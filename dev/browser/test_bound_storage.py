"""Offline receipt controls. Browser behavior requires the live trial."""

from copy import deepcopy
import json
import unittest

import bound_storage
from test_replacement import recovery_trace

NONCE = "0123456789abcdef" * 2
CASE = "author-replacement"
RECORD = {"storage_pid": 2, "storage_shortcuts": [150_014_000, 150_024_000, 150_034_000, 150_080_000],
          "timeline": {"close": 150_041_500, "shortcut": 150_080_000}}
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
        insert = log.index(f"KPAINT /tmp/demo-{generation}.png Saved start_us=1 end_us=3", index)
        attempt = f"{NONCE}-1-{generation}"
        identity = f"{attempt} 2 7 {generation + 10} {generation}"
        start = 150_000 + generation * 10
        log[insert:insert] = [
            f"KSTORE begin {identity} {start} about:srcdoc null",
            f"KSTORE result {identity} {start + 1} " + json.dumps(DENIALS),
        ]
        edge = log.index(f"KSESSION key {key}", insert)
        log.insert(edge, f"KSTORE edge {generation} {start + 2}")
    return log


def readbacks(phase, generation, *names):
    rows = deepcopy(DENIALS)
    for row in rows:
        name = row[0]
        if name in names:
            row[1:] = ["empty" if name == "cookie" else "absent", "done",
                       f"{NONCE}-{phase}-{generation}-{name}"]
    return rows


