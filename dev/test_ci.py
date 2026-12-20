"""Challenge the local gate without running Cargo or trusting its selection."""
from pathlib import Path
import contextlib
import hashlib
import io
import runpy
import tempfile
import unittest

DEV = Path(__file__).resolve().parent
ci = runpy.run_path(str(DEV / "ci"))


class Gate(unittest.TestCase):
    def test_selection(self):
        workflow = (DEV.parent / ".github/workflows/grant-contract.yml").read_text()
        self.assertEqual(workflow.split("on:\n", 1)[1].split("permissions:", 1)[0], "  workflow_call:\n")
        expected = []
        for line in workflow.splitlines():
            if "run: python3 dev/mutate-host.py " in line:
                expected.extend(line.split("mutate-host.py ")[1].split())
        self.assertEqual(len(set(expected)), 17)
        self.assertEqual(expected, ci["FAULTS"])

    def test_missing_repeated_or_wrong_mutations(self):
        rows = [f"killed {name}: regression failed, clean control passed; evidence dir\n"
                for name in ci["FAULTS"]]
        check = ci["validate"]
        check("mutations", "".join(rows))
        for bad in (rows[:-1], rows + rows[:1], rows + ["test result: FAILED. 1 failed"], rows[1:] + rows[1:2], [], ["killed other:"]):
            with self.assertRaises(ValueError):
                check("mutations", "".join(bad))

    def test_no_empty_stages_or_skips(self):
        for name in ("native", "release", "desktop", "mutations"):
            with self.assertRaises(ValueError):
                ci["validate"](name, "")
        for bad in ("Ran 1 tests in 1s\nOK", "Ran 0 tests in 1s\nOK", "Ran 14 tests in 1s\nOK (skipped=1)"):
            with self.assertRaises(ValueError):
                ci["validate"]("release", bad)

    def test_all_stages_required_and_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            head = "a" * 40
            hashes = {}
            for name in ("release", "native", "desktop", "mutations"):
                log = dest / f"{name}.log"
                log.write_text(name)
                hashes[name] = hashlib.sha256(log.read_bytes()).hexdigest()
            for missing in hashes:
                subset = {k: v for k, v in hashes.items() if k != missing}
                with self.assertRaises(SystemExit):
                    ci["finish"](dest, head, subset)
                self.assertFalse((dest / "passed").exists())
            ci["finish"](dest, head, hashes)
            ci["verify"](dest, head)
            for name in ("passed", "SHA256SUMS", *(f"{s}.log" for s in hashes)):
                path = dest / name
                old = path.read_bytes()
                path.write_bytes(old[:-1])
                with self.assertRaises(SystemExit):
                    ci["verify"](dest, head)
                path.write_bytes(old)
            with self.assertRaises(SystemExit):
                ci["verify"](dest, "b" * 40)

    def test_late_failure_keeps_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ci["stage"](Path(tmp), "release", ["sh", "-c",
                    "printf 'Ran 14 tests in 1s\\nOK\\n'; exit 67"], {})
            self.assertIn("OK", (Path(tmp) / "release.log").read_text())


if __name__ == "__main__":
    unittest.main()
