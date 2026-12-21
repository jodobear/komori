"""Installed KDE FileChooser control. Only the disposable picker session calls exercise."""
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
    # -D preserves the inspector as the direct child. Follow GTK workers.
    args = ['./strace', '-D', '-f', '-q', '-ttt', '-yy', '-s', '0', '-o', str(TRACE)]
    for path in paths:
        args.extend(['-P', str(path)])
    return servers, args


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

    check('idle', verdict='Inspect a local napplet')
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
            active(inspector, 'Koodu')
            check('cancelled HTML' if step else 'cancelled', verdict='Open cancelled')
            send('reload', expect_disabled=True)

    def interval(begin):
        tasks = sorted(int(p.name) for p in Path(f'/proc/{inspector}/task').iterdir())
        result = (begin, time.time_ns(), tasks)
        print('INTERVAL', result, flush=True)
        return result

    begin = press(str(paths[1]))
    active(inspector, 'Koodu')
    check('verified A', 'valid.json', [1, 2])
    first = interval(begin)
    paths[0].write_bytes(Path('optional.json').read_bytes())
    require(events() == [1], 'manifest replacement')
    begin = send('reload')
    check('reloaded optional', 'optional.json', [1, 2])
    second = interval(begin)
    send('quit')
    return first, second


def verify(lines, inspector, intervals, sizes):
    """Validate path-filtered Debian strace 6.13 output, including EOF and exit."""
    require(len(intervals) == 2 and 0 < intervals[0][0] < intervals[0][1] < intervals[1][0] < intervals[1][1],
            'ambiguous selection or reload')
    expected = [(i, '/tmp/.' + name, sizes[source])
                for i, manifest in enumerate(('valid.json', 'optional.json'))
                for name, source in [('valid.json', manifest), ('index.html', 'index.html')]]
    exits, workers = set(), set()
    opened = None
    for line in lines:
        tid, stamp, call = line.split(maxsplit=2)
        tid = int(tid)
        require(tid not in exits, 'event after thread exit')
        require(re.fullmatch(r'\d+\.\d{6}', stamp), 'invalid timestamp')
        timestamp = int(stamp.replace('.', '')) * 1000
        if call == '+++ exited with 0 +++':
            if tid == inspector:
                require(not expected and timestamp > intervals[1][1], 'premature inspector exit')
            exits.add(tid)
            continue
        require(expected, 'extra fixture access')
        index, path, size = expected[0]
        start, end, tasks = intervals[index]
        require(start < timestamp < end, 'fixture access outside selection or reload')
        require(tid in tasks and inspector in tasks, 'unattributed file access')
        workers.add(tid)
        if call.startswith('statx(') and call.endswith(' = 0'):
            continue
        if opened is None:
            match = re.fullmatch(r'openat\(AT_FDCWD</lab>, "' + re.escape(path) +
                                 r'", O_RDONLY\|O_NOCTTY\|O_NONBLOCK\|O_NOFOLLOW\|O_CLOEXEC\) = (\d+<'
                                 + re.escape(path) + r'>)', call)
            require(match, ('expected read-only open', path, call))
            opened = tid, match[1]
            total, eof = 0, False
            continue
        worker, fd = opened
        require(tid == worker, 'file changed worker')
        if call == f'close({fd}) = 0':
            require(total == size and eof, 'incomplete read')
            expected.pop(0)
            opened = None
            continue
        read = re.fullmatch(r'read\(' + re.escape(fd) + r', ""(?:\.\.\.)?, (\d+)\) = (\d+)', call)
        require(read and not eof and 0 <= int(read[2]) <= int(read[1]) and int(read[1]) > 0, call)
        total += int(read[2])
        eof = int(read[2]) == 0
    require(not expected and workers | {inspector} <= exits, 'missing reads or cleanup')


def finish(servers, inspector, intervals):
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
    verify(lines, inspector, intervals, sizes)
