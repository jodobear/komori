"""Offline challenges to the containment checker. No browser runs here."""
import unittest

from containment import CASES, check


READY = dict(generation=1, hello=1, first=1, verdict="ready", closed=1, removed=True, contexts=0)
REFUSED = dict(READY, verdict="blank-createElement-refused")
CREATED = dict(READY, verdict="blank-created", contexts=1)
PARTIAL = dict(READY, verdict="locks-missing", first=0)
FAILED = dict(PARTIAL, verdict="namespace-missing", hello=0, closed=0)
SECOND = dict(READY, generation=2)

HOST = ["KFRAME init", "KFRAME window 7 10 1"]
END = ["KFRAME release 7 10 1"]
DIRECT = ["KFRAME window 7 11 0"]
RELEASE = ["KFRAME release 7 11 0"]
EXTRA = ["KFRAME window 7 12 0", "KFRAME release 7 12 0"]
ARMED = ["KFRAME marker 11 armed-1", "KFRAME marker 11 first-1"]
CONTROL = ["KFRAME marker 11 control-1", "KFRAME marker 11 first-1"]
FAILURE = ["KFRAME marker 11 failed-1"]
NEXT = ["KFRAME window 7 13 0", "KFRAME marker 13 armed-2",
        "KFRAME marker 13 first-2", "KFRAME release 7 13 0"]


def trace(markers, extra=()):
    return HOST + DIRECT + markers + list(extra) + RELEASE + END


def replacement_trace(markers, second=NEXT):
    return HOST + DIRECT + markers + RELEASE + second + END


SHELL = dict(generation=1, hello=1, first=1, wire=2, ready=2, auto=1, sent=1,
             init=1, waiting=True, early=1, late=1,
             drained=True, closed=1, revoked=1, contexts=0, removed=True)
SHELL_ROWS = [SHELL, dict(SHELL, generation=2, auto=0, sent=0, init=0, early=0, late=0), dict(SHELL, generation=3)]
SHELL_TRACE = replacement_trace(ARMED, NEXT + [
    "KFRAME window 7 14 0", "KFRAME marker 14 armed-3",
    "KFRAME marker 14 first-3", "KFRAME release 7 14 0",
])


