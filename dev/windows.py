"""Check Ctrl+N, Ctrl+W and final inspector exit on private KWin."""
import argparse
import ctypes
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

if __file__ == '/lab/session.py':
    sys.path.insert(0, '/lab')
from picker import (WINDOW_ACTIONS, action_groups, check_address_sockets, keyboard, keyboard_display,
                    require, wait_for, window_groups)

CASE = 'three-windows'
TITLES = ('Komori #1', 'Komori #2', 'Komori #3')
STEPS = (
    (1, TITLES[:1], 'new-window', 49),
    (2, TITLES[:2], 'new-window', 49),
    (3, TITLES, 'close-window', 17),
    (3, TITLES[:2], 'close-window', 17),
    (3, TITLES[:1], 'close-window', 17),
)
TRACE = Path('/tmp/windows-wayland')
SOCKETS = Path('/tmp/windows-sockets')
EVENT = re.compile(r'^\[\s*\d+\.\d+\]\s+(?:\{[^}]+\}\s+)?(->\s+)?(\w+)#(\d+)\.(\w+)\((.*)\)$')


@dataclass
class Root:
    surface: int
    generation: int
    opened: int
    title: str = ''
    attached: bool = False
    mapped: bool = False
    closed: int | None = None


@dataclass
class Protocol:
    roots: list[Root]
    keys: list[tuple[int, int, int, int | None]]
    focused: int | None


def parse_trace(trace):
    protocol = Protocol([], [], None)
    surfaces, shells, tops, live_roots = {}, {}, {}, {}
    keyboards = set()
    require('org_kde_kwin_fake_input' not in trace, 'fake input visible to inspector')
    for offset, line in enumerate(trace.splitlines()):
        event = EVENT.fullmatch(line)
        if not event:
            continue
        outgoing, kind, obj, op, args = event.groups()
        obj = int(obj)
        if outgoing:
            if (kind, op) == ('wl_compositor', 'create_surface'):
                surface = int(re.fullmatch(r'new id wl_surface#(\d+)', args)[1])
                require(surface not in surfaces, 'reused live Wayland surface ID')
                surfaces[surface] = offset
            elif (kind, op) == ('xdg_wm_base', 'get_xdg_surface'):
                shell, surface = map(int, re.fullmatch(
                    r'new id xdg_surface#(\d+), wl_surface#(\d+)', args).groups())
                require(shell not in shells and surface not in shells.values() and surface in surfaces,
                        'invalid xdg surface binding')
                shells[shell] = surface
            elif (kind, op) == ('xdg_surface', 'get_toplevel'):
                top = int(re.fullmatch(r'new id xdg_toplevel#(\d+)', args)[1])
                surface = shells[obj]
                require(top not in tops and surface not in live_roots, 'duplicate toplevel role')
                root = Root(surface, surfaces[surface], offset)
                protocol.roots.append(root)
                tops[top] = root
                live_roots[surface] = root
            elif kind == 'xdg_toplevel':
                if op == 'set_title':
                    tops[obj].title = json.loads(args)
                elif op == 'destroy':
                    del tops[obj]
            elif (kind, op) == ('xdg_surface', 'destroy'):
                require(not any(root.surface == shells[obj] for root in tops.values()),
                        'xdg surface destroyed before toplevel')
                del shells[obj]
            elif op in ('get_popup', 'get_subsurface', 'get_layer_surface'):
                raise RuntimeError(('unexpected secondary surface role', line))
            elif kind == 'wl_surface':
                root = live_roots.get(obj)
                if op == 'attach' and root:
                    root.attached = args.startswith('wl_buffer#')
                elif op == 'commit' and root:
                    root.mapped |= root.attached
                elif op == 'destroy':
                    require(obj not in shells.values(), 'Wayland surface destroyed before xdg surface')
                    if root:
                        root.closed = offset
                        del live_roots[obj]
                    if protocol.focused == surfaces.pop(obj):
                        protocol.focused = None
        elif (kind, op) == ('xdg_toplevel', 'close'):
            raise RuntimeError('compositor requested close during keyboard trial')
        elif kind == 'wl_keyboard' and op in ('enter', 'leave', 'key'):
            keyboards.add(obj)
            if op == 'enter':
                surface = int(re.fullmatch(r'\d+, wl_surface#(\d+), array\[\d+\]', args)[1])
                require(protocol.focused is None and surface in live_roots, 'invalid Wayland focus enter')
                protocol.focused = live_roots[surface].generation
            elif op == 'leave':
                target = re.fullmatch(r'\d+, (?:wl_surface#(\d+)|nil)', args)[1]
                require((surfaces[int(target)] if target else None) == protocol.focused,
                        'invalid Wayland focus leave')
                protocol.focused = None
            else:
                _, _, code, state = map(int, args.split(', '))
                protocol.keys.append((offset, code, state, protocol.focused))
    require(len(keyboards) <= 1, 'ambiguous Wayland keyboard')
    return protocol


