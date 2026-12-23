"""Run from Komori root. Private KWin and AT-SPI, real GTK client, scripted or installed portal."""
import argparse
from contextlib import contextmanager
import ctypes
import hashlib
from itertools import groupby
import json
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import tempfile
import time

FILES = ('valid.json', 'index.html', 'independent.json', 'independent.html')
DECLARATIONS = ('required.json', 'optional.json')
RECORDING_RECOVERY_FIXTURE = 'blank.json'
CHOOSER = 'org.freedesktop.portal.FileChooser'
DESKTOP = '/org/freedesktop/portal/desktop'
SERVICE = 'org.freedesktop.portal.Desktop'
INSPECTOR_TITLE = 'Komori #1'
APP_PATH = '/org/komori/Inspector'
WINDOW_ACTIONS = {
    'focus-address', 'resolve', 'pin', 'refresh', 'open', 'recording', 'reload', 'cancel',
    'new-window', 'close-window',
}
MISSING_DBUS_METHOD = {
    'org.freedesktop.DBus.Error.UnknownInterface',
    'org.freedesktop.DBus.Error.UnknownMethod',
    'org.freedesktop.DBus.Error.UnknownObject',
}
ADDRESS_CASES = ('address', 'address-2x')
HELD_CASES = ('recording-cancel', 'recording-close-event', 'recording-close-html')
TRACED_RECORDING_CASES = (*HELD_CASES, 'recording-timeout')
RECORDING_CASES = ('recording', 'recording-2x', *TRACED_RECORDING_CASES)
FOLDER_HELD = 'recording-folder-held'
FOLDER_CASES = ('recording-folder', 'recording-folder-2x', 'recording-folder-no-portal', FOLDER_HELD)
GUIDE_DISMISS = {
    'guide': 'cancel', 'guide-shortcut': 'focus', 'guide-toggle': 'guide',
    'guide-details': 'cancel', 'guide-report': 'space',
}
GUIDE_CASES = tuple(GUIDE_DISMISS)
POPUP_CASES = (*GUIDE_CASES, 'sessions')
COMPACT_CASES = ('compact', *POPUP_CASES)
SESSION_BUTTONS = ['New window', f'Show {INSPECTOR_TITLE}', f'Close {INSPECTOR_TITLE}', 'Session bar']
COMPACT_TRAVERSAL = ('Keyboard guide', 'Resolve', 'Pin', 'Refresh', 'Open', 'Clear address', 'Quit',
                     'Show recording details')
ENTRY_CASES = (*COMPACT_CASES, *ADDRESS_CASES, *RECORDING_CASES, *FOLDER_CASES)
FOLDER_TRACE = Path('/tmp/folder.trace')
FOLDER_BUTTON = 'Recording…'
FOLDER_PENDING = 'Choosing recording folder…'
FOLDER_CANCELLED = 'Recording selection cancelled'
FOLDER_INVALID = 'Choose one local recording folder'
FOLDER_UNAVAILABLE = ('Recording chooser unavailable. Start the desktop file chooser portal '
                      'or use komori --recording DIRECTORY.')
KEYBOARD_CASES = ('keyboard', 'keyboard-2x', 'pending-f12', *ENTRY_CASES)
SENSITIVE = 1 << 24  # AT-SPI reports sensitivity for GTK controls.
FOCUSED = 1 << 12
FOCUS_ROLES = ('button', 'text box', 'group', 'toggle button', 'menu button')
NAMED_ADDRESS = (
    'naddr1qq9xkmm0v36j6ar9wd6qygxlcy27a4t0clnweksqywgmeh37hdrurtw8ejygk6sqwr9ftzp3hypsgqqq3yus'
    'zythwden5te0dahx2tn90psk6urvv5q3zamnwvaz7tm5wahjuetcv9khqmr929zypd'
)
FIRST_PIN = 'nevent1qqswkrsr4c7uwjeyq59e3xcv4z8lkmyguf8fkw63p2h2d7dxcymq95gzzh23p'
ALTERNATE_PIN = 'nevent1qqsw72tan2zk2re36r24l68u7wy0f5hlcajc6258z02wpcxfy23vmngn3v7mh'
POLICY = ('No grant · No bound document · No available domains\n'
          'Execution blocked until browser containment is verified.')
RECORDING_POLICY = ('No grant · No bound document · No available domains\n'
                    'Permissions never requested · Execution never attempted.')
READ_STATES = {
    'reading': ('Choosing files…', 'Verifying build…'),
    'cancelling': ('Verifying build…', 'Cancelling inspection…'),
    'discarded': ('Cancelling inspection…', 'Inspection cancelled'),
}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def check_sessions_tree(labels, groups, popup):
    drawers = [buttons for buttons in groups if any(name == 'New window' for name, _ in buttons)]
    require(len(drawers) == int(popup), 'wrong number of accessible Sessions popovers')
    buttons = drawers[0] if popup else []
    names = [name for name, _ in buttons]
    require(names == (SESSION_BUTTONS if popup else []), ('wrong Sessions actions', names))
    toolbar = [node for role, name, node in labels if (role, name) == ('button', 'New window')
               and (name, node) not in buttons]
    require(len(toolbar) == 1, 'missing or duplicate toolbar New window')
    return toolbar[0]


def wait_for(predicate, label, timeout=6):
    from gi.repository import GLib
    limit = time.monotonic() + timeout
    context = GLib.MainContext.default()
    while not predicate():
        if time.monotonic() > limit:
            raise TimeoutError(label)
        context.iteration(False)
        time.sleep(.01)


def keyboard(owner, clock=time.monotonic_ns):
    # Bind only the disposable compositor already authenticated by kwin.verify.
    import socket
    peer = socket.socket(socket.AF_UNIX)
    peer.settimeout(2)
    peer.connect('/run/test/koodu-test')
    require(struct.unpack('3i', peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0] == owner,
            'wrong keyboard peer')
    def words(*values):
        return struct.pack(f'={len(values)}I', *values)
    def string(text):
        buf = text.encode() + b'\0'
        return words(len(buf)) + buf + bytes(-len(buf) % 4)
    def send(obj, op, args):
        peer.sendall(words(obj, (8 + len(args)) << 16 | op) + args)
        if obj == 4 and op == 10 and os.environ['CASE'] in ENTRY_CASES:
            print('KEYEVENT', *struct.unpack('=II', args), flush=True)
    def events():
        send(1, 0, words(3))  # wl_display.sync
        while True:
            obj, header = struct.unpack('=II', peer.recv(8, socket.MSG_WAITALL))
            size, op = header >> 16, header & 65535
            require(8 <= size <= 4096, 'bad Wayland event size')
            payload = peer.recv(size - 8, socket.MSG_WAITALL) if size > 8 else b''
            require(len(payload) == size - 8 and (obj, op) != (1, 0), 'failed Wayland request')
            if (obj, op) == (3, 0):
                return
            yield obj, op, payload
    send(1, 1, words(2))  # wl_display.get_registry
    interface = 'org_kde_kwin_fake_input'
    [name] = [struct.unpack_from('=I', data)[0] for obj, op, data in events()
              if (obj, op) == (2, 0) and data[4:-4] == string(interface)
              and struct.unpack('=I', data[-4:])[0] >= 4]
    send(2, 0, words(name) + string(interface) + words(4, 4))
    send(4, 0, string('Komori picker test') + string('Check inspector keyboard shortcuts'))
    def press(name):
        if name in ('/tmp/.valid.json', '/tmp/.index.html'):
            codes = dict(zip('qwertyuiopasdfghjklzxcvbnm./',
                             [*range(16, 26), *range(30, 39), *range(44, 51), 52, 53], strict=True))
            for code in [codes[c] for c in name] + [28]:
                if code == 28:
                    submit = clock()
                send(4, 10, words(code, 1))
                send(4, 10, words(code, 0))
                time.sleep(.03)
            return submit
        if name.startswith('type:'):
            codes = dict(zip('1234567890qwertyuiopasdfghjklzxcvbnm',
                             [*range(2, 12), *range(16, 26), *range(30, 39), *range(44, 51)], strict=True))
            for char in name[5:]:
                code = codes[char]
                send(4, 10, words(code, 1))
                send(4, 10, words(code, 0))
                time.sleep(.005)
            print('KEY typed fixture', flush=True)
            return clock()
        keys = {
            'focus': (29, 38), 'select': (29, 30), 'copy': (29, 46), 'paste': (29, 47),
            'backspace': (14,), 'tab': (15,), 'backtab': (42, 15), 'space': (57,), 'f5': (63,), 'enter': (28,),
            'guide': (64,), 'new-window': (29, 49), 'close-window': (29, 17),
            'sessions': (29, 42, 31),
            'open': (29, 24), 'recording': (29, 42, 24), 'preview': (29, 28),
            'reload': (29, 19), 'pin': (29, 25), 'cancel': (1,), 'quit': (29, 16), 'f12': (88,),
        }[name]
        started = clock()
        for code in keys:
            send(4, 10, words(code, 1))
        for code in reversed(keys):
            send(4, 10, words(code, 0))
        print('KEY', name, flush=True)
        return started
    return press


def current_labels(labels):
    text = [title for role, title in labels if role == 'label']
    return text[:text.index('Recent decisions · newest first')]


def identity_text(event):
    tags = {k: v for k, v in event['tags']}
    return (f"Identifier    {tags['d']}\nPublisher     {event['pubkey']}\n"
            f"Manifest ID   {event['id']}\nSHA-256       {tags['x']}")


def check_read_sample(stage, current, settled=False):
    before, wanted = READ_STATES[stage]
    report = current[current.index('Quit') + 1:]
    require(report == [wanted, POLICY, ''] or (not settled and report == [before, POLICY, '']),
            (stage, 'unexpected inspection report'))


def check_read_states(lines, replacement):
    for line in lines:
        if not line.startswith(b'STATE '):
            continue
        stage, record = line[6:].split(b' [', 1)
        opened, labels = json.loads(b'[' + record)
        stage = stage.decode()
        current = current_labels(labels)
        if stage in READ_STATES:
            check_read_sample(stage, current, settled=True)
        elif stage == 'reloaded optional':
            require(current[current.index('Quit') + 1:] == [
                'Verified build', POLICY, identity_text(replacement), 'Required    None\nOptional    shell'
            ], 'wrong replacement report')
        require(opened == {'reading': [1], 'discarded': [2], 'reloaded optional': [1, 2]}.get(stage, []),
                (stage, 'wrong file opens'))


def sample_offsets(text):
    # GTK returned first-line coordinates for the next line after two middle dots.
    if not text.isascii():
        return []
    offsets = []
    start = 0
    for line in text.split('\n'):
        # The fixtures separate each field name and its value with padding.
        value = line.partition('  ')[2].lstrip()
        offsets.extend([start, start + len(line) - 1])
        if value:
            offsets.append(start + len(line) - len(value))
        start += len(line) + 1
    return sorted(set(offsets))


def check_bounds(window, rows, expected, viewport=None):
    def fits(box, outer):
        x, y, w, h = box
        left, top, width, height = outer
        return (all(type(n) is int for n in box) and w > 0 and h > 0 and x >= left and y >= top
                and x + w <= left + width and y + h <= top + height)

    require(window == [0, 0, 760, 640], 'unexpected inspector bounds')
    if viewport is not None:
        require(fits(viewport, window), 'report viewport outside window')
    require([text for text, _, _ in rows] == expected, 'wrong current report')
    bottom = 0
    for text, box, samples in rows:
        require(fits(box, window), 'report label outside window')
        if viewport is not None:
            require(fits(box, viewport), 'report label outside viewport')
        require(box[1] >= bottom, 'overlapping report labels')
        bottom = box[1] + box[3]
        require(all(type(i) is int for i, _ in samples)
                and [i for i, _ in samples] == sample_offsets(text), 'missing character sample')
        require(all(fits(rect, box) for _, rect in samples), 'character outside label')
        row_bottom = 0
        for (i, prev), (j, rect) in zip(samples, samples[1:]):
            row_bottom = max(row_bottom, prev[1] + prev[3])
            if '\n' not in text[i:j] and prev[1] == rect[1]:
                require(prev[0] + prev[2] <= rect[0], 'characters out of order')
            else:
                require(row_bottom <= rect[1], 'lines out of order')


def check_history(stage, labels, history):
    # Derive decisions from scripted actions, never from the displayed verdict.
    if stage == 'fresh':
        history.clear()
    if stage in ('required', 'optional', 'required again', 'restored A', 'B manifest',
                 'bad B', 'good B', 'pending quit', 'reloaded optional', 'before disconnect',
                 'no-portal') or (stage == 'choose manifest' and history):
        history.insert(0, 'Previous inspection cleared')
    if stage in ('verified A', 'verified B', 'pair', 'optional', 'restored A', 'good B', 'reloaded optional'):
        history.insert(0, 'Verified build')
    elif stage in ('required', 'required again'):
        history.insert(0, 'Missing required domains')
    elif stage in ('cancelled', 'cancelled HTML', 'cancelled replacement', 'cancelled from host'):
        history.insert(0, 'Open cancelled')
    elif stage in ('invalid selection', 'local only'):
        history.insert(0, 'Choose one local file')
    elif stage in ('no-portal', 'lost-portal'):
        history.insert(0, 'File chooser unavailable')
    elif stage == 'bad B':
        history.insert(0, 'Build refused')
    elif stage == 'discarded':
        history.insert(0, 'Inspection cancelled')
    del history[6:]
    marker = ['label', 'Recent decisions · newest first']
    require(labels.count(marker) == 1 and labels[-2:] == [marker, ['label', '   ·   '.join(history)]],
            (stage, 'wrong decision history'))


def check_reports(lines, stages, *, compact=False):
    history = []
    reports = {'pair', 'verified A', 'required', 'optional', 'required again', 'restored A',
               'verified B', 'bad B', 'good B', 'reloaded optional'}
    waiting = None
    seen = []
    for line in lines:
        if line.startswith(b'STATE '):
            require(waiting is None, 'missing report bounds')
            stage, record = line[6:].split(b' [', 1)
            _, labels = json.loads(b'[' + record)
            # The narrow report can already overflow on the idle screen.
            if compact and labels[-2:] == [['scroll bar', ''], ['generic', '']]:
                labels = labels[:-2]
            check_history(stage.decode(), labels, history)
            if stage.decode() in reports:
                text = current_labels(labels)
                start, = [i for i, label in enumerate(text)
                          if label in ('Verified build', 'Missing required domains', 'Build refused')]
                waiting = (stage.decode(), [label for label in text[start:] if label])
        elif line.startswith(b'BOUNDS '):
            stage, window, rows = json.loads(line[7:])
            require(waiting and waiting[0] == stage, 'unexpected report bounds')
            check_bounds(window, rows, waiting[1])
            seen.append(stage)
            waiting = None
    require(waiting is None and seen == [s for s in stages if s in reports], 'missing report bounds')


def report_bounds(stage, nodes, expected, *, prefix=False):
    import dbus

    def bounds(node):
        component = dbus.Interface(node, 'org.a11y.atspi.Component')
        return list(map(int, component.GetExtents(dbus.UInt32(1), timeout=2)))

    window, = [node for role, _, node in nodes if role == 'window']
    rows = []
    for role, text, node in nodes:
        if role != 'label' or not text:
            continue
        if text == 'Recent decisions · newest first':
            break
        if not rows and text != expected[0]:
            continue
        api = dbus.Interface(node, 'org.a11y.atspi.Text')
        samples = [(i, list(map(int, api.GetCharacterExtents(i, dbus.UInt32(1), timeout=2))))
                   for i in sample_offsets(text)]
        rows.append((text, bounds(node), samples))
        if prefix and len(rows) == len(expected):
            break
    size = bounds(window)
    viewport, = [bounds(node) for _, name, node in nodes if name == 'Inspection report']
    check_bounds(size, rows, expected, viewport)
    print('VIEWPORT', stage, json.dumps(viewport), flush=True)
    print('BOUNDS', json.dumps([stage, size, rows]), flush=True)


