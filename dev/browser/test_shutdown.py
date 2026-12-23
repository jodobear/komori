"""Offline controls for pending workspace shutdown evidence."""
import copy
import unittest

import shutdown
import trial


def receipt(action):
    case = f"author-{action}"
    record = {
        "case": case, "action": action, "client": 12, "kwin": 5, "renderer": 16,
        "owner": {"pid": 11, "parent": 15, "helper": "bwrap", "reaped": [[15, 0], [17, 0]],
                  "exited": 90},
        "shutdown_targets": [[12, 11], [12, 11]], "adopted": [],
        "display": "koodu-test", "network": [[1, "lo"]],
        "engine": [2, 54, 3, True, False, False], "focus": [[[12, True]]] * 10,
        "gtk_samples": [[12, 10, 3]] * 3, "web_samples": [[16, 10, 3]],
        "hits": [["/start", None], ["/control", "control=1"], ["/pending", "control=1"]],
        "port_times": [], "control": 12345, "accepted": [12345],
        "stops": [f"stop {action}"] * 2, "status": 0, "children": 0,
        "pending_disconnected": True,
        "timeline": dict(pending=5, inspected=10, armed=15, stop=20, dispatched=25, ack=30,
                         repeat=40, stop_again=50, dispatched_again=55, ack_again=60,
                         retired=70, disconnect=80),
    }
    log = [
        "KSESSION admitted 1", "KSESSION open 1", "KSESSION expired", "KSTOP peer-pending 5",
        "KPAINT /tmp/demo-1.png Saved start_us=1 end_us=2", "KFILES 1 []",
        "KSTOP inspected", "KSTOP inspection-seen 10",
        "KSTOP owner armed 11 5000000000 15",
        f"KSTOP intent {action} 1 12 11 20",
        f"KSTOP dispatched {action} 1 25",
        f"KSTOP live {action}", "KSESSION disconnect 1", f"KSTOP stale {action}",
        f"KSTOP ack {action} 1", f"KSTOP seen {action} 1 30",
        "KSTOP owner repeat 11 30 4999999970 40", f"KSTOP intent {action} 2 12 11 50",
        f"KSTOP dispatched {action} 2 55",
        f"KSTOP ack {action} 2", f"KSTOP seen {action} 2 60",
        "KFRAME release 7 11 0", "KSESSION stopped", "KSTOP retired 70",
        "KSTOP peer-disconnect 80", "KFRAME release 7 10 1", "KSTOP owner-exit 11 90 0",
        "KSTOP owner-reaped [[15, 0], [17, 0]]",
    ]
    event = {"close": "xdg_toplevel#40.close()", "quit": "wl_keyboard#18.key(9, 0, 16, 1)"}
    if action in event:
        log.insert(log.index(f"KSTOP live {action}"), event[action])
        log.insert(log.index(f"KSTOP ack {action} 2"), event[action])
    return record, log


