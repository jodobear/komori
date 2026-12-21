"""Offline controls for the fixed binding trials."""
import unittest

import demo
import frames

from binding import AUTHOR, BINDING, CASES, check


HOST = ["KFRAME init", "KFRAME window 7 10 1"]
FIRST = ["KFRAME window 7 11 0"]
ONE = ["KFRAME message 1"]
RELEASE = ["KFRAME release 7 11 0"]
SECOND = ["KFRAME window 7 12 0", "KFRAME message 1", "KFRAME release 7 12 0"]
END = ["KFRAME release 7 10 1"]
CHILD = ["KFRAME window 7 13 0"]
CHILD_END = ["KFRAME release 7 13 0"]
NESTED = HOST + FIRST + ONE + CHILD + CHILD_END + RELEASE + SECOND + END
RECOVERY = "open-2 bind-2 fresh-delivery invalidate-2 close-2 remove-2"

TRIALS = {
    "bind-valid": (
        "policy open-1 bind-1 invalidate-1 close-1 remove-1",
        HOST + FIRST + ONE + RELEASE + END),
    "bind-missing": (
        "policy open-1 timeout invalidate-1 remove-1",
        HOST + FIRST + RELEASE + END),
    "bind-malformed": (
        "policy open-1 malformed invalidate-1 reject-close reject-close remove-1",
        HOST + FIRST + ["KFRAME message 2"] + RELEASE + END),
    "bind-duplicate": (
        "policy open-1 bind-1 duplicate invalidate-1 reject-close close-1 remove-1",
        HOST + FIRST + ONE + ONE + RELEASE + END),
    "bind-foreign": (
        "policy open-1 bind-1 foreign reject-close invalidate-1 close-1 remove-1",
        HOST + FIRST + ONE + SECOND + RELEASE + END),
    "bind-stale": (
        "policy open-1 hold invalidate-1 reject-close remove-1 open-2 bind-2 stale "
        "invalidate-2 close-2 remove-2",
        HOST + FIRST + ONE + RELEASE + SECOND + END),
    "bind-reload": (
        "policy open-1 bind-1 invalidate-1 close-1 remove-1 open-2 bind-2 late-discard fresh-delivery "
        "invalidate-2 close-2 remove-2",
        HOST + FIRST + ONE + RELEASE + SECOND + END),
    "bind-death": (
        "policy open-1 bind-1 pending",
        HOST + FIRST + ONE),
    "bind-suspend": (
        "policy open-1 bind-1 pending",
        HOST + FIRST + ONE + RELEASE + END),
    "bind-sibling": (
        "policy open-1 bind-1 open-2 hold invalidate-1 close-1 remove-1 open-3 bind-3 "
        "bind-2 invalidate-3 close-3 remove-3 invalidate-2 close-2 remove-2",
        HOST + FIRST + ONE + SECOND[:2] + RELEASE +
        ["KFRAME window 7 13 0", "KFRAME message 1", "KFRAME release 7 13 0"] +
        SECOND[2:] + END),
    "bind-held-duplicate": (
        "policy open-1 hold duplicate invalidate-1 reject-close reject-close remove-1",
        HOST + FIRST + ONE + ONE + RELEASE + END),
    "bind-shape": (
        "policy open-1 malformed invalidate-1 reject-close remove-1",
        HOST + FIRST + ONE + RELEASE + END),
    "bind-type": (
        "policy open-1 wrong-type invalidate-1 reject-close remove-1",
        HOST + FIRST + ONE + RELEASE + END),
    "bind-child-hello": (
        "policy open-1 child-hello invalidate-1 reject-close remove-1 " + RECOVERY,
        HOST + FIRST + CHILD + ONE + CHILD_END + RELEASE + SECOND + END),
    "bind-child-load": (
        "policy open-1 bind-1 child-load invalidate-1 close-1 remove-1 " + RECOVERY,
        NESTED),
    "bind-child-port": (
        "policy open-1 bind-1 load-1 child-port invalidate-1 close-1 remove-1 " + RECOVERY,
        NESTED),
    "bind-child-release": (
        "policy open-1 bind-1 load-1 hold-envelope child-release invalidate-1 close-1 "
        "remove-1 late-discard open-2 bind-2 late-discard fresh-delivery invalidate-2 close-2 remove-2",
        NESTED),
    "bind-clean-release": (
        "policy open-1 bind-1 load-1 hold-envelope fresh-delivery already-released invalidate-1 close-1 remove-1",
        HOST + FIRST + ONE + RELEASE + END),
    "bind-repeat": (
        "policy " + " ".join(f"open-{i} bind-{i} invalidate-{i} close-{i} remove-{i}" for i in range(1, 9)),
        HOST + [row for i in range(11, 19) for row in
                (f"KFRAME window 7 {i} 0", "KFRAME message 1", f"KFRAME release 7 {i} 0")] + END),
    "bind-demo": (
        "policy open-1 bind-1 invalidate-1 close-1 remove-1 open-2 bind-2 "
        "invalidate-2 close-2 remove-2",
        HOST + FIRST + ONE + RELEASE + SECOND + END),
}


