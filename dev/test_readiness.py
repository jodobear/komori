"""Exercise prerequisite refusal before any build or comparison work."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

DEV = Path(__file__).resolve().parent


class Readiness(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="readiness-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.repo = self.root / "repo"
        (self.repo / "dev/admission").mkdir(parents=True)
        (self.repo / "desktop").mkdir()
        for name in ("readiness.py", "check-desktop", "check-kehto"):
            shutil.copyfile(DEV / name, self.repo / "dev" / name)
        lock = '[[package]]\nname="applecider"\nsource="git+fixture"\n'
        for name in ("Cargo.lock", "desktop/Cargo.lock"):
            (self.repo / name).write_text(lock)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.marker = self.root / "expensive-work"
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                        CARGO_TARGET_DIR=str(self.root / "target"),
                        PYTHONDONTWRITEBYTECODE="1", FIXTURE_MARKER=str(self.marker))
        self.executable("rustc", "import os,sys\n"
                        "if os.environ.get('RUST_FAIL'): raise SystemExit(1)\n"
                        "print('rustc 1.100.1 (fixture)')\n")
        self.executable("cargo", "import os,pathlib,sys\n"
                        "if '--version' in sys.argv: print('cargo 1.100.1 (fixture)')\n"
                        "else:\n pathlib.Path(os.environ['FIXTURE_MARKER']).touch()\n raise SystemExit(67)\n")
        self.executable("pkg-config", "import os,sys\n"
                        "if '--cflags' in sys.argv:\n"
                        " if os.environ.get('GTK_FAIL'):\n"
                        "  print('Package libpcre2-8 required by glib-2.0 not found',file=sys.stderr)\n"
                        "  raise SystemExit(1)\n"
                        " print('-Ifixture/include -Lfixture/lib -lgtk-4')\n")
        self.executable("node", "import json,os\n"
                        "print(json.dumps(dict(status=0,error='EPERM' if os.environ.get('NODE_FAIL') else None,"
                        "stdout='komori-ready',stderr='')))\n")
        self.executable("sha256sum", "import os,pathlib\n"
                        "pathlib.Path(os.environ['FIXTURE_MARKER']).touch()\nraise SystemExit(67)\n")

    def executable(self, name, body):
        path = self.bin / name
        path.write_text("#!" + sys.executable + "\n" + body)
        path.chmod(0o755)

    def run_check(self, name, **flags):
        command = (["bash", str(self.repo / "dev/check-desktop")] if name == "desktop"
                   else [sys.executable, str(self.repo / "dev/check-kehto"), str(self.root)])
        return subprocess.run(command, env=dict(self.env, **flags), text=True,
                              capture_output=True, timeout=10)

    def test_transitive_gtk_failure_stops_desktop_before_cargo(self):
        result = self.run_check("desktop", GTK_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("complete pkg-config compiler/linker flags", result.stderr)
        self.assertIn("libpcre2-8", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_rust_failure_stops_desktop_before_cargo(self):
        result = self.run_check("desktop", RUST_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Rust 1.100.1", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_valid_desktop_readiness_reaches_cargo_without_claiming_a_pass(self):
        result = self.run_check("desktop")
        self.assertEqual(result.returncode, 67, result.stderr)
        self.assertTrue(self.marker.exists())

    def test_node_error_with_zero_status_stops_kehto_before_comparison(self):
        result = self.run_check("kehto", NODE_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("approved environment", result.stderr)
        self.assertIn("child spawn refused", result.stderr)
        self.assertFalse(self.marker.exists())

    def test_valid_kehto_readiness_reaches_fixture_check_without_claiming_a_pass(self):
        result = self.run_check("kehto")
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("Environment not ready", result.stderr)
        self.assertTrue(self.marker.exists())

    def test_transitive_gtk_failure_stops_kehto_before_comparison(self):
        result = self.run_check("kehto", GTK_FAIL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("libpcre2-8", result.stderr)
        self.assertFalse(self.marker.exists())


if __name__ == "__main__":
    unittest.main()
