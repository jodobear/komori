"""File access and cancellation controls for the disposable picker session."""
import json
import os
from pathlib import Path
import re
import subprocess
import time

SERVERS = (
    ('/usr/lib/x86_64-linux-gnu/libexec/xdg-desktop-portal-kde', 'org.freedesktop.impl.portal.desktop.kde'),
    ('/usr/libexec/xdg-desktop-portal', 'org.freedesktop.portal.Desktop'),
)
TRACE = Path('/tmp/fixture.trace')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def start(bus, pid_for, wait_for, paths):
    require(not Path('/dev/fuse').exists(), 'unexpected document mount support')
    env = dict(os.environ, XDG_CURRENT_DESKTOP='KDE', QT_QPA_PLATFORM='wayland', XDG_SESSION_TYPE='wayland')
    servers = []
    for executable, name in SERVERS:
        require(name not in bus.list_names(), name)
        child = subprocess.Popen([executable], env=env)
        servers.append(child)
        wait_for(lambda: name in bus.list_names(), name)
        require(pid_for(name) == child.pid, name)
        print('PORTAL', executable, child.pid, flush=True)
    return servers, trace(paths)


def trace(paths):
    # -D preserves the inspector as the direct child. Follow GTK workers.
    args = ['./strace', '-D', '-f', '-q', '-ttt', '-yy', '-s', '0', '-o', str(TRACE)]
    for path in paths:
        args.extend(['-P', str(path)])
    return args


def interval(inspector, begin):
    tasks = sorted(int(p.name) for p in Path(f'/proc/{inspector}/task').iterdir())
    result = (begin, time.time_ns(), tasks)
    print('INTERVAL', json.dumps(result), flush=True)
    return result


def cancel_read(inspector, begin, send, check, events, paths):
    check('reading', opened=[1], verdict='Verifying build…')
    before = time.time_ns()
    send('cancel')
    check('cancelling', verdict='Cancelling inspection…')
    send('open', expect_disabled=True)
    send('reload', expect_disabled=True)
    after = time.time_ns()
    print('HELD', before, after, flush=True)
    check('discarded', opened=[2], verdict='Inspection cancelled')
    first = interval(inspector, begin)
    paths[0].write_bytes(Path('optional.json').read_bytes())
    require(events() == [1], 'manifest replacement')
    begin = time.time_ns()
    send('reload')
    check('reloaded optional', 'optional.json', [1, 2])
    second = interval(inspector, begin)
    send('quit')
    return (first, second), (before, after)


def exercise(inspector, kde, send, press, check, events, paths):
    from kwin import windows

    def active(pid, title):
        expected = [inspector] if pid == inspector else sorted([inspector, kde])
        until = time.monotonic() + 6
        while time.monotonic() < until:
            sample = windows()
            if (sorted(row[0] for row in sample) == expected and
                    [row[0] for row in sample if row[1]] == [pid] and
                    any(row[0] == pid and row[2].startswith(title) for row in sample)):
                time.sleep(.2)
                if sample == windows():
                    print('ACTIVE', sample, flush=True)
                    return
            time.sleep(.05)
        raise TimeoutError((pid, title, sample))

    check('idle', verdict='Inspect an address')
    for step in range(3):
        send('open')
        active(kde, 'Choose the signed manifest')
        # The chooser itself opens files. Keep these events separate from
        # the inspector's syscall trace and the scripted portal expectations.
        print('MANIFEST', events(), flush=True)
        if step:
            press(str(paths[0]))
            active(kde, 'Choose the napplet HTML')
            print('HTML', events(), flush=True)
        if step < 2:
            press('cancel')
            active(inspector, 'Komori')
            check('cancelled HTML' if step else 'cancelled', verdict='Open cancelled')
            send('reload', expect_disabled=True)

    begin = press(str(paths[1]))
    active(inspector, 'Komori')
    check('verified A', 'valid.json', [1, 2])
    first = interval(inspector, begin)
    paths[0].write_bytes(Path('optional.json').read_bytes())
    require(events() == [1], 'manifest replacement')
    begin = send('reload')
    check('reloaded optional', 'optional.json', [1, 2])
    second = interval(inspector, begin)
    send('quit')
    return first, second


