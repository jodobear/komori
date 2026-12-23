"""Synthetic controls for the author-sibling-close observation checker."""
from copy import deepcopy
import unittest

import sibling_close
import trial


BUILD = (
    "871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 "
    "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd "
    "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163 694"
)
MODULE = "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034"


def frames(page, parent, child, start, hello_first=False):
    hello = "KFRAME message 1"
    entry = [f"KPHASE {child} read interactive ready",
             f"KFRAME read {child} module code@about:srcdoc:2375:19 {MODULE}"]
    return [
        "KFRAME init", f"KNAV {start}", f"KFRAME window {page} {parent} 1",
        "KNAV srcdoc", f"KFRAME window {page} {child} 0",
        f"KFRAME watch {child}", f"KFRAME namespace {child}",
        *([hello, *entry] if hello_first else [*entry, hello]),
        f"KPHASE {child} DOMContentLoaded", f"KPHASE {child} load", f"KFRAME gate {child} observed",
    ]


LOG = [
    "KSESSION key open", "KSELECT 1 OnlyMatch", "KBUILD inspect " + BUILD, "KSESSION inspected",
    "KSESSION key preview", "KSELECT 1 Exact", "KBUILD preview " + BUILD, "KSESSION admitted 1",
    *frames(5, 8, 9, "start"),
    "KBUILD bind-1 " + BUILD, "KSESSION open 1", "KSESSION expired", "KNAV refused",
    "KSIBLING launch", "KSELECT 1 Exact", "KBUILD sibling " + BUILD,
    *frames(6, 10, 11, "sibling", hello_first=True),
    "KSIBLING bound", "KPAIR pending A B", "KPAIROBS files [(1, 1), (1, 16), (2, 1), (2, 16)]",
    "KPAIROBS ready [3, 4, 5, 6, 7, 8]", "KSESSION key retire",
    "wl_keyboard#26.key(23, 175, 16, 1)", "KPAIR close A",
    "KSESSION disconnect 1", "KPAIR stale A prompt port", "KPAIR pending B",
    "KFRAME release 5 9 0", "KPAIR detached A", "KPAIROBS eof 41",
    "KPAIROBS survived [3, 4, 5, 6, 7, 8]", "KPAIROBS progress 50", "KPAIR progress B",
    "KPAIR reject B", "KSIBLING disconnect", "KPAIR closed B", "KSESSION empty",
    "KFRAME release 6 11 0", "KPAIR detached B", "KFRAME release 5 8 1",
    "KSESSION stopped", "KFRAME release 6 10 1", "KPAIROBS gone [3, 5, 7]",
]
READY = ["policy", "open-1", "bind-1", "hold-B-1"]
PROGRESS = [*READY, "complete-B-1"]
RETIRE = ["invalidate-1", "close-1", "remove-1"]
RECORD = {
    "case": "author-sibling-close", "display": "koodu-test", "network": [[1, "lo"]],
    "engine": [2, 54, 3, True, False, False], "client": 3, "renderer": 5, "kwin": 2,
    "owner": {"pid": 4, "parent": 6, "helper": "bwrap", "sibling": 7, "sibling_parent": 8,
              "reaped": [[6, 0], [8, 0]], "exited": 80},
    "hits": [["/start", None], ["/control", "control=1"], ["/pending", "control=1"],
             ["/sibling", None], ["/control", "control=2"]],
    "timeline": {"pending": 10, "close": 20, "shortcut": 30, "detached": 40, "disconnect": 41,
                 "progress": 50, "retired": 60, "stop": 70},
    "pair_close": {"ready": READY, "progress": PROGRESS, "retired": [*PROGRESS, *RETIRE],
                   "accepts": [1000, 1001, 1002, 1003, 1004]},
    "adopted": [], "focus": [[[3, True]]] * 10, "port_times": [], "action": "quit",
    "stops": ["stop quit", "stop quit"], "status": 0, "children": 0, "pending_disconnected": True,
    "accepted": [1005], "control": 1005, "gtk_samples": [[3, 10, 5]] * 3,
    "web_samples": [[5, 10, 5]],
    "observed": ["policy", "open-1", "bind-1", "observed-1", *RETIRE, "late-discard"],
}


