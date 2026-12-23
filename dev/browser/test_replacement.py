"""Offline controls for replacement replay."""

import unittest

import replacement

A = "871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd"
B = "146fbedb03603bff82cdebb5167c412ab42181ead591d264ff7df6ca0393cbf0 9dccc293d56c8d53c992895de13565b32d72ddfd5d70d600a75b68cd6ef45d7c"
BUILD = A + " 13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163 694"
VERIFIED = ("Verified fixture SHA-256 13fc55bcceac...4163 No domains "
            "Publisher 68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd No grant")
CASE = "author-replacement-close"
REMOVE = 'KREPLACE renderer ["invalidate-1","close-1","remove-1"]'
WRAPPER = "KFRAME release 7 11 0"
NOTICE = "KREPLACE released 1"
REFUSAL = [
    f"KPIN exact {B}",
    "KSELECT 2 Exact",
    "KREPLACE refused No prepared preview for this event.",
]


def step(stage, key, code, files):
    inputs = [(path, event) for path in files for event in (1, 16)]
    path = f"/tmp/{'demo-' if stage.isdigit() else ''}{stage}.png"
    digest = "Verified fixture   ·   SHA-256  13fc55bcceac…4163"
    publisher = f"Publisher   {A.split()[1]}    ·    No grant"
    if stage == "idle" or stage.startswith("refused-"):
        digest = "" if stage == "idle" else "No prepared preview for this event."
        publisher = "No bound document    ·    No grant"
    return [
        f"KPAINT {path} Saved start_us=1 end_us={3 if stage.isdigit() else 1}",
        f'KIDENTITY {path} "{digest}" "{publisher}"',
        *(["KBLANK " + stage] if stage in ("idle", "inspect") else []),
        f"KFILES {stage} {inputs}",
        f"KSESSION key {key}",
        *(f"[123] wl_keyboard#31.key(1, 2, {button}, {value})"
          for button, value in ((29, 1), (code, 1), (code, 0), (29, 0))),
    ]


def trace():
    return [
        *step("idle", "open", 24, []),
        "KSELECT 2 OnlyMatch",
        f"KBUILD inspect {BUILD}",
        f"KPIN candidate {A}",
        *step("inspect", "preview", 28, [3, 1, 4, 2]),
        f"KPIN exact {A}",
        "KSELECT 2 Exact",
        f"KBUILD preview {BUILD}",
        "KSESSION admitted 1",
        "KFRAME init",
        "KNAV start",
        "KFRAME window 7 10 1",
        "KNAV srcdoc",
        "KFRAME window 7 11 0",
        "KFRAME gate 11 observed",
        f"KBUILD bind-1 {BUILD}",
        "KSESSION open 1",
        "KSESSION expired",
        "KNAV refused",
        "KREPLACE prompt live 1",
        'KREPLACE renderer ["policy","open-1","bind-1","hold-1","observed-1"]',
        *step("1", "open", 24, [1, 4, 2]),
        "KSELECT 2 OnlyMatch",
        f"KPIN candidate {B}",
        *step("candidate", "replace", 28, [3, 4, 1]),
        "KSESSION disconnect 1",
        "KREPLACE revoked 1",
        WRAPPER, REMOVE, NOTICE,
        "KREPLACE retired 1",
        *REFUSAL,
        *step("refused-1", "retry", 19, [4, 1]),
        *REFUSAL,
        *step("refused-2", "retry", 19, [1, 4]),
        *REFUSAL,
        *step("refused-3", "retire", 16, [1, 4]),
        "KSESSION empty",
        "KREPLACE closed blank",
        "KSESSION stopped",
    ]


