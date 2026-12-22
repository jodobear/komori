"""Reject replay when shutdown evidence cannot establish ownership or timing."""
import copy
import unittest

from ownership import check


class OwnerTest(unittest.TestCase):
    def test_owned_exit(self):
        record = dict(client=11, renderer=15, adopted=[], timeline=dict(pending=1, stop=10, disconnect=20),
                      owner=dict(pid=10, parent=14, helper="bwrap", reaped=[[14, 0], [16, 0]], exited=25))
        check("bind-valid", record)
        for key, value in (("parent", 15), ("parent", 10), ("helper", "other"), ("pid", 11),
                           ("pid", 15), ("pid", True), ("exited", 9),
                           ("exited", 5_000_000_011), ("reaped", []), ("reaped", [[11, 0]]),
                           ("reaped", [[10, 0]]), ("reaped", [[15, 0], [15, 0]]),
                           ("reaped", [[15, False]]), ("reaped", [[16, 143]])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                check("bind-valid", dict(record, owner=dict(record["owner"], **{key: value})))
        with self.assertRaises(ValueError):
            check("bind-valid", dict(record, adopted=[[17, 0]]))
        with self.assertRaises(ValueError):
            check("bind-valid", dict(record, timeline=dict(record["timeline"], disconnect=60_000_000_010)))
        close = dict(record, timeline=dict(record["timeline"], close=1, pending=2))
        check("author-ready", close)
        for at in (False, 2, 3):
            with self.assertRaises(ValueError):
                check("author-ready", dict(close, timeline=dict(close["timeline"], close=at)))
        with self.assertRaises(ValueError):
            check("author-ready", dict(close, owner=dict(record["owner"], exited=5_000_000_002)))
        with self.assertRaises(ValueError):
            check("author-ready", dict(close, timeline=dict(close["timeline"], disconnect=5_000_000_002)))
        loss = copy.deepcopy(record)
        loss["owner"]["reaped"][0][1] = 143
        check("bind-death", loss)
        recovered = dict(loss, owner=dict(loss["owner"], sibling=17, sibling_parent=16))
        check("author-death", recovered)
        for reaped in ([[14, 143]], [[16, 0]], [[14, 0], [16, 143]], [[14, 143], [16, 143]]):
            with self.assertRaises(ValueError):
                check("author-death", dict(recovered, owner=dict(recovered["owner"], reaped=reaped)))
        for rows in ([[16, 0]], [[170, 0]], [[14, 143], [15, 0]]):
            with self.assertRaises(ValueError):
                check("bind-death", dict(loss, owner=dict(loss["owner"], reaped=rows)))
        wrong = copy.deepcopy(loss)
        wrong["owner"]["reaped"].reverse()
        wrong["owner"]["reaped"][0][1] = 143
        wrong["owner"]["reaped"][1][1] = 0
        with self.assertRaises(ValueError):
            check("bind-death", wrong)
        with self.assertRaises(ValueError):
            check("bind-death", record)
        loss["owner"]["reaped"][1][1] = 143
        with self.assertRaises(ValueError):
            check("bind-death", loss)

    def test_frozen_deadline(self):
        record = dict(client=11, renderer=15, adopted=[],
                      timeline=dict(pending=1, stop=500_000_010, disconnect=600_000_000),
                      owner=dict(pid=10, parent=14, helper="bwrap", reaped=[[14, 0]], exited=700_000_000,
                                 frozen=10, resumed=550_000_000))
        check("bind-suspend", record)
        pair = dict(record, owner=dict(record["owner"], sibling=17, sibling_parent=16,
                                       reaped=[[14, 0], [16, 0]]))
        check("author-suspend", pair)
        for change in (dict(sibling=15), dict(sibling_parent=14), dict(sibling=16),
                       dict(reaped=[[14, 0]]), dict(reaped=[[14, 0], [16, 143]])):
            with self.assertRaises(ValueError):
                check("author-suspend", dict(pair, owner=dict(pair["owner"], **change)))
        for key, value in (("frozen", 1), ("frozen", 11), ("resumed", 500_000_009),
                           ("resumed", 700_000_001)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check("bind-suspend", dict(record, owner=dict(record["owner"], **{key: value})))
        with self.assertRaises(ValueError):
            check("bind-valid", record)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 2 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete owner controls")
    print("Ownership controls passed")