def verify(lines, inspector, intervals, sizes, held=None):
    """Validate path-filtered Debian strace 6.13 output, including EOF and exit."""
    require(len(intervals) == 2 and 0 < intervals[0][0] < intervals[0][1] < intervals[1][0] < intervals[1][1],
            'ambiguous selection or reload')
    expected = [(i, '/tmp/.' + name, sizes[source])
                for i, manifest in enumerate(('valid.json', 'optional.json'))
                for name, source in [('valid.json', manifest), ('index.html', 'index.html')]]
    sampled = {tid: end for _, end, tasks in intervals for tid in tasks}
    exits = {}
    opened = None
    previous_end = 0
    for line in lines:
        tid, stamp, call = line.split(maxsplit=2)
        tid = int(tid)
        require(tid not in exits, 'event after thread exit')
        require(re.fullmatch(r'\d+\.\d{6}', stamp), 'invalid timestamp')
        timestamp = int(stamp.replace('.', '')) * 1000
        if call == '+++ exited with 0 +++':
            if tid in sampled:
                require(timestamp > sampled[tid], 'worker exited before task sample')
            if tid == inspector:
                require(not expected and timestamp > intervals[1][1], 'premature inspector exit')
            exits[tid] = timestamp
            continue
        require(expected, 'extra fixture access')
        index, path, size = expected[0]
        start, end, tasks = intervals[index]
        require(start < timestamp < end, 'fixture access outside selection or reload')
        require(tid != inspector and tid in tasks and inspector in tasks, 'unattributed file access')
        if held is not None:
            timed = re.fullmatch(r'(.+) <(\d+\.\d{6})>', call)
            require(timed, 'missing syscall duration')
            call = timed[1]
            # strace truncates timestamps and durations to microseconds.
            require(timestamp + 1000 >= previous_end, 'overlapping fixture access')
            previous_end = timestamp + int(timed[2].replace('.', '')) * 1000
            require(previous_end < end, 'unfinished fixture access')
        if call.startswith('statx(') and call.endswith(' = 0'):
            continue
        if opened is None:
            match = re.fullmatch(r'openat\(AT_FDCWD</lab>, "' + re.escape(path) +
                                 r'", O_RDONLY\|O_NOCTTY\|O_NONBLOCK\|O_NOFOLLOW\|O_CLOEXEC\) = (\d+<'
                                 + re.escape(path) + r'>)', call)
            require(match, ('expected read-only open', path, call))
            opened = tid, match[1]
            total, eof, checked = 0, False, False
            continue
        worker, fd = opened
        require(tid == worker, 'file changed worker')
        # Debug builds can check the descriptor just before dropping the file.
        if call == f'fcntl({fd}, F_GETFD) = 0x1 (flags FD_CLOEXEC)':
            require(eof and not checked, 'unexpected descriptor check')
            checked = True
            continue
        if call == f'close({fd}) = 0':
            require(total == size and eof, 'incomplete read')
            expected.pop(0)
            opened = None
            continue
        if held is not None and total == 0 and path.endswith('/.valid.json'):
            if index == 0:
                limit = min(previous_end, timestamp + 3_000_000_000)
                require(call.endswith(' (DELAYED)') and timestamp + 1000 < held[0] < held[1] < limit,
                        'cancellation outside delayed manifest read')
            call = call.removesuffix(' (DELAYED)')
        read = re.fullmatch(r'read\(' + re.escape(fd) + r', ""(?:\.\.\.)?, (\d+)\) = (\d+)', call)
        require(read and not eof and 0 <= int(read[2]) <= int(read[1]) and int(read[1]) > 0, call)
        total += int(read[2])
        eof = int(read[2]) == 0
    require(not expected and set(sampled) | {inspector} <= exits.keys(), 'missing reads or cleanup')
    require(max(exits.values()) == exits[inspector], 'worker exited after inspector')