def first_phase(phase, start, rows):
    pid = phase + 1
    sample = start + 150_010
    identity = f"{NONCE}-{phase}-1 {pid} 7 11 1"
    log = [
        "KFRAME window 7 10 1",
        "KFRAME window 7 11 0",
        "KFRAME gate 11 observed",
        "KSESSION open 1",
        "KSESSION expired",
        "KDIAG title probe",
        f"KSTORE begin {identity} {sample} about:srcdoc null",
        f"KSTORE result {identity} {sample + 1} " + json.dumps(rows),
        "KPAINT /tmp/demo-1.png Saved start_us=1 end_us=3",
        "KFILES 1 []",
        f"KSTORE edge 1 {sample + 2}",
        "KSESSION key retire",
        "KSESSION disconnect 1",
        "KFRAME release 7 11 0",
    ]
    dead = (sample + 9) * 1000
    shortcut = (sample + 3) * 1000
    record = {
        "storage_pid": pid, "storage_shortcuts": [shortcut],
        "kwin": 3, "client": phase * 10, "renderer": phase * 10 + 1,
        "owner": {"pid": phase * 10 + 2, "exited": dead},
        "timeline": {"close": sample * 1000 + 1500, "shortcut": shortcut, "disconnect": dead - 1000},
    }
    return record, log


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
        for time in (5, 150009, 150012, 150080):
            wrong = log[index].replace(" 1 150011 ", f" 1 {time} ", 1)
            with self.subTest(time=time), self.assertRaisesRegex(ValueError, "outside supervisor interval"):
                self.check(log[:index] + [wrong] + log[index + 1:])
        late = log.copy()
        row = late.pop(index)
        late.insert(late.index("KFRAME release 7 11 0") + 1, row)
        with self.assertRaises(ValueError):
            self.check(late)
        nonmonotonic = log.copy()
        next_result = next(i for i in range(index + 1, len(log)) if log[i].startswith("KSTORE result "))
        nonmonotonic[next_result] = nonmonotonic[next_result].replace(" 2 150021 ", " 2 150011 ", 1)
        with self.assertRaisesRegex(ValueError, "outside supervisor interval"):
            self.check(nonmonotonic)

    def test_requires_each_shortcut_and_synchronous_dom_access(self):
        for times in ([], [150_014_000], [150_011_000, 150_024_000, 150_034_000, 150_080_000],
                      [150_014_000, 150_034_000, 150_024_000, 150_080_000], [150_014_000, 150_024_000, 150_034_000, 150_079_000]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                self.check(trace(), dict(RECORD, storage_shortcuts=times))
        for close in (150_013_999, 150_033_999, 150_034_000, 150_034_001, 150_039_999, 150_043_000, 150_079_999):
            with self.subTest(close=close), self.assertRaisesRegex(ValueError, "Close"):
                self.check(trace(), dict(RECORD, timeline=dict(RECORD["timeline"], close=close)))
        self.check(trace(), dict(RECORD, timeline=dict(RECORD["timeline"], close=150_042_999)))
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
        for prior in ("idle", "candidate", "repaired"):
            log = [line.replace("end_us=1", "end_us=7") if f"/{prior}.png" in line else line
                   for line in trace()]
            with self.subTest(prior=prior), self.assertRaisesRegex(ValueError, "interval"):
                self.check(log)

        log = trace()
        inspect = next(line for line in log if "/inspect.png" in line)
        log.remove(inspect)
        log.insert(log.index("KSESSION open 1") + 1, inspect)
        with self.assertRaisesRegex(ValueError, "capture"):
            self.check(log)

        # The first probe must wait for the 150 ms native prompt to expire.
        early = [line.replace(" 1 150010 ", " 1 140010 ") for line in trace()]
        with self.assertRaisesRegex(ValueError, "interval"):
            self.check(early)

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
        early_close = dict(RECORD, timeline=dict(RECORD["timeline"], close=150_040_500))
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

    def test_receipt_outcomes_keep_unavailable_and_contradictory_strict(self):
        rows = deepcopy(DENIALS)
        rows[0][1:] = ["empty", "done", "empty"]
        rows[2][1:] = ["unavailable"] * 3
        rows[3][1:] = [f"{NONCE}-1-1-cache", "done", f"{NONCE}-1-2-cache"]
        log = trace()
        result = next(i for i, line in enumerate(log) if line.startswith(f"KSTORE result {NONCE}-1-2 "))
        log[result] = log[result].split("[", 1)[0] + json.dumps(rows)
        with self.assertRaisesRegex(bound_storage.UnprovenStore, "unproven idb storage isolation") as error:
            self.check(log)
        self.assertEqual(error.exception.attempt, f"{NONCE}-1-2")
        self.assertEqual(error.exception.outcomes, {
            "cookie": "inconclusive-silent-cookie", "local": "denied",
            "idb": "unavailable", "cache": "invalid",
        })
        rows[2] = deepcopy(DENIALS[2])
        log[result] = log[result].split("[", 1)[0] + json.dumps(rows)
        with self.assertRaisesRegex(ValueError, "unproven cache storage isolation"):
            self.check(log)

    def test_replacement_absence_requires_adjacent_positive_in_same_store(self):
        rows = [
            readbacks(1, 1, "cookie", "idb"),
            readbacks(1, 2, "local", "idb"),
            readbacks(1, 3, "cookie", "local", "cache"),
            readbacks(1, 4, "cookie", "idb", "cache"),
        ]
        rows[1][0][1:] = ["empty", "done", "empty"]
        log = trace()
        results = [i for i, line in enumerate(log) if line.startswith("KSTORE result ")]
        for index, stores in zip(results, rows, strict=True):
            log[index] = log[index].split("[", 1)[0] + json.dumps(stores)
        samples, gaps = bound_storage.check(CASE, 1, NONCE, RECORD, log, 5)
        self.assertEqual(gaps, [(1, 2)])
        summary = list(bound_storage.summarize(NONCE, [samples]))
        self.assertEqual([(phase, generation) for phase, generation, _ in summary],
                         [(1, 1), (1, 2), (1, 3), (1, 4)])
        self.assertEqual([tuple(name for name, store in outcomes.items() if store["previous_marker"] == "absent")
                          for _, _, outcomes in summary], [(), ("idb",), ("local",), ("cookie", "cache")])
        self.assertEqual(summary[1][2]["cookie"]["observation"], "inconclusive-silent-cookie")
        self.assertEqual(summary[2][2]["cookie"]["observation"], "write-readback")

    def test_same_home_restart_requires_prior_readback_and_new_attempt(self):
        starts = [5, 200_000]
        first, first_log = first_phase(1, starts[0], readbacks(1, 1, "cookie", "idb"))
        restart, restart_log = first_phase(2, starts[1], readbacks(2, 1, "cookie", "local"))
        records = [first, restart]
        bound_storage.check_restart(records, starts)
        samples = []
        for phase, record, log, start in zip((1, 2), records, (first_log, restart_log), starts, strict=True):
            observed, gaps = bound_storage.check("author-first", phase, NONCE, record, log, start)
            self.assertEqual(gaps, [])
            samples.append(observed)
        summary = list(bound_storage.summarize(NONCE, samples))
        self.assertEqual([(phase, generation) for phase, generation, _ in summary], [(1, 1), (2, 1)])
        self.assertEqual(summary[1][2], {
            "cookie": {"observation": "write-readback", "previous_marker": "absent"},
            "local": {"observation": "write-readback", "previous_marker": "unproven"},
            "idb": {"observation": "denied", "previous_marker": "unproven"},
            "cache": {"observation": "denied", "previous_marker": "unproven"},
        })
        stale = [line.replace(f"{NONCE}-2-1-cookie", f"{NONCE}-1-1-cookie") for line in restart_log]
        with self.assertRaisesRegex(ValueError, "unproven cookie storage isolation"):
            bound_storage.check("author-first", 2, NONCE, restart, stale, starts[1])


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 11 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete bound storage controls")
    print("Bound storage receipt controls passed")
