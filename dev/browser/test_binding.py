"""Offline controls for the fixed binding trials."""
import unittest

import demo
import frames

from binding import AUTHOR, BINDING, CASES, check, sessions, sibling, timing


FIXTURE = ("871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 "
           "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd "
           "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163 694")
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
    "bind-progress": (
        "policy open-1 bind-1 open-2 bind-2 invalidate-1 close-1 remove-1 open-3 bind-3 "
        "late-discard hold-envelope invalidate-3 close-3 remove-3 fresh-delivery "
        "already-released invalidate-2 close-2 remove-2",
        HOST + FIRST + ONE + SECOND[:2] + RELEASE +
        ["KFRAME window 7 13 0", "KFRAME message 1", "KFRAME release 7 13 0"] +
        SECOND[2:] + END),
    "bind-overdue": (
        "policy open-1 bind-1 open-2 bind-2 open-3 bind-3 open-4 bind-4 closing silent scheduled responsive "
        "overdue invalidate-1 close-1 remove-1 invalidate-2 close-2 remove-2 invalidate-3 close-3 remove-3 "
        "late-discard-1 late-discard-2 late-discard-3 hold-envelope fresh-delivery already-released "
        "invalidate-4 close-4 remove-4",
        HOST + FIRST + ONE + SECOND[:2] + CHILD + ONE + ["KFRAME window 7 14 0"] + ONE
        + RELEASE + SECOND[2:] + CHILD_END + ["KFRAME release 7 14 0"] + END),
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
        self.assertEqual(("author-parser", "author-retry", "author-workspace", "author-selection", "author-death", "author-suspend",
                          "author-idle", "author-inspect", "author-first", "author-quit",
                          "author-close", "author-interrupt", "author-quit-once",
                          "author-close-once", "author-interrupt-once", "author-replacement",
                          "author-replacement-close", "author-recover-death", "author-recover-delay",
                          *cases), AUTHOR)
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

    def test_fixture_sessions(self):
        first = ["KSESSION admitted 1", "KNAV start", "KNAV srcdoc", FIRST[0], "KFRAME read 11 module",
                 "KFRAME gate 11 observed", "KSESSION open 1", "KSESSION expired", "KNAV refused",
                 "KSESSION disconnect 1"]
        second = ["KNAV srcdoc", SECOND[0], "KFRAME read 12 module", "KFRAME gate 12 observed",
                  "KSESSION open 2", "KSESSION stale rejected"]
        end = ["KSESSION disconnect 2", "KSESSION empty"]
        release = "KFRAME release 7 12 0"
        stopped = "KSESSION stopped"
        for case, tail in [
            ("author-parser", end + [release, stopped]),
            ("author-retry", end + [release, stopped]),
            ("author-death", ["KSESSION pending at stop"] + end + [stopped]),
            ("author-suspend", ["KSESSION pending at stop"] + end + [stopped, release]),
        ]:
            middle = ["KSESSION admitted 2", *RELEASE]
            if case == "author-retry":
                middle = ["KSESSION rejected bytes", *RELEASE, "KSESSION refusal captured",
                          "KSESSION admitted 2"]
            expected = first + middle + second + tail
            sessions(case, HOST + expected + END)
            with self.assertRaises(ValueError):
                sessions(case, first[:-2] + first[-1:] + middle + ["KNAV refused"] + second + tail)
            early = first[:5] + [first[6], first[5]] + first[7:] + middle + second + tail
            late = first[:-1] + middle + first[-1:] + second + tail
            for bad in (early, late, *mutations(expected)):
                with self.assertRaises(ValueError):
                    sessions(case, bad)

        launch = [first[0], HOST[0], first[1], HOST[1], *first[2:-1]]
        launch.insert(launch.index("KSESSION open 1"), "KBUILD bind-1 " + FIXTURE)
        second = [*second[:4], "KBUILD bind-2 " + FIXTURE, *second[4:]]
        workspace = [
            "KSESSION key open", "KSESSION address refused", "KSESSION key open", "KSESSION unqualified",
            "KSESSION key open", "KSESSION inspected", "KSESSION key preview",
            "KSESSION identity refused", "KSESSION key preview",
            "KSESSION preview refused", "KSESSION key preview", *launch,
            "KSESSION key reload", first[-1], "KSESSION rejected bytes", *RELEASE,
            "KSESSION refusal captured", "KSESSION key retry", "KSESSION admitted 2",
            *second, "KSESSION key retire", *end, release, "KSESSION release confirmed", stopped,
        ]
        for case in ("author-workspace", "author-selection"):
            expected = workspace.copy()
            if case == "author-selection":
                expected[expected.index("KSESSION rejected bytes")] = "KSESSION identity refused"
            sessions(case, expected)
            for generation, anchor, offset in [(1, HOST[0], 0), (2, "KSESSION open 2", 1)]:
                misplaced = expected.copy()
                identity = f"KBUILD bind-{generation} {FIXTURE}"
                misplaced.remove(identity)
                misplaced.insert(misplaced.index(anchor) + offset, identity)
                with self.assertRaisesRegex(ValueError, "Rust session lifecycle mismatch"):
                    sessions(case, misplaced)
            early = [line for line in expected if line not in HOST]
            early[1:1] = HOST
            with self.assertRaisesRegex(ValueError, "Rust session lifecycle mismatch"):
                sessions(case, early)
            refusal = expected.index("KSESSION refusal captured")
            # A refused reload may retire the first frame only.
            unauthorized = expected[:refusal] + ["KNAV srcdoc", "KFRAME window 7 99 0"] + expected[refusal:]
            # DOM removal used to let the owner stop before the wrapper was released.
            for bad in [unauthorized, expected[:-3] + [stopped, release], *mutations(expected)]:
                with self.assertRaises(ValueError):
                    sessions(case, bad)

        inspect = ["KSESSION key open", "KSESSION inspected"]
        for case, trace in [
            ("author-idle", ["KSESSION key retire", "KSESSION empty", stopped]),
            ("author-inspect", inspect + ["KSESSION key retire", "KSESSION empty", stopped]),
            ("author-first", inspect + ["KSESSION key preview", *launch, "KSESSION key retire",
                                        first[-1], "KSESSION empty", *RELEASE,
                                        "KSESSION release confirmed", stopped]),
        ]:
            sessions(case, trace)
            for bad in (["KNAV start"] + trace, *mutations(trace)):
                with self.assertRaises(ValueError):
                    sessions(case, bad)

    def test_workspace_observations(self):
        fixture = FIXTURE
        for case, total, pair, spare, reload in [
            ("author-workspace", 1, [1, 2], 1, ["KSELECT 1 Exact", "KSESSION rejected bytes"]),
            ("author-selection", 2, [1, 4, 2], 4, ["KSELECT 1 missing", "KSESSION identity refused"]),
        ]:
            trace = []
            for number, key, code, files, events in [
                ("idle", "open", 24, [], ["KSELECT 1 missing", "KSESSION address refused"]),
                ("miss", "open", 24, [3, 1], ["KSELECT 1 OnlyMatch", "KSESSION unqualified"]),
                ("unqualified", "open", 24, [3, 1], [f"KSELECT {total} OnlyMatch",
                    "KBUILD inspect " + fixture, "KSESSION inspected"]),
                ("inspect", "preview", 28, [3, *pair], ["KSELECT 1 missing", "KSESSION identity refused"]),
                ("swapped", "preview", 28, [spare], [f"KSELECT {total} Exact", "KSESSION preview refused"]),
                ("blocked", "preview", 28, pair, [f"KSELECT {total} Exact", "KBUILD preview " + fixture,
                    "KSESSION admitted 1", "KBUILD bind-1 " + fixture,
                    "KSESSION open 1", "KSESSION expired"]),
                ("1", "reload", 19, pair, ["KSESSION disconnect 1", *reload]),
                ("refusal", "retry", 19, [4] if total == 2 else pair, [f"KSELECT {total} Exact",
                    "KBUILD reload " + fixture, "KSESSION admitted 2", "KBUILD bind-2 " + fixture,
                    "KSESSION open 2", "KSESSION stale rejected"]),
                ("2", "retire", 16, pair, ["KSESSION disconnect 2"]),
            ]:
                observed = [(file, event) for file in files for event in (1, 16)]
                image = f"demo-{number}" if number.isdigit() else number
                trace.append(f"KPAINT /tmp/{image}.png Saved start_us=1 end_us=3")
                if number == "refusal":
                    trace.append("KSESSION refusal captured")
                elif not number.isdigit():
                    trace.append(f"KBLANK {number}")
                trace.append(f"KFILES {number} {observed}")
                trace.append("KSESSION key " + key)
                for k, edge in [(29, 1), (code, 1), (code, 0), (29, 0)]:
                    trace.append(f"wl_keyboard#26.key(12, 17, {k}, {edge})")
                trace.extend(events)
            log = "\n".join(trace)
            demo.check_keyboard(log, case)
            captured = trace.index("KSESSION refusal captured")
            for neighbor in (captured - 1, captured + 1):
                moved = trace.copy()
                moved[neighbor], moved[captured] = moved[captured], moved[neighbor]
                with self.subTest(case=case, neighbor=neighbor), self.assertRaises(ValueError):
                    demo.check_keyboard("\n".join(moved), case)
            for i, row in enumerate(trace):
                if row.startswith("KPAINT ") and i:
                    early = trace.copy()
                    early.insert(i - 1, early.pop(i))
                    with self.subTest(early=row), self.assertRaises(ValueError):
                        demo.check_keyboard("\n".join(early), case)
            for bad in [log + "\norg_kde_kwin_fake_input", log.replace(", (2, 16)", "", 1),
                        log.replace("(1, 16)", "(1, 16), (1, 1), (1, 16)", 1),
                        log.replace("(2, 16)", "(2, 16), (2, 1), (2, 16)", 1),
                        log.replace("KFILES idle []", "KFILES idle [1, 2]"),
                        log.replace(f"KFILES swapped [({spare}, 1), ({spare}, 16)]",
                                    f"KFILES swapped [({spare}, 1), ({spare}, 16), (2, 1), (2, 16)]"),
                        log.replace("(3, 1), (3, 16), ", "", 1),
                        log.replace(" 694", " 693", 1),
                        log.replace("871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20",
                                    "146fbedb03603bff82cdebb5167c412ab42181ead591d264ff7df6ca0393cbf0", 1),
                        log.replace("68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd",
                                    "9dccc293d56c8d53c992895de13565b32d72ddfd5d70d600a75b68cd6ef45d7c", 1),
                        *("\n".join(trace[:i] + trace[i+1:]) for i in range(len(trace)))]:
                with self.subTest(case=case), self.assertRaises(ValueError):
                    demo.check_keyboard(bad, case)
            if case == "author-selection":
                original = "(1, 1), (1, 16)"
                alternate = "(4, 1), (4, 16)"
                order = f"{original}, {alternate}"
                demo.check_keyboard(log.replace(order, f"{alternate}, {original}", 1), case)
                with self.assertRaises(ValueError):
                    demo.check_keyboard(log.replace(order + ", (2, 1)",
                                                    f"{alternate}, (2, 1), {original}", 1), case)
                for bad in (log.replace("KFILES refusal [(4, 1), (4, 16)]",
                                        "KFILES refusal [(4, 1), (4, 16), (2, 1), (2, 16)]"),
                            log.replace("(4, 1), (4, 16), ", "", 1)):
                    with self.assertRaises(ValueError):
                        demo.check_keyboard(bad, case)
        common = "Open Preview Reload Close No bound document No grant "
        ready = ("Verified fixture SHA-256 Publisher napplet-web 4163 Ready to preview "
                 "Required: none Optional: none Available: none")
        refusal = "Preview refused HTML differs from the signed hash No code ran Restore the signed HTML"
        with self.assertRaises(ValueError):
            demo.check_inspection(common + refusal + " Manifest does not match", "blocked")
        for stage, body in [
            ("idle", "Open staged build"), ("inspect", ready), ("blocked", refusal),
            ("miss", "Open refused Manifest does not match No code ran"),
            ("unqualified", "Open refused No prepared preview for this event No code ran"),
            ("swapped", "Preview refused Manifest does not match No code ran Restore the signed manifest"),
        ]:
            demo.check_inspection(common + body, stage)
            for button in ("Open", "Preview", "Reload", "Close"):
                with self.subTest(stage=stage, button=button), self.assertRaises(ValueError):
                    demo.check_inspection(common.replace(button, "") + body, stage)
            for extra in ("No prepared preview for this event", "Manifest does not match",
                          "HTML differs from the signed hash", "Open refused", "Preview refused",
                          "Ready to preview", "Open staged build", "No code ran", "Reload refused",
                          "Generation 1 closed", "Generation 2 open", "Permissions granted", "Retry",
                          "Frame 3 bound", "Test prompt expired", "Stale prompt rejected",
                          "Restore the signed HTML", "Restore the signed manifest", "Starting preview",
                          "Reloading fixture", "Waiting for supervisor"):
                if extra not in body:
                    with self.subTest(stage=stage, extra=extra), self.assertRaises(ValueError):
                        demo.check_inspection(common + body + " " + extra, stage)
            for wrong in [body, common + body + " Conformant napplet fixture",
                          common + (refusal if stage == "inspect" else ready)]:
                with self.assertRaises(ValueError):
                    demo.check_inspection(wrong, stage)

    def test_workspace_history_and_title_probe(self):
        nav = "Host navigation blocked. Only the local preview is allowed."
        fixture = ("napplet-web Verified fixture SHA-256 4163 No domains Publisher Open Preview Reload Close No grant "
                   "Conformant napplet fixture Host test prompt pending")
        first = ("Preview refused Event selected Preview admitted\n"
                 "Generation 1 open Test prompt pending Test prompt expired\n"
                 "Test prompt pending Navigation denied")
        first_body = f"{fixture} Frame 1 bound {nav}"
        second = ("Generation 1 closed Event selected Reload refused\n"
                  "Event selected Reload admitted Generation 2 open\n"
                  "Test prompt pending Stale prompt rejected")
        second_body = f"{fixture} Frame 2 bound {nav}"
        refused = ("Generation 1 open Test prompt pending Test prompt expired\n"
                   "Test prompt pending Navigation denied Generation 1 closed\n"
                   "Event selected Reload refused")
        refused_body = (f"Reload refused HTML differs from the signed hash No bound document No grant "
                        f"Generation 1 closed Open Preview Retry Close {nav}")
        for stage, body, history in [
            (1, first_body, first),
            (2, second_body, second),
            (None, refused_body, refused),
        ]:
            text = f"{body}\nHost history\n{history}"
            demo.check_workspace_labels(text, "author-workspace", stage)
            for extra in ("Generation 1 closed", "Generation 2 open", "Reload refused", "No code ran",
                          "Open refused", "Preview refused", "Permissions granted", "Ready to preview",
                          "Restore the signed HTML", "Retry", "Manifest does not match",
                          "HTML differs from the signed hash"):
                if extra not in body:
                    with self.subTest(stage=stage, extra=extra), self.assertRaises(ValueError):
                        demo.check_workspace_labels(f"{extra} {text}", "author-workspace", stage)
            if stage:
                joined = text.replace(f"Frame {stage} bound", f"Frame{stage}bound")
                demo.check_workspace_labels(joined, "author-workspace", stage)
                with self.assertRaises(ValueError):
                    demo.check_workspace_labels(joined.replace(f"Frame{stage}bound", "Frame3bound"),
                                                "author-workspace", stage)
            for extra in ("Frame 3 bound", "Frame3bound", "Frame 4 retired", "Test prompt expired",
                          "Stale prompt rejected", "Reload admitted", "Navigation denied",
                          "Starting preview", "Reloading fixture", "Waiting for supervisor",
                          "Reload" if stage is None else "Retry"):
                with self.subTest(stage=stage, extra=extra), self.assertRaises(ValueError):
                    demo.check_workspace_labels(f"{extra} {text}", "author-workspace", stage)
            for wrong in (
                text + " Untrusted title marker",
                "Untrusted\n title marker " + text,
                text.replace(history, "policy open-1 bind-1 observed-1"),
                text.replace(history, "Event selected " + history),
                text.replace(history, history.split(maxsplit=2)[2]),
                text.replace(history, " ".join(reversed(history.splitlines()))),
                text.replace("No grant", "Granted"),
                text.replace("No grant", "No grant Grant pending"),
                text.replace("No grant", "No grant Grant active"),
                text.replace("No grant", "No grant Grant refused"),
                text.replace("No grant", "No grant No grant"),
                text.replace("Test prompt pending", "Permission request pending"),
            ):
                with self.subTest(stage=stage, text=wrong), self.assertRaises(ValueError):
                    demo.check_workspace_labels(wrong, "author-workspace", stage)

        for case, stage, body, history in [
            ("author-first", 1, first_body, first.replace("Preview refused", "Build inspected")),
            ("author-selection", 2, second_body,
             second.replace("Generation 1 closed Event selected", "Navigation denied Generation 1 closed")),
            ("author-selection", None,
             refused_body.replace("HTML differs from the signed hash", "Manifest does not match the requested identity"),
             "Preview admitted Generation 1 open Test prompt pending\n"
             "Test prompt expired Test prompt pending Navigation denied\n"
             "Generation 1 closed Reload refused"),
            ("author-idle", "idle", "Open Preview Reload Close Open staged build No bound document No grant",
             "No host events"),
            ("author-inspect", "inspect", "Open Preview Reload Close No bound document No grant "
             "Verified fixture SHA-256 Publisher napplet-web 4163 Ready to preview "
             "Required: none Optional: none Available: none", "Event selected Build inspected"),
        ]:
            text = f"{body}\nHost history\n{history}"
            demo.check_workspace_labels(text, case, stage)
            with self.subTest(case=case, stage=stage), self.assertRaises(ValueError):
                demo.check_workspace_labels(text.replace(history, "Generation 2 open"), case, stage)

        denied, probe, paint = "KNAV refused", "KDIAG title probe", "KPAINT /tmp/demo-1.png Saved"
        demo.check_title_probe([denied, probe, paint], True)
        demo.check_title_probe([], False)
        for bad in [[], [denied, paint], [probe, denied, paint], [denied, paint, probe],
                    [denied, probe, probe, paint], [denied, probe + " extra", paint]]:
            with self.subTest(log=bad), self.assertRaises(ValueError):
                demo.check_title_probe(bad, True)
        with self.assertRaises(ValueError):
            demo.check_title_probe([denied, probe, paint], False)

    def test_sibling_progress(self):
        prefix = HOST + FIRST + [SECOND[0], "KSESSION stale rejected"]
        opened = [
            "KSIBLING launch", "KFRAME init", "KNAV sibling", "KFRAME window 8 20 1",
            "KNAV srcdoc", "KFRAME window 8 21 0", "KFRAME watch 21", "KFRAME namespace 21",
            "KFRAME message 1", "KPHASE 21 read interactive ready",
            "KFRAME read 21 module code@about:srcdoc:2375:19 "
            "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034",
            "KPHASE 21 DOMContentLoaded", "KPHASE 21 load", "KFRAME gate 21 observed",
            "KSIBLING bound",
        ]
        stop = ["KSESSION pending at stop", "KSESSION disconnect 2"]
        done = [
            "KSIBLING refused", "KSIBLING resolved", "KSIBLING pending at stop",
            "KSIBLING disconnect", "KSIBLING final stale rejected", "KSESSION empty",
            "KFRAME release 8 21 0",
            'KSIBLING closed ["policy","open-1","bind-1","invalidate-1","close-1","remove-1"]',
            "KSESSION stopped", "KFRAME release 8 20 1",
        ]
        for case, fault, reason, tail in [
            ("author-death", "terminate", "death", []),
            ("author-suspend", "frozen", "quit", ["KFAULT resume", SECOND[2], *END]),
        ]:
            body = opened + ["KFAULT " + fault] + stop + [
                "KSIBLING original stale rejected", "KSIBLING release " + reason,
            ] + done
            if case == "author-death":
                with self.assertRaises(ValueError):
                    sibling(case, prefix + body)
                replacement = [
                    "KSIBLING disconnect", "KSIBLING verified replacement", "KFRAME release 8 21 0",
                    "KFAULT original exited", "KNAV srcdoc", "KFRAME window 8 22 0",
                    "KFRAME watch 22", "KFRAME namespace 22", "KPHASE 22 read interactive ready",
                    "KFRAME read 22 module code@about:srcdoc:2375:19 "
                    "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034",
                    "KFRAME message 1", "KPHASE 22 DOMContentLoaded", "KPHASE 22 load",
                    "KFRAME gate 22 observed", "KSIBLING stale rejected", "KSIBLING pending at stop",
                    "KSIBLING replacement disconnect", "KSIBLING final stale rejected",
                    "KSESSION empty", "KFRAME release 8 22 0",
                    'KSIBLING closed ["policy","open-1","bind-1","invalidate-1","close-1","remove-1",'
                    '"open-2","bind-2","late-discard","fresh-delivery","invalidate-2","close-2","remove-2"]',
                ]
                body = body[:body.index("KSIBLING pending at stop")] + replacement + done[-2:]
                for old, new in [("window 8 22", "window 8 21"), ("window 8 22", "window 9 22"),
                                 ("late-discard", "fresh-delivery"), ("close-2", "close-1")]:
                    with self.assertRaises(ValueError):
                        sibling(case, prefix + [line.replace(old, new) for line in body])
            trace = prefix + body + tail
            expected = prefix + stop + ["KSESSION empty", "KSESSION stopped"] + tail[1:]
            self.assertEqual(sibling(case, trace), expected)
            for index, event in enumerate(body + tail[:1], len(prefix)):
                bad = trace.copy()
                bad.pop(index)
                with self.subTest(event=event), self.assertRaises(ValueError):
                    sibling(case, bad)
            for event, destination in [("KSIBLING refused", "KSESSION disconnect 2"),
                                       ("KSIBLING bound", "KSIBLING resolved")]:
                bad = trace.copy()
                bad.remove(event)
                bad.insert(bad.index(destination), event)
                with self.assertRaises(ValueError):
                    sibling(case, bad)
            if tail:
                with self.assertRaises(ValueError):
                    sibling(case, prefix + opened + tail[:1] + body[len(opened):] + tail[1:])

    def test_parser_timing(self):
        events = ("policy open-1 bind-1 observed-1 invalidate-1 close-1 remove-1 open-2 "
                  "bind-2 late-discard fresh-delivery already-released observed-2 "
                  "invalidate-2 close-2 remove-2").split()
        site = ("module code@about:srcdoc:2375:19 "
                "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034")
        lines = HOST.copy()
        for frame in (11, 12):
            lines += [f"KFRAME window 7 {frame} 0", f"KFRAME watch {frame}",
                      f"KFRAME namespace {frame}", f"KFRAME read {frame} {site}",
                      "KFRAME message 1", f"KFRAME gate {frame} observed",
                      f"KFRAME release 7 {frame} 0"]
        lines += END
        check("author-parser", events, lines)
        single = events[:7] + ["late-discard"]
        native = lines[:9] + END
        check("author-first", single, native)
        for bad in mutations(single):
            with self.assertRaises(ValueError):
                check("author-first", bad, native)
        for bad in mutations(native):
            # Message delivery can precede module entry. Both must precede the gate.
            if bad == native[:5] + ONE + [native[5]] + native[7:]:
                check("author-first", single, bad)
                continue
            with self.assertRaises(ValueError):
                check("author-first", single, bad)
        for case in ("author-idle", "author-inspect"):
            check(case, [], [])
            for bad in (HOST, native):
                with self.assertRaises(ValueError):
                    check(case, [], bad)
        pending = events[:-3] + ["pending"]
        check("author-death", pending, lines[:-2])
        check("author-suspend", pending, lines)
        for case, trace in (("author-death", lines), ("author-suspend", lines[:-2])):
            with self.assertRaises(ValueError):
                check(case, pending, trace)
        for case in ("author-parser", "author-ready"):
            trace = HOST.copy()
            for frame in (11, 12):
                trace.append(f"KFRAME window 7 {frame} 0")
                load = [f"KPHASE {frame} DOMContentLoaded", f"KPHASE {frame} load"]
                read = f"KFRAME read {frame} {site}"
                if case == "author-parser":
                    trace += [f"KPHASE {frame} read interactive ready", read, *load,
                              f"KFRAME gate {frame} observed"]
                else:
                    trace += [*load, f"KFRAME gate {frame} released",
                              f"KPHASE {frame} read complete ready", read]
            timing(case, trace)
            for other in {"author-ready", "author-parser"} - {case}:
                with self.assertRaises(ValueError):
                    timing(other, trace)
            for index, item in enumerate(trace):
                if item.startswith("KPHASE"):
                    for change in ([], [item, item], [item + " "], [None]):
                        with self.assertRaises(ValueError):
                            timing(case, trace[:index] + change + trace[index+1:])
                if item.startswith("KFRAME read") or item.endswith(" load"):
                    reordered = trace.copy()
                    reordered[index - 1], reordered[index] = item, trace[index - 1]
                    with self.assertRaises(ValueError):
                        timing(case, reordered)
        for index, item in enumerate(lines):
            if item.startswith("KFRAME read"):
                for replacement in ([], [item, item], [item[:-1]], [item.replace(" 11 ", " 13 ").replace(" 12 ", " 13 ")]):
                    with self.assertRaises(ValueError):
                        check("author-parser", events, lines[:index] + replacement + lines[index+1:])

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

    def test_paint_deadline(self):
        first = "KPAINT /tmp/demo-1.png "
        blank = first + "MissingInk start_us=100097 end_us=2008874"
        saved = first + "Saved start_us=2200000 end_us=2999999"
        stale = "KPAINT /tmp/refusal.png RetainedInk start_us=100000 end_us=110000"
        refusal = "KPAINT /tmp/refusal.png Saved start_us=200000 end_us=210000"
        expected = [("demo-1", True), ("refusal", False)]
        demo.check_paint([blank, saved, stale, refusal], expected)
        rejected = "KSESSION rejected bytes"
        captured = "KSESSION refusal captured"
        demo.check_retry_capture([rejected, *RELEASE, stale, refusal, captured])
        demo.check_retry_capture([rejected, refusal, *RELEASE, captured])
        for bad in ([refusal, rejected, captured], [rejected, captured, refusal],
                    [rejected, stale, captured], [rejected, refusal, refusal, captured]):
            with self.assertRaises(ValueError):
                demo.check_retry_capture(bad)
        for bad in (
            [], [blank, refusal], [saved], [saved, saved, refusal], [refusal, saved],
            [saved, refusal, stale], [saved, stale.replace("Retained", "Missing"), refusal],
            [blank, saved.replace("2200000", "1999999"), refusal],
            [saved.replace("2999999", "2199999"), refusal],
            [saved.replace("2999999", "3000000"), refusal],
            [first + "Saved start_us=510769 end_us=3198877", refusal],
            [first + "MissingInk start_us=2896192 end_us=3404708", saved, refusal],
            ["junk " + blank, saved, refusal],
        ):
            with self.subTest(lines=bad), self.assertRaises(ValueError):
                demo.check_paint(bad, expected)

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

    def test_first_capture_fits_the_native_preview(self):
        trace = [
            "KBUILD preview " + FIXTURE,
            "KSESSION admitted 1",
            "KNAV start",
            "KBUILD bind-1 " + FIXTURE,
            "KSESSION open 1",
            "KSESSION expired", "KDIAG title probe",
            "KPAINT /tmp/demo-1.png Saved start_us=100000 end_us=200000",
            "KCAPTURE first 1000000000 1350000000",
            "KFILES 1 [(1, 1), (1, 16), (2, 1), (2, 16)]",
            "KSESSION key retire",
        ]
        close = 1_350_000_000
        demo.check_paint(trace, [("demo-1", True)])
        demo.check_first_capture(trace, close)

        too_early = trace.copy()
        too_early[8] = too_early[8].replace("1350000000", "1349999999")
        with self.assertRaises(ValueError):
            demo.check_first_capture(too_early, close - 1)
        pair = [*trace[:-1], "KSIBLING launch", trace[-1]]
        demo.check_first_capture(pair, close + 1, pending=1_150_000_000)
        with self.assertRaisesRegex(ValueError, "before first prompt expiry"):
            demo.check_first_capture(pair, close + 1, pending=1_149_999_999)
        with self.assertRaises(ValueError):
            demo.check_first_capture(pair, close, pending=1_150_000_000)
        with self.assertRaises(ValueError):
            demo.check_first_capture(["KSIBLING launch", *trace], close + 1, pending=1_150_000_000)

        # A per-image duration can meet its deadline yet exceed the entire
        # independently observed Preview-to-Close interval.
        late = trace.copy()
        late[7] = late[7].replace("end_us=200000", "end_us=200001")
        demo.check_paint(late, [("demo-1", True)])
        with self.assertRaisesRegex(ValueError, "paint cannot fit before Close"):
            demo.check_first_capture(late, close)
        with self.assertRaisesRegex(ValueError, "paint cannot fit before Close"):
            demo.check_first_capture(trace, close - 1)

        retries = [*trace[:7], "KPAINT /tmp/demo-1.png MissingInk start_us=100000 end_us=100001",
                   trace[7].replace("start_us=100000", "start_us=100001"), *trace[8:]]
        demo.check_paint(retries, [("demo-1", True)])
        demo.check_first_capture(retries, close)
        for wrong in (
            [*trace[1:2], trace[0], *trace[2:]],
            [*trace[:3], trace[7], *trace[3:7], *trace[8:]],
            [*trace[:8], *trace[9:], trace[7]],
            [*trace[:8], *trace[9:]],
            [*trace[:9], *trace[8:]],
            [*trace[:8], trace[8] + " 1", *trace[9:]],
        ):
            with self.subTest(trace=wrong), self.assertRaises(ValueError):
                demo.check_first_capture(wrong, close)

    def test_rejected_reload(self):
        fields = ["Reload refused", "HTML differs from the signed hash", "No bound document",
                  "No grant", "Frame 1 retired", "Retry", "Close"]
        message = " ".join(fields)
        demo.check_labels(message, None, [])
        identity = "Manifest does not match the requested identity"
        other = message.replace(fields[1], identity)
        demo.check_labels(other, None, [], identity)
        for reason in (fields[1], identity):
            with self.subTest(reason=reason), self.assertRaises(ValueError):
                demo.check_labels(message + " " + identity, None, [], reason)
        for field in fields:
            with self.assertRaises(ValueError):
                demo.check_labels(message.replace(field, ""), None, [])
        for stale in ("Frame 1 bound", "Frame 2 bound", "No prepared preview for this event",
                      "Verified fixture", "Publisher", "napplet-web", "SHA-256",
                      "4163", "Conformant napplet fixture"):
            with self.assertRaises(ValueError):
                demo.check_labels(message + " " + stale, None, [])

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
    if not result.wasSuccessful() or result.testsRun != 16 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete binding controls")
    print("Binding controls passed")