def verify_recording_access(calls, root, manifest=None, artifact=None):
    """Check one worker's directory and file descriptors in observed order."""
    calls = iter(calls)
    directory = 'O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_DIRECTORY'
    listing = 'O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_DIRECTORY'
    regular = 'O_RDONLY|O_NOCTTY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC'

    def take(pattern):
        call = next(calls, '')
        match = re.fullmatch(pattern, call)
        require(match, ('unexpected recording access', call, pattern))
        return match

    def opened(source, flags, path):
        prefix = f'openat(AT_FDCWD</lab>, "{source}", {flags}) = '
        return take(re.escape(prefix) + r'(\d+)<' + re.escape(path) + '>')[1]

    def close(number, path):
        take(re.escape(f'close({number}<{path}>) = 0'))

    def file(parent, folder, fixture, checks):
        name, size = fixture
        path = f'{folder}/{name}'
        alias = f'/proc/self/fd/{parent}/{name}'
        for _ in range(checks):
            take(re.escape(f'statx(AT_FDCWD</lab>, "{alias}", AT_STATX_SYNC_AS_STAT|AT_SYMLINK_NOFOLLOW, ')
                 + r'STATX_ALL, \{.*\}\) = 0')
        number = opened(alias, regular, path)
        fd = re.escape(f'{number}<{path}>')
        for _ in range(checks):
            take(rf'statx\({fd}, "", AT_STATX_SYNC_AS_STAT\|AT_EMPTY_PATH, STATX_ALL, \{{.*\}}\) = 0')
        total = 0
        while True:
            call = take(rf'read\({fd}, ""(?:\.\.\.)?, ([1-9]\d*)\) = (\d+)')
            requested, received = map(int, call.groups())
            require(received <= requested, 'read exceeded request')
            if received == 0:
                break
            total += received
        require(total == size, 'incomplete recording file')
        close(number, path)

    source = opened(root, directory, root)
    if manifest is not None:
        events = root + '/events'
        entries = opened(f'/proc/self/fd/{source}/events', directory, events)
        scan = opened(f'/proc/self/fd/{entries}', listing, events)
        enumerate_dir = rf'getdents64\({re.escape(f"{scan}<{events}>")}, 0x[0-9a-f]+ /\* '
        take(enumerate_dir + r'3 entries \*/, \d+\) = [1-9]\d*')
        file(entries, events, manifest, 1)
        take(enumerate_dir + r'0 entries \*/, \d+\) = 0')
        close(scan, events)
        close(entries, events)
        file(source, root, artifact, 2)
    else:
        take(re.escape(f'openat(AT_FDCWD</lab>, "/proc/self/fd/{source}/events", {directory})'
                       ' = -1 ENOENT (No such file or directory)'))
    close(source, root)
    require(next(calls, None) is None, 'extra recording access')


def check_cancel_trace(lines, inspector, sizes):
    order = []
    for line in lines:
        if line.startswith(('ACTION ', 'DISABLED ')):
            order.append(line)
        elif line.startswith('STATE '):
            order.append(line.partition(' [')[0])
        elif line.startswith(('HELD ', 'INTERVAL ')):
            order.append(line.split()[0])
    require(order == ['STATE idle', 'ACTION open', 'STATE choose manifest', 'STATE pending HTML',
                      'STATE reading', 'ACTION cancel', 'STATE cancelling', 'DISABLED open',
                      'DISABLED reload', 'HELD', 'STATE discarded', 'INTERVAL', 'ACTION reload',
                      'STATE reloaded optional', 'INTERVAL', 'ACTION quit'], 'wrong cancellation actions')
    hold, = [line for line in lines if line.startswith('HELD ')]
    before, after = map(int, hold.split()[1:])
    trace_rows = [line[6:] for line in lines if line.startswith('TRACE ')]
    intervals = [json.loads(line[9:]) for line in lines if line.startswith('INTERVAL ')]
    verify(trace_rows, inspector, intervals, sizes, (before, after))


def finish(servers, inspector, intervals, held=None):
    for child in reversed(servers):
        require(child.poll() is None, 'lost portal')
        child.terminate()
        print('REAPED', child.pid, child.wait(timeout=3), flush=True)
    until = time.monotonic() + 3
    while True:
        try:
            pid, status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            break
        if pid:
            require(status == 0, ('helper failed', pid, status))
            print('ADOPTED', pid, status, flush=True)
        elif time.monotonic() >= until:
            raise TimeoutError('live chooser helper')
        else:
            time.sleep(.05)
    lines = TRACE.read_text().splitlines()
    for line in lines:
        print('TRACE', line, flush=True)
    sizes = {name: Path(name).stat().st_size for name in ('valid.json', 'optional.json', 'index.html')}
    verify(lines, inspector, intervals, sizes, held)
