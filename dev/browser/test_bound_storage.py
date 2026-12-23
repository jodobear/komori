"""Offline receipt controls. Browser behavior requires the live trial."""

from copy import deepcopy
import json
import unittest

import bound_storage
from test_replacement import recovery_trace

NONCE = "0123456789abcdef" * 2
CASE = "author-replacement"
RECORD = {"storage_pid": 2, "storage_shortcuts": [14_000, 24_000, 34_000, 80_000],
          "timeline": {"close": 41_500, "shortcut": 80_000}}
DENIALS = [
    ["cookie", "denied-sync", "denied-sync", "denied-sync"],
    ["local", "denied-sync", "denied-sync", "denied-sync"],
    ["idb", "denied-async", "denied-async", "denied-async"],
    ["cache", "denied-async", "denied-async", "denied-async"],
]


def trace():
    log = recovery_trace()
    keys = ("open", "reload", "reload", "retire")
    for generation, key in enumerate(keys, 1):
        index = log.index(f"KSESSION open {generation}")
        insert = log.index(f"KFILES {generation} [(1, 1), (1, 16), (4, 1), (4, 16), (2, 1), (2, 16)]", index)
        assert log[insert + 1] == f"KSESSION key {key}"
        attempt = f"{NONCE}-1-{generation}"
        identity = f"{attempt} 2 7 {generation + 10} {generation}"
        start = generation * 10
        log[insert:insert] = [
            f"KSTORE begin {identity} {start} about:srcdoc null",
            f"KSTORE result {identity} {start + 1} " + json.dumps(DENIALS),
        ]
        log.insert(insert + 2, f"KPAINT /tmp/demo-{generation}.png Saved start_us=1 end_us=3")
        log.insert(insert + 4, f"KSTORE edge {generation} {start + 2}")
    return log