def check_keys(protocol, chords, *, final=False):
    expected = [(code, state, cursor, generation)
                for key, cursor, generation in chords
                for code, state in ((29, 1), (key, 1), (key, 0), (29, 0))]
    require(len(protocol.keys) <= len(expected), 'extra GTK key events')
    for (offset, code, state, focus), (want_code, want_state, cursor, generation) in zip(protocol.keys, expected):
        require((code, state) == (want_code, want_state) and offset >= cursor,
                ('wrong GTK key event', offset, code, state))
        if state == 1:
            require(focus == generation, ('GTK key reached wrong surface generation', offset, focus, generation))
    # The final close can disconnect before the two key releases arrive.
    return len(protocol.keys) >= len(expected) - (2 if final else 0)


def check_state(rows, pid, protocol, step, bindings):
    opened, live, *_ = step
    ids, active = {}, []
    for row in rows:
        require(isinstance(row, list) and len(row) == 4, ('malformed KWin window', row))
        actor, focused, title, identity = row
        require(type(actor) is int and actor == pid and type(focused) is bool, ('foreign KWin window', row))
        require(title in TITLES[:opened] and title not in ids and isinstance(identity, str) and identity
                and identity not in ids.values(), ('wrong KWin window identity', row))
        ids[title] = identity
        if focused:
            active.append(title)
    require(len(active) <= 1, ('multiple active KWin windows', rows))
    require(len(protocol.roots) <= opened, 'extra Wayland toplevel')
    for title, (identity, surface, generation) in bindings.items():
        root = protocol.roots[TITLES.index(title)]
        require((root.surface, root.generation, root.title) == (surface, generation, title),
                ('changed Wayland root binding', title))
        require(ids.get(title, identity) == identity, ('changed KWin window identity', title))
        if title in live:
            require(root.closed is None, ('survivor surface destroyed', title))
    if set(ids) != set(live) or active != [live[-1]] or len(protocol.roots) != opened:
        return False
    if tuple(root.title for root in protocol.roots) != TITLES[:opened] or any(
            not root.mapped or (root.closed is None) != (root.title in live) for root in protocol.roots):
        return False
    target = protocol.roots[len(live) - 1]
    if protocol.focused != target.generation:
        return False
    return target


def check_actions(ids, groups, opened, live):
    if opened > len(ids):
        new = set(groups) - set(ids)
        require(len(new) == 1, ('missing or ambiguous action group', groups))
        ids.extend(new)
    require(len(ids) == opened and set(groups) <= set(ids), 'unexpected window action group')
    for index, key in enumerate(ids):
        if index < len(live):
            require(groups.get(key) == sorted(WINDOW_ACTIONS), ('wrong live commands', key, groups))
        else:
            # Some GTK versions keep an empty object path until the app exits.
            require(not groups.get(key), ('commands survived window close', key, groups))


def check_final(protocol, chords):
    require(tuple(root.title for root in protocol.roots) == TITLES, 'wrong Wayland roots at exit')
    targets = [(code, protocol.roots[len(live) - 1].generation) for _, live, _, code in STEPS]
    require([(code, generation) for code, _, generation in chords] == targets, 'wrong keyboard targets')
    require(check_keys(protocol, chords, final=True), 'missing GTK key events')
    a, b, c = protocol.roots
    require(len({root.generation for root in protocol.roots}) == len(TITLES)
            and all(root.mapped for root in protocol.roots), 'missing distinct mapped roots')
    for index, root, event in [(0, b, b.opened), (1, c, c.opened),
                               (2, c, c.closed), (3, b, b.closed), (4, a, a.closed)]:
        key_down = protocol.keys[4 * index + 1][0]
        next_cursor = chords[index + 1][1] if index + 1 < len(chords) else float('inf')
        require(event is not None and key_down < event < next_cursor, ('wrong root lifetime', root.title))
    require(protocol.focused is None, 'Wayland focus survived final close')


