"""Challenge the file attribution checker without a display or tracer."""
import unittest
from chooser import verify
from picker import current_labels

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
    def test_cancellation_in_history(self):
        history = [('label', 'Recent decisions · newest first'), ('label', 'Open cancelled')]
        self.assertNotIn('Open cancelled', current_labels([('label', 'Choosing files…'), *history]))
        self.assertEqual(current_labels([('label', 'Open cancelled'), *history]), ['Open cancelled'])

    def test_attribution(self):
        verify(GOOD, 7, INTERVALS, SIZES)
        for bad in [
            access(8, 0, 'valid.json', 3) + GOOD,
            access(8, 2, 'valid.json', 3) + GOOD[4:],
            access(6, 1, 'valid.json', 3) + GOOD[4:],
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
    if not result.wasSuccessful() or result.testsRun != 2 or result.skipped or result.expectedFailures:
        raise SystemExit('incomplete chooser controls')
    print('Chooser controls passed')