def check_prompt(stage, title):
    expected = {
        'choose manifest': 'Choose the signed manifest (1 of 2) · Komori #1',
        'pending HTML': 'Choose the napplet HTML (2 of 2) · Komori #1',
        'pending quit': 'Choose the signed manifest (1 of 2) · Komori #1',
    }
    if stage in expected:
        require(title == expected[stage], (stage, title))


def check_shutdown(final, closed, pending, gone, start, close_times):
    require(closed == [final] and not pending, ('wrong shutdown Close', closed))
    require(len(gone) == 1 and gone[0][:2] == (final[0], ''), ('unexpected client change', gone))
    require(len(close_times) == 1 and start < close_times[0] <= gone[0][2], 'Close outside shutdown')


def check_restart(lines, out):
    names = (b'STOP ', b'CLOSE ', b'DISCONNECTED ', b'REAPED ', b'DISABLED ', b'LATE ')
    records = [line for line in lines if line.startswith(names)]
    require([line.split()[0] for line in records] == [name.strip() for name in names],
            'missing or reordered restart evidence')
    stop, close, gone, reaped, disabled, late = records
    _, action, old, path = stop.split()
    require(action.decode() == out['case'].partition('-')[2] and close.split()[1:] == [old, path],
            'wrong stopped request')
    _, sender, start, end, disconnect = gone.split()
    require(sender == old and 0 < int(start) < int(end) <= int(disconnect), 'wrong disconnect')
    first = json.loads(reaped[7:])
    require(first['pid'] not in (out['pid'], out['kwin']) and first['focus'] and all(
        json.dumps(row) == json.dumps([[first['pid'], True]]) for row in first['focus']), 'old focus')
    require(json.dumps(first['status']) == '0' and type(first['exit_seconds']) is float
            and 0 < first['exit_seconds'] <= 5, 'first inspector exit')
    require(int(disconnect) - int(start) <= first['exit_seconds'] * 1e9, 'disconnect after exit')
    _, fresh, stale, current = late.split()
    require(disabled == b'DISABLED reload' and old != fresh and path == stale != current,
            'wrong restart request')
    requests = [line.split()[-1] for line in lines if line.startswith(b'REQUEST ')]
    replies = [line.split()[1] for line in lines if line.startswith(b'RESPONSE ')]
    require(len(requests) == len(set(requests)) == 6 and requests[3] == path and requests[5] == current,
            'wrong request sequence')
    for request, owner in zip(requests, [old] * 4 + [fresh] * 2):
        require(owner.startswith(b':') and request.split(b'/')[-2] == owner[1:].replace(b'.', b'_'),
                'wrong request owner')
    require(replies == requests[:3] + [requests[4], stale, current], 'wrong response sequence')
    states = {}
    sequence = []
    for line in lines:
        kind, _, rest = line.partition(b' ')
        if kind == b'STATE':
            stage, record = rest.split(b' [', 1)
            opened, labels = json.loads(b'[' + record)
            require(opened == {b'verified A': [1, 2], b'verified B': [3, 4]}.get(stage, []),
                    (stage, 'wrong file opens'))
            sequence.append(stage)
            states[stage] = labels
        elif kind in (b'REQUEST', b'RESPONSE', b'STOP', b'CLOSE', b'DISCONNECTED',
                      b'REAPED', b'DISABLED', b'LATE'):
            sequence.append(kind)
        elif kind == b'ACTION':
            sequence.append(rest)
    require(sequence == [
        b'idle', b'open', b'REQUEST', b'A manifest', b'RESPONSE', b'REQUEST', b'A HTML',
        b'RESPONSE', b'verified A', b'open', b'REQUEST', b'choose manifest', b'RESPONSE',
        b'REQUEST', b'pending HTML', b'STOP', *([b'quit'] if action == b'quit' else []),
        b'CLOSE', b'DISCONNECTED', b'REAPED', b'fresh', b'DISABLED', b'open', b'REQUEST',
        b'new B manifest', b'RESPONSE', b'REQUEST', b'new B HTML', b'RESPONSE', b'LATE',
        b'late A reply', b'RESPONSE', b'verified B', b'quit',
    ], 'reordered restart events')
    require(states[b'fresh'] == states[b'idle'], 'old state after restart')
    require(states[b'late A reply'] == states[b'new B HTML'], 'old reply changed the report')


def action_groups(bus, clients):
    import dbus

    apps = []
    for client in clients:
        node = bus.get_object(client, APP_PATH, introspect=False)
        actions = dbus.Interface(node, 'org.gtk.Actions')
        try:
            names = set(map(str, actions.List(timeout=2)))
        except dbus.DBusException as error:
            if error.get_dbus_name() not in MISSING_DBUS_METHOD:
                raise
            continue
        require(names == {'quit'}, ('wrong app actions', sorted(names)))
        apps.append((client, actions))
    require(len(apps) == 1, ('expected one GTK app action group', len(apps)))
    (client, app_actions), = apps

    groups = window_groups(bus, client)
    require(len(groups) == 1, ('expected one GTK window action group', list(groups)))
    window_actions, = groups.values()
    names = set(map(str, window_actions.List(timeout=2)))
    require(names == WINDOW_ACTIONS, ('wrong window actions', sorted(names)))
    return client, app_actions, window_actions


def window_groups(bus, client):
    import dbus
    from xml.etree import ElementTree

    # GTK exports each GtkApplicationWindow under its own toolkit-assigned ID.
    parent = f'{APP_PATH}/window'
    obj = bus.get_object(client, parent, introspect=False)
    xml = dbus.Interface(obj, 'org.freedesktop.DBus.Introspectable').Introspect(timeout=2)
    paths = [node.get('name', '') for node in ElementTree.fromstring(xml).findall('node')]
    groups = {}
    for index in paths:
        require(index.isascii() and index.isdecimal() and index[0] != '0' and index not in groups,
                ('invalid GTK window object path', index))
        node = bus.get_object(client, f'{parent}/{index}', introspect=False)
        groups[index] = dbus.Interface(node, 'org.gtk.Actions')
    return groups


def observe():
    sys.path.insert(0, '/lab')
    from kwin import bus, focus, owner, verify, windows
    import dbus.service

    mode = os.environ['CASE']
    installed = 'KDE_CHOOSER' in os.environ
    delayed = mode == 'cancel-read'
    pair = mode in ('pair', 'no-portal', 'lost-portal')
    libc = ctypes.CDLL(None)
    require(libc.prctl(36, 1, 0, 0, 0) == 0, 'cannot observe orphaned children')
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    require(fd >= 0, 'inotify')
    paths = [Path('/tmp') / ('.' + name if installed or delayed else name) for name in FILES]
    for index, (path, source) in enumerate(zip(paths, FILES, strict=True), 1):
        path.write_bytes(Path(source).read_bytes())
        require(libc.inotify_add_watch(fd, bytes(path), 32) == index, 'private file watch')

    def events():
        if not select.select([fd], [], [], 0)[0]:
            return []
        rows = list(struct.iter_unpack('iIII', os.read(fd, 4096)))
        require(all(row[1:] == (32, 0, 0) for row in rows), rows)
        return [row[0] for row in rows]

    recording = Path('/tmp/recording') if mode in (*COMPACT_CASES, *RECORDING_CASES) else None
    if recording is not None:
        (recording / 'events').mkdir(parents=True)
        for name in ('valid.json', 'optional.json'):
            (recording / 'events' / name).write_bytes(Path(name).read_bytes())
        html = Path('index.html').read_bytes()
        artifact = recording / hashlib.sha256(html).hexdigest()
        artifact.write_bytes(html)
        inputs = [recording / 'events' / name for name in ('valid.json', 'optional.json')]
        for index, path in enumerate([*inputs, artifact], len(FILES) + 1):
            require(libc.inotify_add_watch(fd, bytes(path), 32) == index, 'recording file watch')

    folders = {}
    if mode in FOLDER_CASES:
        html = Path('index.html').read_bytes()
        for key, name in [('a', 'valid.json'), ('b', 'optional.json'), ('empty', None)]:
            folder = folders[key] = Path(f'/tmp/recording-{key}')
            folder.mkdir()
            if name is None:
                continue
            (folder / 'events').mkdir()
            (folder / 'events' / name).write_bytes(Path(name).read_bytes())
            (folder / hashlib.sha256(html).hexdigest()).write_bytes(html)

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
    close_times = []

    class Request(dbus.service.Object):
        @dbus.service.method('org.freedesktop.portal.Request', in_signature='', out_signature='',
                             path_keyword='path', sender_keyword='sender')
        def Close(self, path, sender):
            close_times.append(time.monotonic_ns())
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

    prefix = []
    held = None
    if mode in HELD_CASES:
        import chooser
        # One candidate makes the first open deterministic. Keep both inodes watched.
        inputs[1].rename('/tmp/retired.json')
        held_input = artifact if mode == 'recording-close-html' else inputs[0]
        prefix = chooser.trace([held_input]) + ['-T', '-e', 'inject=read:delay_enter=4s:when=1']
    elif mode == 'recording-timeout':
        import chooser
        prefix = chooser.trace([artifact]) + ['-T', '-e', 'inject=read:delay_enter=7s:when=1']
    elif mode == FOLDER_HELD:
        import chooser
        held_input = folders['a'] / 'events' / 'valid.json'
        require(libc.inotify_add_watch(fd, bytes(held_input), 32) == len(FILES) + 1, 'held event file watch')
        prefix = chooser.trace([held_input]) + ['-T', '-e', 'inject=read:delay_enter=4s:when=1']
    elif mode in FOLDER_CASES:
        prefix = ['./strace', '-D', '-f', '-q', '-ttt', '-yy', '-s', '0', '-T',
                  '-e', 'trace=%file,read,close,getdents64,socket,connect', '-o', str(FOLDER_TRACE)]
    elif mode in ENTRY_CASES:
        prefix = ['./strace', '-D', '-f', '-q', '-s', '128', '-e', 'trace=socket,connect', '-o', '/tmp/network.trace']
    if installed:
        import chooser
        servers, prefix = chooser.start(bus, pid_for, wait_for, paths)
    elif mode not in ('no-portal', 'recording-folder-no-portal'):
        portal = Portal(dbus.service.BusName(SERVICE, bus), DESKTOP)
        if delayed:
            import chooser
            servers = []
            prefix = chooser.trace(paths) + ['-T', '-e', 'inject=read:delay_enter=3s:when=1']
    else:
        require(SERVICE not in bus.list_names(), 'unexpected portal')
    root = '/org/a11y/atspi/accessible/root'
    accessible = 'org.a11y.atspi.Accessible'

    def start_client():
        start = set(bus.list_names())
        if mode in KEYBOARD_CASES:
            os.environ['WAYLAND_DEBUG'] = 'client'
        if 'CPU_LOAD' in os.environ:
            os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
        args = ['--recording', str(recording)] if recording is not None else paths[:2] if pair else []
        if mode in COMPACT_CASES:
            # Disposable keyfile and HOME inside the private KWin session only.
            os.environ['GSETTINGS_BACKEND'] = 'keyfile'
            for key, value in [('text-scaling-factor', '2.0'), ('enable-animations', 'false')]:
                command = ['/usr/bin/gsettings', 'set', 'org.gnome.desktop.interface', key, value]
                subprocess.run(command, check=True)
                command[1] = 'get'
                require(subprocess.check_output(command[:-1], text=True).strip() == value, key)
        app = subprocess.Popen([*prefix, './komori', *args], stdout=subprocess.DEVNULL)

        parent = None
        popup_window = None

        def guard(*, popup=False, waiting=False):
            nonlocal parent, popup_window
            require(app.poll() is None, f'inspector exited, code {app.returncode}')
            rows = windows(identify=True)
            if parent is None and waiting and not rows:
                return False
            require(os.path.samefile(f'/proc/{app.pid}/exe', 'komori'), 'different client')
            if parent is None:
                require(len(rows) == 1 and rows[0][:3] == [app.pid, True, INSPECTOR_TITLE] and rows[0][3],
                        ('wrong inspector window', rows))
                parent, = rows
            require(parent in rows, ('lost original inspector window', rows))
            others = [row for row in rows if row != parent]
            require(len(rows) == 1 + len(others), ('duplicate inspector window', rows))
            if mode not in POPUP_CASES:
                require(not others and not popup, ('extra window', rows))
            require(len(others) <= 1, ('extra popup window', rows))
            if others:
                child, = others
                require(child[:3] == [app.pid, False, ''] and child[3] and child[3] != parent[3],
                        ('unexpected popup', child))
                if popup_window is None:
                    require(popup, 'unexpected popup before opening it')
                    popup_window = child
                require(child == popup_window, 'popup changed identity')
            if bool(others) != popup:
                require(waiting, ('wrong popup window state', rows))
                return False
            focus.append([parent[:2]])
            return [parent, *others]

        wait_for(lambda: guard(waiting=True), 'missing inspector window', timeout=20 if installed else 6)
        time.sleep(.4)
        guard()
        clients = sorted(n for n in set(bus.list_names()) - start if n.startswith(':') and pid_for(n) == app.pid)
        client, app_actions, window_actions = action_groups(bus, clients)

        def action(name):
            require(app.poll() is None and pid_for(client) == app.pid, 'wrong action owner')
            return app_actions if name == 'quit' else window_actions

        roots = []
        for address in clients:
            require(pid_for(address) == app.pid, 'wrong accessibility owner')
            api = dbus.Interface(bus.get_object(address, root, introspect=False), accessible)
            try:
                role = str(api.GetRoleName(timeout=2))
            except dbus.DBusException as error:
                if error.get_dbus_name() not in MISSING_DBUS_METHOD:
                    raise
                continue
            require(role == 'application', ('wrong AT-SPI root role', role))
            roots.append((address, api))
        require(len(roots) == 1, ('expected one AT-SPI app root', len(roots)))
        (address, api), = roots
        frame_path = None

        def tree(*, popup=False):
            nonlocal frame_path
            guard(popup=popup)
            require(pid_for(address) == app.pid, 'wrong accessibility owner')
            children = api.GetChildren(timeout=2)
            require(len(children) == 1, ('expected one AT-SPI inspector frame', children))
            (sender, frame), = children
            require(sender == address and (frame_path is None or frame_path == frame), 'wrong AT-SPI frame')
            frame_path = frame
            labels = []
            groups = []

            def visit(path, session_buttons=None):
                require(len(labels) < 128, 'unbounded accessibility tree')
                node = bus.get_object(address, path, introspect=False)
                obj = dbus.Interface(node, accessible)
                role = str(obj.GetRoleName(timeout=2))
                name = str(dbus.Interface(node, dbus.PROPERTIES_IFACE).Get(accessible, 'Name', timeout=2))
                if not labels:
                    require((role, name) == ('window', INSPECTOR_TITLE),
                            ('wrong AT-SPI inspector frame', role, name))
                labels.append((role, name, node))
                if mode == 'sessions' and name == 'Sessions':
                    session_buttons = []
                    groups.append(session_buttons)
                if session_buttons is not None and role == 'button':
                    session_buttons.append((name, node))
                for sender, child in obj.GetChildren(timeout=2):
                    require(sender == address, 'different owner')
                    visit(child, session_buttons)

            visit(frame)
            guard(popup=popup)
            if mode == 'sessions':
                toolbar = check_sessions_tree(labels, groups, popup)
                if popup:
                    state = dbus.Interface(toolbar, accessible).GetState(timeout=2)
                    require(not state[0] & FOCUSED, 'toolbar New window focused during Sessions')
            else:
                require(sum(role == 'button' and name == 'New window' for role, name, _ in labels) == 1,
                        'missing or duplicate New window')
            return labels

        return app, guard, clients, action, tree

    app, guard, clients, action, tree = start_client()
    quit_at = None

    # strace -ttt uses wall time. Loaded cancellation measures elapsed time.
    press = None
    if mode in KEYBOARD_CASES:
        press = keyboard(owner, time.time_ns if installed else time.monotonic_ns)

    def describe(name):
        return action(name).Describe(name, timeout=2)

    def send(name, expect_disabled=False):
        nonlocal quit_at
        guard()
        if name in ('close', 'interrupt', 'f12'):
            require(quit_at is None, 'duplicate stop')
            started = press(name) if name == 'f12' else time.monotonic_ns()
            quit_at = started / 1e9
            if name == 'close':
                verify(app.pid, close=True)
            elif name == 'interrupt':
                app.send_signal(signal.SIGINT)
            return started
        enabled, signature, _ = describe(name)
        require(not signature, name)
        if expect_disabled:
            require(not enabled, f'{name} must be disabled')
            print('DISABLED', name, flush=True)
            return
        require(enabled, name)
        if name == 'quit':
            require(quit_at is None, 'duplicate quit')
            started = time.monotonic_ns()
            quit_at = started / 1e9
        if press:
            guard()
            return press(name)
        action(name).Activate(name, dbus.Array([], signature='v'), dbus.Dictionary({}, signature='sv'), timeout=2)
        print('ACTION', name, flush=True)
        if name == 'quit':
            return started

    def check(stage, expected=None, opened=(), verdict=None):
        deadline = time.monotonic() + 5
        # Hold each chooser reply while looking for early reads. Allow
        # asynchronous verification or a disappearing portal to settle.
        wanted = 'Verified build' if expected else verdict
        while True:
            time.sleep(.2)
            nodes = tree()
            labels = [(role, name) for role, name, _ in nodes]
            current = current_labels(labels)
            if delayed and stage in READ_STATES:
                check_read_sample(stage, current)
            if not wanted or wanted in current or time.monotonic() > deadline:
                break
        actual = events()
        print('STATE', stage, json.dumps([actual, labels]), flush=True)
        require(actual == list(opened), (stage, actual, opened))
        text = [title for role, title in labels if role == 'label']
        joined = ' '.join(text)
        expected_policy = RECORDING_POLICY if recording is not None else POLICY
        require([value for value in text if value in (POLICY, RECORDING_POLICY)] == [expected_policy],
                (stage, 'wrong inspection policy'))
        if stage == 'fresh':
            require(text[len(current) + 1:] == [''], 'old history after restart')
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
                identity = identity_text(event)
        require({field for field in known if field in joined} == wanted_fields, (stage, 'incorrect identity'))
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
        if wanted:
            require(current.count(wanted) == 1, stage)
        if wanted in outcomes:
            if verdict == 'Build refused':
                identity = 'Bytes · HTML differs from the signed hash. Select the exact build.'
            elif verdict == 'Missing required domains':
                identity = 'Launch refused. This build requires unavailable domains.'
            guard()
            report_bounds(stage, nodes, [wanted, POLICY, identity, *declarations])
            guard()

    if installed:
        intervals = chooser.exercise(app.pid, servers[0].pid, send, press, check, events, paths)
    elif pair:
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
    elif recording is not None:
        check('idle', verdict='Inspect an address')
        if mode in COMPACT_CASES:
            compact_trial(press, tree, events, guard, mode)
            if mode in POPUP_CASES:
                popup_parent = guard()
            send('quit')
        else:
            recording_trial(press, tree, send, recording, pending, describe, events, mode, app.pid)
        require(not pending and not closed, 'unexpected file chooser')
    elif mode in FOLDER_CASES:
        check('idle', verdict='Inspect an address')
        folder_trial(press, tree, send, folders, pending, closed, close_times, guard, bus, describe, events,
                     app.pid, pid_for, mode)
    else:
        check('idle', verdict='Inspect an address')
        begin = exercise(send, check, events, paths, pending, closed, close_times, guard, bus, app, pid_for,
                         address_input=(press, tree) if mode in ADDRESS_CASES else None)
        if delayed:
            intervals, held = chooser.cancel_read(app.pid, begin, send, check, events, paths)

    def wait_exit():
        require(quit_at is not None, 'missing quit')
        status = app.wait(max(0, quit_at + 5 - time.monotonic()))
        elapsed = time.monotonic() - quit_at
        require(elapsed <= 5, 'shutdown exceeded five seconds')
        require(status == 0 and not events(), 'abnormal exit or late file open')
        return status, elapsed

    status, elapsed = wait_exit()
    if mode in POPUP_CASES:
        def unmapped():
            rows = windows(identify=True)
            require(not rows or rows == popup_parent, ('unexpected window after popup trial quit', rows))
            return not rows
        wait_for(unmapped, 'popup parent still mapped')
        require(not pending and not closed, 'unexpected file chooser during popup trial exit')
    if mode.startswith('restart-'):
        retired, = closed
        require(retired[0] not in bus.list_names(), 'old client still connected')
        first = dict(pid=app.pid, status=status, exit_seconds=elapsed, focus=focus.copy())
        print('REAPED', json.dumps(first), flush=True)
        focus.clear()
        app, guard, clients, action, tree = start_client()
        require(app.pid != first['pid'] and retired[0] not in clients, 'reused inspector')
        quit_at = None
        check('fresh', verdict='Inspect an address')
        send('reload', expect_disabled=True)
        exercise(send, check, events, paths, pending, closed, close_times, guard, bus, app, pid_for, retired)
        status, elapsed = wait_exit()
        require(not pending and closed == [retired], 'unexpected chooser after restart')
    if mode in ENTRY_CASES:
        deadline = time.monotonic() + 3
        while True:
            try:
                pid, tracer_status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                break
            if pid:
                require(pid != registry.pid and tracer_status == 0, ('tracer failed', pid, tracer_status))
                break
            elif time.monotonic() > deadline:
                raise TimeoutError('inspector tracer')
            else:
                time.sleep(.05)
        if mode in TRACED_RECORDING_CASES:
            print('HELD_TRACE', json.dumps(chooser.TRACE.read_text()), flush=True)
        elif mode == FOLDER_HELD:
            print('FOLDER_TRACE', json.dumps(chooser.TRACE.read_text()), flush=True)
        elif mode in FOLDER_CASES:
            print('FOLDER_TRACE', json.dumps(FOLDER_TRACE.read_text()), flush=True)
        else:
            print('SOCKETS', json.dumps(Path('/tmp/network.trace').read_text()), flush=True)
    registry.terminate()
    registry.wait(3)
    if installed or delayed:
        chooser.finish(servers, app.pid, intervals, held)
    try:
        os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise RuntimeError('child outlived app')
    print('RESULT', json.dumps(dict(case=os.environ['CASE'], run=os.environ['RUN'], status=status, children=0,
                                   focus=focus, pid=app.pid, kwin=int(owner), exit_seconds=elapsed)), flush=True)


