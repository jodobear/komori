"""Challenge the private storage observations without launching WebKit."""
import copy
import unittest

from storage import check_storage


class StorageTest(unittest.TestCase):
    def test_restart(self):
        keys = [ch * 32 for ch in "abcd"]
        records = []
        for i, old in enumerate(["absent", "absent", "absent", keys[0]]):
            cookie = [f"lab={i}"]
            hits = [["/start", ["lab=0"] if i == 3 else []],
                    ["/before/" + old, cookie], ["/after/" + keys[i], cookie], ["/pending", cookie]]
            records.append(dict(marker=keys[i], hits=hits, local=["0" if i == 3 else None, str(i)]))
        check_storage(records)
        for i, pos, path in [
            (1, 1, "/before/" + keys[0]), (2, 1, "/before/" + keys[1]),
            (3, 1, "/before/absent"), (3, 1, "/before/" + keys[2]),
            (1, 2, "/after/" + keys[0]), (0, 1, "/error"), (2, 2, "/unobserved")
        ]:
            changed = copy.deepcopy(records)
            changed[i]["hits"][pos][0] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "IndexedDB"):
                check_storage(changed)
        for name, change in [
            ("missing", lambda r: r.pop()),
            ("reopen", lambda r: r[1]["hits"].pop(2)),
            ("marker", lambda r: r[1].update(marker=keys[0])),
            ("cookie", lambda r: r[3]["hits"][0][1].clear()),
            ("local", lambda r: r[2].update(local=["1", "2"])),
        ]:
            changed = copy.deepcopy(records)
            change(changed)
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_storage(changed)


if __name__ == "__main__":
    result = unittest.main(exit=False).result
    if not result.wasSuccessful() or result.testsRun != 1 or result.skipped or result.expectedFailures:
        raise SystemExit("incomplete storage controls")
    print("Storage controls passed")
