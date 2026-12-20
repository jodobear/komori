"""Run from Koodu root. Private KWin and AT-SPI, real GTK client, scripted portal."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import tempfile
import time

FILES = ('valid.json', 'index.html', 'independent.json', 'independent.html')
DECLARATIONS = ('required.json', 'optional.json')
CHOOSER = 'org.freedesktop.portal.FileChooser'
DESKTOP = '/org/freedesktop/portal/desktop'
SERVICE = 'org.freedesktop.portal.Desktop'


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def wait_for(predicate, label):
    from gi.repository import GLib
    limit = time.monotonic() + 6
    context = GLib.MainContext.default()
    while not predicate():
        if time.monotonic() > limit:
            raise TimeoutError(label)
        context.iteration(False)
        time.sleep(.01)


def observe():
    sys.path.insert(0, '/lab')
    from kwin import bus, focus, owner, verify
    import dbus.service

    mode = os.environ['CASE']
    pair = mode in ('pair', 'no-portal', 'lost-portal')
    libc = ctypes.CDLL(None)
    require(libc.prctl(36, 1, 0, 0, 0) == 0, 'cannot observe orphaned children')
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    require(fd >= 0, 'inotify')
    paths = [Path('/tmp') / name for name in FILES]
    for index, path in enumerate(paths, 1):
        path.write_bytes(Path(path.name).read_bytes())
        require(libc.inotify_add_watch(fd, bytes(path), 32) == index, 'private file watch')

    def events():
        if not select.select([fd], [], [], 0)[0]:
            return []
        rows = list(struct.iter_unpack('iIII', os.read(fd, 4096)))
        require(all(row[1:] == (32, 0, 0) for row in rows), rows)
        return [row[0] for row in rows]

    address = os.environ['DBUS_SESSION_BUS_ADDRESS']
    require(address.startswith('unix:path=/run/test/'), 'unexpected D-Bus address')
    os.environ.update(AT_SPI_BUS_ADDRESS=address, GTK_A11Y='atspi')
    os.environ.pop('NO_AT_BRIDGE', None)
    registry = subprocess.Popen(['/usr/libexec/at-spi2-registryd'])
    wait_for(lambda: 'org.a11y.atspi.Registry' in bus.list_names(), 'registry')
    interface = 'org.freedesktop.DBus'
    pid_for = dbus.Interface(bus.get_object(interface, '/org/freedesktop/DBus'), interface).GetConnectionUnixProcessID
    require(pid_for('org.a11y.atspi.Registry') == registry.pid, 'wrong accessibility registry')
    pending, closed, requests = [], [], {}

    class Request(dbus.service.Object):
        @dbus.service.method('org.freedesktop.portal.Request', in_signature='', out_signature='',
                             path_keyword='path', sender_keyword='sender')
        def Close(self, path, sender):
            closed.append((sender, path))
            print('CLOSE', sender, path, flush=True)

    class Portal(dbus.service.Object):
        @dbus.service.method('org.freedesktop.portal.Settings', in_signature='as', out_signature='a{sa{sv}}')
        def ReadAll(self, namespaces):
            return {}

        @dbus.service.method(dbus.PROPERTIES_IFACE, in_signature='s', out_signature='a{sv}')
        def GetAll(self, interface):
            return {'version': dbus.UInt32(4)} if interface == CHOOSER else {}

        @dbus.service.method(CHOOSER, in_signature='ssa{sv}', out_signature='o', sender_keyword='sender')
        def OpenFile(self, parent, title, options, sender):
            token = options['handle_token']
            path = '/org/freedesktop/portal/desktop/request/' + sender[1:].replace('.', '_') + '/' + token
            require(path not in requests, 'reused request token')
            requests[path] = Request(bus, path)
            pending.append((sender, title, options, path))
            return path

    if mode != 'no-portal':
        portal = Portal(dbus.service.BusName(SERVICE, bus), DESKTOP)
    else:
        require(SERVICE not in bus.list_names(), 'unexpected portal')
    start = set(bus.list_names())
    app = subprocess.Popen(['./koodu', *(paths[:2] if pair else [])], stdout=subprocess.DEVNULL)

    def mapped():
        require(app.poll() is None, f'exited before mapping, code {app.returncode}')
        return verify(app.pid, waiting=True)

    wait_for(mapped, 'missing inspector window')

    def guard():
        require(app.poll() is None, f'inspector exited, code {app.returncode}')
        require(os.path.samefile(f'/proc/{app.pid}/exe', 'koodu'), 'different client')
        verify(app.pid)

    time.sleep(.4)
    guard()
    clients = [n for n in set(bus.list_names()) - start if n.startswith(':') and pid_for(n) == app.pid]
    actions = None
    root = '/org/a11y/atspi/accessible/root'
    accessible = 'org.a11y.atspi.Accessible'
    for client in clients:
        try:
            group = dbus.Interface(bus.get_object(client, '/org/koodu/Inspector', introspect=False), 'org.gtk.Actions')
            names = set(map(str, group.List(timeout=2)))
        except dbus.DBusException:
            continue
        require({'quit', 'reload'} <= names and (pair or 'open' in names), sorted(names))
        actions = group
        break
    require(actions is not None, 'missing GTK actions')

    quit_at = None

    def send(name, expect_disabled=False):
        nonlocal quit_at
        guard()
        enabled, signature, _ = actions.Describe(name, timeout=2)
        require(not signature and pid_for(client) == app.pid, name)
        if expect_disabled:
            require(not enabled, f'{name} must be disabled')
            print('DISABLED', name, flush=True)
            return
        require(enabled, name)
        if name == 'quit':
            require(quit_at is None, 'duplicate quit')
            quit_at = time.monotonic()
        actions.Activate(name, dbus.Array([], signature='v'), dbus.Dictionary({}, signature='sv'), timeout=2)
        print('ACTION', name, flush=True)

    def tree():
        guard()
        labels = []
        for address in clients:
            require(app.poll() is None, f"inspector exited before capture, code {app.returncode}")
            require(pid_for(address) == app.pid, 'wrong accessibility owner')
            def visit(path):
                require(len(labels) < 128, 'unbounded accessibility tree')
                node = bus.get_object(address, path, introspect=False)
                obj = dbus.Interface(node, accessible)
                role = str(obj.GetRoleName(timeout=2))
                name = str(dbus.Interface(node, dbus.PROPERTIES_IFACE).Get(accessible, 'Name', timeout=2))
                labels.append((role, name))
                for sender, child in obj.GetChildren(timeout=2):
                    require(sender == address, 'different owner')
                    visit(child)
            try:
                visit(root)
            except dbus.DBusException:
                if labels:
                    raise
                continue
            break
        guard()
        require(labels, 'missing AT-SPI tree')
        return labels

    def check(stage, expected=None, opened=(), verdict=None):
        deadline = time.monotonic() + 5
        # Hold each chooser reply while looking for early reads. Allow
        # asynchronous verification or a disappearing portal to settle.
        wanted = 'Verified build' if expected else verdict
        while True:
            time.sleep(.2)
            labels = tree()
            if not wanted or ('label', wanted) in labels or time.monotonic() > deadline:
                break
        actual = events()
        print('STATE', stage, json.dumps([actual, labels]), flush=True)
        require(actual == list(opened), (stage, actual, opened))
        text = [title for role, title in labels if role == 'label']
        joined = ' '.join(text)
        policy = ('No grant · No bound document · No available domains\n'
                  'Execution blocked until browser containment is verified.')
        require(text.count(policy) == 1, 'missing blocked policy')
        if not pair and stage == 'idle':
            for button in ('Open', 'Reload', 'Quit'):
                require(any(r == 'button' and n.startswith(button) for r, n in labels), f'missing {button}')
        # Same publisher, identifier and bytes across the three A manifests.
        # Match the complete set so a previous manifest ID cannot stay visible.
        known, wanted_fields = set(), set()
        for manifest in (*FILES[::2], *DECLARATIONS):
            event = json.loads(Path(manifest).read_bytes())
            fields = {event['id'], event['pubkey'], *(v for k, v in event['tags'] if k in ('d', 'x'))}
            known.update(fields)
            if manifest == expected:
                wanted_fields = fields
        require({field for field in known if field in joined} == wanted_fields, (stage, 'incorrect identity'))
        # A one-event history can repeat the current verdict verbatim.
        current = text[:text.index('Recent decisions · newest first')]
        outcomes = {'Verified build', 'Build refused', 'Missing required domains'}
        expected_outcomes = [wanted] if wanted in outcomes else []
        require([name for name in current if name in outcomes] == expected_outcomes, stage)
        declarations = []
        if verdict == 'Missing required domains':
            declarations = ['Required    shell']
        elif expected:
            optional = 'shell' if expected == 'optional.json' else 'None'
            declarations = [f'Required    None\nOptional    {optional}']
        require([name for name in text if name.startswith(('Required ', 'Optional '))] == declarations,
                (stage, 'wrong declarations'))
        if verdict:
            require(verdict in text, stage)
        if verdict == 'Build refused':
            require('HTML differs' in joined, stage)

    if pair:
        check('pair', FILES[0], [1, 2])
        if mode != 'pair':
            send('open')
            if mode == 'lost-portal':
                wait_for(lambda: pending, 'missing request before portal disconnect')
                require(len(pending) == 1 and pid_for(pending[0][0]) == app.pid, pending)
                check('before disconnect', verdict='Choosing files…')
                guard()
                bus.release_name(SERVICE)
                require(SERVICE not in bus.list_names(), 'portal still active')
                # The old owner surrendered its name but keeps its connection.
                wait_for(lambda: closed, 'missing Request.Close after portal loss')
                require(closed == [(pending[0][0], pending[0][3])], ('wrong portal-loss Close', closed))
            check(mode, verdict='File chooser unavailable')
        send('quit')
    else:
        check('idle', verdict='Inspect a local napplet')
        exercise(send, check, events, paths, pending, closed, guard, bus, app, pid_for)

    require(quit_at is not None, 'missing quit')
    status = app.wait(max(0, quit_at + 5 - time.monotonic()))
    elapsed = time.monotonic() - quit_at
    require(elapsed <= 5, 'shutdown exceeded five seconds')
    require(status == 0 and not events(), 'abnormal exit or late file open')
    registry.terminate()
    registry.wait(3)
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise RuntimeError('child outlived app')
    print('RESULT', json.dumps(dict(case=os.environ['CASE'], run=os.environ['RUN'], status=status, children=0,
                                   focus=focus, pid=app.pid, kwin=int(owner), exit_seconds=elapsed)), flush=True)


def exercise(send, check, events, paths, pending, closed, guard, bus, app, pid_for):
    import dbus.service

    def request(stage):
        wait_for(lambda: pending, f'missing chooser {stage}')
        require(len(pending) == 1, 'concurrent chooser requests')
        sender, title, options, path = pending.pop()
        require(pid_for(sender) == app.pid and not options.get('multiple'), 'wrong chooser owner or type')
        print('REQUEST', stage, title, path, flush=True)
        check(stage, verdict='Choosing files…')
        return sender, path

    def respond(target, choices):
        sender, path = target
        result = dbus.lowlevel.SignalMessage(path, 'org.freedesktop.portal.Request', 'Response')
        result.set_destination(sender)
        fields = {'uris': dbus.Array(choices, signature='s')}
        if not choices and os.environ['CASE'] == 'empty-cancel':
            fields = {}
        result.append(int(not choices), fields, signature='ua{sv}')
        print('RESPONSE', path, fields, flush=True)
        guard()
        bus.send_message(result)
        bus.flush()

    def reply(stage, index):
        respond(request(stage), [] if index is None else [paths[index].as_uri()])

    send('open')
    reply('first', None)
    check('cancelled', verdict='Open cancelled')
    send('open')
    respond(request('two paths'), [p.as_uri() for p in paths[:2]])
    check('invalid selection', verdict='Choose one local file')
    send('open')
    respond(request('nonlocal'), ['resource:///no-local-path'])
    check('local only', verdict='Choose one local file')
    send('open')
    reply('A manifest', 0)
    reply('A HTML', 1)
    check('verified A', FILES[0], [1, 2])
    for stage, name in [('required', 'required.json'), ('optional', 'optional.json'),
                        ('required again', 'required.json'), ('restored A', FILES[0])]:
        guard()
        paths[0].write_bytes(Path(name).read_bytes())
        require(events() == [1], 'unexpected manifest writer')
        send('reload')
        if name == 'required.json':
            check(stage, opened=[1, 2], verdict='Missing required domains')
        else:
            check(stage, name, [1, 2])
    send('open')
    reply('B manifest', 2)
    reply('B HTML cancelled', None)
    check('cancelled replacement', verdict='Open cancelled')
    send('reload', expect_disabled=True)
    check('cannot reload cancelled input', verdict='Open cancelled')
    send('open')
    reply('staged A', 0)
    retired = request('held A HTML')
    send('cancel')
    wait_for(lambda: closed, 'expected Request.Close after cancellation')
    require(closed == [retired], ('wrong request closed', closed))
    check('cancelled from host', verdict='Open cancelled')
    send('open')
    fresh = request('new B manifest')
    respond(retired, [paths[1].as_uri()])
    check('late A reply', verdict='Choosing files…')
    respond(fresh, [paths[2].as_uri()])
    reply('new B HTML', 3)
    check('verified B', FILES[2], [3, 4])
    for changed in (True, False):
        guard()
        data = Path(FILES[3]).read_bytes()
        paths[3].write_bytes(data[:-1] + bytes([data[-1] ^ int(changed)]))
        require(events() == [4], 'unexpected writer')
        send('reload')
        if changed:
            check('bad B', opened=[3, 4], verdict='Build refused')
        else:
            check('good B', FILES[2], [3, 4])
    send('open')
    final = request('pending quit')
    require(closed == [retired], ('unexpected Close', closed))
    send('quit')
    wait_for(lambda: len(closed) >= 2, 'missing Request.Close on shutdown')
    require(closed == [retired, final], ('wrong shutdown Close', closed))


def launch():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    modes = parser.add_mutually_exclusive_group()
    for name in ('pair', 'empty-cancel', 'no-portal', 'lost-portal'):
        modes.add_argument('--' + name, dest='mode', action='store_const', const=name)
    args = parser.parse_args()
    mode = args.mode or 'open'
    binary = args.binary.resolve(strict=True)
    require(binary.name == 'koodu', 'expected inspector binary')
    dev = Path.cwd() / 'dev'
    sys.path.insert(0, str(dev / 'browser'))
    from isolated import command
    dest = Path(tempfile.mkdtemp(prefix='koodu-picker-'))
    print(dest, flush=True)
    def keep(name, content):
        (dest / name).write_bytes(content)
    keep('session.py', Path(__file__).read_bytes())
    paths = [binary, dest / 'session.py', dev / 'browser/dbus.conf', dev / 'browser/kwin.py',
             *(dev / 'admission' / name for name in (*FILES, *DECLARATIONS))]
    cmd = command(dest, keep, paths, mode)
    tracked = paths + [dev / 'browser/isolated.py', Path('/usr/bin/kwin_wayland'),
                       Path('/usr/libexec/at-spi2-registryd'), Path('desktop/Cargo.lock').resolve(), Path('Cargo.lock').resolve()]
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip()
    keep('inputs.json', json.dumps(dict(command=cmd, revision=revision,
         hashes={str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked})).encode())
    result = subprocess.run(cmd, env={'PATH': '/usr/bin:/bin'}, capture_output=True, timeout=60)
    keep('stdout', result.stdout)
    keep('stderr', result.stderr)
    require(result.returncode == 0, f'private KWin exited {result.returncode}, see {dest}/stderr')
    [out] = [json.loads(l[7:]) for l in result.stdout.splitlines() if l.startswith(b'RESULT ')]
    require(out['run'] == dest.name and out['case'] == mode, 'wrong run')
    require(json.dumps([out['children'], out['status']]) == '[0, 0]', 'teardown')
    require(type(out['exit_seconds']) is float and 0 < out['exit_seconds'] <= 5, 'shutdown deadline')
    require(out['pid'] != out['kwin'] and out['focus'] and all(
        json.dumps(row) == json.dumps([[out['pid'], True]]) for row in out['focus']), 'missing focus')
    stages = [line[6:].split(b' [', 1)[0].decode() for line in result.stdout.splitlines() if line.startswith(b'STATE ')]
    expected = [
        'idle', 'first', 'cancelled', 'two paths', 'invalid selection', 'nonlocal', 'local only', 'A manifest', 'A HTML', 'verified A',
        'required', 'optional', 'required again', 'restored A', 'B manifest',
        'B HTML cancelled', 'cancelled replacement', 'cannot reload cancelled input',
        'staged A', 'held A HTML', 'cancelled from host', 'new B manifest', 'late A reply',
        'new B HTML', 'verified B', 'bad B', 'good B', 'pending quit',
    ]
    if mode == 'pair':
        expected = ['pair']
    elif mode == 'no-portal':
        expected = ['pair', 'no-portal']
    elif mode == 'lost-portal':
        expected = ['pair', 'before disconnect', 'lost-portal']
    require(stages == expected, ('incomplete run', stages))
    print('PASS', mode)


if __name__ == '__main__':
    if __file__ == '/lab/session.py':
        observe()
    else:
        launch()