@contextmanager
def competition(app):
    if 'CPU_LOAD' not in os.environ:
        yield None
        return
    # Both inherit the observer's single CPU. Keep the compositor independent.
    cpu = os.sched_getaffinity(0)
    program = """import time
deadline = time.monotonic() + 15
print('ready', flush=True)
while time.monotonic() < deadline:
    pass
"""
    with subprocess.Popen(['/usr/bin/python3', '-IBc', program], stdout=subprocess.PIPE) as worker:
        def runtime():
            require(worker.poll() is None, 'CPU worker exited early')
            require(len(cpu) == 1 and os.sched_getaffinity(app.pid) == cpu
                    and os.sched_getaffinity(worker.pid) == cpu, 'missing shared CPU')
            return int(Path(f'/proc/{worker.pid}/schedstat').read_text().split()[0])

        try:
            require(worker.stdout.readline() == b'ready\n', 'missing CPU worker')
            initial = runtime()
            time.sleep(.1)
            held = runtime() - initial
            require(held >= 10_000_000, 'no CPU work with chooser held')
            yield runtime
        finally:
            worker.terminate()
            worker.wait(2)
    print('LOAD', min(cpu), held, flush=True)


def exercise(send, check, events, paths, pending, closed, close_times, guard, bus, app, pid_for,
             retired=None, address_input=None):
    import dbus.service

    def request(stage):
        wait_for(lambda: pending, f'missing chooser {stage}')
        require(len(pending) == 1, 'concurrent chooser requests')
        sender, title, options, path = pending.pop()
        require(pid_for(sender) == app.pid and not options.get('multiple'), 'wrong chooser owner or type')
        check_prompt(stage, title)
        print('REQUEST', stage, title, path, flush=True)
        check(stage, verdict='Choosing files…')
        if address_input:
            nodes = address_input[1]()
            value, state = address_entry(nodes)
            require(not value and not state & SENSITIVE, 'address still active during selection')
            require(not any(name.startswith('Requested ') for _, name, _ in nodes), 'stale address')
            print('CLEARED', stage, flush=True)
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
        return result.get_destination(), result.get_path()

    def reply(stage, index):
        respond(request(stage), [] if index is None else [paths[index].as_uri()])

    def stop_with_pending(final, stop):
        already = len(closed)
        # A unique bus name disappears after the last message from its owner.
        # Drain through that signal so a second Close cannot hide behind the first.
        gone = []
        bus.add_signal_receiver(
            lambda name, old, new: gone.append((old, new, time.monotonic_ns())), signal_name='NameOwnerChanged',
            dbus_interface='org.freedesktop.DBus', bus_name='org.freedesktop.DBus',
            path='/org/freedesktop/DBus', arg0=final[0])
        print('STOP', stop, final[0], final[1], flush=True)
        started = send(stop)
        wait_for(lambda: gone, 'chooser client stayed on the bus', timeout=5)
        check_shutdown(final, closed[already:], pending, gone, started, close_times[already:])
        print('DISCONNECTED', final[0], started, close_times[already], gone[0][2], flush=True)

    mode = os.environ['CASE']
    if address_input:
        return address_trial(*address_input, send, events, check, reply)
    if mode == 'cancel-read':
        send('open')
        reply('choose manifest', 0)
        final = request('pending HTML')
        begin = time.time_ns()
        respond(final, [paths[1].as_uri()])
        return begin
    if retired:
        send('open')
        reply('new B manifest', 2)
        new = request('new B HTML')
        require(new[0] != retired[0] and new[1] != retired[1], 'reused request')
        # Even a reply directed to the fresh connection must match the new path.
        destination, path = respond((new[0], retired[1]), [paths[1].as_uri()])
        print('LATE', destination, path, new[1], flush=True)
        check('late A reply', verdict='Choosing files…')
        respond(new, [paths[3].as_uri()])
        check('verified B', FILES[2], [3, 4])
        send('quit')
        return
    if mode.startswith(('pending-', 'restart-')):
        if mode.startswith('restart-'):
            send('open')
            reply('A manifest', 0)
            reply('A HTML', 1)
            check('verified A', FILES[0], [1, 2])
        send('open')
        first = request('choose manifest')
        respond(first, [paths[0].as_uri()])
        final = request('pending HTML')
        require(first[0] == final[0] and first[1] != final[1], 'wrong chooser sequence')
        require(not closed, 'premature Request.Close')
        stop_with_pending(final, mode.partition('-')[2])
        return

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
    with competition(app) as runtime:
        require(not closed, 'premature Request.Close')
        start = send('cancel')
        if runtime:
            before = runtime()
        wait_for(lambda: closed, 'expected Request.Close after cancellation')
        require(closed == [retired], ('wrong request closed', closed))
        observed, = close_times
        if start is not None:
            require(observed > start, 'Request.Close preceded Escape')
        check('cancelled from host', verdict='Open cancelled')
        if runtime:
            during = runtime() - before
            require(during >= 10_000_000, 'no CPU work during cancellation')
            print('CANCEL', observed - start, during, flush=True)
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
    stop_with_pending(final, 'quit')


def check_address_sockets(trace, pid):
    own = [line.split(None, 1)[1] for line in trace.splitlines() if line.split()[:1] == [str(pid)]]
    require(any(line.startswith('connect(') and 'AF_UNIX' in line for line in own)
            and own[-1] == '+++ exited with 0 +++', 'missing inspector connection or exit')
    require('AF_INET' not in trace, 'IP socket or connection attempted')


def address_entry(nodes):
    import dbus
    entry, = [node for role, name, node in nodes if role == 'text box' and name == 'Napplet address']
    text = dbus.Interface(entry, 'org.a11y.atspi.Text')
    count = int(dbus.Interface(entry, dbus.PROPERTIES_IFACE).Get('org.a11y.atspi.Text', 'CharacterCount'))
    state = dbus.Interface(entry, 'org.a11y.atspi.Accessible').GetState(timeout=2)
    return str(text.GetText(0, count, timeout=2)), state[0]


def address_trial(press, tree, send, events, check, reply):
    import dbus
    a = NAMED_ADDRESS
    b = ALTERNATE_PIN
    bad = a[:-1] + 'q'

    event_a = json.loads(Path('valid.json').read_bytes())
    event_b = json.loads(Path('optional.json').read_bytes())

    def capture(value, title, *, replaced_build=False):
        def matches():
            nodes = tree()
            actual, state = address_entry(nodes)
            labels = [name for role, name, _ in nodes if role == 'label']
            if actual != value or title not in labels:
                return False
            require(state & (1 << 12), 'address entry lacks focus')
            wanted = None
            if value == a:
                wanted = (f"Requested identifier    koodu-test\nRequested publisher     {event_a['pubkey']}\n"
                          'Requested event ID      Absent\nRequested kind          35129\nRelay hints             2')
            elif value == b:
                wanted = (f"Requested identifier    Absent\nRequested publisher     Absent\nRequested event ID      {event_b['id']}\n"
                          'Requested kind          Absent\nRelay hints             0')
            identities = [x for x in labels if x.startswith('Requested identifier')]
            if identities != ([wanted] if wanted else []):
                return False
            require(labels.count(POLICY) == 1, 'missing authority state')
            require(not any(s.startswith(('Identifier    ', 'Manifest ID', 'SHA-256', 'Required    '))
                            or 'wss://' in s for s in labels), 'stale build or disclosed hint')
            buttons = {name: node for role, name, node in nodes if role == 'button'}
            require({'Resolve', 'Open', 'Reload', 'Quit'} <= buttons.keys(), 'missing controls')
            require(('Clear address' in buttons) == bool(value), 'wrong clear action')
            state = dbus.Interface(buttons['Resolve'], 'org.a11y.atspi.Accessible').GetState(timeout=2)
            require(not state[0] & SENSITIVE, 'Resolve unexpectedly enabled')
            if wanted:
                require('No resolver configured.' in labels, 'missing resolver status')
                report_bounds('address', nodes, [title, 'No resolver configured.', POLICY, wanted])
            if value == bad:
                reason = 'Invalid Bech32 encoding or checksum. Press Ctrl+L to replace the address.'
                require(reason in labels, 'wrong address refusal')
                report_bounds('address', nodes, [title, reason, POLICY])
            for role, _, item in nodes:
                if role not in ('text box', 'button'):
                    continue
                component = dbus.Interface(item, 'org.a11y.atspi.Component')
                x, y, w, h = map(int, component.GetExtents(dbus.UInt32(1), timeout=2))
                require(w > 0 and h > 0 and x >= 0 and y >= 0 and x + w <= 760 and y + h <= 640,
                        'address control outside window')
            history = labels[labels.index('Recent decisions · newest first') + 1:]
            expected = 'Previous inspection cleared   ·   Verified build' if replaced_build else ''
            require(history == [expected], 'unexpected address history')
            print('ADDRESS', title, flush=True)
            return True
        wait_for(matches, title)
        require(not events(), 'unexpected local file read')

    capture('', 'Inspect an address')
    press('type:' + a)
    capture(a, 'Unverified address')
    press('select')
    press('copy')
    press('backspace')
    capture('', 'Inspect an address')
    press('paste')
    capture(a, 'Unverified address')
    press('focus')
    press('type:' + b[:6])
    capture(b[:6], 'Address refused')
    press('type:' + b[6:])
    capture(b, 'Unverified address')
    press('focus')
    press('type:' + bad)
    capture(bad, 'Address refused')
    press('cancel')
    capture('', 'Inspect an address')
    press('type:' + a)
    capture(a, 'Unverified address')
    send('open')
    reply('choose manifest', 0)
    reply('pending HTML', 1)
    check('verified A', FILES[0], [1, 2])
    press('focus')
    press('type:' + b)
    capture(b, 'Unverified address', replaced_build=True)
    send('reload', expect_disabled=True)
    press('f5')
    press('enter')
    capture(b, 'Unverified address', replaced_build=True)
    send('close')