def mutations(trace):
    for i, event in enumerate(trace):
        for change in ([], [event, event], [event + " "], [None]):
            yield trace[:i] + change + trace[i + 1:]
        if i and event != trace[i - 1]:
            yield trace[:i - 1] + [event, trace[i - 1]] + trace[i + 1:]


class BindingTest(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(BINDING, tuple(TRIALS))
        for case, (events, lines) in TRIALS.items():
            check(case, events.split(), lines)
            for wrong in (*CASES, "unknown", None, []):
                if wrong != case:
                    with self.subTest(case=case, wrong=wrong), self.assertRaises(ValueError):
                        check(wrong, events.split(), lines)

    def test_mutations(self):
        for case, (events, lines) in TRIALS.items():
            observed = events.split()
            for bad in (None, [], events, *mutations(observed)):
                with self.subTest(case=case, observed=bad), self.assertRaises(ValueError):
                    check(case, bad, lines)
            for bad in (None, [], *mutations(lines)):
                with self.subTest(case=case, lines=bad), self.assertRaises(ValueError):
                    check(case, observed, bad)

    def test_author(self):
        prefix = "policy open-1 bind-1 released-1 invalidate-1 close-1 remove-1 open-2 "
        live = ("bind-2 late-discard fresh-delivery already-released released-2 "
                "invalidate-2 close-2 remove-2")
        refused = " invalidate-2 close-2 remove-2 late-discard refused-2 closed"
        cases = {
            "author-ready": (live, "released"),
            "author-inert": (live, "released"),
            "author-missing": ("timeout invalidate-2 remove-2 late-discard refused-2 closed", None),
            "author-frame": ("bind-2 no-frame-lock" + refused, "no-frame-lock"),
            "author-hint": ("bind-2 no-hint-lock" + refused, "no-hint-lock"),
            "author-partial": ("bind-2 incomplete-frame-lock" + refused, "incomplete-frame-lock"),
        }
        self.assertEqual(tuple(cases), AUTHOR)
        site = ("module code@about:srcdoc:5:19 "
                "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034")
        for case, (tail, verdict) in cases.items():
            events = (prefix + tail).split()
            trace = HOST + FIRST + ["KFRAME watch 11", "KFRAME namespace 11", "KFRAME message 1", "KFRAME gate 11 released"]
            if case != "author-inert":
                trace.append("KFRAME read 11 " + site)
            trace += RELEASE + [SECOND[0], "KFRAME watch 12"]
            if verdict:
                trace += ["KFRAME namespace 12"] + ONE + ["KFRAME gate 12 " + verdict]
            if case == "author-ready":
                trace += ["KFRAME read 12 " + site]
            trace += SECOND[2:] + END
            check(case, events, trace)
            for wrong in set(AUTHOR) - {case}:
                with self.assertRaises(ValueError):
                    check(wrong, events, trace)
            for bad in mutations(events):
                with self.assertRaises(ValueError):
                    check(case, bad, trace)
            for bad in (*mutations(trace), trace[:-2] + ["KFRAME read 11 " + site] + trace[-2:]):
                with self.assertRaises(ValueError):
                    check(case, events, bad)
            mixed = trace[:-2] + ["kwin: warningKFRAME read 12 " + site] + trace[-2:]
            with self.assertRaises(ValueError):
                check(case, events, frames.records(mixed))
            if case == "author-ready":
                for replacement in ("KFRAME read 11 " + site, "KFRAME read 12 " + site[:-1]):
                    with self.assertRaises(ValueError):
                        check(case, events, trace[:-3] + [replacement] + trace[-2:])

    def test_foreign_after_binding(self):
        events, lines = TRIALS["bind-foreign"]
        check("bind-foreign", events.split(), lines)
        early = "policy foreign reject-close open-1 bind-1 invalidate-1 close-1 remove-1"
        with self.assertRaises(ValueError):
            check("bind-foreign", early.split(), lines)
        with self.assertRaises(ValueError):
            check("bind-foreign", events.split(), HOST + ONE + FIRST + ONE + RELEASE + END)
        with self.assertRaises(ValueError):
            check("bind-foreign", events.split(), HOST + FIRST + ONE + RELEASE + SECOND + END)

    def test_native_identity(self):
        events, lines = TRIALS["bind-reload"]
        for old, new in (
            ("7 12", "8 12"), ("7 12", "7 11"), ("7 11", "7 10"),
            ("7 11", "7 0"), ("7 10", "0 10"), ("12 0", "12 1"),
            ("10 1", "10 0"), ("release 7 11", "release 7 12"),
            ("message 1", "message 2"), ("message 1", "message 01"),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                check("bind-reload", events.split(), [line.replace(old, new) for line in lines])
        with self.assertRaises(ValueError):
            check("bind-reload", events.split(), HOST + FIRST + ONE + SECOND + RELEASE + END)

    def test_demo_samples(self):
        row = [11, 40000, 21]
        demo.resources(dict(client=11, gtk_samples=[row, row]))
        for bad in (None, [], [row], [row, row, row], [row, [12, 40000, 21]],
                    [row, [11, False, 21]], [row, [11, 40000, 0]]):
            with self.assertRaises(ValueError):
                demo.resources(dict(client=11, gtk_samples=bad))

    def test_visible_refusal(self):
        labels = "napplet-web Verified fixture SHA-256 4163 No domains Close Fixture timeline Frame 2 refused "
        for reason in ("timeout", "no-frame-lock", "no-hint-lock", "incomplete-frame-lock"):
            expected = [reason, "invalidate-2", "remove-2", "refused-2"]
            demo.check_labels(labels + reason.replace("-", "-\n", 1), 2, expected)
            for wrong in ("", "timeout" if reason != "timeout" else "no-frame-lock",
                          reason + " Conformant napplet fixture"):
                with self.assertRaises(ValueError):
                    demo.check_labels(labels + wrong, 2, expected)

    def test_child_revocation(self):
        clean, single = TRIALS["bind-clean-release"]
        for phase in ("hello", "load", "port", "release"):
            case = "bind-child-" + phase
            events, lines = TRIALS[case]
            close = "reject-close" if phase == "hello" else "close-1"
            for bad in (
                events.replace("invalidate-1", "fresh-delivery invalidate-1"),
                events.replace("invalidate-1 " + close, close + " invalidate-1"),
                events.replace("fresh-delivery", "late-discard"),
                events.replace("fresh-delivery", "dispatch"),
            ):
                with self.subTest(case=case, bad=bad), self.assertRaises(ValueError):
                    check(case, bad.split(), lines)
            for bad in (
                HOST + FIRST + ONE + RELEASE + SECOND + END,
                HOST + FIRST + ONE + CHILD + RELEASE + CHILD_END + SECOND + END,
                *([line.replace("7 13", new) for line in lines]
                  for new in ("8 13", "7 11", "7 12")),
            ):
                with self.subTest(case=case, lines=bad), self.assertRaises(ValueError):
                    check(case, events.split(), bad)
        with self.assertRaises(ValueError):
            check("bind-clean-release", clean.replace("already-released", "fresh-delivery").split(), single)
        held, nested = TRIALS["bind-child-release"]
        with self.assertRaises(ValueError):
            check("bind-child-release", held.replace("late-discard", "fresh-delivery").split(), nested)
        with self.assertRaises(ValueError):
            check("bind-clean-release", clean.replace("fresh-delivery", "late-discard").split(), single)
        with self.assertRaises(ValueError):
            check("bind-clean-release", clean.split(), HOST + FIRST + ONE + CHILD + CHILD_END + RELEASE + END)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 8 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete binding controls")
    print("Binding controls passed")