class ContainmentTest(unittest.TestCase):
    def test_matrix(self):
        cases = {
            "stage-ready": ([dict(READY, verdict="completed")], trace(
                [ARMED[0], ARMED[1] + " 3570f9731b98b4500f99806a9e291cac6ab4423bec1006cd41cf357216145d6e"])),
            "stage-missing": ([dict(FAILED, verdict="no-bootstrap")], trace(FAILURE)),
            "stage-frame": ([dict(PARTIAL, verdict="no-frame-lock")], trace(FAILURE)),
            "stage-partial": ([dict(PARTIAL, verdict="incomplete-frame-lock")], trace(FAILURE)),
            "stage-hint": ([dict(PARTIAL, verdict="no-hint-lock")], trace(FAILURE)),
            "guard-shell": (SHELL_ROWS, SHELL_TRACE),
            "guard-transport": ([READY], trace(ARMED)),
            "guard-static": ([dict(FAILED, verdict="static-refused", removed=None)], HOST + END),
            "control-transport": ([READY], trace(CONTROL)),
            "control-static": ([dict(CREATED, verdict="static-created")], trace(CONTROL, EXTRA)),
            "guard-install-failure": ([FAILED], trace(FAILURE)),
            "guard-reload": ([READY, SECOND], replacement_trace(ARMED)),
            "guard-partial": ([PARTIAL], trace(FAILURE)),
            "guard-recover": ([PARTIAL, SECOND], replacement_trace(FAILURE)),
        }
        for name in ("blank", "inline", "transient", "markup"):
            op = "innerHTML" if name == "markup" else "createElement"
            refusal = dict(READY, verdict=f"{name}-{op}-refused")
            cases["guard-" + name] = ([refusal], trace(ARMED))
            row = dict(CREATED, verdict=name+"-created", contexts=int(name != "transient"))
            cases["control-" + name] = ([row], trace(CONTROL, EXTRA))
        self.assertCountEqual(CASES, cases.keys())
        with self.assertRaises(ValueError):
            check("stage-ready", [dict(READY, verdict="completed")], trace(ARMED))
        # Same signed module, previous lab entry event.
        previous = "dcaebb08f25d8670430d0936954657363925ae87004d66045dfdebb865b9f601"
        with self.assertRaisesRegex(ValueError, "unexpected containment marker"):
            check("stage-ready", cases["stage-ready"][0], trace([ARMED[0], ARMED[1] + " " + previous]))
        for case, (rows, lines) in cases.items():
            check(case, rows, lines)
            for index, line in enumerate(lines):
                for copies in (0, 2):
                    altered = lines[:index] + [line] * copies + lines[index + 1:]
                    with self.subTest(case=case, line=line, copies=copies), self.assertRaises(ValueError):
                        check(case, rows, altered)
        with self.assertRaises(ValueError):
            check("guard-reload", [READY, SECOND], HOST + DIRECT + ARMED + NEXT + RELEASE + END)
        with self.assertRaises(ValueError):
            check("control-static", [dict(CREATED, verdict="static-created")], trace(EXTRA + CONTROL))
        with self.assertRaises(ValueError):
            check("guard-static", [dict(FAILED, verdict="static-refused")], HOST + END)

    def test_shell(self):
        for index, bad in (
            (0, dict(wire=1)), (0, dict(waiting=False)), (1, dict(sent=1)), (2, dict(sent=2)),
            (0, dict(ready=1)), (0, dict(auto=0)), (0, dict(init=2)), (0, dict(early=2, late=0)),
            (0, dict(early=0, late=2)), (1, dict(init=1)), (1, dict(auto=1)), (1, dict(early=1)),
            (1, dict(late=1)), (1, dict(closed=0)),
            (2, dict(ready=3)), (2, dict(drained=1)), (2, dict(revoked=0)), (2, dict(relay=True)),
        ):
            rows = SHELL_ROWS.copy()
            rows[index] = dict(rows[index], **bad)
            with self.subTest(index=index, bad=bad), self.assertRaises(ValueError):
                check("guard-shell", rows, SHELL_TRACE)

    def test_observations(self):
        lines = replacement_trace(FAILURE)
        for rows in ([], [SECOND], [PARTIAL, PARTIAL], [SECOND, PARTIAL], [FAILED, SECOND],
                     [READY, SECOND], [PARTIAL, SECOND, SECOND], [PARTIAL, dict(SECOND, extra=1)]):
            with self.assertRaises(ValueError):
                check("guard-recover", rows, lines)
        with self.assertRaises(ValueError):
            check("guard-partial", [dict(PARTIAL, verdict="namespace-missing")], trace(FAILURE))
        with self.assertRaises(ValueError):
            check("guard-markup", [dict(REFUSED, verdict="markup-createElement-refused")], trace(ARMED))
        for key, value in READY.items():
            missing = READY.copy()
            del missing[key]
            with self.assertRaises(ValueError):
                check("guard-transport", [missing], trace(ARMED))
            if type(value) is int:
                wrong = (1 - value, bool(value), float(value))
            else:
                wrong = (False, 1) if key == "removed" else ("created", None)
            for replacement in wrong:
                with self.subTest(key=key, value=replacement), self.assertRaises(ValueError):
                    check("guard-transport", [dict(READY, **{key: replacement})], trace(ARMED))
        with self.assertRaises(ValueError):
            check("control-transient", [CREATED], trace(CONTROL, EXTRA))
        with self.assertRaises(ValueError):
            check("unknown", [READY], trace(ARMED))

    def test_native_order_and_identity(self):
        valid = trace(CONTROL, EXTRA)
        for lines in (
            [line.replace("marker 11", "marker 12") for line in valid],
            trace(CONTROL), trace(ARMED, EXTRA), trace(CONTROL[::-1], EXTRA),
            trace(CONTROL[:1] + EXTRA + CONTROL[1:]), trace(CONTROL, EXTRA[::-1]),
            HOST + CONTROL + DIRECT + EXTRA + RELEASE + END,
            HOST + DIRECT + RELEASE + CONTROL + EXTRA + END,
            HOST + DIRECT + CONTROL + RELEASE + EXTRA + END,
            [line.replace("7 12", "8 12") for line in valid],
            [line.replace("7 12", "7 11") for line in valid],
            [line.replace("12 0", "12 1") for line in valid],
            [line.replace("10 1", "10 0") for line in valid],
            [line.replace("release 7 12 0", "release 7 12 1") for line in valid],
            [line.replace("7 12", "7 0") for line in valid],
        ):
            with self.subTest(lines=lines), self.assertRaises(ValueError):
                check("control-blank", [CREATED], lines)
        for lines in (HOST + DIRECT + END + ARMED + RELEASE, trace(ARMED[:1]), HOST + DIRECT + ARMED[:1] + RELEASE + ARMED[1:] + END):
            with self.assertRaises(ValueError):
                check("guard-transport", [READY], lines)
        with self.assertRaises(ValueError):
            check("guard-blank", [REFUSED], trace(ARMED, EXTRA))
        with self.assertRaises(ValueError):
            check("guard-recover", [PARTIAL, SECOND], replacement_trace(FAILURE, NEXT[:1] + ARMED + NEXT[-1:]))


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 4 or result.skipped:
        raise SystemExit("incomplete containment controls")
    print("Containment controls passed")