def folder_trial(keypress, tree, send, folders, pending, closed, close_times, guard, bus, describe, events,
                 pid, pid_for, mode):
    import dbus.service

    def press(key):
        guard()
        return keypress(key)

    def state(node):
        return int(dbus.Interface(node, 'org.a11y.atspi.Accessible').GetState(timeout=2)[0])

    def focused(nodes, role, name):
        return any(r == role and label == name and state(node) & FOCUSED for r, label, node in nodes)

    first = json.loads(Path('valid.json').read_bytes())
    second = json.loads(Path('optional.json').read_bytes())
    tags_a, tags_b = (dict(event['tags']) for event in (first, second))
    require(first['id'] != second['id'] and tags_a['x'] == tags_b['x']
            == hashlib.sha256(Path('index.html').read_bytes()).hexdigest()
            and first['pubkey'] == second['pubkey'] and tags_a['d'] == tags_b['d'],
            'folder fixtures require one named target, two signed IDs and one HTML hash')
    chooser_labels = {FOLDER_PENDING, FOLDER_CANCELLED, FOLDER_INVALID, FOLDER_UNAVAILABLE}
    history_marker = 'Recent decisions · newest first'
    show = 'Show recording details'
    hide = 'Hide recording details'
    first_decision = 'Resolve: Verified build (First signed event)'
    pinned_history = 'Pin: Verified build (Same event as last selection)   ·   ' + first_decision

    def capture(stage, title, *, status=None, focus=None, history='', address=NAMED_ADDRESS,
                keep=None, contains=(), absent=(), details=None, resolve=None, recording=None):
        def sample():
            nodes = tree()
            value, entry_state = address_entry(nodes)
            labels = [label for role, label, _ in nodes if role == 'label']
            buttons = {label: node for role, label, node in nodes if role == 'button'}
            require(FOLDER_BUTTON in buttons, 'missing Recording… button on plain launch')
            if value != address or title not in labels:
                return
            if [label for label in labels if label in chooser_labels] != ([status] if status else []):
                return
            if focus and not focused(nodes, *focus):
                return
            if details and details not in buttons:
                return
            if any(not any(part in label for label in labels) for part in contains):
                return
            require(labels.count(history_marker) == 1 and labels[-2:] == [history_marker, history],
                    (stage, 'wrong decision history', labels[-2:]))
            require(not any(part in label for part in absent for label in labels), (stage, 'stale report'))
            require(not any(str(path) in label or 'wss://' in label or 'ws://' in label
                            for label in labels for path in folders.values()), (stage, 'path or relay hint shown'))
            active = status != FOLDER_PENDING
            require(bool(entry_state & SENSITIVE) == active, (stage, 'address sensitivity'))
            require(bool(state(buttons[FOLDER_BUTTON]) & SENSITIVE) == (active if recording is None else recording),
                    (stage, 'Recording sensitivity'))
            if resolve is not None:
                require(bool(state(buttons['Resolve']) & SENSITIVE) == resolve, (stage, 'Resolve sensitivity'))
            report = [label for label in labels[labels.index(title):] if label and label not in chooser_labels]
            if keep is not None:
                require(report == keep and hide in buttons, (stage, 'chooser changed expanded report'))
                require(('Clear address' in buttons) == active and ('Cancel' in buttons) != active,
                        (stage, 'wrong cancel control during recording choice'))
            print('FOLDER_STATE', json.dumps([stage, value, labels, list(buttons)]), flush=True)
            return report

        captured = None

        def matches():
            nonlocal captured
            captured = sample()
            return captured is not None

        wait_for(matches, stage)
        return captured

    def request(stage, key='recording'):
        press(key)
        wait_for(lambda: pending, f'missing recording chooser request {stage}')
        require(len(pending) == 1, 'concurrent chooser requests')
        sender, title, options, path = pending.pop()
        require(pid_for(sender) == pid and title == 'Choose a recording folder · Komori #1', (stage, 'wrong chooser'))
        for name, wanted in [('directory', True), ('multiple', False), ('modal', True)]:
            require(type(options.get(name)) is dbus.Boolean and bool(options[name]) == wanted,
                    (stage, 'wrong chooser option', name, options))
        print('FOLDER_REQUEST', json.dumps([stage, sender, path, title, dict(options)]), flush=True)
        return sender, path

    def reply(target, code, choices=None):
        sender, path = target
        result = dbus.lowlevel.SignalMessage(path, 'org.freedesktop.portal.Request', 'Response')
        result.set_destination(sender)
        fields = {} if choices is None else {'uris': dbus.Array(choices, signature='s')}
        result.append(code, fields, signature='ua{sv}')
        guard()
        bus.send_message(result)
        bus.flush()

    entry = ('text box', 'Napplet address')
    button = ('button', FOLDER_BUTTON)
    no_source = ('No resolver configured.', POLICY)
    no_previous = ('Selected event ', 'Manifest ID ', 'Since last verified artifact',
                   'Last checked artifact', FIRST_PIN, ALTERNATE_PIN)
    capture('plain launch', 'Inspect an address', address='', focus=entry, resolve=False)
    press('type:' + NAMED_ADDRESS)
    capture('draft', 'Unverified address', focus=entry, contains=no_source, resolve=False)
    if mode == 'recording-folder-no-portal':
        press('recording')
        capture('absent portal', 'Unverified address', status=FOLDER_UNAVAILABLE, focus=button,
                contains=no_source, resolve=False)
        require(not pending and not closed and SERVICE not in bus.list_names(), 'portal unexpectedly available')
        send('close')
        return

    press('backtab')
    wait_for(lambda: focused(tree(), *button), 'Recording… button focus')
    a = request('first folder', 'space')
    capture('first pending', 'Unverified address', status=FOLDER_PENDING, contains=no_source, resolve=False)
    reply(a, 0, [folders['a'].as_uri()])
    local = 'Local recording · Resolve reads the selected folder. Freshness unknown.'
    capture('first committed', 'Unverified address', focus=entry, contains=(local, RECORDING_POLICY),
            absent=no_previous, resolve=True)

    if mode == FOLDER_HELD:
        held_before = time.time_ns()
        press('preview')
        capture('active read', 'Reading recording…', recording=False, resolve=False)
        wait_for(lambda: events() == [len(FILES) + 1], 'missing held event open')
        tasks = [int(path.name) for path in Path(f'/proc/{pid}/task').iterdir()]
        active = time.time_ns()
        send('recording', expect_disabled=True)
        press('recording')
        require(not pending and not closed, 'chooser started while reading')
        press('cancel')
        press('type:' + NAMED_ADDRESS)
        capture('cancelling read', 'Cancelling previous read…', recording=False, resolve=False)
        send('recording', expect_disabled=True)
        press('recording')
        cancelling = time.time_ns()
        require(not pending and not closed, 'chooser started while cancelling')
        capture('drained read', 'Unverified address', contains=(local, RECORDING_POLICY),
                absent=no_previous, resolve=True)
        restored = time.time_ns()
        after_read = request('chooser restored')
        capture('restored pending', 'Unverified address', status=FOLDER_PENDING, resolve=False)
        reply(after_read, 1)
        capture('restored cancelled', 'Unverified address', status=FOLDER_CANCELLED, focus=button,
                resolve=True)
        require(not pending and not closed, 'unexpected chooser activity during held read')
        print('FOLDER_HELD', json.dumps([held_before, active, cancelling, restored, tasks]), flush=True)
        send('close')
        return

    def read(stage, key, address_status, history, *, contains=(), absent=(), details=None):
        start = time.time_ns()
        press(key)
        capture(stage, address_status, history=history, contains=contains, absent=absent, details=details)
        print('FOLDER_READ', json.dumps([stage, start, time.time_ns()]), flush=True)

    read('first resolve', 'preview', 'Verified build', first_decision, details=show,
         contains=(f'Selected event {first["id"][:12]}…', RECORDING_POLICY))

    def expand():
        press('focus')
        wait_for(lambda: focused(tree(), *entry), 'address focus')
        for _ in range(12):
            before = [(r, n) for r, n, node in tree() if r in FOCUS_ROLES and state(node) & FOCUSED]
            press('tab')
            def next_focus():
                after = [(r, n) for r, n, node in tree() if r in FOCUS_ROLES and state(node) & FOCUSED]
                return after and after != before
            wait_for(next_focus, 'Tab focus')
            if focused(tree(), 'button', show):
                press('space')
                wait_for(lambda: focused(tree(), 'button', hide), 'details focus')
                return
        raise RuntimeError('recording details unreachable by Tab')

    expand()
    pinned = 'Pinned event · Resolve retries this pin. Refresh checks the original address.'
    read('pin A', 'pin', 'Verified build', pinned_history, details=hide,
         contains=(first['id'], FIRST_PIN, pinned, 'Since last verified artifact · Same signed event'))
    before = capture('pinned report', 'Verified build', history=pinned_history, resolve=True, details=hide)

    def pick(stage, *, status=FOLDER_PENDING, focus=None, resolve=False):
        capture(stage, 'Verified build', status=status, history=pinned_history, keep=before, focus=focus,
                resolve=resolve)

    cancelled = request('portal cancel')
    pick('cancel pending')
    for action in ('open', 'recording', 'resolve', 'refresh', 'reload', 'pin'):
        enabled, signature, _ = describe(action)
        require(not enabled and not signature, ('action active during chooser', action))
    for key in ('open', 'recording', 'preview', 'reload', 'f5', 'pin', 'focus', 'backspace'):
        press(key)
    pick('blocked shortcuts')
    require(not pending and not closed, 'pending chooser changed after blocked shortcuts')
    reply(cancelled, 1)
    pick('portal cancelled', status=FOLDER_CANCELLED, focus=button, resolve=True)

    invalid = request('invalid response')
    pick('invalid pending')
    reply(invalid, 0, [folders['a'].as_uri(), folders['b'].as_uri()])
    pick('invalid rejected', status=FOLDER_INVALID, focus=button, resolve=True)

    nonlocal_reply = request('nonlocal response')
    reply(nonlocal_reply, 0, ['file://remote.invalid/tmp/recording-b'])
    pick('nonlocal rejected', status=FOLDER_INVALID, focus=button, resolve=True)

    retired = request('escape')
    pick('escape pending')
    started = press('cancel')
    wait_for(lambda: closed, 'Escape did not close folder request')
    require(closed == [retired] and close_times[0] > started, 'Escape closed wrong request')
    pick('escape cancelled', status=FOLDER_CANCELLED, focus=button, resolve=True)

    lost = request('portal loss')
    pick('loss pending')
    bus.release_name(SERVICE)
    require(SERVICE not in bus.list_names(), 'portal still owns name')
    wait_for(lambda: len(closed) >= 2, 'portal loss did not withdraw folder request')
    require(closed == [retired, lost], 'portal loss closed wrong request')
    pick('portal lost', status=FOLDER_UNAVAILABLE, focus=button, resolve=True)
    require(bus.request_name(SERVICE) == dbus.bus.REQUEST_NAME_REPLY_PRIMARY_OWNER, 'cannot restore portal')

    fresh = request('replacement folder')
    reply(retired, 0, [folders['a'].as_uri()])
    pick('stale reply ignored')
    reply(fresh, 0, [folders['b'].as_uri()])
    capture('replacement committed', 'Unverified address', focus=entry, contains=(local, RECORDING_POLICY),
            absent=(*no_previous, first['id']), resolve=True)
    read('replacement resolve', 'preview', 'Verified build', first_decision, details=show,
         contains=(f'Selected event {second["id"][:12]}…', RECORDING_POLICY),
         absent=(first['id'][:12], 'Since last verified artifact', 'Last checked artifact'))
    expand()
    capture('B details', 'Verified build', history=first_decision, details=hide, resolve=True,
            contains=(second['id'], ALTERNATE_PIN, 'Optional       shell', tags_b['x']),
            absent=(first['id'][:12], FIRST_PIN, 'Since last verified artifact'))

    # Pasting identical text is an edit. The previous candidate must not survive it.
    press('focus')
    wait_for(lambda: focused(tree(), *entry), 'address focus')
    press('copy')
    press('paste')
    capture('identical paste', 'Unverified address', history=first_decision, focus=entry,
            contains=(local,), absent=(*no_previous, second['id'][:12]), resolve=True)
    send('pin', expect_disabled=True)

    # A local directory with malformed contents still commits. Only Resolve inspects it.
    empty = request('malformed recording')
    reply(empty, 0, [folders['empty'].as_uri()])
    capture('malformed committed', 'Unverified address', focus=entry, contains=(local, RECORDING_POLICY),
            absent=no_previous, resolve=True)
    read('malformed resolve', 'preview', 'Recording refused', 'Resolve: Recording refused',
         contains=(RECORDING_POLICY,), absent=(first['id'][:12], second['id'][:12], 'Last checked artifact'))

    final = request('window close')
    capture('closing pending', 'Recording refused', status=FOLDER_PENDING,
            history='Resolve: Recording refused', resolve=False)
    gone = []
    bus.add_signal_receiver(
        lambda name, old, new: gone.append((old, new, time.monotonic_ns())), signal_name='NameOwnerChanged',
        dbus_interface='org.freedesktop.DBus', bus_name='org.freedesktop.DBus',
        path='/org/freedesktop/DBus', arg0=final[0])
    started = send('close')
    wait_for(lambda: gone, 'folder chooser client stayed on the bus', timeout=5)
    check_shutdown(final, closed[2:], pending, gone, started, close_times[2:])
    print('FOLDER_WITHDRAWN', json.dumps([*final, started, close_times[-1], gone[0][2]]), flush=True)