class SiblingClose(unittest.TestCase):
    def test_good(self):
        trial.check("author-sibling-close", RECORD)
        primary_log = sibling_close.verify(RECORD, LOG)
        self.assertEqual(["KSELECT 1 OnlyMatch", "KSELECT 1 Exact"],
                         [row for row in primary_log if row.startswith("KSELECT ")])
        self.assertFalse(any(row.startswith("KBUILD sibling ") for row in primary_log))

    def test_missing_or_duplicate_decision(self):
        for marker in ("KREQUEST", "KREQOBS", "KREQSTART", "KSTOP", "KRECOVER", "KREPLACE", "KSTORE"):
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                sibling_close.verify(RECORD, [*LOG, marker + " unexpected"])
        for row in LOG:
            if any(marker in row for marker in ("KPAIR", "KSIBLING", "read ", "release ", "KBUILD sibling")):
                index = LOG.index(row)
                for replacement in ([], [row, row]):
                    with self.subTest(row=row, replacement=replacement), self.assertRaises(ValueError):
                        sibling_close.verify(RECORD, [*LOG[:index], *replacement, *LOG[index + 1:]])

    def test_wrong_order_or_identity(self):
        for before, after in [
            ("KPAIR close A", "KPAIR pending A B"),
            ("KPAIR close A", "wl_keyboard#26.key(23, 175, 16, 1)"),
            ("KPAIR pending B", "KPAIR progress B"),
            ("KPAIR stale A prompt port", "KFRAME release 5 9 0"),
            ("KPAIROBS eof 41", "KPAIROBS progress 50"),
            ("KPAIR reject B", "KSIBLING disconnect"),
        ]:
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                sibling_close.verify(RECORD, [after if row == before else before if row == after else row
                                              for row in LOG])
        for before, after in [
            ("KFRAME window 6 10 1", "KFRAME window 5 10 1"),
            ("KFRAME window 6 11 0", "KFRAME window 6 9 0"),
            ("KPAIROBS survived [3, 4, 5, 6, 7, 8]", "KPAIROBS survived [3, 4, 5, 6, 9, 8]"),
            ("KPAIROBS ready [3, 4, 5, 6, 7, 8]", "KPAIROBS ready [3, 9, 5, 6, 7, 8]"),
            ("KBUILD sibling " + BUILD, "KBUILD sibling " + BUILD[:-1]),
            ("KPAIR reject B", "KPAIR allow B"),
        ]:
            with self.subTest(before=before, after=after), self.assertRaises(ValueError):
                sibling_close.verify(RECORD, [after if row == before else row for row in LOG])
        with self.assertRaises(ValueError):
            sibling_close.verify(RECORD, LOG[:-1] + ["KFAULT frozen", LOG[-1]])

    def test_contradictory_saved_report(self):
        for section, field, value in [
            ("pair_close", "ready", PROGRESS),
            ("pair_close", "progress", [*READY, "complete-A-1"]),
            ("pair_close", "progress", [*PROGRESS, "complete-B-1"]),
            ("pair_close", "retired", [*PROGRESS, *RETIRE[::-1]]),
            ("pair_close", "accepts", [1000] * 5),
            ("pair_close", "accepts", list(range(1000, 1006))),
            ("owner", "sibling", 5),
            ("owner", "sibling_parent", 6),
            ("owner", "exited", 5_000_000_021),
            ("owner", "reaped", [[6, 0]]),
            ("owner", "reaped", [[6, 143], [8, 0]]),
            ("timeline", "disconnect", 25),
            ("timeline", "disconnect", 55),
            ("timeline", "progress", 35),
            ("timeline", "detached", 55),
        ]:
            record = deepcopy(RECORD)
            record[section][field] = value
            with self.subTest(section=section, field=field), self.assertRaises(ValueError):
                trial.check("author-sibling-close", record)
        for change in [
            {"hits": [*RECORD["hits"], ["/forbidden", None]]},
            {"accepted": [1005, 2000]},
            {"pending_disconnected": False},
            {"stops": ["stop quit"]},
            {"children": 1},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                trial.check("author-sibling-close", dict(RECORD, **change))
        with self.assertRaises(ValueError):
            sibling_close.verify(dict(RECORD, observed=RECORD["observed"][:-1]), LOG)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 4 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete sibling close controls")
    print("Sibling close controls passed")
