"""Challenge picker observations without a display or tracer."""
import hashlib
import json
import unittest
from chooser import check_cancel_trace, verify, verify_recording_access
from picker import check_bounds, check_prompt, check_reports, check_shutdown, current_labels, sample_offsets
from picker import check_folder_order, check_held_folder_trace, check_recording_hold, check_recording_timeout
from picker import POLICY, check_address_sockets, check_read_sample, check_read_states, check_restart

SIZES = {'valid.json': 3, 'index.html': 4, 'optional.json': 5}
INTERVALS = [(10**9, 2 * 10**9, [7, 8]), (3 * 10**9, 4 * 10**9, [7, 9])]


def access(tid, stamp, file, size):
    path = '/tmp/.' + file
    fd = f'12<{path}>'
    return [f'{tid} {stamp}.100000 {call}' for call in [
        f'openat(AT_FDCWD</lab>, "{path}", O_RDONLY|O_NOCTTY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC) = {fd}',
        f'read({fd}, ""..., 16) = {size}',
        f'read({fd}, "", 16) = 0',
        f'close({fd}) = 0',
    ]]


FIRST = access(8, 1, 'valid.json', 3) + access(8, 1, 'index.html', 4)
RELOAD = access(9, 3, 'valid.json', 5) + access(9, 3, 'index.html', 4)
EXITS = [f'{tid} 5.000000 +++ exited with 0 +++' for tid in (8, 9, 7)]
GOOD = FIRST + RELOAD + EXITS