def compact_trial(press, tree, events, guard, mode):
    """Inspect, Tab into the scrolled report, then replace the address."""
    import dbus

    def bounds(node):
        component = dbus.Interface(node, 'org.a11y.atspi.Component')
        return list(map(int, component.GetExtents(dbus.UInt32(1), timeout=2)))

    def inside(rect, outer):
        x, y, w, h = rect
        left, top, width, height = outer
        return w > 0 and h > 0 and x >= left and y >= top and x+w <= left+width and y+h <= top+height

    def key(name, *, popup=False):
        guard(popup=popup)
        press(name)

    key('type:' + NAMED_ADDRESS)
    wait_for(lambda: address_entry(tree())[0] == NAMED_ADDRESS, 'address')
    require(not events(), 'read before Resolve')
    key('preview')
    event = json.loads(Path('valid.json').read_bytes())['id']
    summary = f'Verified artifact · Selected event {event[:12]}… · No active build'
    wait_for(lambda: summary in [name for role, name, _ in tree() if role == 'label'], 'verified event')
    opened = events()
    require(sorted(opened) == [5, 6, 7] and opened[-1] == 7, opened)
    nodes = tree()
    window, = [bounds(node) for role, _, node in nodes if role == 'window']
    require(window[:2] == [0, 0] and 0 < window[2] <= 480 and window[3] == 640, window)
    print('COMPACT_WIDTH', window[2], flush=True)

    def focused(expected, *, popup=False):
        observed = None

        def selected():
            nonlocal observed
            nodes = tree(popup=popup)
            focus = [(name, bounds(node), str(node.object_path)) for role, name, node in nodes
                     if role in FOCUS_ROLES and
                     dbus.Interface(node, 'org.a11y.atspi.Accessible').GetState(timeout=2)[0] & FOCUSED]
            if len(focus) != 1 or focus[0][0] != expected or not inside(focus[0][1], window):
                return False
            if expected == 'Show recording details':
                viewport, = [bounds(node) for _, name, node in nodes if name == 'Inspection report']
                if not inside(viewport, window) or not inside(focus[0][1], viewport):
                    return False
            observed = nodes, focus[0][1], focus[0][2]
            return True

        wait_for(selected, f'missing visible focus on {expected}')
        print('VISIBLE_FOCUS', expected, flush=True)
        return observed

    def tab_to_details():
        for action in COMPACT_TRAVERSAL:
            key('tab')
            focused(action)

    from_details = mode in ('guide-shortcut', 'guide-details')
    if mode == 'sessions':
        def sessions_step(step, expected, *, popup):
            nodes, rect, path = focused(expected, popup=popup)
            require(address_entry(nodes)[0] == NAMED_ADDRESS
                    and sum((role, name) == ('label', summary) for role, name, _ in nodes) == 1,
                    (step, 'Sessions changed address or verified selection'))
            require(not events(), (step, 'unexpected read during Sessions'))
            area, = [bounds(node) for role, _, node in nodes if role == 'window']
            viewport, = [bounds(node) for _, name, node in nodes if name == 'Inspection report']
            print('SESSIONS', json.dumps([step, guard(popup=popup), rect, path, area, viewport]), flush=True)

        sessions_step('before', 'Napplet address', popup=False)
        key('sessions')
        wait_for(lambda: guard(popup=True, waiting=True), 'Sessions popup did not map')
        sessions_step('opened', 'New window', popup=True)
        for direction, step, name in [
            ('tab', 'show', SESSION_BUTTONS[1]),
            ('tab', 'close', SESSION_BUTTONS[2]),
            ('tab', 'settings', SESSION_BUTTONS[3]),
            ('backtab', 'close-back', SESSION_BUTTONS[2]),
            ('backtab', 'show-back', SESSION_BUTTONS[1]),
            ('backtab', 'new-back', 'New window'),
        ]:
            key(direction, popup=True)
            sessions_step(step, name, popup=True)
        key('cancel', popup=True)
        wait_for(lambda: guard(waiting=True), 'Sessions popup did not close')
        sessions_step('dismissed', 'Napplet address', popup=False)
    elif mode in GUIDE_CASES:
        def guide_step(step, expected, *, popup):
            nodes, rect, _ = focused(expected, popup=popup)
            labels = [(role, name) for role, name, _ in nodes]
            buttons = [name for role, name in labels if role == 'button'
                       and name in ('Focus address', 'Focus report', 'Close guide')]
            require(buttons == (['Focus address', 'Focus report', 'Close guide'] if popup else []),
                    (step, 'wrong guide content'))
            require(address_entry(nodes)[0] == NAMED_ADDRESS and labels.count(('label', summary)) == 1,
                    (step, 'guide changed address or verified selection'))
            require(not events(), (step, 'unexpected read during keyboard guide'))
            print('GUIDE', json.dumps([step, guard(popup=popup), rect]), flush=True)

        if from_details:
            focused('Napplet address')
            tab_to_details()
        guide_step('before', 'Show recording details' if from_details else 'Napplet address', popup=False)
        key('guide')
        wait_for(lambda: guard(popup=True, waiting=True), 'guide popup did not map')
        guide_step('opened', 'Focus address', popup=True)
        key('tab', popup=True)
        guide_step('tab', 'Focus report', popup=True)
        if mode != 'guide-report':
            for direction, step, name in [
                ('tab', 'list', 'Inspector shortcuts'),
                ('tab', 'close', 'Close guide'),
                ('backtab', 'list-back', 'Inspector shortcuts'),
                ('backtab', 'report-back', 'Focus report'),
                ('backtab', 'backtab', 'Focus address'),
            ]:
                key(direction, popup=True)
                guide_step(step, name, popup=True)
        key(GUIDE_DISMISS[mode], popup=True)
        wait_for(lambda: guard(waiting=True), 'guide popup did not close')
        target = {'guide-details': 'Show recording details', 'guide-report': 'Inspection report'}
        guide_step('dismissed', target.get(mode, 'Napplet address'), popup=False)
    else:
        focused('Napplet address')
    if not from_details and mode != 'guide-report':
        tab_to_details()
    if mode != 'guide-shortcut':
        key('focus')
        focused('Napplet address')
    key('type:q')

    def visible_refusal():
        nodes = tree()
        if address_entry(nodes)[0] != 'q':
            return False
        viewport, = [bounds(node) for _, name, node in nodes if name == 'Inspection report']
        expected = ['Address refused', 'Invalid Bech32 encoding or checksum. Press Ctrl+L to replace the address.']
        labels = [(name, bounds(node)) for role, name, node in nodes if role == 'label' and name in expected]
        return (inside(viewport, window) and [name for name, _ in labels] == expected
                and all(inside(rect, viewport) for _, rect in labels)
                and all(name != summary for _, name, _ in nodes))

    wait_for(visible_refusal, 'new refusal or recovery outside the report')
    require(not events(), 'unexpected read after edit')
    print('VISIBLE_REFUSAL', flush=True)


def recording_trial(press, tree, send, recording, pending, describe, events, mode, pid):
    import dbus

    first = json.loads(Path('valid.json').read_bytes())
    alternate = json.loads(Path('optional.json').read_bytes())
    tags = dict(first['tags'])
    require(first['id'] != alternate['id'] and tags['x'] == dict(alternate['tags'])['x'],
            'recording fixtures must have distinct event IDs and the same HTML hash')
    local = 'Local recording · Resolve reads the selected folder. Freshness unknown.'
    follow = 'Local recording · Resolve follows this named address. Freshness unknown.'
    retry_exact = 'Local recording · Resolve retries this exact event. Freshness unknown.'
    pinned = 'Pinned event · Resolve retries this pin. Refresh checks the original address.'
    tied = 'Lowest signed event ID at newest timestamp'
    named = 'Only matching signed event'
    exact = 'Matched the exact signed event ID'
    show = 'Show recording details'
    hide = 'Hide recording details'
    same = 'Since last verified artifact · Same signed event'
    changed = ('Since last verified artifact · Different signed event · same HTML hash\n'
               'Optional declarations    Added shell · Removed None')
    miss_recovery = 'Check the recording or request a different address.'
    damage_recovery = 'HTML differs from the signed hash. Select the exact build.'
    unchecked = 'Domain check    Unchecked for this read'

    def selected(event, stage='Verified artifact'):
        return f"{stage} · Selected event {event['id'][:12]}… · No active build"

    def last_checked(event):
        return f"Last checked artifact    {event['id']} · No required domains"

    def last_checked_short(event):
        return f"Last checked artifact    {event['id'][:12]}… · No required domains"

    def replay_header(count):
        return ['Offline replay · one recording · freshness unknown', f'Recorded events    {count}']

    def verified(event, pin, optional, count, rule, comparison=None, *, damaged=False):
        fields = dict(event['tags'])
        identity = [
            *replay_header(count),
            'Verified manifest',
            f'Selection      {rule}',
            f"Identifier     {fields['d']}",
            f"Publisher      {event['pubkey']}",
            f"Manifest ID    {event['id']}",
            f"Created at     {event['created_at']}",
            f"SHA-256        {fields['x']}",
            f'Pin            {pin}',
        ]
        if not damaged:
            identity.append('Verified artifact · 119 bytes')
        if comparison:
            identity.append(comparison)
        return '\n'.join(identity), f'Required       None\nOptional       {optional}'

    history = []

    def capture(stage, title, detail, report, *, address=NAMED_ADDRESS, enabled=None, files=(),
                summary=None, expanded=False, focused=False, decision=None):
        observed_at = None
        opened = []
        expected = [title, detail, RECORDING_POLICY]
        if summary is None:
            expected.extend(report)
        else:
            toggle = hide if expanded else show
            expected.extend([summary, toggle])
            if expanded:
                expected.extend(report)

        if decision is not None:
            history.insert(0, decision)
            del history[6:]

        def matches():
            nonlocal observed_at
            nodes = tree()
            if address_entry(nodes)[0] != address:
                return False
            current = current_labels([(role, name) for role, name, _ in nodes])
            if title not in current or current[current.index(title):] != expected:
                return False
            observed_at = time.time_ns()
            opened.extend(events())
            if len(opened) < len(files):
                return False
            # Directory enumeration order varies. The artifact must open last.
            require(sorted(opened) == list(files) and (7 not in opened or opened[-1] == 7),
                    (stage, 'unexpected recording reads', opened))
            marker = 'Recent decisions · newest first'
            labels = [name for role, name, _ in nodes if role == 'label']
            require(labels.count(marker) == 1 and labels[-2:] == [marker, '   ·   '.join(history)],
                    (stage, 'wrong decision history', labels[-2:]))
            require(current.count(RECORDING_POLICY) == 1, (stage, 'wrong policy'))
            require(not any('wss://' in name or 'ws://' in name for _, name, _ in nodes),
                    (stage, 'disclosed relay hint'))
            if summary is not None:
                button, = [node for role, name, node in nodes if role == 'button' and name == toggle]
                state = dbus.Interface(button, 'org.a11y.atspi.Accessible').GetState(timeout=2)[0]
                require(state & SENSITIVE and (not focused or state & FOCUSED),
                        (stage, 'details button state', state))
                report_bounds(f'recording {stage}', nodes, expected[:5], prefix=True)
            if enabled is not None:
                button, = [node for role, name, node in nodes if role == 'button' and name == 'Resolve']
                state = dbus.Interface(button, 'org.a11y.atspi.Accessible').GetState(timeout=2)
                sensitive = bool(state[0] & SENSITIVE)
                active, signature, _ = describe('resolve')
                print('RESOLVE', stage, int(sensitive), int(active), flush=True)
                require(sensitive == enabled, (stage, 'Resolve button sensitivity'))
                require(bool(active) == enabled and not signature, (stage, 'win.resolve action state'))
            require(not pending, (stage, 'unexpected file chooser'))
            print('REPLAY_FILES', stage, opened, flush=True)
            print('REPLAY', stage, flush=True)
            print('REPLAY_LABELS', stage, json.dumps(current), flush=True)
            print('REPLAY_HISTORY', json.dumps([stage, labels[-1]]), flush=True)
            return True

        wait_for(matches, stage, timeout=10)
        return observed_at

    def focus_details(wanted=show):
        def focus():
            return [(role, name) for role, name, node in tree() if role in FOCUS_ROLES
                    and dbus.Interface(node, 'org.a11y.atspi.Accessible').GetState(timeout=2)[0] & FOCUSED]

        press('focus')
        wait_for(lambda: focus() == [('text box', 'Napplet address')], 'address focus')
        focused = focus()
        for _ in range(8):
            press('tab')
            wait_for(lambda: focus() not in ([], focused), 'Tab focus')
            focused = focus()
            if focused == [('button', wanted)]:
                return
        raise RuntimeError(('details unreachable by Tab', focused))

    empty = 'Paste an naddr or nevent. Press Ctrl+Enter to check the local recording.'
    requested = (f"Requested identifier    {tags['d']}\nRequested publisher     {first['pubkey']}\n"
                 'Requested event ID      Absent\nRequested kind          35129\nRelay hints             2')

    capture('empty', 'Inspect an address', empty, [''], address='', enabled=False)
    press('type:' + NAMED_ADDRESS)
    capture('typed', 'Unverified address', local, [requested, ''], enabled=True)
    press('select')
    press('copy')
    press('backspace')
    capture('cleared', 'Inspect an address', empty, [''], address='', enabled=False)
    press('paste')
    capture('address', 'Unverified address', local, [requested, ''], enabled=True)
    started = time.time_ns()
    press('preview')
    if mode == 'recording-timeout':
        reading = capture('reading', 'Reading recording…', local, [requested, ''],
                          enabled=False, files=(5, 6, 7))
        tasks = [int(path.name) for path in Path(f'/proc/{pid}/task').iterdir()]
        time.sleep(max(0, (reading + 5_100_000_000 - time.time_ns()) / 1e9))
        overdue = capture('reading past deadline', 'Reading recording…', local,
                          [requested, ''], enabled=False)
        timed_out = capture('timed out', 'Artifact refused', follow, [],
                            summary=f"{selected(first, 'Verified manifest')}\nRead timed out. Retry from a local copy.",
                            decision='Resolve: Verified manifest, artifact refused (First signed event)')
        retry = time.time_ns()
        press('preview')
        verified_again = verified(first, FIRST_PIN, 'None', 2, tied)
        retried = capture('retried', 'Verified build', follow, verified_again, summary=selected(first),
                          files=(5, 6, 7), decision='Resolve: Verified build (Same event as last selection)')
        retry_tasks = [int(path.name) for path in Path(f'/proc/{pid}/task').iterdir()]
        focus_details()
        press('space')
        capture('retry expanded', 'Verified build', follow, verified_again,
                summary=selected(first), expanded=True, focused=True)
        print('TIMEOUT', json.dumps([started, reading, overdue, timed_out, retry, retried,
                                     tasks, retry_tasks]), flush=True)
        send('close')
        return
    if mode in HELD_CASES:
        opened = (5, 7) if mode == 'recording-close-html' else (5,)
        capture('reading', 'Reading recording…', local, [requested, ''], enabled=False, files=opened)
        tasks = [int(p.name) for p in Path(f'/proc/{pid}/task').iterdir()]
        before = time.time_ns()
        if mode == 'recording-cancel':
            press('cancel')
            capture('cancelled', 'Inspect an address', empty, [''], address='', enabled=False)
            press('type:' + ALTERNATE_PIN)
            replacement = ["Requested identifier    Absent\nRequested publisher     Absent\n"
                           f"Requested event ID      {alternate['id']}\nRequested kind          Absent\n"
                           "Relay hints             0", '']
            capture('replaced', 'Cancelling previous read…', local, replacement,
                    address=ALTERNATE_PIN, enabled=False)
            print('HELD', before, time.time_ns(), *tasks, flush=True)
            capture('drained', 'Unverified address', local, replacement, address=ALTERNATE_PIN, enabled=True)
            Path('/tmp/retired.json').rename(recording / 'events' / 'optional.json')
            press('preview')
            retried = verified(alternate, ALTERNATE_PIN, 'shell', 2, exact)
            capture('retried', 'Verified build', retry_exact, retried, address=ALTERNATE_PIN,
                    summary=selected(alternate), files=(5, 6, 7),
                    decision='Resolve: Verified build (First signed event)')
            focus_details()
            press('space')
            capture('retry expanded', 'Verified build', retry_exact, retried, address=ALTERNATE_PIN,
                    summary=selected(alternate), expanded=True, focused=True)
            send('close')
        else:
            send('close')
            print('HELD', before, time.time_ns(), *tasks, flush=True)
        return
    first_report = verified(first, FIRST_PIN, 'None', 2, tied)
    capture('verified', 'Verified build', follow, first_report, summary=selected(first), files=(5, 6, 7),
            decision='Resolve: Verified build (First signed event)')
    focus_details()
    press('space')
    capture('verified expanded', 'Verified build', follow, first_report, summary=selected(first),
            expanded=True, focused=True)
    press('pin')
    capture('pinned', 'Verified build', pinned,
            verified(first, FIRST_PIN, 'None', 2, exact, same),
            summary=f'{selected(first)}\n{same}', expanded=True, files=(5, 6, 7),
            decision='Pin: Verified build (Same event as last selection)')
    # Keep the inode watched after removing it from the recording.
    (recording / 'events' / 'valid.json').rename('/tmp/retired.json')
    press('preview')
    miss = '\n'.join([*replay_header(1), 'Selection      Exact event ID', last_checked(first)])
    no_selection = ('Recording read · No selected event · No active build\n'
                    f'{miss_recovery}\n{last_checked_short(first)}')
    capture('pinned miss', 'No matching manifest', pinned, [miss, ''],
            summary=no_selection, expanded=True, files=(6,),
            decision='Resolve: No matching manifest')
    focus_details(hide)
    press('space')
    capture('miss collapsed', 'No matching manifest', pinned, [miss, ''],
            summary=no_selection, focused=True)
    press('reload')
    alternate_report = verified(alternate, ALTERNATE_PIN, 'shell', 1, named, changed)
    alternate_summary = f'{selected(alternate)}\n{changed}'
    capture('alternate', 'Verified build', follow, alternate_report,
            summary=alternate_summary, files=(6, 7),
            decision='Refresh: Verified build (Different event from last selection)')
    focus_details()
    press('space')
    capture('alternate expanded', 'Verified build', follow, alternate_report,
            summary=alternate_summary, expanded=True, focused=True)
    original = Path('index.html').read_bytes()
    artifact = recording / tags['x']
    damaged_report = verified(alternate, ALTERNATE_PIN, 'shell', 1, exact, same, damaged=True)
    damaged_report = (f'{damaged_report[0]}\n{unchecked}\n{last_checked(alternate)}', damaged_report[1])
    manifest_only = selected(alternate, 'Verified manifest')
    last_alternate = last_checked_short(alternate)
    damaged_summary = f'{manifest_only}\n{damage_recovery}\n{same}\n{unchecked}\n{last_alternate}'
    repaired_report = verified(alternate, ALTERNATE_PIN, 'shell', 1, exact, same)
    repaired_summary = f'{selected(alternate)}\n{same}'
    for attempt, action in enumerate(('Pin', 'Resolve')):
        artifact.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        require(events() == [7], 'expected one supervisor edit')
        press('pin' if not attempt else 'preview')
        capture('damaged', 'Artifact refused', pinned, damaged_report,
                summary=damaged_summary, expanded=True, files=(6, 7),
                decision=f'{action}: Verified manifest, artifact refused (Same event as last selection)')
        if not attempt:
            focus_details(hide)
            press('space')
            capture('damaged collapsed', 'Artifact refused', pinned, damaged_report,
                    summary=damaged_summary, focused=True)
        artifact.write_bytes(original)
        require(events() == [7], 'expected one supervisor repair')
        press('preview')
        capture('repaired', 'Verified build', pinned, repaired_report,
                summary=repaired_summary, expanded=bool(attempt), files=(6, 7),
                decision='Resolve: Verified build (Same event as last selection)')
        if not attempt:
            focus_details()
            press('space')
            capture('repair expanded', 'Verified build', pinned, repaired_report,
                    summary=repaired_summary, expanded=True, focused=True)
    held = artifact.rename('/tmp/held-html')
    press('preview')
    absent = 'Add the original file under the signed hash and retry.'
    capture('missing artifact', 'Artifact refused', pinned, damaged_report,
            summary=f'{manifest_only}\n{absent}\n{same}\n{unchecked}\n{last_alternate}', expanded=True, files=(6,),
            decision='Resolve: Verified manifest, artifact refused (Same event as last selection)')
    held.rename(artifact)
    press('preview')
    capture('restored artifact', 'Verified build', pinned, repaired_report,
            summary=repaired_summary, expanded=True, files=(6, 7),
            decision='Resolve: Verified build (Same event as last selection)')
    press('f5')
    capture('refreshed', 'Verified build', follow,
            verified(alternate, ALTERNATE_PIN, 'shell', 1, named, same),
            summary=repaired_summary, expanded=True, files=(6, 7),
            decision='Refresh: Verified build (Same event as last selection)')

    focus_details(hide)
    press('space')
    capture('refresh collapsed', 'Verified build', follow, [],
            summary=repaired_summary, focused=True)
    candidate = recording / 'events' / 'optional.json'
    saved = candidate.rename('/tmp/saved-candidate.json')
    empty_selection = 'Recording read · No selected event · No active build'
    press('preview')
    capture('named miss', 'No matching manifest', follow, [],
            summary=f'{empty_selection}\n{miss_recovery}\n{last_alternate}',
            decision='Resolve: No matching manifest')

    saved.write_bytes(Path(RECORDING_RECOVERY_FIXTURE).read_bytes())
    require(events() == [6], 'expected one supervisor manifest edit')
    saved.rename(candidate)
    press('preview')
    capture('manifest refused', 'Manifest refused', follow, [],
            summary=f'{empty_selection}\nMissing plain-text description. Restore a valid signed recording.\n{last_alternate}',
            files=(6,), decision='Resolve: Manifest refused')

    required = Path('required.json').read_bytes()
    candidate.write_bytes(required)
    require(events() == [6], 'expected one supervisor manifest repair')
    required_event = json.loads(required)
    required_change = [
        'Since last verified artifact · Different signed event · same HTML hash',
        'Required declarations    Added shell · Removed None',
        'Optional declarations    Added None · Removed shell',
    ]
    held = artifact.rename('/tmp/held-html')
    press('preview')
    capture('new manifest only', 'Artifact refused', follow, [], files=(6,),
            summary='\n'.join([selected(required_event, 'Verified manifest'), absent,
                               *required_change, unchecked, last_alternate]),
            decision='Resolve: Verified manifest, artifact refused (Different event from last selection)')
    held.rename(artifact)
    press('preview')
    capture('required unavailable', 'Launch refused', follow, [], files=(6, 7),
            summary='\n'.join([
                selected(required_event),
                'Choose a build without required domains.',
                *required_change,
                'Domain check    No required domains → Required domains unavailable',
            ]),
            decision='Resolve: Verified artifact, required domains unavailable (Same event as last selection)')

    candidate.write_bytes(Path('optional.json').read_bytes())
    require(events() == [6], 'expected one supervisor manifest restore')
    press('preview')
    capture('named recovered', 'Verified build', follow, [], files=(6, 7),
            summary='\n'.join([
                selected(alternate),
                'Since last verified artifact · Different signed event · same HTML hash',
                'Required declarations    Added None · Removed shell',
                'Optional declarations    Added shell · Removed None',
                'Domain check    Required domains unavailable → No required domains',
            ]),
            decision='Resolve: Verified build (Different event from last selection)')

    press('pin')
    capture('pinned before edit', 'Verified build', pinned, [], files=(6, 7),
            summary=repaired_summary, decision='Pin: Verified build (Same event as last selection)')
    press('focus')
    press('type:invalid')
    capture('invalid address', 'Address refused',
            'Invalid Bech32 encoding or checksum. Press Ctrl+L to replace the address.',
            [''], address='invalid')
    Path('/tmp/retired.json').rename(recording / 'events' / 'valid.json')
    press('focus')
    press('type:' + FIRST_PIN)
    press('preview')
    capture('edited exact', 'Verified build', retry_exact, [], address=FIRST_PIN,
            summary=selected(first), files=(5, 6, 7),
            decision='Resolve: Verified build (First signed event)')
    send('close')