def record(name, value):
    print(name, json.dumps(value), flush=True)


def reap_tracer():
    deadline = time.monotonic() + 3
    reaped = 0
    while time.monotonic() < deadline:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            require(reaped == 1, 'missing detached tracer exit')
            return
        if pid:
            require(status == 0, ('abnormal child exit after inspector close', pid, status))
            reaped += 1
        else:
            time.sleep(.02)
    raise TimeoutError('inspector child survived shutdown')


def observe():
    import dbus
    from kwin import bus, owner, windows

    daemon = 'org.freedesktop.DBus'
    pid_for = dbus.Interface(bus.get_object(daemon, '/org/freedesktop/DBus'), daemon).GetConnectionUnixProcessID
    initial = set(bus.list_names())

    require(os.environ['CASE'] == CASE and os.environ['DBUS_SESSION_BUS_ADDRESS'].startswith('unix:path=/run/test/'),
            'expected private window trial')
    require(not windows(identify=True), 'unexpected initial KWin window')
    require('org.freedesktop.portal.Desktop' not in bus.list_names(), 'unexpected desktop portal')
    # Reap the detached strace process as well as the inspector.
    libc = ctypes.CDLL(None)
    require(libc.prctl(36, 1, 0, 0, 0) == 0, 'cannot observe orphaned children')
    bindings, chords = {}, []
    last_rows = None

    def sample():
        nonlocal last_rows
        rows = windows(identify=True)
        if rows != last_rows:
            record('KWIN', rows)
            last_rows = rows
        return rows

    with TRACE.open('wb') as stderr:
        app = subprocess.Popen(
            ['./strace', '-D', '-f', '-q', '-s', '128', '-e', 'trace=socket,connect',
             '-o', str(SOCKETS), './komori'],
            env={**os.environ, 'WAYLAND_DEBUG': 'client'}, stderr=stderr, stdout=subprocess.DEVNULL)
        try:
            press = keyboard(owner)

            def settled(step):
                require(app.poll() is None, ('early inspector exit', app.returncode))
                rows = sample()
                trace = TRACE.read_text(errors='replace')
                # Keep the cursor at the last complete line while GTK writes.
                trace = trace[:trace.rfind('\n') + 1]
                protocol = parse_trace(trace)
                target = check_state(rows, app.pid, protocol, step, bindings)
                if not (target and check_keys(protocol, chords)):
                    return False
                require(os.path.samefile(f'/proc/{app.pid}/exe', './komori'), 'wrong inspector executable')
                identity = next(row[3] for row in rows if row[2] == target.title)
                if target.title not in bindings:
                    require(identity not in {binding[0] for binding in bindings.values()}, 'reused KWin window ID')
                    bindings[target.title] = (identity, target.surface, target.generation)
                return len(trace.splitlines()), target

            client = None
            ids = []
            for step in STEPS:
                opened, live, key, code = step
                state = None

                def ready():
                    nonlocal state
                    state = settled(step)
                    return state

                wait_for(ready, f'missing active root {live[-1]} with live set {live}')
                cursor, target = state
                if client is None:
                    clients = [n for n in set(bus.list_names()) - initial if n.startswith(':') and pid_for(n) == app.pid]
                    client, _, _ = action_groups(bus, clients)
                require(pid_for(client) == app.pid, 'window action owner changed')
                groups = {key: sorted(map(str, actions.List(timeout=2)))
                          for key, actions in window_groups(bus, client).items()}
                record('COMMANDS', groups)
                check_actions(ids, groups, opened, live)
                chords.append((code, cursor, target.generation))
                record('ROUTE', dict(key=key, title=target.title, binding=bindings[target.title], live=live, cursor=cursor))
                started = press(key) / 1_000_000_000

            status = app.wait(max(0, started + 5 - time.monotonic()))
            elapsed = time.monotonic() - started
            require(status == 0 and 0 < elapsed <= 5, ('unclean inspector exit', status, elapsed))
            wait_for(lambda: not sample(), 'KWin root survived exit')
            wait_for(lambda: client not in bus.list_names(), 'action owner survived exit')
            reap_tracer()
            check_final(parse_trace(TRACE.read_text(errors='replace')), chords)
            check_address_sockets(SOCKETS.read_text(), app.pid)
            record('RESULT', dict(run=os.environ['RUN'], case=CASE, pid=app.pid, kwin=int(owner),
                                  status=status, exit_seconds=elapsed, children=0))
        finally:
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(2)
                except subprocess.TimeoutExpired:
                    app.kill()
                    app.wait(2)
            for name, path in [('WAYLAND', TRACE), ('SOCKETS', SOCKETS)]:
                if path.exists():
                    record(name, path.read_text(errors='replace'))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    require(binary.name == 'komori', 'expected inspector binary')
    dev = Path(__file__).resolve().parent
    sys.path.insert(0, str(dev / 'browser'))
    from isolated import command

    tracer = shutil.which('strace')
    require(tracer, 'socket trace requires strace')
    dest = Path(tempfile.mkdtemp(prefix='komori-windows-', dir=os.environ.get('KOMORI_EVIDENCE_DIR')))
    print(dest, flush=True)

    def keep(name, content):
        (dest / name).write_bytes(content)

    keep('session.py', Path(__file__).read_bytes())
    paths = [binary, dest / 'session.py', dev / 'picker.py', dev / 'browser/dbus.conf',
             dev / 'browser/kwin.py', Path(tracer)]
    cmd = command(dest, keep, paths, CASE)
    keyboard_display(cmd, paths, dest, keep, 1)
    tracked = paths + [dev / 'browser/isolated.py', Path('/usr/bin/kwin_wayland')]
    revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=dev, text=True).strip()
    keep('inputs.json', json.dumps(dict(command=cmd, revision=revision,
         hashes={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in tracked})).encode())

    def save(stdout, stderr):
        keep('stdout', stdout)
        keep('stderr', stderr)
        for line in stdout.splitlines():
            if line.startswith((b'WAYLAND ', b'SOCKETS ')):
                name, _, payload = line.partition(b' ')
                try:
                    trace = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                keep(name.decode().lower() + '.trace', trace.encode())

    try:
        result = subprocess.run(cmd, env={'PATH': '/usr/bin:/bin'}, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired as error:
        save(error.stdout or b'', error.stderr or b'')
        raise
    save(result.stdout, result.stderr)
    require(result.returncode == 0, f'private KWin exited {result.returncode}, see {dest}')
    lines = result.stdout.splitlines()
    [out] = [json.loads(line[7:]) for line in lines if line.startswith(b'RESULT ')]
    require(out['run'] == dest.name and out['case'] == CASE and out['pid'] != out['kwin'], 'wrong run')
    require(out['status'] == out['children'] == 0 and 0 < out['exit_seconds'] <= 5, 'unclean shutdown')
    snapshots = [json.loads(line[9:]) for line in lines if line.startswith(b'COMMANDS ')]
    ids = []
    for groups, (opened, live, _, _) in zip(snapshots, STEPS, strict=True):
        check_actions(ids, groups, opened, live)
    routes = [json.loads(line[6:]) for line in lines if line.startswith(b'ROUTE ')]
    require([(row['title'], row['key'], tuple(row['live'])) for row in routes]
            == [(live[-1], key, live) for _, live, key, _ in STEPS], 'wrong keyboard routes')
    chords = [(step[3], row['cursor'], row['binding'][2]) for step, row in zip(STEPS, routes)]
    check_final(parse_trace((dest / 'wayland.trace').read_text()), chords)
    check_address_sockets((dest / 'sockets.trace').read_text(), out['pid'])
    print('PASS', CASE)


if __name__ == '__main__':
    if __file__ == '/lab/session.py':
        observe()
    else:
        launch()
