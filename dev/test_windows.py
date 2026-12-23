"""Challenge window and keyboard evidence without KWin."""
import unittest

from picker import WINDOW_ACTIONS
from windows import STEPS, TITLES, check_actions, check_final, check_keys, check_state, parse_trace


def trace(lines):
    return '\n'.join(f'[ {index}.000] {line}' for index, line in enumerate(lines))


def root(index, surface):
    return [
        f'-> wl_compositor#4.create_surface(new id wl_surface#{surface})',
        f'-> xdg_wm_base#8.get_xdg_surface(new id xdg_surface#18, wl_surface#{surface})',
        '-> xdg_surface#18.get_toplevel(new id xdg_toplevel#19)',
        f'-> xdg_toplevel#19.set_title("{TITLES[index]}")',
        f'-> wl_surface#{surface}.attach(wl_buffer#23, 0, 0)',
        f'-> wl_surface#{surface}.commit()',
        f'wl_keyboard#25.enter(1, wl_surface#{surface}, array[0])',
    ]


def destroy(surface, top=19, shell=18):
    return [f'-> xdg_toplevel#{top}.destroy()', f'-> xdg_surface#{shell}.destroy()',
            f'-> wl_surface#{surface}.destroy()']


def chord(code, released=True):
    keys = [(29, 1), (code, 1)]
    if released:
        keys += [(code, 0), (29, 0)]
    return [f'wl_keyboard#25.key(1, 1, {key}, {state})' for key, state in keys]


def sample(rows, active):
    return [[9, title == active, title, f'kwin-{index}'] for index, title in enumerate(rows)]


def route():
    lines = root(0, 17)
    chords, bindings = [], {}
    for index, step in enumerate(STEPS):
        _, live, _, code = step
        protocol = parse_trace(trace(lines))
        rows = sample(live, live[-1])
        target = check_state(rows, 9, protocol, step, bindings)
        if not target or not check_keys(protocol, chords):
            raise AssertionError('incomplete three-window fixture')
        bindings[target.title] = (rows[-1][3], target.surface, target.generation)
        chords.append((code, len(lines), target.generation))
        lines.extend(chord(code, released=index != 4))
        if index < 2:
            new = root(index + 1, 27 + index)
            # The three live roots have independent role IDs.
            new = [line.replace('xdg_surface#18', f'xdg_surface#{28 + index}')
                   .replace('xdg_toplevel#19', f'xdg_toplevel#{31 + index}') for line in new]
            lines += [f'wl_keyboard#25.leave(2, wl_surface#{target.surface})', *new]
        else:
            lines += destroy(target.surface, [32, 31, 19][index - 2], [29, 28, 18][index - 2])
            lines.append('wl_keyboard#25.leave(2, nil)')
            if index < 4:
                previous = protocol.roots[len(live) - 2].surface
                lines.append(f'wl_keyboard#25.enter(2, wl_surface#{previous}, array[0])')
    return lines, chords


class WindowsTest(unittest.TestCase):
    def test_only_live_windows_can_keep_commands(self):
        names = sorted(WINDOW_ACTIONS)
        ids = []
        check_actions(ids, {'7': names}, 1, TITLES[:1])
        check_actions(ids, {'7': names, '9': names}, 2, TITLES[:2])
        for closed in ({}, {'9': []}):
            check_actions(ids, {'7': names, **closed}, 2, TITLES[:1])
        for stale in ({'9': names}, {'9': ['open']}, {'8': names}, {'7': []}):
            with self.subTest(stale=stale), self.assertRaises(RuntimeError):
                check_actions(ids, {'7': names, **stale}, 2, TITLES[:1])

    def test_wrong_compositor_focus_or_identity(self):
        step = STEPS[0]
        protocol = parse_trace(trace(root(0, 17)))
        self.assertFalse(check_state(sample(TITLES[:1], None), 9, protocol, step, {}))
        rows = sample(TITLES[:1], TITLES[0])
        for bad_row in ([8, True, TITLES[0], 'kwin-0'], [9, True, TITLES[0], '']):
            with self.subTest(row=bad_row), self.assertRaisesRegex(RuntimeError, 'KWin window'):
                check_state([bad_row], 9, protocol, step, {})
        with self.assertRaisesRegex(RuntimeError, 'changed KWin window'):
            check_state(rows, 9, protocol, step, {TITLES[0]: ('other', 17, 0)})

    def test_key_without_expected_surface_focus(self):
        lines = root(0, 17)
        events = lines + ['wl_keyboard#25.leave(2, wl_surface#17)', *chord(49)]
        protocol = parse_trace(trace(events))
        self.assertFalse(check_state(sample(TITLES[:1], TITLES[0]), 9, protocol, STEPS[0], {}))
        with self.assertRaisesRegex(RuntimeError, 'GTK key reached wrong surface'):
            check_keys(protocol, [(49, len(lines), 0)])

    def test_reused_wayland_id_has_new_generation(self):
        first = root(0, 17)
        protocol = parse_trace(trace(first + destroy(17) + root(1, 17) + chord(49)))
        a, b = protocol.roots
        self.assertEqual(a.surface, b.surface)
        self.assertNotEqual(a.generation, b.generation)
        self.assertTrue(check_keys(protocol, [(49, b.opened, b.generation)]))
        with self.assertRaisesRegex(RuntimeError, 'GTK key reached wrong surface'):
            check_keys(protocol, [(49, b.opened, a.generation)])
        with self.assertRaisesRegex(RuntimeError, 'reused live Wayland surface'):
            parse_trace(trace(first + root(1, 17)))

    def test_clean_teardown_requires_each_root_close(self):
        lines, chords = route()
        check_final(parse_trace(trace(lines)), chords)
        for bad, reason in [
            (lines[:-4], 'wrong root lifetime'),
            (lines[:chords[-1][1] + 1], 'missing GTK key events'),
            (lines + ['wl_keyboard#25.key(1, 1, 49, 1)'], 'wrong GTK key event'),
            (lines + ['xdg_toplevel#19.close()'], 'compositor requested close'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(RuntimeError, reason):
                check_final(parse_trace(trace(bad)), chords)


if __name__ == '__main__':
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 5 or result.skipped or result.expectedFailures:
        raise SystemExit('incomplete window controls')
    print('Window controls passed')