def trace_ns(stamp):
    import re
    require(re.fullmatch(r'\d+\.\d{6}', stamp), 'wrong strace precision')
    return int(stamp.replace('.', '')) * 1000


def clean_exit(lines, tid):
    exits = [line.split(maxsplit=2) for line in lines if '+++' in line and line.split()[0] == str(tid)]
    require(len(exits) == 1 and exits[0][2] == '+++ exited with 0 +++', 'missing or conflicting exit')
    return trace_ns(exits[0][1])


def check_folder_order(intervals):
    # strace timestamps and elapsed times are truncated to microseconds.
    for (start, finish), (following, _) in zip(intervals, intervals[1:]):
        require(start <= following and finish <= following + 1000, 'overlapping recording operations')


def check_folder_trial(lines, pid, mode, fixtures):
    import re
    from chooser import verify_recording_access

    def records(tag):
        prefix = tag.encode() + b' '
        return [json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]

    state = ['plain launch', 'draft']
    requests = []
    reads = []
    absent = mode == 'recording-folder-no-portal'
    held = mode == FOLDER_HELD
    if absent:
        state += ['absent portal']
    elif held:
        state += ['first pending', 'first committed', 'active read', 'cancelling read',
                  'drained read', 'restored pending', 'restored cancelled']
        requests = ['first folder', 'chooser restored']
    else:
        state += [
            'first pending', 'first committed', 'first resolve', 'pin A', 'pinned report',
            'cancel pending', 'blocked shortcuts', 'portal cancelled', 'invalid pending', 'invalid rejected',
            'nonlocal rejected', 'escape pending', 'escape cancelled', 'loss pending', 'portal lost',
            'stale reply ignored', 'replacement committed', 'replacement resolve', 'B details', 'identical paste',
            'malformed committed', 'malformed resolve', 'closing pending',
        ]
        requests = ['first folder', 'portal cancel', 'invalid response', 'nonlocal response', 'escape',
                    'portal loss', 'replacement folder', 'malformed recording', 'window close']
        reads = ['first resolve', 'pin A', 'replacement resolve', 'malformed resolve']
    require([item[0] for item in records('FOLDER_STATE')] == state, 'missing folder observations')
    actual_requests = records('FOLDER_REQUEST')
    require([item[0] for item in actual_requests] == requests, 'wrong folder request sequence')
    require(len({item[2] for item in actual_requests}) == len(requests), 'reused folder request')
    actual_read = records('FOLDER_READ')
    require([item[0] for item in actual_read] == reads, 'missing explicit folder reads')
    if absent or held:
        require(not records('FOLDER_WITHDRAWN') and not any(line.startswith(b'CLOSE ') for line in lines),
                'unexpected portal withdrawal')
    else:
        [sender, path, started, closed, gone], = records('FOLDER_WITHDRAWN')
        require([sender, path] == actual_requests[-1][1:3] and started < closed <= gone,
                'missing folder withdrawal before disconnect')
        require([line.decode().split()[1:] for line in lines if line.startswith(b'CLOSE ')]
                == [actual_requests[i][1:3] for i in (4, 5, 8)], 'wrong folder withdrawals')
    trace, = records('FOLDER_TRACE')
    if held:
        samples, = records('FOLDER_HELD')
        check_held_folder_trace(trace, pid, samples, (fixtures / 'valid.json').stat().st_size)
        return
    # Folder traces add a wall-clock timestamp between the thread ID and syscall.
    check_address_sockets(re.sub(r'^(\d+\s+)\d+\.\d{6} ', r'\1', trace, flags=re.M), pid)
    end = clean_exit(trace.splitlines(), pid)
    previous = 0
    for _, start, stop in actual_read:
        require(previous < start < stop < end, 'misordered folder read window')
        previous = stop

    html = (fixtures / 'index.html').read_bytes()
    sha = hashlib.sha256(html).hexdigest()
    roots = ['/tmp/recording-' + source for source in ('a', 'a', 'b', 'empty')]
    names = ['valid.json', 'valid.json', 'optional.json']
    access = [[] for _ in actual_read]
    intervals = []
    unfinished = {}
    standalone = re.compile(r'(/tmp/(?:valid|optional|independent)\.json|/tmp/(?:index|independent)\.html)(?=["/>])')
    for line in trace.splitlines():
        tid, stamp, call = line.split(maxsplit=2)
        if call.endswith(' <unfinished ...>'):
            require(tid not in unfinished, 'overlapping calls for one thread')
            unfinished[tid] = stamp, call.removesuffix(' <unfinished ...>')
            continue
        if call.startswith('<... '):
            require(tid in unfinished, 'unmatched resumed syscall')
            start, prefix = unfinished.pop(tid)
            marker = '<... ' + prefix.partition('(')[0] + ' resumed>'
            require(call.startswith(marker), 'wrong resumed syscall')
            call = prefix + call.removeprefix(marker)
            resumed = trace_ns(stamp)
        else:
            start, resumed = stamp, 0
        require(not standalone.search(call), 'standalone pair read during folder selection')
        if '/tmp/recording-' not in call and '/proc/self/fd/' not in call:
            continue
        start = trace_ns(start)
        duration = re.search(r' <(\d+\.\d{6})>$', call)
        require(duration, ('missing folder syscall duration', call))
        finish = max(start + trace_ns(duration[1]), resumed)
        windows = [i for i, (_, before, after) in enumerate(actual_read) if before < start <= finish < after]
        require(len(windows) == 1, ('folder access outside explicit reads', call))
        i, = windows
        intervals.append((start, finish))
        access[i].append((int(tid), call[:duration.start()], finish))
    require(not unfinished, 'incomplete traced syscalls')
    check_folder_order(intervals)

    for index, calls in enumerate(access):
        root = roots[index]
        require(calls and len({tid for tid, _, _ in calls}) == 1 and calls[0][0] != pid,
                ('wrong folder reader ownership', index))
        worker = calls[0][0]
        require(max(finish for _, _, finish in calls) <= clean_exit(trace.splitlines(), worker) <= end,
                'wrong folder worker exit order')
        syscalls = [call for _, call, _ in calls]
        if index == len(names):
            verify_recording_access(syscalls, root)
        else:
            event = names[index]
            verify_recording_access(syscalls, root, (event, (fixtures / event).stat().st_size),
                                    (sha, len(html)))


def check_held_folder_trace(trace, pid, samples, size):
    import re

    started, active, cancelling, restored, tasks = samples
    lines = trace.splitlines()
    path = '/tmp/recording-a/events/valid.json'
    # The reader opens through /proc/self/fd. The path filter sees the
    # resulting descriptor on statx, reads and close, not the openat path.
    calls = [line.split(maxsplit=2) for line in lines if '+++' not in line]
    require(len(calls) >= 4, 'missing held file activity')
    tid = int(calls[0][0])
    duration = r' <(\d+\.\d{6})>'
    stat = re.fullmatch(r'statx\((\d+<' + re.escape(path) + r'>), "", AT_STATX_SYNC_AS_STAT\|AT_EMPTY_PATH, '
                        r'STATX_ALL, \{.*\}\) = 0' + duration, calls[0][2])
    require(stat and tid in tasks and tid != pid and all(int(worker) == tid for worker, _, _ in calls),
            'wrong held reader')
    fd = re.escape(stat[1])
    require(re.fullmatch(rf'close\({fd}\) = 0' + duration, calls[-1][2]), 'missing held file close')
    close = trace_ns(calls[-1][1])
    read_calls = calls[1:-1]
    if re.fullmatch(rf'fcntl\({fd}, F_GETFD\) = 0x1 \(flags FD_CLOEXEC\)' + duration, read_calls[-1][2]):
        read_calls.pop()
    reads = [(trace_ns(stamp), re.fullmatch(rf'read\({fd}, ""(?:\.\.\.)?, ([1-9]\d*)\) = (\d+)( \(DELAYED\))?'
             + duration, call)) for _, stamp, call in read_calls]
    require(len(reads) >= 2 and all(m and int(m[2]) <= int(m[1]) for _, m in reads)
            and all(int(m[2]) > 0 for _, m in reads[:-1]) and int(reads[-1][1][2]) == 0
            and sum(int(m[2]) for _, m in reads) == size, 'incomplete held event read')
    start, delay = reads[0]
    require(not any(m[3] for _, m in reads[1:]), 'unexpected held read order')
    intervals = [(trace_ns(stamp), trace_ns(stamp) + trace_ns(re.search(duration + '$', call)[1]))
                 for _, stamp, call in calls]
    check_folder_order(intervals)
    finished = intervals[-1][1]
    require(delay[3] and started < trace_ns(calls[0][1]) <= start < active < cancelling
            < start + trace_ns(delay[4]) <= reads[1][0] + 1000 and reads[-1][0] < close <= finished < restored,
            'chooser attempt missed the delayed event read')
    require(restored < clean_exit(lines, pid) and finished <= clean_exit(lines, tid) <= clean_exit(lines, pid),
            'missing reader or inspector exit after cancellation')


def check_recording_hold(mode, pid, held, trace):
    """Require the inspector worker's real file read to span cancel or close."""
    import re
    before, after, *tasks = held
    lines = trace.splitlines()
    html = 'a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8'
    path = '/tmp/recording/' + (html if mode == 'recording-close-html' else 'events/valid.json')
    reads = [line for line in lines if ' read(' in line]
    require(reads, 'missing held read')
    match = re.fullmatch(r'(\d+)\s+(\d+\.\d{6}) read\((\d+<' + re.escape(path) + r'>), (.*)', reads[0])
    require(match and int(match[1]) != pid and int(match[1]) in tasks, 'wrong held read')
    worker, stamp, fd, result = match.groups()

    start = trace_ns(stamp)
    require(start + 1000 < before < after < start + 4_000_000_000, 'action outside held read')

    require(after < clean_exit(lines, worker) <= clean_exit(lines, pid), 'worker or inspector exit order')
    if mode == 'recording-cancel':
        timed = re.fullmatch(r'""\.\.\., \d+\) = [1-9]\d* \(DELAYED\) <(\d+\.\d{6})>', result)
        require(timed and start + trace_ns(timed[1]) > after, 'missing read delay')
        # Retry opens the same event again and may reuse the worker and descriptor.
        closes = [line for line in lines if ' close(' in line]
        require(len(closes) == 2 and closes[0].split()[0] == worker and f'close({fd}) = 0' in closes[0]
                and trace_ns(closes[0].split()[1]) > after and trace_ns(closes[0].split()[1]) < trace_ns(reads[-1].split()[1])
                < trace_ns(closes[1].split()[1]), 'missing cancelled reader close or retry')
    else:
        require(len(reads) == 1 and result.strip() == '<unfinished ...>', 'close missed pending read')
        resumed, = [line for line in lines if '<... read resumed>' in line]
        require(resumed.split()[0] == worker and trace_ns(resumed.split()[1]) > before
                and resumed.endswith('= ?'), 'worker read not interrupted by close')


