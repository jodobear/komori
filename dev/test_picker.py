"""Challenge Sessions accessibility and keyboard observations without KWin."""
import json
import unittest

from picker import check_sessions_tree, verify_sessions


def session_evidence():
    parent = [17, True, 'Komori #1', 'root']
    popup = [17, False, '', 'popup']
    window = [0, 0, 480, 640]
    report = [0, 300, 480, 340]
    addr = [100, 36, 150, 30]
    new = [225, 70, 100, 30]
    show = [225, 110, 50, 30]
    close = [280, 110, 50, 30]
    observations = [
        ('before', [parent], addr, '/addr'),
        ('opened', [parent, popup], new, '/new'),
        ('show', [parent, popup], show, '/show'),
        ('close', [parent, popup], close, '/close'),
        ('settings', [parent, popup], [225, 145, 100, 30], '/settings'),
        ('close-back', [parent, popup], close, '/close'),
        ('show-back', [parent, popup], show, '/show'),
        ('new-back', [parent, popup], new, '/new'),
        ('dismissed', [parent], addr, '/addr'),
    ]
    focus = [
        'Napplet address', 'New window', 'Show Komori #1', 'Close Komori #1',
        'Session bar', 'Close Komori #1', 'Show Komori #1',
        'New window', 'Napplet address', 'Keyboard guide', 'Resolve', 'Pin', 'Refresh',
        'Open', 'Clear address', 'Quit', 'Show recording details', 'Napplet address',
    ]
    keys = [
        'typed fixture', 'preview', 'sessions', 'tab', 'tab', 'tab', 'backtab', 'backtab', 'backtab', 'cancel',
        *(['tab'] * 8), 'focus', 'typed fixture', 'quit',
    ]
    return (
        [f'SESSIONS {json.dumps([*item, window, report])}'.encode() for item in observations]
        + [f'VISIBLE_FOCUS {name}'.encode() for name in focus]
        + [f'KEY {key}'.encode() for key in keys]
    )


def wayland_evidence():
    def keys(*states):
        return [f'wl_keyboard#18.key({serial}, 1234, {code}, {edge})' for serial, code, edge in states]

    return '\n'.join([
        'xdg_wm_base#5.get_xdg_surface(new id xdg_surface#20, wl_surface#19)',
        'xdg_surface#20.get_toplevel(new id xdg_toplevel#21)',
        'wl_keyboard#18.enter(1, wl_surface#19, array[0])',
        *keys((2, 29, 1), (3, 42, 1), (4, 31, 1)),
        'xdg_wm_base#5.get_xdg_surface(new id xdg_surface#24, wl_surface#23)',
        'xdg_surface#24.get_popup(new id xdg_popup#25, xdg_surface#20, xdg_positioner#26)',
        'xdg_popup#25.grab(wl_seat#17, 4)',
        'xdg_popup#25.configure(220, 60, 120, 70)',
        *keys((5, 31, 0), (6, 42, 0), (7, 29, 0)),
        'xdg_popup#25.configure(220, 60, 120, 120)',
        'wl_surface#23.attach(wl_buffer#27, 0, 0)',
        'wl_surface#23.commit()',
        'wl_keyboard#18.leave(8, wl_surface#19)',
        'wl_keyboard#18.enter(8, wl_surface#23, array[0])',
        *keys((9, 15, 1), (10, 15, 0), (11, 15, 1), (12, 15, 0),
              (13, 15, 1), (14, 15, 0), (15, 42, 1), (16, 15, 1), (17, 15, 0), (18, 42, 0),
              (19, 42, 1), (20, 15, 1), (21, 15, 0), (22, 42, 0),
              (23, 42, 1), (24, 15, 1), (25, 15, 0), (26, 42, 0), (27, 1, 1)),
        'xdg_popup#25.destroy()',
        'wl_keyboard#18.leave(28, wl_surface#23)',
        'wl_keyboard#18.enter(28, wl_surface#19, array[0])',
        *keys((29, 1, 0), (30, 15, 1)),
    ])


