"""Challenge the private storage observations without launching WebKit."""
import copy
import unittest

from storage import check_storage


class StorageTest(unittest.TestCase):
    def test_restart(self):
        keys = [ch * 32 for ch in "abcd"]
        cache = [ch * 32 for ch in "0123"]
        http = [ch * 32 for ch in "45678"]
        records = []
        for i, old in enumerate(["absent", "absent", "absent", keys[0]]):
            cookie = [f"lab={i}"]
            hits = [["/start", ["lab=0"] if i == 3 else []],
                    ["/before/" + old, cookie], ["/after/" + keys[i], cookie],
                    ["/cache-before/" + (cache[0] if i == 3 else "absent"), cookie],
                    ["/cache-after/" + cache[i], cookie]]
            if i in (1, 2):
                served = http[1:3] if i == 1 else http[3:]
                hits.extend([["/resource", cookie], ["/http-first/" + served[0], cookie],
                             ["/resource", cookie], ["/http-repeat/" + served[1], cookie]])
            else:
                served = http[:1] if i == 0 else []
                if served:
                    hits.append(["/resource", cookie])
                hits.extend([["/http-first/" + http[0], cookie], ["/http-repeat/" + http[0], cookie]])
            hits.append(["/pending", cookie])
            records.append(dict(marker=keys[i], cache_marker=cache[i], hits=hits, served=served,
                                local=["0" if i == 3 else None, str(i)]))
        check_storage(records)
        for i, pos, path in [
            (1, 3, "/cache-before/" + cache[0]), (2, 3, "/cache-before/" + cache[1]),
            (3, 3, "/cache-before/absent"), (3, 3, "/cache-before/" + cache[2]),
            (1, 4, "/cache-after/" + keys[1]), (2, 4, "/cache-after/" + cache[0]),
            (3, 4, "/unobserved"), (0, 3, "/error"),
        ]:
            changed = copy.deepcopy(records)
            changed[i]["hits"][pos][0] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Cache Storage"):
                check_storage(changed)
        for i, pos, path in [
            (1, 1, "/before/" + keys[0]), (2, 1, "/before/" + keys[1]),
            (3, 1, "/before/absent"), (3, 1, "/before/" + keys[2]),
            (1, 2, "/after/" + keys[0]), (0, 1, "/error"), (2, 2, "/unobserved")
        ]:
            changed = copy.deepcopy(records)
            changed[i]["hits"][pos][0] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "IndexedDB"):
                check_storage(changed)
        for i, pos, path in [
            (0, 7, "/http-repeat/" + keys[0]), (1, 6, "/http-first/" + http[0]),
            (2, 6, "/http-first/" + http[1]), (2, 8, "/http-repeat/" + http[3]),
            (3, 5, "/http-first/" + http[-1]), (3, 6, "/unobserved"),
        ]:
            changed = copy.deepcopy(records)
            changed[i]["hits"][pos][0] = path
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "HTTP cache"):
                check_storage(changed)
        for name, change in [
            ("unexpected fetch", lambda r: r[3]["served"].append("9" * 32)),
            ("duplicate response", lambda r: r[1].update(served=[http[1], http[1]])),
            ("missing fetch", lambda r: r[2]["hits"].pop(7)),
            ("extra fetch", lambda r: r[3]["hits"].insert(5, ["/resource", ["lab=3"]])),
            ("missing", lambda r: r.pop()),
            ("reopen", lambda r: r[1]["hits"].pop(2)),
            ("marker", lambda r: r[1].update(marker=keys[0])),
            ("cache marker", lambda r: r[0].update(cache_marker=keys[0])),
            ("missing cache read", lambda r: r[1]["hits"].pop(4)),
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