def artifact_calls(lines):
    """Join a split strace call only with its own reader and syscall."""
    pending = None
    for line in lines:
        tid, stamp, call = line.split(maxsplit=2)
        resumed = call.startswith(('<... read resumed>', '<... close resumed>'))
        if not resumed and not call.startswith(('read(', 'close(')):
            require(not pending or pending[0] != tid, 'reader left an incomplete call')
            continue
        if resumed:
            require(pending and pending[0] == tid, 'unexpected resumed syscall')
            _, started, prefix = pending
            marker = '<... ' + prefix.partition('(')[0] + ' resumed>'
            require(call.startswith(marker), 'wrong resumed syscall')
            yield tid, started, prefix + call.removeprefix(marker), trace_ns(stamp)
            pending = None
        else:
            require(not pending, 'overlapping artifact calls')
            if call.endswith(' <unfinished ...>'):
                pending = tid, stamp, call.removesuffix(' <unfinished ...>')
            else:
                yield tid, stamp, call, None
    require(not pending, 'missing resumed syscall')


def check_recording_timeout(pid, samples, trace, artifact):
    """Require a real delayed read, its close, then a complete read on retry."""
    import re

    started, reading, overdue, refused, retry, retried, tasks, retry_tasks = samples
    require(pid in tasks and pid in retry_tasks and started < reading < overdue < refused < retry < retried,
            'wrong timeout observation order')
    path = '/tmp/recording/' + hashlib.sha256(artifact).hexdigest()
    lines = trace.splitlines()
    calls = list(artifact_calls(lines))
    expected = [('read', len(artifact), True), ('close', 0, False),
                ('read', len(artifact), False), ('read', 0, False), ('close', 0, False)]
    require(len(calls) == len(expected), 'unexpected timeout or retry reads')

    intervals = []
    owners = []
    for (tid, stamp, call, resumed), (op, count, delayed) in zip(calls, expected, strict=True):
        args = r', ""(?:\.\.\.)?, (?P<size>\d+)' if op == 'read' else ''
        delay = r' \(DELAYED\)' if delayed else ''
        match = re.fullmatch(rf'{op}\((\d+<{re.escape(path)}>){args}\) = {count}{delay} '
                             r'<(?P<duration>\d+\.\d{6})>', call)
        require(match and int(tid) != pid, ('wrong artifact syscall', call))
        if op == 'read':
            # A zero-length request returns zero without establishing EOF.
            require(int(match['size']) >= max(count, 1), 'impossible artifact read size')
        when = trace_ns(stamp)
        end = when + trace_ns(match['duration'])
        if resumed is not None:
            require(resumed + 1000 >= end, 'resumed before recorded duration')
            end = max(end, resumed)
        intervals.append((when, end))
        owners.append((int(tid), match[1]))

    (read, returned), (close, closed), (again, finished), (eof, ended), (release, released) = intervals
    require(owners[0] == owners[1] and owners[0][0] in tasks
            and owners[2] == owners[3] == owners[4] and owners[2][0] in retry_tasks,
            'wrong artifact reader ownership')
    require(started < read and reading < read + 5_000_000_000 < overdue < returned
            and returned <= close + 1000 and closed < refused, 'missing delayed return before refusal')
    require(retry < again <= finished <= eof + 1000 and ended <= release + 1000 and released < retried,
            'retry did not finish before verification')
    inspector_exit = clean_exit(lines, pid)
    require(closed < clean_exit(lines, owners[0][0]) <= inspector_exit
            and retried < clean_exit(lines, owners[2][0]) <= inspector_exit,
            'missing clean reader and inspector exit')


def verify_keyboard(trace, scale, installed=False, f12=False):
    import re
    # Compare actual events at the GTK client with the fixed picker workflow.
    expected = []
    sequence = [24] * 4 + [19] * 4 + [24, 24, 1, 24, 19, 19, 24, 16]
    if installed:
        sequence = [24, 24, 24, 19, 16]
    elif f12:
        sequence = [24, 88]
    for key in sequence:
        if key in (1, 88):
            expected.extend([(key, 1), (key, 0)])
        else:
            expected.extend([(29, 1), (key, 1), (key, 0), (29, 0)])
    keys = re.findall(r'wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)', trace)
    require([(int(code), int(state)) for code, state in keys] == expected, 'wrong GTK key sequence')
    verify_display(trace, scale)


def verify_display(trace, scale, width=760, *, surfaces=1):
    import re
    require('org_kde_kwin_fake_input' not in trace, 'input protocol visible to inspector')
    require(re.findall(r'wl_output#\d+\.scale\((\d+)\)', trace) == [str(scale)], 'wrong output scale')
    require(re.findall(r'wp_fractional_scale_v1#\d+\.preferred_scale\((\d+)\)', trace)
            == [str(scale * 120)] * surfaces, 'wrong surface scale')
    require(f'set_window_geometry(0, 0, {width}, 640)' in trace, 'wrong logical window')
    dimensions = f'0, {width * scale}, {640 * scale}, {4 * width * scale}, 0)'
    require(re.search(r'create_buffer\(new id wl_buffer#\d+, ' + re.escape(dimensions), trace),
            'missing scaled GTK buffer')
    require(re.search(r'wp_presentation_feedback#\d+\.presented\(', trace), 'missing presentation feedback')


def verify_guide(lines, trace, pid, mode):
    import re

    report = mode == 'guide-report'
    from_details = mode in ('guide-details', 'guide-shortcut')
    samples = [json.loads(line[6:]) for line in lines if line.startswith(b'GUIDE ')]
    extra = [] if report else ['list', 'close', 'list-back', 'report-back', 'backtab']
    steps = ['before', 'opened', 'tab', *extra, 'dismissed']
    require([step for step, _, _ in samples] == steps, 'incomplete keyboard guide observations')
    _, [parent], opener = samples[0]
    _, [_, child], first = samples[1]
    restored = samples[-1][2]
    require(parent[:3] == [pid, True, INSPECTOR_TITLE] and child[:3] == [pid, False, '']
            and parent[3] and child[3] and parent[3] != child[3], 'wrong guide window identities')
    require(samples[-1][1] == [parent] and all(rows == [parent, child] for _, rows, _ in samples[1:-1]),
            'guide window identity changed')
    changed = mode in ('guide-shortcut', 'guide-report')
    require((opener != restored) == changed, 'wrong guide focus recovery')
    rects = [rect for _, _, rect in samples[1:-1]]
    require(first != rects[1], 'guide buttons share bounds')
    if not report:
        require(rects == rects[::-1] and len(set(map(tuple, rects))) == 4, 'wrong guide focus bounds')
    traversal = ['Keyboard guide', 'Resolve', 'Pin', 'Refresh', 'Open', 'Clear address', 'Quit',
                 'Show recording details']
    tabs = ['tab'] * len(traversal)
    navigation = ['tab'] if report else ['tab'] * 3 + ['backtab'] * 3
    guide_keys = ['guide', *navigation, GUIDE_DISMISS[mode]]
    route = tabs + guide_keys if from_details else guide_keys + ([] if report else tabs)
    if mode != 'guide-shortcut':
        route.append('focus')
    keys = [line[4:].decode() for line in lines if line.startswith(b'KEY ')]
    require(keys == ['typed fixture', 'preview', *route, 'typed fixture', 'quit'], 'wrong guide action order')
    visible = [line[14:].decode() for line in lines if line.startswith(b'VISIBLE_FOCUS ')]
    order = ['Napplet address']
    if from_details:
        order.extend([*traversal, 'Show recording details'])
    order.extend(['Focus address', 'Focus report'])
    if not report:
        order.extend(['Inspector shortcuts', 'Close guide', 'Inspector shortcuts', 'Focus report', 'Focus address'])
    if mode == 'guide-details':
        order.append('Show recording details')
    elif report:
        order.append('Inspection report')
    elif not from_details:
        order.extend(['Napplet address', *traversal])
    require(visible == [*order, 'Napplet address'], 'wrong guide focus order')

    def unique(pattern, description, source=trace):
        matches = list(re.finditer(pattern, source))
        require(len(matches) == 1, ('expected one', description))
        return matches[0]

    toplevel = unique(r'xdg_surface#(\d+)\.get_toplevel\(new id xdg_toplevel#\d+\)', 'guide toplevel')
    popup = unique(r'xdg_surface#(\d+)\.get_popup\(new id xdg_popup#(\d+), xdg_surface#(\d+), '
                   r'xdg_positioner#\d+\)', 'guide xdg popup')
    root_xdg, = toplevel.groups()
    popup_xdg, widget, popup_parent = popup.groups()
    xdg_surfaces = re.findall(r'\.get_xdg_surface\(new id xdg_surface#(\d+), wl_surface#(\d+)\)', trace)
    require(len(xdg_surfaces) == 2 and [identity for identity, _ in xdg_surfaces] == [root_xdg, popup_xdg]
            and popup_parent == root_xdg and popup_xdg != root_xdg,
            'guide popup lacks original xdg parent')
    [(root_xdg, root), (popup_xdg, overlay)] = xdg_surfaces
    created = re.findall(r'\.create_surface\(new id wl_surface#(\d+)\)', trace)
    # GDK also creates one wl_surface without an xdg role at startup.
    require(len(created) == len(set(created)) == 3 and root in created and overlay in created
            and root != overlay and '.get_subsurface(' not in trace and '.get_layer_surface(' not in trace,
            'unexpected guide client surface')

    keyboard = r'wl_keyboard#\d+'
    focus_changes = list(re.finditer(rf'{keyboard}\.(enter|leave)\(\d+, wl_surface#(\d+)', trace))
    require([match.groups() for match in focus_changes[:5]] ==
            [('enter', root), ('leave', root), ('enter', overlay), ('leave', overlay), ('enter', root)],
            'wrong Wayland guide focus transitions')
    last_key = trace.rindex('.key(')
    require(not focus_changes[5:] or (len(focus_changes) == 6
            and focus_changes[5].groups() == ('leave', root) and focus_changes[5].start() > last_key),
            'unexpected Wayland guide focus transition')
    entered, left, entered_popup, left_popup, returned = focus_changes[:5]
    f6_down = unique(rf'{keyboard}\.key\((\d+), \d+, 64, 1\)', 'opening F6 press', trace[:popup.start()])
    f6_up = unique(rf'{keyboard}\.key\((\d+), \d+, 64, 0\)', 'opening F6 release', trace[:popup.start()])
    grab = unique(rf'xdg_popup#{widget}\.grab\(wl_seat#\d+, (\d+)\)', 'guide popup grab')
    configured = unique(rf'xdg_popup#{widget}\.configure\((-?\d+), (-?\d+), (\d+), (\d+)\)',
                        'guide popup configure')
    destroyed = unique(rf'xdg_popup#{widget}\.destroy\(\)', 'guide popup destroy')
    require(entered.start() < f6_down.start() < f6_up.start() < popup.start() < grab.start()
            < configured.start() < left.start() < entered_popup.start() < destroyed.start()
            < left_popup.start() < returned.start() < last_key
            and grab[1] in (f6_down[1], f6_up[1]), 'wrong guide popup lifetime')
    focus_keys = re.findall(rf'{keyboard}\.key\(\d+, \d+, (\d+), (\d+)\)',
                            trace[entered_popup.end():destroyed.start()])
    dismiss = {
        'guide': [('1', '1'), ('1', '0')],
        'guide-shortcut': [('29', '1'), ('38', '1'), ('38', '0'), ('29', '0')],
        'guide-toggle': [('64', '1'), ('64', '0')],
        'guide-details': [('1', '1'), ('1', '0')],
        'guide-report': [('57', '1'), ('57', '0')],
    }[mode]
    tab = [('15', '1'), ('15', '0')]
    backtab = [('42', '1'), *tab, ('42', '0')]
    navigation_keys = tab if report else tab * 3 + backtab * 3
    require(focus_keys == navigation_keys + dismiss, 'wrong popup keyboard delivery')
    mapping = trace[configured.end():entered_popup.start()]
    operations = re.findall(rf'wl_surface#{overlay}\.(attach|commit)\(([^)]*)\)', mapping)
    require(len(operations) >= 2 and operations[-2][0] == 'attach'
            and re.fullmatch(r'wl_buffer#\d+, 0, 0', operations[-2][1]) and operations[-1] == ('commit', ''),
            'guide popup lacked a committed buffer')
    left, top, width, height = map(int, configured.groups())
    for x, y, w, h in rects:
        require(w > 0 and h > 0 and left <= x and top <= y and x + w <= left + width
                and y + h <= top + height, 'guide focus outside configured popup')


def verify_sessions(lines, trace, pid, width):
    import re

    samples = [json.loads(line[9:]) for line in lines if line.startswith(b'SESSIONS ')]
    steps = ['before', 'opened', 'show', 'close', 'settings', 'close-back', 'show-back', 'new-back', 'dismissed']
    require([sample[0] for sample in samples] == steps, 'incomplete Sessions observations')
    _, [parent], opener, address, window, viewport = samples[0]
    _, [_, child], *_ = samples[1]
    require(parent[:3] == [pid, True, INSPECTOR_TITLE] and child[:3] == [pid, False, '']
            and parent[3] and child[3] and parent[3] != child[3], 'wrong Sessions window identities')
    require(samples[-1][1:4] == [[parent], opener, address] and address.startswith('/')
            and all(rows == [parent, child] for _, rows, *_ in samples[1:-1]),
            'Sessions did not restore the same address or preserve window identity')
    require(window == [0, 0, width, 640] and viewport[2] > 0 and viewport[3] > 0
            and all(sample[4:] == [window, viewport] for sample in samples),
            'Sessions changed inspector geometry')
    rects = [sample[2] for sample in samples[1:-1]]
    paths = [sample[3] for sample in samples[1:-1]]
    require(rects == rects[::-1] and len(set(map(tuple, rects))) == len(SESSION_BUTTONS)
            and paths == paths[::-1] and len(set(paths)) == len(SESSION_BUTTONS) and address not in paths,
            'wrong Sessions focus bounds or control identity')
    order = ['Napplet address', *SESSION_BUTTONS, *SESSION_BUTTONS[-2::-1], 'Napplet address',
             *COMPACT_TRAVERSAL, 'Napplet address']
    visible = [line[14:].decode() for line in lines if line.startswith(b'VISIBLE_FOCUS ')]
    require(visible == order, 'wrong Sessions focus order')
    keys = [line[4:].decode() for line in lines if line.startswith(b'KEY ')]
    require(keys == ['typed fixture', 'preview', 'sessions', *(['tab'] * 3), *(['backtab'] * 3),
                     'cancel', *(['tab'] * len(COMPACT_TRAVERSAL)), 'focus', 'typed fixture', 'quit'],
            'wrong Sessions action order')

    def unique(pattern):
        matches = list(re.finditer(pattern, trace))
        require(len(matches) == 1, ('missing or duplicate Sessions Wayland event', pattern))
        return matches[0]

    toplevel = unique(r'xdg_surface#(\d+)\.get_toplevel\(new id xdg_toplevel#\d+\)')
    popup = unique(r'xdg_surface#(\d+)\.get_popup\(new id xdg_popup#(\d+), xdg_surface#(\d+),')
    popup_xdg, widget, root_xdg = popup.groups()
    xdg = re.findall(r'\.get_xdg_surface\(new id xdg_surface#(\d+), wl_surface#(\d+)\)', trace)
    require([shell for shell, _ in xdg] == [toplevel[1], popup_xdg]
            and root_xdg == toplevel[1] and root_xdg != popup_xdg, 'wrong Sessions popup parent')
    (_, root), (_, overlay) = xdg
    require(root != overlay, 'Sessions shares the parent surface')

    keyboard = r'wl_keyboard#\d+'
    focus = list(re.finditer(rf'{keyboard}\.(enter|leave)\(\d+, wl_surface#(\d+)', trace))
    require([match.groups() for match in focus[:5]] ==
            [('enter', root), ('leave', root), ('enter', overlay), ('leave', overlay), ('enter', root)],
            'wrong Sessions Wayland focus route')
    last_key = trace.rindex('.key(')
    require(not focus[5:] or (len(focus) == 6 and focus[5].groups() == ('leave', root)
                              and focus[5].start() > last_key), 'extra Sessions Wayland focus change')
    entered, left, entered_popup, left_popup, returned = focus[:5]
    events = rf'{keyboard}\.key\((\d+), \d+, (\d+), (\d+)\)'
    opening = list(re.finditer(events, trace[entered.end():left.start()]))[-6:]
    require([match.groups()[1:] for match in opening] ==
            [('29', '1'), ('42', '1'), ('31', '1'), ('31', '0'), ('42', '0'), ('29', '0')],
            'Sessions shortcut did not reach the parent')
    grab = unique(rf'xdg_popup#{widget}\.grab\(wl_seat#\d+, (\d+)\)')
    destroyed = unique(rf'xdg_popup#{widget}\.destroy\(\)')
    # GDK can use the S press or a subsequent release it already received.
    chord_serials = [match[1] for match in opening[2:] if entered.end() + match.start() < grab.start()]
    require(entered.end() + opening[2].start() < popup.start() < grab.start()
            < left.start() < entered_popup.start() < destroyed.start() < left_popup.start()
            < returned.start() < last_key and grab[1] in chord_serials, 'wrong Sessions popup lifetime')
    delivered = [match[1:] for match in re.findall(events, trace[entered_popup.end():destroyed.start()])]
    tab = [('15', '1'), ('15', '0')]
    navigation = tab * 3 + [('42', '1'), *tab, ('42', '0')] * 3 + [('1', '1')]
    require(delivered in (navigation, [*navigation, ('1', '0')]), 'wrong Sessions popup keyboard delivery')

    mapping = trace[grab.end():entered_popup.start()]
    geometry = re.compile(rf'xdg_popup#{widget}\.configure\((-?\d+), (-?\d+), (\d+), (\d+)\)')
    configs = list(geometry.finditer(mapping))
    require(configs, 'missing Sessions popup configuration')
    configured = configs[-1]
    # This single-window traversal makes no changes to the list or bar.
    later = geometry.finditer(trace, entered_popup.end(), destroyed.start())
    require(all(item.groups() == configured.groups() for item in later),
            'Sessions popup moved during keyboard navigation')
    operations = re.findall(rf'wl_surface#{overlay}\.(attach|commit)\(([^)]*)\)', mapping[configured.end():])
    require(len(operations) >= 2 and operations[-2][0] == 'attach'
            and re.fullmatch(r'wl_buffer#\d+, 0, 0', operations[-2][1]) and operations[-1] == ('commit', ''),
            'Sessions popup lacked a committed buffer')
    left, top, popup_width, popup_height = map(int, configured.groups())
    for x, y, w, h in rects:
        require(w > 0 and h > 0 and left <= x and top <= y and x + w <= left + popup_width
                and y + h <= top + popup_height, 'Sessions focus outside configured popup')


