"""Synthetic replay controls. These records establish no GUI behavior."""

import copy
import json
import unittest
from unittest.mock import Mock, patch

import request_review as review
import trial


def ui(stage, generation, deadline):
    nodes = [["window", "Lab", "/window", False, True, [0, 0, 700, 700], []]]

    def add(role, name, focus=False):
        key = {review.REVIEW: "/review", review.DISMISS: "/dismiss", review.DENY: "/deny",
               review.COLLAPSE: "/collapse", review.EXPAND: "/expand"}.get(name, f"/n{len(nodes)}")
        top = len(nodes) * 24
        glyphs = [[offset, [12 + offset * 6, top, 6, 20]] for offset in review.character_offsets(name)]
        nodes.append([role, name, key, focus, True, [12, top, 620, 20], glyphs])

    add("button", "Close", stage in ("baseline", "pending", "denied"))
    if stage != "baseline":
        add("label", f"Frame {generation} bound")
        if stage != "collapsed":
            add("panel", review.PREVIEW_FRAME)
    if stage == "baseline":
        add("label", review.BASE_PENDING)
    elif stage in ("denied", "expired"):
        add("label", review.DENIED if stage == "denied" else review.EXPIRED)
        add("label", "Publisher · No grant")
    else:
        add("label", review.PENDING)
        add("button", review.REVIEW, stage == "dismissed")
        add("button", review.EXPAND if stage == "collapsed" else review.COLLAPSE)
        if stage in ("shown", "reopened", "stale"):
            add("button", review.DENY, True)
            add("button", review.DISMISS)
            for field in (f"Generation {generation}", *review.DETAILS):
                add("label", field)
            add("label", f"Expires at {deadline}.000000000 s on lab clock")
    return nodes


def transcript(case=review.REVIEW_CASE):
    lines, stamp = [], 2 * review.NS

    def keys(*codes):
        for state in (1, 0):
            for code in codes if state else reversed(codes):
                lines.append(f"[0] wl_keyboard#4.key(1, 1, {code}, {state})")

    def observe(stage, generation, data=None):
        nonlocal stamp
        stamp += 1
        if data is None:
            data = ui(stage, generation, 20 + (generation - 1) * 3)
        lines.append(review.OBS + json.dumps([stage, generation, stamp, 40, "one-window", data]))

    keys(29, 24)
    if case == review.EXPIRY:
        lines.append("KREQSTART 2000000000")
    keys(29, 28)
    lines.append("KSESSION expired")
    if case == review.RED:
        observe("baseline", 1)
    else:
        lines.extend(["KREQUEST pending 1 20000000000", 'KREQUEST focus 1 unchanged "Close" "Close"'])
        observe("pending", 1)
        if case == review.REVIEW_CASE:
            observe("activate", 1, [review.COLLAPSE, "/collapse"])
            observe("collapsed", 1)
            observe("activate", 1, [review.EXPAND, "/expand"])
            observe("expanded", 1)
        observe("activate", 1, [review.REVIEW, "/review"])
        lines.append("KREQUEST review 1 1 20000000000")
        observe("shown", 1)
    if case == review.EXPIRY:
        lines.extend(["KREQUEST expired 1", "KREQUEST deadline 1 20000000000 20000100000"])
        stamp = 22 * review.NS
        observe("expired", 1)
    elif case == review.REVIEW_CASE:
        observe("activate", 1, [review.DISMISS, "/dismiss"])
        lines.append("KREQUEST dismiss 1 1")
        observe("dismissed", 1)
        observe("activate", 1, [review.REVIEW, "/review"])
        lines.append("KREQUEST review 1 2 20000000000")
        observe("reopened", 1)
        observe("key", 1, "f12")
        keys(88)
        lines.append("KREQUEST stale 1 1")
        observe("stale", 1)
        lines.append("KSESSION key reload")
        keys(29, 19)
        lines.extend(["KSESSION disconnect 1", "KSESSION open 2",
                      "KREQUEST pending 2 23000000000", 'KREQUEST focus 2 unchanged "Close" "Close"'])
        stamp = 5 * review.NS
        observe("pending", 2)
        observe("activate", 2, [review.REVIEW, "/review"])
        lines.append("KREQUEST review 2 3 23000000000")
        observe("shown", 2)
        observe("key", 2, "f12")
        keys(88)
        lines.append("KREQUEST stale 1 2")
        observe("stale", 2)
        observe("key", 2, "enter")
        keys(28)
        lines.append("KREQUEST denied 2 3")
        observe("denied", 2)
    lines.append("KSESSION key retire")
    keys(29, 16)
    lines.append("KSESSION disconnect 2" if case == review.REVIEW_CASE else "KSESSION disconnect 1")
    if case == review.REVIEW_CASE:
        lines.append("KREQUEST terminal 2 denied")
    elif case == review.EXPIRY:
        lines.append("KREQUEST terminal 1 expired")
    lines.append("KSESSION empty")
    return lines