class ChooserTest(unittest.TestCase):
    def test_timeout_and_retry_require_both_inspector_workers(self):
        artifact = b'local'
        path = '/tmp/recording/' + hashlib.sha256(artifact).hexdigest()
        fd = f'12<{path}>'
        trace = '\n'.join([
            f'8 1.100000 read({fd}, ""..., 32) = 5 (DELAYED) <7.000000>',
            f'8 8.100001 close({fd}) = 0 <0.000001>',
            f'9 8.400000 read({fd}, ""..., 32) = 5 <0.000001>',
            f'9 8.400010 read({fd}, "", 32) = 0 <0.000001>',
            f'9 8.400020 close({fd}) = 0 <0.000001>',
            *[f'{tid} 9.000000 +++ exited with 0 +++' for tid in (8, 9, 7)],
        ])
        samples = [ms * 1_000_000 for ms in (1000, 1200, 6500, 8200, 8300, 8500)]
        samples.extend([[7, 8], [7, 9]])
        check_recording_timeout(7, samples, trace, artifact)
        # A separate worker may exit while strace is delaying this read.
        split = trace.replace('""..., 32) = 5 (DELAYED)',
                              ' <unfinished ...>\n10 7.000000 +++ exited with 0 +++\n'
                              '8 8.100000 <... read resumed>""..., 32) = 5 (DELAYED)')
        check_recording_timeout(7, samples, split, artifact)
        for bad in [split.replace('8 8.100000', '9 8.100000'),
                    split.replace('8 8.100000', '8 5.100000'),
                    split.replace('8 8.100000', '8 8.200000'),
                    split.replace('read resumed', 'close resumed'),
                    split.replace(' <unfinished ...>', ''),
                    split.replace('<... read resumed>', ''),
                    split + '\n8 8.100000 <... read resumed>""..., 32) = 5 (DELAYED) <7.000000>',
                    trace + '\n7 10.000000 +++ exited with 1 +++',
                    trace + '\n8 9.000000 +++ exited with 0 +++',
                    '9 1.000000 +++ exited with 1 +++\n' + trace,
                    trace.replace('9 8.', '77 8.').replace('9 9.', '77 9.'),
                    trace.replace('7.000000', '1.000000'), trace.replace('8.400000', '8.200000'),
                    trace.replace('9 9.000000 +++ exited with 0', '9 9.000000 +++ exited with 1'),
                    trace.replace('= 5 <', '= 4 <'), trace.replace('= 0 <', '= 1 <'),
                    trace.replace('9 9.000000', '9 8.450000'),
                    trace.replace('"", 32) = 0', '"", 0) = 0'),
                    trace.replace('32) = 5 <', '1) = 5 <'),
                    trace.replace('32) = 5 (DELAYED)', '1) = 5 (DELAYED)'),
                    trace.replace(path, '/tmp/other')]:
            with self.subTest(trace=bad), self.assertRaises(RuntimeError):
                check_recording_timeout(7, samples, bad, artifact)

    def test_recording_action_during_read(self):
        path = '/tmp/recording/events/valid.json'
        held = (1_200_000_000, 1_300_000_000, 7, 8)
        start = f'8 1.100000 read(12<{path}>, '
        stopped = start + ' <unfinished ...>\n8 1.400000 <... read resumed> <unfinished ...>) = ?'
        read = start + '""..., 32) = 32 (DELAYED) <4.000010>\n' + f'8 5.110000 close(12<{path}>) = 0 <0.000010>'
        read += f'\n8 5.120000 read(12<{path}>, ""..., 32) = 32 <0.000010>\n8 5.130000 close(12<{path}>) = 0 <0.000010>'
        for mode, observed in [('recording-close-event', stopped), ('recording-cancel', read)]:
            trace = '\n'.join([observed, '8 5.200000 +++ exited with 0 +++', '7 5.300000 +++ exited with 0 +++'])
            check_recording_hold(mode, 7, held, trace)
            for bad in [(900_000_000, *held[1:]), (held[0], 5_150_000_000, 7, 8), (*held[:2], 7, 9)]:
                with self.assertRaises(RuntimeError):
                    check_recording_hold(mode, 7, bad, trace)
            for bad in [trace.replace(path, '/tmp/other'), trace.replace('with 0', 'with 1', 1),
                        trace.replace(observed, read if observed == stopped else stopped),
                        trace.replace('8 5.200000', '8 6.200000'),
                        trace.replace(observed, observed.replace('8 1.400000', '8 1.100100')
                                      .replace('4.000010', '0.010000'))]:
                with self.assertRaises(RuntimeError):
                    check_recording_hold(mode, 7, held, bad)

    def test_address_sockets(self):
        local = '7 connect(3, {sa_family=AF_UNIX}, 20) = 0\n'
        exit_row = '7 +++ exited with 0 +++\n'
        check_address_sockets(local + exit_row, 7)
        for trace in [local, exit_row, local.replace('7 ', '8 ') + exit_row,
                      local + '7 socket(AF_INET, SOCK_STREAM, 0) = -1\n' + exit_row,
                      local + '8 connect(3, {sa_family=AF_INET6}, 28) = -1\n' + exit_row]:
            with self.subTest(trace=trace), self.assertRaises(RuntimeError):
                check_address_sockets(trace, 7)

    def test_restart(self):
        out = dict(pid=20, kwin=5, case='restart-close')
        first = dict(pid=10, status=0, focus=[[[10, True]]], exit_seconds=0.1)
        lines = [
            b'STATE idle [[], []]', b'ACTION open', b'REQUEST manifest /1_5/a',
            b'STATE A manifest [[], []]', b'RESPONSE /1_5/a', b'REQUEST HTML /1_5/b',
            b'STATE A HTML [[], []]', b'RESPONSE /1_5/b', b'STATE verified A [[1, 2], []]',
            b'ACTION open', b'REQUEST manifest /1_5/c', b'STATE choose manifest [[], []]',
            b'RESPONSE /1_5/c', b'REQUEST HTML /1_5/old', b'STATE pending HTML [[], []]',
            b'STOP close :1.5 /1_5/old', b'CLOSE :1.5 /1_5/old', b'DISCONNECTED :1.5 1 2 3',
            b'REAPED ' + json.dumps(first).encode(), b'STATE fresh [[], []]', b'DISABLED reload',
            b'ACTION open', b'REQUEST manifest /1_8/d', b'STATE new B manifest [[], []]',
            b'RESPONSE /1_8/d', b'REQUEST HTML /1_8/new', b'STATE new B HTML [[], []]',
            b'RESPONSE /1_5/old', b'LATE :1.8 /1_5/old /1_8/new', b'STATE late A reply [[], []]',
            b'RESPONSE /1_8/new', b'STATE verified B [[3, 4], []]', b'ACTION quit',
        ]
        check_restart(lines, out)
        for i in range(len(lines)):
            with self.subTest(missing=i), self.assertRaises(RuntimeError):
                check_restart(lines[:i] + lines[i + 1:], out)
        for prefix, before, after in [
            (b'STOP', b'close', b'quit'), (b'CLOSE', b':1.5', b':1.8'),
            (b'DISCONNECTED', b'1 2 3', b'2 1 3'), (b'DISCONNECTED', b'1 2 3', b'1 2 100000002'),
            (b'REAPED', b'10', b'20'), (b'REAPED', b'0.1', b'5.1'),
            (b'DISABLED', b'reload', b'open'), (b'LATE', b':1.8', b':1.9'), (b'LATE', b':1.8', b':1.5'),
            (b'LATE', b'/1_8/new', b'/1_5/old'), (b'REQUEST HTML /1_5/old', b'/1_5/old', b'/1_5/b'),
            (b'RESPONSE /1_5/old', b'/1_5/old', b'/1_8/new'), (b'STATE fresh', b'[], []', b'[], ["old"]'),
            (b'STATE late A', b'[], []', b'[3, 2], []'), (b'STATE verified B', b'3, 4', b'1, 2'),
        ]:
            with self.subTest(prefix=prefix, after=after), self.assertRaises(RuntimeError):
                check_restart([l.replace(before, after) if l.startswith(prefix) else l for l in lines], out)

    def test_cancel_samples(self):
        waiting = ['Quit', 'Cancelling inspection…', POLICY, '']
        check_read_sample('discarded', waiting)
        with self.assertRaises(RuntimeError):
            check_read_sample('discarded', waiting, settled=True)
        with self.assertRaises(RuntimeError):
            check_read_sample('discarded', ['Quit', 'Verified build', POLICY, 'old ID'])
        with self.assertRaises(RuntimeError):
            check_read_sample('cancelling', [*waiting, 'old ID'])
        replacement = {'pubkey': 'author', 'id': 'new', 'tags': [['d', 'name'], ['x', 'hash']]}
        identity = 'Identifier    name\nPublisher     author\nManifest ID   new\nSHA-256       hash'
        text = ['Quit', 'Verified build', POLICY, identity, 'Required    None\nOptional    shell',
                'Recent decisions · newest first']
        row = b'STATE reloaded optional ' + json.dumps([[1, 2], [('label', t) for t in text]]).encode()
        check_read_states([row], replacement)
        with self.assertRaisesRegex(RuntimeError, 'wrong replacement report'):
            check_read_states([row.replace(b'   new', b'   old')], replacement)

    def test_delayed_read(self):
        held = (1200000000, 1400000000)
        lines = [line + ' <0.000000>' for line in FIRST + RELOAD]
        lines[1] = FIRST[1] + ' (DELAYED) <0.400000>'
        for i in range(2, len(FIRST)):
            lines[i] = lines[i].replace(' 1.100000 ', ' 1.600000 ')
        verify(lines + EXITS, 7, INTERVALS, SIZES, held)
        with self.assertRaisesRegex(ValueError, 'worker exited after inspector'):
            verify(lines + ['8 15.000000 +++ exited with 0 +++', *EXITS[1:]], 7, INTERVALS, SIZES, held)
        record = ['STATE idle []', 'ACTION open', 'STATE choose manifest []', 'STATE pending HTML []',
                  'STATE reading []', 'ACTION cancel', 'STATE cancelling []', 'DISABLED open', 'DISABLED reload',
                  'HELD 1200000000 1400000000', 'STATE discarded []', 'INTERVAL ' + json.dumps(INTERVALS[0]),
                  'ACTION reload', 'STATE reloaded optional []', 'INTERVAL ' + json.dumps(INTERVALS[1]), 'ACTION quit',
                  *['TRACE ' + row for row in lines + EXITS]]
        check_cancel_trace(record, 7, SIZES)
        with self.assertRaisesRegex(ValueError, 'wrong cancellation actions'):
            check_cancel_trace([*record[:5], record[6], record[5], *record[7:]], 7, SIZES)
        with self.assertRaisesRegex(ValueError, 'wrong cancellation actions'):
            check_cancel_trace([record[9], *record[:9], *record[10:]], 7, SIZES)
        with self.assertRaisesRegex(ValueError, 'worker exited'):
            verify(lines + ['8 1.300000 +++ exited with 0 +++', *EXITS[1:]], 7, INTERVALS, SIZES, held)
        late_sample = [INTERVALS[0], (3 * 10**9, 4 * 10**9, [7, 8, 9])]
        with self.assertRaisesRegex(ValueError, 'worker exited'):
            verify(lines + ['8 2.900000 +++ exited with 0 +++', *EXITS[1:]], 7, late_sample, SIZES, held)
        with self.assertRaisesRegex(ValueError, 'missing reads or cleanup'):
            verify(lines + EXITS, 7, [INTERVALS[0], (3 * 10**9, 4 * 10**9, [7, 9, 10])], SIZES, held)
        long = [row.replace('3.100000', '7.100000').replace('1.600000', '4.700000')
                .replace('<0.400000>', '<3.500000>') for row in lines]
        windows = [(10**9, 5 * 10**9, [7, 8]), (7 * 10**9, 8 * 10**9, [7, 9])]
        exits = [row.replace('5.000000', '9.000000') for row in EXITS]
        verify(long + exits, 7, windows, SIZES, held)
        with self.assertRaisesRegex(ValueError, 'outside delayed manifest read'):
            verify(long + exits, 7, windows, SIZES, (4200000000, 4300000000))
        for i in range(16):
            with self.subTest(missing=i), self.assertRaises(ValueError):
                check_cancel_trace(record[:i] + record[i+1:], 7, SIZES)
        for invalid in [(held[1], held[0]), (1100000000, held[1]), (held[0], 1500000000)]:
            with self.assertRaisesRegex(ValueError, 'outside delayed manifest read'):
                verify(lines + EXITS, 7, INTERVALS, SIZES, invalid)
        for index, bad in [
            (1, lines[1].replace(' (DELAYED)', '')), (1, FIRST[1]),
            (1, lines[1].replace('0.400000', '0.600000')),
            (2, lines[2].replace('1.600000', '1.100000')),
            (5, lines[5].replace('0.000000', '1.000000')),
        ]:
            with self.subTest(index=index, bad=bad), self.assertRaises(ValueError):
                verify([*lines[:index], bad, *lines[index + 1:], *EXITS], 7, INTERVALS, SIZES, held)

    def test_report_observer(self):
        text = 'Verified build'
        labels = [('label', text), ('label', 'Recent decisions · newest first'), ('label', text)]
        state = b'STATE pair ' + json.dumps([[], labels]).encode()
        row = [text, [0, 0, 100, 20], [[0, [0, 0, 8, 16]], [13, [90, 0, 8, 16]]]]
        bounds = b'BOUNDS ' + json.dumps(['pair', [0, 0, 760, 640], [row]]).encode()
        check_reports([state, bounds], ['pair'])
        for lines in ([state], [bounds, state], [state, bounds, bounds],
                      [state, bounds.replace(b'pair', b'bad B')],
                      [state, bounds.replace(b'Verified build', b'Build refused')]):
            with self.assertRaises(RuntimeError):
                check_reports(lines, ['pair'])

    def test_report_bounds(self):
        window = [0, 0, 760, 640]
        expected = ['OK', 'ID  abc']
        title = ('OK', [1, 2, 100, 20], [(0, [1, 2, 8, 16]), (1, [9, 2, 8, 16])])
        box = [1, 22, 100, 18]
        ends = [(0, [1, 22, 8, 16]), (4, [33, 22, 8, 16]), (6, [49, 22, 8, 16])]
        self.assertEqual(sample_offsets('ID  abc\nHash  123'), [0, 4, 6, 8, 14, 16])
        policy = 'No grant · No domains\nBlocked'
        self.assertEqual(sample_offsets(policy), [])
        check_bounds(window, [(policy, box, [])], [policy])
        lines = 'A\nB'
        separate = [(0, [1, 22, 8, 8]), (2, [1, 31, 8, 8])]
        check_bounds(window, [(lines, box, separate)], [lines])
        with self.assertRaisesRegex(RuntimeError, 'lines out of order'):
            check_bounds(window, [(lines, box, [separate[0], (2, [1, 22, 8, 8])])], [lines])
        with self.assertRaisesRegex(RuntimeError, 'lines out of order'):
            check_bounds(window, [(lines, box, [separate[0], (2, [1, 23, 8, 8])])], [lines])
        with self.assertRaisesRegex(RuntimeError, 'lines out of order'):
            backwards = [*separate, (3, [9, 22, 8, 8])]
            check_bounds(window, [('A\nBC', box, backwards)], ['A\nBC'])
        with self.assertRaisesRegex(RuntimeError, 'lines out of order'):
            tall = [(0, [1, 22, 8, 10]), (1, [9, 22, 8, 8]), (3, [1, 31, 8, 8])]
            check_bounds(window, [('AB\nC', box, tall)], ['AB\nC'])
        check_bounds(window, [title, ('ID  abc', box, ends)], expected)
        with self.assertRaisesRegex(RuntimeError, 'outside viewport'):
            check_bounds(window, [title, ('ID  abc', box, ends)], expected, [0, 0, 760, 39])
        for label, samples in [
            ([1, 22, 760, 18], ends), ([1, 22, 100, 619], ends),
            ([1, 21, 100, 19], ends), ([1, 22, 0, 18], ends),
            (box, ends[:1] + ends[2:]), (box, ends[:2] + [(6, [94, 22, 8, 16])]),
            (box, ends[:2] + [(6, [49, 22, 8, 0])]),
            (box, [(False, ends[0][1]), *ends[1:]]),
            (box, ends[:2] + [(6, [33, 22, 8, 16])]),
        ]:
            with self.subTest(box=label, samples=samples), self.assertRaises(RuntimeError):
                check_bounds(window, [title, ('ID  abc', label, samples)], expected)
        with self.assertRaises(RuntimeError):
            check_bounds(window, [title], expected)

    def test_prompt_order(self):
        manifest = 'Choose the signed manifest (1 of 2) · Komori #1'
        html = 'Choose the napplet HTML (2 of 2) · Komori #1'
        check_prompt('choose manifest', manifest)
        check_prompt('pending HTML', html)
        with self.assertRaises(RuntimeError):
            check_prompt('pending HTML', html.replace('#1', '#2'))
        with self.assertRaises(RuntimeError):
            check_prompt('pending HTML', manifest)
        with self.assertRaises(RuntimeError):
            check_prompt('choose manifest', html)

    def test_shutdown(self):
        final = ('client', 'html')
        gone = [('client', '', 30)]
        check_shutdown(final, [final], [], gone, 10, [20])
        for closed, pending, changes, times in [
            ([], [], gone, []), ([final, final], [], gone, [20, 21]),
            ([('client', 'manifest')], [], gone, [20]), ([('other', 'html')], [], gone, [20]),
            ([final], [final], gone, [20]), ([final], [], [], [20]),
            ([final], [], [('other', '', 30)], [20]), ([final], [], gone, [9]),
            ([final], [], gone, [31]),
        ]:
            with self.subTest(closed=closed, changes=changes, times=times), self.assertRaises(RuntimeError):
                check_shutdown(final, closed, pending, changes, 10, times)

    def test_decision_history(self):
        def state(stage, *entries, extra=()):
            labels = [('label', 'Recent decisions · newest first'), ('label', '   ·   '.join(entries)), *extra]
            return b'STATE ' + stage.encode() + b' ' + json.dumps([[], labels]).encode()

        cancel = 'Open cancelled'
        refused = 'Choose one local file'
        stages = ['cancelled'] * 6 + ['invalid selection', 'late A reply', 'fresh']
        prefix = [state('cancelled', *([cancel] * n)) for n in range(1, 7)]
        expected = [refused] + [cancel] * 5
        lines = prefix + [state('invalid selection', *expected), state('late A reply', *expected), state('fresh')]
        check_reports(lines, stages)
        for index, bad in [
            (8, state('fresh', extra=[('text', '/private/file')])),
            (6, state('invalid selection', *expected, cancel)),
            (6, state('invalid selection', *reversed(expected))),
            (7, state('late A reply', *expected[1:])),
            (7, state('late A reply', '/private/file', *expected[1:])),
            (8, state('fresh', cancel)),
        ]:
            with self.assertRaisesRegex(RuntimeError, 'wrong decision history'):
                check_reports(lines[:index] + [bad] + lines[index + 1:], stages)

    def test_cancellation_in_history(self):
        history = [('label', 'Recent decisions · newest first'), ('label', 'Open cancelled')]
        self.assertNotIn('Open cancelled', current_labels([('label', 'Choosing files…'), *history]))
        self.assertEqual(current_labels([('label', 'Open cancelled'), *history]), ['Open cancelled'])

    def test_recording_access_requires_only_complete_read_only_operations(self):
        root = '/tmp/recording-a'
        events = root + '/events'
        directory = 'O_RDONLY|O_NOFOLLOW|O_CLOEXEC|O_DIRECTORY'
        listing = 'O_RDONLY|O_NONBLOCK|O_CLOEXEC|O_DIRECTORY'
        regular = 'O_RDONLY|O_NOCTTY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC'

        def opened(path, flags, fd):
            return f'openat(AT_FDCWD</lab>, "{path}", {flags}) = {fd}'

        def file(parent, path, name):
            fd = f'9<{path}/{name}>'
            alias = f'/proc/self/fd/{parent}/{name}'
            checks = 1 if name == 'a.json' else 2
            before = f'statx(AT_FDCWD</lab>, "{alias}", AT_STATX_SYNC_AS_STAT|AT_SYMLINK_NOFOLLOW, STATX_ALL, {{}}) = 0'
            after = f'statx({fd}, "", AT_STATX_SYNC_AS_STAT|AT_EMPTY_PATH, STATX_ALL, {{}}) = 0'
            return [*([before] * checks), opened(alias, regular, fd), *([after] * checks),
                    f'read({fd}, ""..., 32) = 5', f'read({fd}, "", 27) = 0', f'close({fd}) = 0']

        calls = [opened(root, directory, f'5<{root}>'),
                 opened('/proc/self/fd/5/events', directory, f'6<{events}>'),
                 opened('/proc/self/fd/6', listing, f'7<{events}>'),
                 f'getdents64(7<{events}>, 0xf0 /* 3 entries */, 32768) = 80',
                 *file(6, events, 'a.json'),
                 f'getdents64(7<{events}>, 0xf0 /* 0 entries */, 32768) = 0',
                 f'close(7<{events}>) = 0', f'close(6<{events}>) = 0',
                 *file(5, root, 'hash'), f'close(5<{root}>) = 0']

        def check(rows):
            verify_recording_access(rows, root, ('a.json', 5), ('hash', 5))

        check(calls)
        missing = f'openat(AT_FDCWD</lab>, "/proc/self/fd/5/events", {directory}) = -1 ENOENT (No such file or directory)'
        verify_recording_access([calls[0], missing, calls[-1]], root)
        with self.assertRaises(ValueError):
            verify_recording_access([calls[0], calls[-1]], root)
        for index in range(len(calls)):
            with self.subTest(omitted=index), self.assertRaises(ValueError):
                check(calls[:index] + calls[index + 1:])
        extra = opened(root + '/unrelated', 'O_WRONLY|O_CREAT', f'8<{root}/unrelated>')
        for bad in [calls[:4] + ['unlink("/proc/self/fd/6/a.json") = 0'] + calls[4:],
                    calls + [f'unlink("{events}/a.json") = 0'], calls[:1] + [extra] + calls[1:],
                    [v.replace('27) = 0', '0) = 0') for v in calls],
                    [v.replace('O_RDONLY', 'O_RDWR') for v in calls],
                    [v.replace('close(6<', 'close(7<') for v in calls]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(bad)

    def test_cancelled_folder_read_requires_the_same_live_reader(self):
        fd = '12</tmp/recording-a/events/valid.json>'
        trace = '\n'.join([
            f'8 1.100000 statx({fd}, "", AT_STATX_SYNC_AS_STAT|AT_EMPTY_PATH, STATX_ALL, {{}}) = 0 <0.000001>',
            f'8 1.200000 read({fd}, ""..., 32) = 3 (DELAYED) <4.000000>',
            f'8 5.200010 read({fd}, "", 29) = 0 <0.000002>',
            f'8 5.200015 fcntl({fd}, F_GETFD) = 0x1 (flags FD_CLOEXEC) <0.000001>',
            f'8 5.200020 close({fd}) = 0 <0.000001>',
            '8 6.000000 +++ exited with 0 +++',
            '7 6.000001 +++ exited with 0 +++',
        ])
        samples = [10**9, 2*10**9, 3*10**9, 5500000000, [7, 8]]
        check_held_folder_trace(trace, 7, samples, 3)
        with self.assertRaisesRegex(RuntimeError, 'overlapping recording operations'):
            check_folder_order([(5000, 6000), (2000, 3000)])
        for bad in [trace.replace('29) = 0', '0) = 0'),
                    trace.replace('0.000002>', '9.000002>'),
                    trace.replace(f'close({fd}) = 0 <0.000001>', f'close({fd}) = 0 <9.000001>'),
                    trace.replace(f'fcntl({fd}, F_GETFD) = 0x1 (flags FD_CLOEXEC)', f'write({fd}, ""..., 1) = 1'),
                    trace.replace('4.000000', '1.000000'), trace.replace('8 5.200020', '9 5.200020'),
                    trace.replace(' = 3 ', ' = 2 '), trace.replace('(DELAYED) ', ''),
                    trace.replace('8 6.000000', '8 6.000002'), trace.replace(' = 0 <0.000002>', ' = 1 <0.000002>')]:
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                check_held_folder_trace(bad, 7, samples, 3)

    def test_descriptor_check_only_after_eof_on_the_open_file(self):
        query = '8 1.100000 fcntl(12</tmp/.valid.json>, F_GETFD) = 0x1 (flags FD_CLOEXEC)'
        verify(GOOD[:3] + [query] + GOOD[3:], 7, INTERVALS, SIZES)
        for bad in [GOOD[:2] + [query] + GOOD[2:], GOOD[:3] + [query, query] + GOOD[3:],
                    GOOD[:3] + [query.replace('12<', '13<')] + GOOD[3:],
                    GOOD[:3] + [query.replace('F_GETFD', 'F_SETFD')] + GOOD[3:]]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify(bad, 7, INTERVALS, SIZES)

    def test_attribution(self):
        verify(GOOD, 7, INTERVALS, SIZES)
        for bad in [
            access(8, 0, 'valid.json', 3) + GOOD,
            access(8, 2, 'valid.json', 3) + GOOD[4:],
            access(6, 1, 'valid.json', 3) + GOOD[4:],
            access(7, 1, 'valid.json', 3) + GOOD[4:],
            access(8, 1, 'index.html', 3) + GOOD[4:],
            FIRST + access(9, 3, 'valid.json', 3) + GOOD[12:],
            FIRST + RELOAD + FIRST + EXITS,
            GOOD[:1] + ['8 1.100000 mmap(12</tmp/.valid.json>) = 0'] + GOOD[1:],
            [GOOD[0].replace('O_RDONLY', 'O_RDWR')] + GOOD[1:],
            [GOOD[0], GOOD[1].replace('12<', '13<')] + GOOD[2:],
            GOOD[:2] + GOOD[3:], GOOD[:3] + GOOD[4:], GOOD[:-1], GOOD[:-3] + GOOD[-2:], [],
            EXITS[-1:] + GOOD[:-1], GOOD[:-1] + ['7 2.000000 +++ exited with 0 +++'],
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify(bad, 7, INTERVALS, SIZES)


if __name__ == '__main__':
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 16 or result.skipped or result.expectedFailures:
        raise SystemExit('incomplete chooser controls')
    print('Chooser controls passed')