class SessionsTest(unittest.TestCase):
    def test_drawer_needs_its_own_named_buttons_and_toolbar_button(self):
        toolbar = ('button', 'New window', '/toolbar')
        buttons = [('New window', '/new'), ('Show Komori #1', '/show'), ('Close Komori #1', '/close'),
                   ('Session bar', '/settings')]
        labels = [toolbar, *(('button', name, path) for name, path in buttons)]
        self.assertEqual(check_sessions_tree(labels, [buttons], True), '/toolbar')
        self.assertEqual(check_sessions_tree([toolbar], [], False), '/toolbar')
        with self.assertRaisesRegex(RuntimeError, 'missing or duplicate toolbar'):
            check_sessions_tree(labels[1:], [buttons], True)
        for observed in (buttons[:-1], [buttons[0], ('Show', '/show'), ('Close', '/close'), buttons[-1]]):
            with self.subTest(buttons=observed), self.assertRaisesRegex(RuntimeError, 'wrong Sessions actions'):
                check_sessions_tree(labels, [observed], True)
        with self.assertRaisesRegex(RuntimeError, 'wrong number of accessible Sessions'):
            check_sessions_tree(labels, [buttons], False)

    def test_exact_address_and_stable_viewport(self):
        trace = wayland_evidence()
        lines = session_evidence()
        verify_sessions(lines, trace, 17, 480)
        for row, old, new, error in [
            (8, b'"/addr"', b'"/replacement"', 'restore the same address'),
            (6, b'[0, 300, 480, 340]', b'[0, 301, 480, 339]', 'changed inspector geometry'),
            (7, b'"/new"', b'"/toolbar"', 'focus bounds or control identity'),
        ]:
            stale = lines.copy()
            stale[row] = stale[row].replace(old, new)
            with self.subTest(error=error), self.assertRaisesRegex(RuntimeError, error):
                verify_sessions(stale, trace, 17, 480)

    def test_buffer_must_follow_the_last_popup_configure(self):
        lines = session_evidence()
        trace = wayland_evidence()
        resize = 'xdg_popup#25.configure(220, 60, 120, 120)\n'
        enter = 'wl_keyboard#18.leave(8, wl_surface#19)'
        stale = trace.replace(resize, '').replace(enter, resize + enter)
        with self.assertRaisesRegex(RuntimeError, 'lacked a committed buffer'):
            verify_sessions(lines, stale, 17, 480)

        tab = 'wl_keyboard#18.key(9, 1234, 15, 1)'
        shrink = ('xdg_popup#25.configure(220, 60, 1, 1)\n'
                  'wl_surface#23.attach(wl_buffer#28, 0, 0)\nwl_surface#23.commit()\n')
        with self.assertRaisesRegex(RuntimeError, 'Sessions popup moved'):
            verify_sessions(lines, trace.replace(tab, shrink + tab), 17, 480)

    def test_shortcut_and_escape_reach_the_correct_surfaces(self):
        lines = session_evidence()
        trace = wayland_evidence()
        early_grab = 'xdg_popup#25.grab(wl_seat#17, 4)\n'
        late_grab = 'xdg_popup#25.grab(wl_seat#17, 7)'
        released = '\n'.join(line for line in trace.splitlines() if 'configure' not in line)
        released = released.replace(early_grab, '').replace(
            'wl_keyboard#18.key(7, 1234, 29, 0)',
            f'wl_keyboard#18.key(7, 1234, 29, 0)\n{late_grab}\nxdg_popup#25.configure(220, 60, 120, 120)',
        )
        verify_sessions(lines, released, 17, 480)
        for old, new, error in [
            ('4, 1234, 31, 1', '4, 1234, 32, 1', 'shortcut did not reach'),
            ('wl_seat#17, 4', 'wl_seat#17, 2', 'wrong Sessions popup lifetime'),
            ('8, wl_surface#23, array', '8, wl_surface#19, array', 'wrong Sessions Wayland focus route'),
            ('27, 1234, 1, 1', '27, 1234, 28, 1', 'wrong Sessions popup keyboard delivery'),
        ]:
            with self.subTest(error=error), self.assertRaisesRegex(RuntimeError, error):
                verify_sessions(lines, trace.replace(old, new), 17, 480)


if __name__ == '__main__':
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 4 or result.skipped or result.expectedFailures:
        raise SystemExit('incomplete Sessions controls')
    print('Sessions controls passed')