def check_record(case, client, lines, close=23 * review.NS):
    edges = [1, review.NS, 2 * review.NS]
    if case == review.REVIEW_CASE:
        edges.append(5 * review.NS)
    review.check_review(case, client, lines, edges, close)


class RequestReview(unittest.TestCase):
    def test_only_resample_retiring_controls(self):
        driver = object.__new__(review.Driver)
        driver.client, driver.window, driver.reads = 40, "one-window", lambda: []
        driver.tree = Mock(side_effect=[review.RetiredChild(), (ui("dismissed", 1, 20), {})])
        with patch("sys.stderr"):
            driver.sample("dismissed", 1)
        self.assertEqual(driver.tree.call_count, 2)
        driver.tree = Mock(side_effect=review.RetiredChild())
        with self.assertRaises(review.RetiredChild):
            driver.sample("stale", 1)

    def test_supervisor_must_observe_the_decision_window(self):
        for start in ("KREQSTART 99", "KREQSTART 2000000001", "KREQSTART 0", "KREQSTART 1\nKREQSTART 2"):
            lines = transcript(review.EXPIRY)
            lines[lines.index("KREQSTART 2000000000")] = start
            with self.subTest(start=start), self.assertRaises(ValueError):
                check_record(review.EXPIRY, 40, lines)

    def test_samples_after_close_and_impossible_host_deadlines(self):
        for case in review.CASES:
            with self.subTest(case=case), self.assertRaises(ValueError):
                check_record(case, 40, transcript(case), close=2 * review.NS + 1)
        for case in (review.EXPIRY, review.REVIEW_CASE):
            lines = [line.replace("20000000000", "11000000000").replace("20000100000", "11000100000")
                     .replace("20.000000000 s", "11.000000000 s") for line in transcript(case)]
            with self.subTest(case=case), self.assertRaises(ValueError):
                check_record(case, 40, lines)

    def test_accepts_exact_review_baseline_and_expiry_records(self):
        for case in review.CASES:
            check_record(case, 40, transcript(case))

    def test_rejects_wrong_native_effects(self):
        for old, changed in (
            ("KREQUEST stale 1 2", "KREQUEST stale 2 3"),
            ("KREQUEST stale 1 1", "KREQUEST stale 1 2"),
            ('KREQUEST focus 1 unchanged "Close" "Close"', 'KREQUEST focus 1 changed "Close" "Close"'),
            ('KREQUEST focus 1 unchanged "Close" "Close"', 'KREQUEST focus 1 unchanged "Review" "Review"'),
            ('KREQUEST focus 1 unchanged "Close" "Close"', 'KREQUEST focus 1 unchanged "Open" "Close"'),
            ("KREQUEST pending 2 23000000000", "KREQUEST pending 2 20000000000"),
            ("KREQUEST denied 2 3", "KREQUEST denied 2 2"),
            ("KREQUEST terminal 2 denied", "KREQUEST terminal 2 expired"),
            ("KREQUEST dismiss 1 1", "KREQUEST denied 1 1"),
            ("[0] wl_keyboard#4.key(1, 1, 88, 1)", "[0] wl_keyboard#4.key(1, 1, 87, 1)"),
        ):
            with self.subTest(changed=changed):
                lines = transcript()
                lines[lines.index(old)] = changed
                with self.assertRaises(ValueError):
                    check_record(review.CASES[0], 40, lines)

    def test_rejects_early_or_unbound_expiry(self):
        old = "KREQUEST deadline 1 20000000000 20000100000"
        for changed in (
            "KREQUEST deadline 1 20000000000 19999999999",
            "KREQUEST deadline 1 19999999999 20000100000",
            "KREQUEST deadline 1 20000000000 22000100000",
        ):
            lines = transcript(review.EXPIRY)
            lines[lines.index(old)] = changed
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                check_record(review.EXPIRY, 40, lines)

    def test_requires_reload_and_retire_after_keyboard_delivery(self):
        for code, affected in ((19, "KSESSION disconnect 1"), (16, "KSESSION disconnect 2")):
            lines = transcript()
            lines.remove(affected)
            key = f"[0] wl_keyboard#4.key(1, 1, {code}, 1)"
            lines.insert(lines.index(key), affected)
            with self.subTest(affected=affected), self.assertRaises(ValueError):
                check_record(review.REVIEW_CASE, 40, lines)

    def test_collapsed_preview_really_leaves_accessible_tree(self):
        nodes = ui("collapsed", 1, 20)
        review.check_ui("collapsed", 1, nodes)
        frame, = [row for row in ui("expanded", 1, 20) if row[1] == review.PREVIEW_FRAME]
        with self.assertRaises(ValueError):
            review.check_ui("collapsed", 1, nodes + [frame])

    def test_rejects_wrong_visible_identity_and_focus(self):
        nodes = ui("shown", 2, 23)
        for name, field, replacement in (
            ("Event ID " + review.EVENT, 1, "Event ID different"),
            ("Generation 2", 1, "Generation 1"),
            ("Expires at 23.000000000 s on lab clock", 5, [0, 800, 600, 20]),
            (review.DENY, 3, False),
            (review.DENY, 4, False),
            ("Event ID " + review.EVENT, 6, []),
            ("Event ID " + review.EVENT, 6, [[i, [0, 800, 6, 20]]
                                            for i in review.character_offsets("Event ID " + review.EVENT)]),
            (review.PENDING, 1, review.DENIED),
        ):
            with self.subTest(name=name):
                changed = copy.deepcopy(nodes)
                row, = [row for row in changed if row[1] == name]
                row[field] = replacement
                with self.assertRaises(ValueError):
                    review.check_ui("shown", 2, changed)

    def test_distinguishes_unlabelled_focus_from_no_focus(self):
        nodes = ui("pending", 1, 20)
        focused, = [row for row in nodes if row[3]]
        focused[1] = ""
        token = json.dumps({"gtk_role": "Widget", "gtk_type": "GtkBox", "unlabelled": True})
        row = f"KREQUEST focus 1 unchanged {token} {token}"
        self.assertEqual(review.focus_record(1, nodes, [row]), row)
        focused[3] = False
        with self.assertRaises(ValueError):
            review.focus_record(1, nodes, [row])

    def test_keeps_owner_and_peer_cleanup_checks(self):
        for case in review.CASES:
            count = len(review.captures(case))
            record = {
                "case": case, "action": "quit", "client": 12, "kwin": 5, "renderer": 16,
                "owner": {"pid": 11, "parent": 15, "helper": "bwrap", "reaped": [[15, 0]],
                          "exited": 90},
                "adopted": [], "display": "koodu-test", "network": [[1, "lo"]],
                "engine": [2, 54, 3, True, False, False], "focus": [[[12, True]]] * (4 + 2 * count),
                "gtk_samples": [[12, 10, 3]] * count, "web_samples": [[16, 10, 3]] * (count - 2),
                "hits": [["/start", None], ["/control", "control=1"], ["/pending", "control=1"]],
                "port_times": [], "control": 12345, "accepted": [12345],
                "stops": ["stop quit"] * 2, "status": 0, "children": 0,
                "pending_disconnected": True,
                "timeline": dict(close=5, shortcut=10, pending=15, retired=20, stop=30, disconnect=80),
            }
            trial.check(case, record)
            for field, value in (
                ("pending_disconnected", False), ("adopted", [[17, 0]]), ("accepted", [12345, 45678]),
                ("owner", dict(record["owner"], reaped=[])),
                ("timeline", dict(record["timeline"], disconnect=23)),
            ):
                with self.subTest(case=case, field=field):
                    with self.assertRaises(ValueError):
                        trial.check(case, dict(record, **{field: value}))

    def test_baseline_cannot_hide_a_review_button(self):
        nodes = ui("baseline", 1, 20)
        nodes.append(["button", review.REVIEW, "/review", False, True, [0, 0, 80, 30], []])
        with self.assertRaises(ValueError):
            review.check_ui("baseline", 1, nodes)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 12 or result.skipped or result.expectedFailures:
        raise SystemExit(1)
    print("Request review controls passed")