class ShutdownTest(unittest.TestCase):
    def test_one_request_is_sufficient_only_in_the_single_stop_trials(self):
        for action in ("close", "quit", "interrupt"):
            record, log = receipt(action)
            case = record["case"] + "-once"
            record["case"] = case
            record["shutdown_targets"].pop()
            record["stops"].pop()
            record["focus"].pop()
            for key in shutdown.REPEAT_TIMES:
                del record["timeline"][key]
            del log[log.index("KSTOP owner repeat 11 30 4999999970 40"):log.index("KFRAME release 7 11 0")]
            trial.check(case, record)
            shutdown.check(case, record, log)
            with self.assertRaises(ValueError):
                shutdown.check(case.removesuffix("-once"), record, log)
            with self.assertRaises(ValueError):
                shutdown.check(case, record, log + [f"KSTOP ack {action} 2"])

    def test_each_intent_needs_native_ack_and_paired_witnesses(self):
        for action in ("close", "quit", "interrupt"):
            record, log = receipt(action)
            trial.check(record["case"], record)
            shutdown.check(record["case"], record, log)
            for index, event in enumerate(log):
                with self.subTest(action=action, missing=event), self.assertRaises(ValueError):
                    shutdown.check(record["case"], record, log[:index] + log[index + 1:])
                with self.subTest(action=action, repeated=event), self.assertRaises(ValueError):
                    shutdown.check(record["case"], record, log[:index] + [event] + log[index:])

    def test_shutdown_follows_live_preview_and_wayland_delivery(self):
        for action in ("close", "quit", "interrupt"):
            record, log = receipt(action)
            case = record["case"]
            for start in ("KSTOP peer-pending 5", "KSTOP inspected"):
                wrong = log.copy()
                first = wrong.index(start)
                last = wrong.index(f"KSTOP dispatched {action} 1 25") + 1
                block = wrong[first:last]
                del wrong[first:last]
                wrong[0:0] = block
                with self.subTest(action=action, start=start), self.assertRaises(ValueError):
                    shutdown.check(case, record, wrong)
            if action != "interrupt":
                delivery = log.pop(log.index(f"KSTOP live {action}") - 1)
                log.insert(log.index(f"KSTOP ack {action} 1"), delivery)
                with self.subTest(action=action), self.assertRaises(ValueError):
                    shutdown.check(case, record, log)

    def test_wrong_pid_parent_deadline_and_forced_exit(self):
        record, log = receipt("interrupt")
        case = record["case"]
        for change in (
            dict(shutdown_targets=[[16, 11], [12, 11]]),
            dict(shutdown_targets=[[12, 11], [12, 15]]),
            dict(timeline=dict(record["timeline"], disconnect=33)),
            dict(owner=dict(record["owner"], exited=5_000_000_016)),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                shutdown.check(case, dict(record, **change), log)
        for field, replacement in (
            ("4999999970", "5000000000"),
            ("intent interrupt 1 12 11", "intent interrupt 1 16 11"),
            ("intent interrupt 2 12 11", "intent interrupt 2 12 15"),
            ("owner-exit 11 90 0", "owner-exit 11 90 1"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                shutdown.check(case, record, [line.replace(field, replacement) for line in log])
        forced = copy.deepcopy(record)
        forced["owner"]["reaped"][0][1] = -9
        with self.assertRaises(ValueError):
            trial.check(case, forced)

    def test_release_and_repeat_match_the_observed_shutdown_interval(self):
        record, log = receipt("interrupt")
        case = record["case"]
        for row, after in (("KFRAME release 7 11 0", "KSTOP retired 70"),
                           ("KFRAME release 7 10 1", "KSTOP owner-exit 11 90 0")):
            wrong = log.copy()
            wrong.remove(row)
            wrong.insert(wrong.index(after) + 1, row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                shutdown.check(case, record, wrong)
        bad_clock = [line.replace("30 4999999970", "31 4999999969") for line in log]
        with self.assertRaises(ValueError):
            shutdown.check(case, record, bad_clock)
        late = dict(record, owner=dict(record["owner"], exited=5_000_000_011))
        late_log = [line.replace("11 90 0", "11 5000000011 0") for line in log]
        with self.assertRaises(ValueError):
            shutdown.check(case, late, late_log)

    def test_ack_without_request_or_dispatch_and_late_delivery(self):
        record, log = receipt("close")
        case = record["case"]
        wrong = log.copy()
        close = wrong.pop(wrong.index("xdg_toplevel#40.close()"))
        wrong.insert(wrong.index("KSTOP seen close 1 30"), close)
        with self.assertRaises(ValueError):
            shutdown.check(case, record, wrong)
        # The signed frame's held completion may report a discard only.
        observed = ["policy", "open-1", "bind-1", "observed-1", "invalidate-1", "close-1",
                    "remove-1", "late-discard"]
        native = [
            "KFRAME init", "KFRAME window 7 10 1", "KFRAME window 7 11 0", "KFRAME watch 11",
            "KFRAME namespace 11",
            "KFRAME read 11 module code@about:srcdoc:2375:19 "
            "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034",
            "KFRAME message 1", "KFRAME gate 11 observed", "KFRAME release 7 11 0",
            "KFRAME release 7 10 1",
        ]
        trial.binding.check(case, observed, native)
        with self.assertRaisesRegex(ValueError, "binding observation mismatch"):
            trial.binding.check(case, observed[:-1] + ["fresh-delivery"], native)
        for release in native[-2:]:
            with self.subTest(release=release), self.assertRaises(ValueError):
                trial.binding.check(case, observed, [row for row in native if row != release])


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 6 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete shutdown controls")
    print("Shutdown controls passed")