class StorageReceipt(unittest.TestCase):
    def check(self, log, record=RECORD, nonce=NONCE):
        bound_storage.check(CASE, 1, nonce, record, log, 5)

    def test_requires_observations(self):
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            self.check(recovery_trace())
        log = trace()
        self.check(log)
        for i, line in enumerate(log):
            if "KSTORE" in line:
                with self.subTest(line=line), self.assertRaisesRegex(ValueError, "missing or extra"):
                    self.check(log[:i] + log[i + 1:])

    def test_rejects_wrong_context_and_replayed_frames(self):
        log = trace()
        index = next(i for i, line in enumerate(log) if line.startswith("KSTORE begin "))
        begin = log[index]
        for wrong in (
            begin.replace("about:srcdoc", "about:blank"),
            begin.replace(" null", " http://127.0.0.1:38765"),
            begin.replace(" 2 7 11 1 ", " 3 7 11 1 "),
            begin.replace(" 2 7 11 1 ", " 2 8 11 1 "),
            begin.replace(" 2 7 11 1 ", " 2 7 10 1 "),
            begin.replace(" 2 7 11 1 ", " 2 7 12 2 "),
        ):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.check(log[:index] + [wrong] + log[index + 1:])
        with self.assertRaisesRegex(ValueError, "wrong frame, process or attempt"):
            self.check(log, nonce="0" * 32)
        replay = log.copy()
        later = next(i for i in range(index + 2, len(log)) if log[i].startswith("KSTORE result "))
        replay[later] = replay[index + 1]
        with self.assertRaisesRegex(ValueError, "wrong frame, process or attempt"):
            self.check(replay)

    def test_rejects_stale_or_untimely_results(self):
        log = trace()
        index = next(i for i, line in enumerate(log) if line.startswith("KSTORE result "))
        for time in (5, 9, 12, 80):
            wrong = log[index].replace(" 1 11 ", f" 1 {time} ", 1)
            with self.subTest(time=time), self.assertRaisesRegex(ValueError, "outside supervisor interval"):
                self.check(log[:index] + [wrong] + log[index + 1:])
        late = log.copy()
        row = late.pop(index)
        late.insert(late.index("KFRAME release 7 11 0") + 1, row)
        with self.assertRaises(ValueError):
            self.check(late)
        nonmonotonic = log.copy()
        next_result = next(i for i in range(index + 1, len(log)) if log[i].startswith("KSTORE result "))
        nonmonotonic[next_result] = nonmonotonic[next_result].replace(" 2 21 ", " 2 11 ", 1)
        with self.assertRaisesRegex(ValueError, "outside supervisor interval"):
            self.check(nonmonotonic)

    def test_requires_each_shortcut_and_synchronous_dom_access(self):
        for times in ([], [14_000], [11_000, 24_000, 34_000, 80_000],
                      [14_000, 34_000, 24_000, 80_000], [14_000, 24_000, 34_000, 79_000]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                self.check(trace(), dict(RECORD, storage_shortcuts=times))
        for close in (13_999, 33_999, 34_000, 34_001, 39_999, 43_000, 79_999):
            with self.subTest(close=close), self.assertRaisesRegex(ValueError, "Close"):
                self.check(trace(), dict(RECORD, timeline=dict(RECORD["timeline"], close=close)))
        self.check(trace(), dict(RECORD, timeline=dict(RECORD["timeline"], close=42_999)))
        for generation in range(1, 5):
            log = trace()
            edge = next(i for i, line in enumerate(log) if line.startswith(f"KSTORE edge {generation} "))
            log[edge - 1], log[edge] = log[edge], log[edge - 1]
            with self.subTest(generation=generation), self.assertRaisesRegex(ValueError, "capture"):
                self.check(log)
        slow = [line.replace("end_us=3", "end_us=8") if "demo-4" in line else line for line in trace()]
        with self.assertRaisesRegex(ValueError, "Close"):
            self.check(slow)
        for store in (0, 1):
            for operation in (1, 2, 3):
                rows = deepcopy(DENIALS)
                rows[store][operation] = "denied-async"
                with self.subTest(store=store, operation=operation), self.assertRaises(ValueError):
                    bound_storage.check_stores(f"{NONCE}-1-1", rows)

    def test_store_clocks_allow_time_for_all_completed_captures(self):
        for prior, at in (("idle", 0), ("repaired", 1)):
            log = trace()
            inserted = 0 if not at else log.index("KFRAME release 7 11 0") + 1
            log.insert(inserted, f"KPAINT /tmp/{prior}.png Saved start_us=1 end_us=7")
            with self.subTest(prior=prior), self.assertRaisesRegex(ValueError, "interval"):
                self.check(log)

        log = trace()
        start = log.index("KREPLACE prompt live 4")
        begin = next(i for i, row in enumerate(log) if row.startswith(f"KSTORE begin {NONCE}-1-4 "))
        for count in (1, 2):
            moved = log.copy()
            rows = moved[begin:begin+count]
            del moved[begin:begin+count]
            moved[start:start] = rows
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "capture"):
                self.check(moved)

        # A result logged before the saved image cannot postdate Close.
        early_close = dict(RECORD, timeline=dict(RECORD["timeline"], close=40_500))
        with self.assertRaisesRegex(ValueError, "Close"):
            self.check(log, early_close)
        # An asynchronous result can still arrive after capture, before the edge.
        log[begin + 1], log[begin + 2] = log[begin + 2], log[begin + 1]
        self.check(log, early_close)

    def test_positive_requires_exact_marker_and_prior_absence(self):
        attempt = f"{NONCE}-1-2"
        rows = [
            [name, "empty" if name == "cookie" else "absent", "done", f"{attempt}-{name}"]
            for name in bound_storage.STORES
        ]
        bound_storage.check_stores(attempt, rows)
        for field, value in (
            (1, f"{NONCE}-1-1-idb"), (2, "denied-async"), (3, f"{attempt}-cache"),
            (3, f"{NONCE}-1-1-idb"), (3, "absent"), (1, "unavailable"), (2, "rejected-async"),
        ):
            wrong = deepcopy(rows)
            wrong[2][field] = value
            with self.subTest(wrong=wrong[2]), self.assertRaisesRegex(ValueError, "unproven idb"):
                bound_storage.check_stores(attempt, wrong)
        with self.assertRaisesRegex(ValueError, "unproven cookie"):
            bound_storage.check_stores(attempt, [["cookie", "empty", "done", "empty"], *rows[1:]])
        with self.assertRaisesRegex(ValueError, "swapped"):
            bound_storage.check_stores(attempt, [rows[1], rows[0], *rows[2:]])

    def test_silent_cookie_cannot_hide_later_errors(self):
        log = trace()
        original = json.dumps(DENIALS)
        rows = [["cookie", "empty", "done", "empty"], *deepcopy(DENIALS[1:])]
        with self.assertRaises(bound_storage.SilentCookie):
            bound_storage.check_stores(f"{NONCE}-1-1", rows)
        silent = [line.replace(original, json.dumps(rows)) for line in log]
        observations, gaps = bound_storage.check(CASE, 1, NONCE, RECORD, silent, 5)
        self.assertEqual(observations, [rows] * 4)
        self.assertEqual(gaps, [(1, n) for n in range(1, 5)])
        last = max(i for i, line in enumerate(silent) if line.startswith("KSTORE result "))
        rows[-1][1] = "foreign"
        silent[last] = silent[last].split("[", 1)[0] + json.dumps(rows)
        with self.assertRaisesRegex(ValueError, "unproven cache"):
            self.check(silent)

    def test_restart_requires_both_phases_after_owner_and_peer_exit(self):
        output = ["STATE []", "RESULT {}", "STATE []", "RESULT {}"]
        log = ["KSTORE phase 1 10", "first", "KSTORE phase 2 40", "restart"]
        outputs, logs, starts = bound_storage.split("author-first", output, log)
        self.assertEqual([len(lines) for lines in outputs], [2, 2])
        self.assertEqual(logs, [["first"], ["restart"]])
        # Keep all compositor evidence for the normal keyboard validators.
        prefix = ["org_kde_kwin_fake_input", "wl_keyboard#26.key(9, 2502600873, 29, 1)"]
        _, prefixed, _ = bound_storage.split("author-first", output, prefix + log)
        self.assertEqual(prefixed, [[*prefix, "first"], ["restart"]])
        for early in ("KNAV srcdoc", "KFILES inspect [(1, 1)]", "KSTORE edge 1 1", "KPIN forged"):
            with self.subTest(early=early), self.assertRaisesRegex(ValueError, "before storage phase"):
                bound_storage.split("author-first", output, [early, *log])
        first = {"kwin": 3, "client": 5, "renderer": 6, "owner": {"pid": 4, "exited": 32_000},
                 "timeline": {"close": 20_000, "disconnect": 30_000}}
        restart = {"kwin": 3, "client": 9, "renderer": 10, "owner": {"pid": 8, "exited": 70_000},
                   "timeline": {"close": 50_000, "disconnect": 65_000}}
        bound_storage.check_restart([first, restart], starts)
        for second in (20, 30, 32, 50):
            with self.assertRaisesRegex(ValueError, "overlaps"):
                bound_storage.check_restart([first, restart], [10, second])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            bound_storage.check_restart([first, dict(restart, client=5)], starts)
        with self.assertRaisesRegex(ValueError, "missing or extra"):
            bound_storage.split("author-first", output[:2], log)
        with self.assertRaisesRegex(ValueError, "invalid storage phase"):
            bound_storage.split("author-first", output, log[:2] + log[:2])


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 8 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete bound storage controls")
    print("Bound storage receipt controls passed")