def recovery_trace():
    initial = trace()
    repaired = next(index for index, row in enumerate(initial) if row.startswith("KPAINT /tmp/refused-3.png "))
    rows = initial[:repaired] + step("refused-3", "open", 24, [1, 4]) + [
        "KSELECT 2 OnlyMatch", f"KBUILD inspect {BUILD}", f"KPIN candidate {A}",
        *step("repaired", "preview", 28, [3, 4, 1, 2]),
    ]
    for n in (2, 3, 4):
        action = "preview" if n == 2 else "reload"
        stale = '"late-discard-1",' if n == 2 else ''
        rows.extend([
            f"KPIN exact {A}", "KSELECT 2 Exact", f"KBUILD {action} {BUILD}",
            f"KSESSION admitted {n}", "KNAV srcdoc", f"KFRAME window 7 {10 + n} 0",
            f"KFRAME gate {10 + n} observed", f"KBUILD bind-{n} {BUILD}",
            f"KSESSION open {n}", "KSESSION stale rejected", f"KREPLACE prompt live {n}",
            f'KREPLACE renderer ["open-{n}","bind-{n}",{stale}'
            f'"fresh-delivery-{n}","already-released-{n}","observed-{n}"]',
            *step(str(n), "retire" if n == 4 else "reload", 16 if n == 4 else 19, [1, 4, 2]),
            f"KSESSION disconnect {n}", "KSESSION empty" if n == 4 else f"KREPLACE revoked {n}",
            f'KREPLACE renderer ["invalidate-{n}","close-{n}","remove-{n}"]',
            f"KFRAME release 7 {10 + n} 0", f"KREPLACE released {n}", f"KREPLACE retired {n}",
        ])
    return rows + ["KSESSION stopped"]


