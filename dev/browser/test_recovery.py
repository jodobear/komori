"""Offline controls for the preview recovery receipt."""
import copy
import unittest

import recovery
import ownership


class PreviewRecoveryControls(unittest.TestCase):
    def setUp(self):
        self.record = {
            "recovery": {
                "renderer": 31, "parent": 30, "pending": 20, "armed": 40,
                "signal": 42, "detached": 43, "disconnect": 44, "exited": 45, "cleared": 46,
            },
            "timeline": {"pending": 50, "disconnect": 55},
            "client": 12, "renderer": 33, "kwin": 5, "owner": {"pid": 11, "exited": 60},
        }

    def test_death_needs_pending_signal_exit_and_peer_clearance(self):
        recovery.check_times("author-recover-death", self.record)
        recovery.check_durations(self.record, 6, None)
        for elapsed in (1, 11):
            with self.assertRaises(ValueError):
                recovery.check_durations(self.record, elapsed, None)
        for key, wrong in (("pending", 47), ("signal", 45), ("exited", 52), ("disconnect", 51),
                           ("cleared", 51)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                altered = copy.deepcopy(self.record)
                altered["recovery"][key] = wrong
                recovery.check_times("author-recover-death", altered)

    def test_only_the_old_renderer_parent_reports_forced_exit(self):
        record = dict(self.record, adopted=[], timeline=dict(pending=50, close=51, stop=52, disconnect=55))
        for case, status, wrong in (("author-recover-death", 143, 137), ("author-recover-delay", 137, 143)):
            owner = dict(record["owner"], parent=32, helper="bwrap", reaped=[[30, status], [32, 0]])
            ownership.check(case, dict(record, owner=owner))
            for rows in ([[30, 0], [32, status]], [[30, 0], [32, 0]], [[32, 0]],
                         [[30, wrong], [32, 0]], [[30, status], [32, 0], [34, status]]):
                with self.subTest(case=case, rows=rows), self.assertRaises(ValueError):
                    ownership.check(case, dict(record, owner=dict(owner, reaped=rows)))

    def test_delay_needs_full_frozen_interval(self):
        t = recovery.DEADLINE
        self.record["recovery"].pop("signal")
        self.record["recovery"].update(
            frozen=39, revoked=40+t, resumed=41+t, detached=42+t,
            disconnect=43+t, exited=44+t, cleared=45+t,
        )
        self.record["timeline"]["pending"] = t + 50
        recovery.check_times("author-recover-delay", self.record)
        recovery.check_durations(self.record, t + 6, t)
        for elapsed, timer in ((1, t), (t + 4, t), (t + 11, t), (t + 6, t - 1), (t + 6, t + 1)):
            with self.assertRaises(ValueError):
                recovery.check_durations(self.record, elapsed, timer)
        for key, wrong in (("frozen", 41), ("revoked", 39+t), ("resumed", 39+t),
                           ("disconnect", 39+t), ("cleared", 40+recovery.BUDGET)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                altered = copy.deepcopy(self.record)
                altered["recovery"][key] = wrong
                recovery.check_times("author-recover-delay", altered)

    def test_restart_needs_distinct_client_after_exit_in_same_compositor(self):
        empty = {"client": 42, "kwin": 5, "owner": {"pid": 41}, "timeline": {"close": 70}}
        recovery.check_restart(self.record, empty, [10, 65])
        for key, wrong in (("client", 12), ("kwin", 6), ("owner", {"pid": 11})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                recovery.check_restart(self.record, dict(empty, **{key: wrong}), [10, 65])
        with self.assertRaises(ValueError):
            recovery.check_restart(self.record, empty, [10, 54])

    def test_same_window_needs_both_wayland_and_compositor_identity(self):
        identity = "{78fcf3cc-f1b1-4b19-aada-cb761b8267af}"
        self.record.update(focus=[[[12, True]]] * 2, window_ids=[identity] * 2)
        wayland = ["[1] -> xdg_surface#39.get_toplevel(new id xdg_toplevel#40)",
                   "[2] wl_surface#36.preferred_buffer_scale(2)"]
        log = wayland + [f"KRECOVER capture {stage} 2 false" for stage in recovery.STAGES[2:]]
        self.assertEqual(recovery.check_window(self.record, log), 2)
        for altered in (log[1:], log + wayland[:1], log[:1] + ["wl_surface#36.preferred_buffer_scale(1)"] + log[2:]):
            with self.assertRaises(ValueError):
                recovery.check_window(self.record, altered)
        for wrong in ("undefined", "{f8fcf3cc-f1b1-4b19-aada-cb761b8267af}"):
            with self.assertRaises(ValueError):
                recovery.check_window(dict(self.record, window_ids=[identity, wrong]), log)

    def test_navigation_precedes_binding_and_retirement_precedes_release(self):
        windows = ["KFRAME window 7 10 1", "KFRAME window 7 11 0"]
        release = "KFRAME release 7 11 0"
        for view, retired in [(1, "KRECOVER revoked 1 deadline"), (2, "KSESSION empty")]:
            rows = [f"KSESSION admitted {view}", "KFRAME init", "KNAV start", windows[0],
                    "KNAV srcdoc", windows[1], "KFRAME gate 11 observed", f"KRECOVER bound view {view} local 1",
                    retired, release, f"KRECOVER wrapper {view} 1"]
            recovery.check_frame_order(rows, view, windows, release)
            for index in (*range(7), 8, 9):
                changed = rows.copy()
                changed.insert(index + 1, changed.pop(index))
                with self.subTest(view=view, index=index), self.assertRaises(ValueError):
                    recovery.check_frame_order(changed, view, windows, release)

    def test_blank_refusal_keeps_native_reason_and_expanded_history(self):
        body = ("Retry refused Open Preview Retry Close Preview deadline expired HTML differs from the signed hash "
                "No bound document No grant Ctrl+R verifies the pinned event and signed HTML again.")
        closed = ("Generation 1 open Test prompt pending Test prompt expired "
                  "Test prompt pending Navigation denied Generation 1 closed")
        before = "Event selected Preview admitted " + closed
        after = closed + " Event selected Reload refused"
        text = body + " Host history " + after
        recovery.labels("author-recover-delay", "recovery-refused", text)
        paused = body.replace("Retry refused", "Preview paused").replace(recovery.BYTES + " ", "")
        paused += " Host history " + before
        recovery.labels("author-recover-delay", "recovery-details", paused)
        fresh = ("napplet-web Open Preview Reload Close Frame 2 bound Host test prompt pending "
                 "Verified fixture Publisher No grant Conformant napplet fixture "
                 "Host navigation blocked. Only the local preview is allowed. "
                 "Host history Event selected Reload refused Event selected Reload admitted "
                 "Generation 2 open Test prompt pending Stale prompt rejected Navigation denied")
        recovery.labels("author-recover-delay", "demo-2", fresh)
        for stage, wrong in (("recovery-details", paused.replace(before, after)),
                             ("recovery-refused", text.replace(after, before)),
                             ("demo-2", fresh.replace("Stale prompt rejected", "Reload refused"))):
            with self.subTest(history=stage), self.assertRaises(ValueError):
                recovery.labels("author-recover-delay", stage, wrong)
        for stage, sample in (("recovery-details", paused), ("demo-2", fresh)):
            for wrong in (sample.replace(sample.split(" Open ")[0], "Retry refused"),
                          sample.replace("No grant", "No grant Reload refused"),
                          sample.replace("No grant", "Frame1bound No grant"),
                          sample.replace("No grant", "No grant " + recovery.BYTES),
                          sample.replace("No grant", "No grant Retry refused")):
                with self.subTest(stage=stage, wrong=wrong), self.assertRaises(ValueError):
                    recovery.labels("author-recover-delay", stage, wrong)
        for altered in ("Preview process exited " + text, "Preview deadline expired " + text,
                        text.replace("Retry Close", "Reload Close"), text + " " + recovery.BYTES,
                        text + " Preview process exited",
                        text.replace("deadline expired", "process exited"),
                        text.replace("No grant", "Grant issued"),
                        text.replace("Generation 1 closed", ""),
                        text.replace("Retry refused", "Conformant napplet fixture"),
                        text.replace(recovery.BYTES, "")):
            with self.assertRaises(ValueError):
                recovery.labels("author-recover-delay", "recovery-refused", altered)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 7 or result.skipped or result.expectedFailures:
        raise SystemExit(1)
    print("Recovery controls passed")