def keyboard_display(cmd, paths, dest, keep, scale, *, kde_chooser=False, cpu_load=False):
    # Only the observer gets KWin's emulated input protocol. This entry,
    # menu and output configuration exist only inside the disposable bwrap.
    entry = b"""[Desktop Entry]
Name=Komori keyboard trial
Type=Application
Exec=/lab/observer
X-KDE-Wayland-Interfaces=org_kde_kwin_fake_input
"""
    keep('org.komori.Observer.desktop', entry)
    keep('applications.menu', b'<Menu><Name>Applications</Name><AppDir>/home/lab/.local/share/applications</AppDir><Include><All/></Include></Menu>')
    keep('kwinoutputconfig.json', json.dumps([
        dict(name='outputs', data=[dict(connectorName='Virtual-1', scale=scale)]),
        dict(name='setups', data=[dict(outputs=[dict(outputIndex=0, enabled=True, priority=0, position=dict(x=0, y=0))])]),
    ]).encode())
    index = cmd.index('/usr/bin/dbus-run-session')
    if kde_chooser:
        cmd[index:index] = ['--setenv', 'KDE_CHOOSER', '1']
    if cpu_load:
        cmd[index:index] = ['--setenv', 'CPU_LOAD', '1']
    cmd[index:index] = ['--ro-bind', str(dest / 'applications.menu'), '/etc/xdg/menus/applications.menu',
                        '--ro-bind', str(dest / 'kwinoutputconfig.json'), '/etc/xdg/kwinoutputconfig.json',
                        '--ro-bind', str(Path('/usr/bin/python3').resolve()), '/lab/observer',
                        '--ro-bind', str(dest / 'org.komori.Observer.desktop'),
                        '/home/lab/.local/share/applications/org.komori.Observer.desktop']
    cmd[-1] = '/lab/observer -IB /lab/session.py'
    cmd[cmd.index('--virtual') + 1:cmd.index('--virtual') + 1] = ['--scale', str(scale)]
    paths += [dest / 'applications.menu', dest / 'kwinoutputconfig.json', dest / 'org.komori.Observer.desktop', Path('/usr/bin/python3').resolve()]


def launch():
    parser = argparse.ArgumentParser()
    parser.add_argument('binary', type=Path)
    modes = parser.add_mutually_exclusive_group()
    for name in (*ENTRY_CASES, 'keyboard', 'keyboard-2x', 'pair', 'empty-cancel', 'no-portal', 'lost-portal',
                 'pending-quit', 'pending-close', 'pending-interrupt', 'pending-f12', 'cancel-read',
                 'restart-quit', 'restart-close', 'restart-interrupt'):
        modes.add_argument('--' + name, dest='mode', action='store_const', const=name)
    parser.add_argument('--cpu-load', action='store_true',
                        help='compete for one CPU during keyboard cancellation')
    parser.add_argument('--kde-chooser', action='store_true',
                        help='exercise installed KDE portal and trace inspector fixture reads')
    args = parser.parse_args()
    if args.kde_chooser and (args.cpu_load or args.mode not in ('keyboard', 'keyboard-2x')):
        parser.error('--kde-chooser requires --keyboard or --keyboard-2x without --cpu-load')
    if args.cpu_load and args.mode not in ('keyboard', 'keyboard-2x'):
        parser.error('--cpu-load requires --keyboard or --keyboard-2x')
    mode = args.mode or 'open'
    binary = args.binary.resolve(strict=True)
    require(binary.name == 'komori', 'expected inspector binary')
    dev = Path.cwd() / 'dev'
    sys.path.insert(0, str(dev / 'browser'))
    from isolated import command
    dest = Path(tempfile.mkdtemp(prefix='komori-picker-'))
    print(dest, flush=True)
    def keep(name, content):
        (dest / name).write_bytes(content)
    keep('session.py', Path(__file__).read_bytes())
    paths = [binary, dest / 'session.py', dev / 'browser/dbus.conf', dev / 'browser/kwin.py',
             *(dev / 'admission' / name for name in (*FILES, *DECLARATIONS))]
    if mode in ('recording', 'recording-2x'):
        paths.append(dev / 'admission' / RECORDING_RECOVERY_FIXTURE)
    if args.kde_chooser or mode in ('cancel-read', *ENTRY_CASES):
        import shutil
        import chooser
        tracer = shutil.which('strace')
        require(tracer, 'file trace requires strace')
        paths.extend([dev / 'chooser.py', Path(tracer).absolute()])
    cmd = command(dest, keep, paths, mode)
    if mode in COMPACT_CASES:
        cmd[cmd.index('--width') + 1] = '480'
    if mode in KEYBOARD_CASES:
        scale = 2 if mode.endswith('-2x') else 1
        keyboard_display(cmd, paths, dest, keep, scale, kde_chooser=args.kde_chooser, cpu_load=args.cpu_load)
    tracked = paths + [dev / 'browser/isolated.py', Path('/usr/bin/kwin_wayland'),
                       Path('/usr/libexec/at-spi2-registryd'), Path('desktop/Cargo.lock').resolve(), Path('Cargo.lock').resolve()]
    if args.kde_chooser:
        tracked += [Path(exe) for exe, _ in chooser.SERVERS] + [Path('/usr/share/xdg-desktop-portal/kde-portals.conf')]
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
    if args.kde_chooser:
        expected = ['idle', 'cancelled', 'cancelled HTML', 'verified A', 'reloaded optional']
    elif mode == 'cancel-read':
        expected = ['idle', 'choose manifest', 'pending HTML', 'reading', 'cancelling', 'discarded', 'reloaded optional']
    elif mode == 'pair':
        expected = ['pair']
    elif mode == 'no-portal':
        expected = ['pair', 'no-portal']
    elif mode == 'lost-portal':
        expected = ['pair', 'before disconnect', 'lost-portal']
    elif mode.startswith('restart-'):
        check_restart(result.stdout.splitlines(), out)
        expected = ['idle', 'A manifest', 'A HTML', 'verified A', 'choose manifest', 'pending HTML',
                    'fresh', 'new B manifest', 'new B HTML', 'late A reply', 'verified B']
    elif mode.startswith('pending-'):
        expected = ['idle', 'choose manifest', 'pending HTML']
    elif mode in (*COMPACT_CASES, *RECORDING_CASES, *FOLDER_CASES):
        expected = ['idle']
    if mode in TRACED_RECORDING_CASES:
        trace, = [json.loads(line[11:]) for line in result.stdout.splitlines() if line.startswith(b'HELD_TRACE ')]
        if mode == 'recording-timeout':
            samples, = [json.loads(line.removeprefix(b'TIMEOUT ')) for line in result.stdout.splitlines()
                        if line.startswith(b'TIMEOUT ')]
            check_recording_timeout(out['pid'], samples, trace, (dev / 'admission/index.html').read_bytes())
        else:
            held, = [list(map(int, line.split()[1:])) for line in result.stdout.splitlines()
                     if line.startswith(b'HELD ')]
            check_recording_hold(mode, out['pid'], held, trace)
    elif mode in FOLDER_CASES:
        check_folder_trial(result.stdout.splitlines(), out['pid'], mode, dev / 'admission')
    elif mode in ENTRY_CASES:
        sockets, = [json.loads(line[8:]) for line in result.stdout.splitlines() if line.startswith(b'SOCKETS ')]
        check_address_sockets(sockets, out['pid'])
    if mode in ADDRESS_CASES:
        titles = [line[8:].decode() for line in result.stdout.splitlines() if line.startswith(b'ADDRESS ')]
        cleared = [line[8:].decode() for line in result.stdout.splitlines() if line.startswith(b'CLEARED ')]
        require(cleared == ['choose manifest', 'pending HTML'], 'missing address retirement')
        require(stages == ['idle', 'choose manifest', 'pending HTML', 'verified A'], 'wrong import sequence')
        check_reports([line for line in result.stdout.splitlines()
                       if not line.startswith(b'BOUNDS ["address",')], stages)
        require(titles == ['Inspect an address', 'Unverified address'] * 2 +
                ['Address refused', 'Unverified address', 'Address refused', 'Inspect an address', 'Unverified address',
                 'Unverified address', 'Unverified address'], 'incomplete address observations')
    else:
        require(stages == expected, ('incomplete run', stages))
        check_reports([line for line in result.stdout.splitlines()
                       if not line.startswith(b'BOUNDS ["recording ')], expected, compact=mode in COMPACT_CASES)
    if mode in RECORDING_CASES:
        lines = result.stdout.splitlines()
        steps = ['empty', 'typed', 'cleared', 'address']
        sensitivity = ['empty 0 0', 'typed 1 1', 'cleared 0 0', 'address 1 1']
        keys = ['typed fixture', 'select', 'copy', 'backspace', 'paste', 'preview']
        if mode in HELD_CASES:
            steps.append('reading')
            sensitivity.append('reading 0 0')
            if mode == 'recording-cancel':
                steps += ['cancelled', 'replaced', 'drained', 'retried', 'retry expanded']
                sensitivity += ['cancelled 0 0', 'replaced 0 0', 'drained 1 1']
                keys += ['cancel', 'typed fixture', 'preview', 'focus', 'tab', 'space']
        elif mode == 'recording-timeout':
            steps += ['reading', 'reading past deadline', 'timed out', 'retried', 'retry expanded']
            sensitivity += ['reading 0 0', 'reading past deadline 0 0']
            keys += ['preview', 'focus', 'tab', 'space']
        else:
            steps += ['verified', 'verified expanded', 'pinned', 'pinned miss', 'miss collapsed',
                      'alternate', 'alternate expanded', 'damaged', 'damaged collapsed', 'repaired',
                      'repair expanded', 'damaged', 'repaired', 'missing artifact', 'restored artifact',
                      'refreshed', 'refresh collapsed', 'named miss', 'manifest refused',
                      'new manifest only', 'required unavailable', 'named recovered', 'pinned before edit',
                      'invalid address', 'edited exact']
            details = ['focus', 'tab', 'space']
            keys += [*details, 'pin', 'preview', *details, 'reload', *details, 'pin', *details,
                     'preview', *details, 'preview', 'preview', 'preview', 'preview', 'f5',
                     *details, 'preview', 'preview', 'preview', 'preview', 'preview', 'pin',
                     'focus', 'typed fixture', 'focus',
                     'typed fixture', 'preview']
        for tag, wanted in [('REPLAY ', steps), ('RESOLVE ', sensitivity)]:
            require([line[len(tag):].decode() for line in lines if line.startswith(tag.encode())] == wanted,
                    ('incomplete recording observations', tag))
        histories = [json.loads(line.removeprefix(b'REPLAY_HISTORY ')) for line in lines
                     if line.startswith(b'REPLAY_HISTORY ')]
        require([stage for stage, _ in histories] == steps, 'incomplete recording history')
        actual_keys = [line[4:].decode() for line in lines if line.startswith(b'KEY ')]
        observed = []
        for key, group in groupby(actual_keys):
            if key == 'tab':
                require(1 <= len(list(group)) <= 8, 'unexpected Tab count')
                observed.append(key)
            else:
                observed.extend(group)
        require(observed == keys, ('incomplete recording keyboard observations', observed))
        bounds = [json.loads(line[7:])[0] for line in lines if line.startswith(b'BOUNDS ["recording ')]
        require(bounds == [f'recording {stage}' for stage in steps[len(sensitivity):] if stage != 'invalid address'],
                ('incomplete recording bounds', bounds))
    if mode == 'cancel-read':
        check_read_states(result.stdout.splitlines(), json.loads((dev / 'admission/optional.json').read_bytes()))
        sizes = {name: (dev / 'admission' / name).stat().st_size
                 for name in ('valid.json', 'optional.json', 'index.html')}
        chooser.check_cancel_trace(result.stdout.decode().splitlines(), out['pid'], sizes)
    if mode in ENTRY_CASES:
        import re
        expected_keys = [tuple(map(int, line.split()[1:])) for line in result.stdout.splitlines() if line.startswith(b'KEYEVENT ')]
        trace = result.stderr.decode()
        actual_keys = [tuple(map(int, match)) for match in re.findall(r'wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)', trace)]
        require(expected_keys and actual_keys == expected_keys, 'wrong GTK key sequence')
        if mode in COMPACT_CASES:
            lines = result.stdout.splitlines()
            width, = [int(line.split()[1]) for line in lines if line.startswith(b'COMPACT_WIDTH ')]
            require(0 < width <= 480 and lines.count(b'VISIBLE_REFUSAL') == 1, 'incomplete compact trial')
            if mode in GUIDE_CASES:
                verify_guide(lines, trace, out['pid'], mode)
            if mode == 'sessions':
                verify_sessions(lines, trace, out['pid'], width)
            verify_display(trace, scale, width, surfaces=2 if mode in POPUP_CASES else 1)
        else:
            verify_display(trace, scale)
    elif mode in KEYBOARD_CASES:
        verify_keyboard(result.stderr.decode(), scale, args.kde_chooser, mode == 'pending-f12')
    if args.cpu_load:
        for label in (b'LOAD ', b'CANCEL '):
            [line] = [line for line in result.stdout.splitlines() if line.startswith(label)]
            first, work = map(int, line.split()[1:])
            require(first >= (0 if label == b'LOAD ' else 1) and work >= 10_000_000, line)
            print(line.decode())
    print('PASS', mode)


if __name__ == '__main__':
    if __file__ == '/lab/session.py':
        observe()
    else:
        launch()