class ReplacementReplay(unittest.TestCase):
    def test_retirement_requires_both_observations_before_exact_read(self):
        good = trace()
        replacement.check(CASE, good)
        index = good.index(WRAPPER)
        for order in ([WRAPPER, NOTICE, REMOVE], [REMOVE, WRAPPER, NOTICE]):
            replacement.check(CASE, good[:index] + order + good[index + 3:])
        for order in ([WRAPPER, NOTICE], [REMOVE, NOTICE], [WRAPPER, REMOVE],
                      [NOTICE, REMOVE, WRAPPER], [WRAPPER, REMOVE, REMOVE, NOTICE],
                      [WRAPPER, REMOVE, NOTICE.replace("1", "2")],
                      [WRAPPER, REMOVE.replace('"close-1",', ""), NOTICE],
                      [*REFUSAL, WRAPPER, REMOVE, NOTICE]):
            with self.subTest(order=order), self.assertRaises(ValueError):
                replacement.check(CASE, good[:index] + order + good[index + 3:])

    def test_rejects_wrong_pin_extra_reads_and_wrong_key(self):
        good = trace()
        for original, wrong in (
            (f"KPIN exact {B}", f"KPIN exact {B.split()[0]} {A.split()[1]}"),
            (f"KPIN exact {B}", f"KPIN exact {A}"),
            ("KFILES refused-1 [(4, 1), (4, 16), (1, 1), (1, 16)]",
             "KFILES refused-1 [(4, 1), (4, 16), (1, 1), (1, 16), (2, 1), (2, 16)]"),
            ("KFILES refused-2 [(1, 1), (1, 16), (4, 1), (4, 16)]",
             "KFILES refused-2 [(3, 1), (3, 16), (1, 1), (1, 16), (4, 1), (4, 16)]"),
            ("KSESSION key retry", "KSESSION key reload"),
            ("KREPLACE closed blank", "KSESSION disconnect 1"),
            ("KREPLACE prompt live 1", "KREPLACE prompt live 2"),
        ):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                index = good.index(original)
                replacement.check(CASE, good[:index] + [wrong] + good[index + 1:])

    def test_candidate_labels_keep_native_active_identity(self):
        text = (
            f"napplet-web Open Replace Reload Close Frame1bound Host test prompt pending {VERIFIED} "
            "Conformant napplet fixture Candidate unprepared "
            "Event 146fbedb0360 Publisher 9dccc293d56c Host history Generation 1 open Test prompt pending "
            "Test prompt expired Test prompt pending Navigation denied Event selected No prepared build"
        )
        text = text.replace("Host history ", "Host history Preview admitted ", 1)
        replacement.check_labels(text, "candidate")
        split = text.replace("8318e4ce0dd", "831 8e4ceddd")
        for reading in ("13fc5Sbcceac", "13fcS5bcceac"):
            replacement.check_labels(split.replace("13fc55bcceac", reading), "candidate")
        rows = trace()
        index = next(i for i, line in enumerate(rows) if line.startswith("KIDENTITY /tmp/candidate.png"))
        label = rows[index]
        for bad in ("", label.replace("0dd", "ddd"), label.replace("8318", "831 8"),
                    label.replace("13fc55", "13fcS5"), label.replace("candidate", "inspect")):
            with self.subTest(label=bad), self.assertRaises(ValueError):
                replacement.check(CASE, rows[:index] + [bad] + rows[index + 1:])
        for wrong in (text.replace("Frame1bound", "Frame2bound"),
                      split.replace("8e4ceddd", "8e4cedde"),
                      text.replace("13fc55", "13fc56"),
                      text.replace("No prepared build", "Open refused"),
                      text.replace("No domains", "Domains enabled"),
                      text.replace("Host history", "Untrusted title marker Host history"),
                      text.replace(" Publisher 9dccc293d56c", "")
                          .replace("No grant", "Publisher 9dccc293d56c No grant"),
                      text.replace("68da9b00a6aaf3d5", "other", 1)
                          .replace("9dccc293d56c", "68da9b00a6aaf3d5").replace("other", "9dccc293d56c"),
                      text.replace("Event 146fbedb0360 Publisher 9dccc293d56c",
                                   "Publisher 146fbedb0360 Event 9dccc293d56c"),
                      text.replace("Host history", "No code ran Host history"),
                      text.replace("68da9b00a6aaf3d5", "9dccc293d56c8d53"),
                      text.replace("Candidate unprepared", "Candidate prepared"),
                      text.replace("Host history", "Preview blank Host history"),
                      text.replace("Host history", "Frame3bound Host history"),
                      text.replace("No grant", "No grant Grant pending"),
                      text.replace("No grant", "No grant No grant"),
                      text.replace("No grant", "No grant Permission never requested"),
                      text.replace("Replace Reload", "Replace Retry")):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                replacement.check_labels(wrong, "candidate")

    def test_blank_refusal_has_no_verified_build(self):
        text = (
            "Replace refused Open Preview Retry Close Preview blank No prepared preview for this event. "
            "No domains No bound document No grant Choose another event or retry this one. "
            "Host history Test prompt expired Test prompt pending "
            "Navigation denied Event selected No prepared build Generation 1 closed Event selected Replace refused"
        )
        replacement.check_labels(text, "refused-1")
        for missing in ("Choose another event or retry this one.", "No domains"):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                replacement.check_labels(text.replace(missing, ""), "refused-1")
        for leaked in ("Waiting for supervisor", "Cannot read the signed HTML.", "Build inspected",
                       "No prepared build", "HTML differs from the signed hash", "Verified fixture", "napplet-web", "SHA-256", "Publisher", "871792cc4026",
                       "68da9b00a6aaf3d5", "146fbedb0360", "9dccc293d56c"):
            with self.subTest(leaked=leaked), self.assertRaises(ValueError):
                replacement.check_labels(leaked + " " + text, "refused-1")

    def test_prepared_candidate_has_one_publisher(self):
        text = (
            f"napplet-web Open Preview Reload Close Ready to preview {VERIFIED} "
            "Candidate prepared Event 871792cc4026 "
            "Host history Event selected Build inspected"
        )
        replacement.check_labels(text, "inspect")
        for bad in ("Publisher 68da9b00a6aa ", "Candidate unprepared ", "Frame2bound "):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replacement.check_labels(bad + text, "inspect")

    def test_fresh_delivery_and_stale_rejection_after_repair(self):
        good = recovery_trace()
        case = "author-replacement"
        replacement.check(case, good)
        for i, row in enumerate(good):
            if row.startswith("KPAINT ") and i:
                early = good.copy()
                early.insert(i - 1, early.pop(i))
                with self.subTest(early=row), self.assertRaises(ValueError):
                    replacement.check(case, early)
        index = next(i for i, row in enumerate(good) if '"late-discard-1"' in row)
        report = good[index]
        for wrong in (report.replace('"late-discard-1",', ""),
                      report.replace("late-discard-1", "late-discard-2"),
                      report.replace("late-discard-1", "fresh-delivery-1"),
                      report.replace("already-released-2", "fresh-delivery-2"),
                      report.replace('"fresh-delivery-2","already-released-2"',
                                     '"already-released-2","fresh-delivery-2"')):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                replacement.check(case, good[:index] + [wrong] + good[index + 1:])
        for marker in ("KSESSION stale rejected", "KREPLACE prompt live 2", "KREPLACE released 3"):
            with self.subTest(missing=marker), self.assertRaises(ValueError):
                index = good.index(marker)
                replacement.check(case, good[:index] + good[index + 1:])


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 6 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete replacement controls")
    print("Replacement controls passed")
