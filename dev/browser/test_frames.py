"""Offline controls for the fixed, single-page WebKit frame trial."""
import unittest

from frames import check


class FrameTest(unittest.TestCase):
    def test_ordered_native_events(self):
        start = ["KFRAME init", "KFRAME window 7 10 1", "KFRAME window 7 11 0"]
        child = ["KFRAME window 7 12 0", "KFRAME release 7 12 0"]
        end = ["KFRAME release 7 11 0", "KFRAME release 7 10 1"]
        baseline = start + end
        complete = start + child + end
        check("transport", baseline)
        for case in ("nested", "transient"):
            check(case, complete)
            for index in range(len(complete)):
                for copies in (0, 2):
                    altered = complete[:index] + [complete[index]] * copies + complete[index + 1:]
                    with self.subTest(case=case, index=index, copies=copies), self.assertRaises(ValueError):
                        check(case, altered)
            for bad in (baseline, start + child[::-1] + end, [],
                        [s.replace("7 12", "8 12") for s in complete],
                        [s.replace("7 12", "7 11") for s in complete],
                        [s.replace("12 0", "12 1") for s in complete]):
                with self.assertRaises(ValueError):
                    check(case, bad)
        with self.assertRaises(ValueError):
            check("transport", complete)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 1 or result.skipped:
        raise SystemExit("incomplete native frame controls")
    print("Native frame controls passed")
