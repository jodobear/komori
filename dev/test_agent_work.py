"""Exercise cleanup against real files, Git worktrees and live child processes."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import signal
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

TOOL = Path(__file__).with_name("agent-work")


class AgentWork(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="agent-work-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "--initial-branch=master")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        (self.repo / "dev").mkdir()
        self.tool = self.repo / "dev/agent-work"
        shutil.copyfile(TOOL, self.tool)
        (self.repo / "tracked").write_text("original\n")
        self.git("add", ".")
        self.git("commit", "-m", "Initial fixture")
        self.env = dict(os.environ, KOMORI_AGENT_HOME=str(self.root / "home"),
                        PYTHONDONTWRITEBYTECODE="1")

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", "-C", str(cwd or self.repo), *args],
                                       text=True, stderr=subprocess.DEVNULL).strip()

    def call(self, *args, code=0):
        result = subprocess.run([sys.executable, str(self.tool), *args], env=self.env,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result

    def new(self, worktree=False):
        args = ["new", "case"] + (["--base", "HEAD"] if worktree else [])
        row = json.loads(self.call(*args).stdout)
        run = next((self.root / "home").glob("*/runs/" + row["run"]))
        return run

    def test_success_and_failure_remove_builds_keep_evidence(self):
        for expected in (0, 7):
            result = self.call("run", "once", "--", sys.executable, "-c",
                               "import os,pathlib,sys; "
                               "pathlib.Path(os.environ['CARGO_TARGET_DIR'],'artifact').touch(); "
                               "pathlib.Path(os.environ['TMPDIR'],'scratch').touch(); "
                               "print('actual command output'); sys.exit(" + str(expected) + ")",
                               code=expected)
            row = json.loads(result.stdout)
            run = Path(row["evidence"]).parent
            self.assertFalse((run / "target").exists())
            self.assertFalse((run / "tmp").exists())
            self.assertIn("actual command output", next((run / "evidence").glob("command-*.log")).read_text())
            receipt = json.loads(next((run / "evidence").glob("receipt-*.json")).read_text())
            self.assertEqual(receipt["exit_code"], expected)

    def test_exec_reuses_own_target_then_finish_removes_worktree(self):
        run = self.new(True)
        self.call("exec", run.name, "--", sys.executable, "-c",
                  "import pathlib,os; pathlib.Path(os.environ['CARGO_TARGET_DIR'],'saved').write_text('ok')")
        self.call("exec", run.name, "--", sys.executable, "-c",
                  "import pathlib,os; assert pathlib.Path(os.environ['CARGO_TARGET_DIR'],'saved').read_text()=='ok'")
        self.call("finish", run.name)
        self.assertFalse((run / "target").exists())
        self.assertFalse((run / "work").exists())
        self.assertNotIn(str(run / "work"), self.git("worktree", "list"))

    def test_dirty_and_untracked_work_survives(self):
        for name in ("tracked", "untracked"):
            run = self.new(True)
            (run / "work" / name).write_text("keep\n")
            row = json.loads(self.call("finish", run.name).stdout)
            self.assertEqual(row["phase"], "retained")
            self.assertEqual((run / "work" / name).read_text(), "keep\n")

    def test_ignored_evidence_survives(self):
        run = self.new(True)
        self.git("config", "core.excludesFile", str(self.root / "ignore"))
        (self.root / "ignore").write_text("evidence.txt\n")
        (run / "work/evidence.txt").write_text("keep")
        self.assertEqual(json.loads(self.call("finish", run.name).stdout)["phase"], "retained")

    def test_detached_undelivered_commit_survives(self):
        run = self.new(True)
        (run / "work/tracked").write_text("new commit\n")
        self.git("add", ".", cwd=run / "work")
        self.git("commit", "-m", "Undelivered", cwd=run / "work")
        commit = self.git("rev-parse", "HEAD", cwd=run / "work")
        self.call("finish", run.name)
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=run / "work"), commit)
        self.call("finish", run.name, "--delivered-to", "HEAD", code=2)
        self.assertTrue((run / "work").exists())

    def test_symlink_and_foreign_run_refused(self):
        run = self.new()
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "keep").touch()
        (run / "target").symlink_to(outside, target_is_directory=True)
        self.call("finish", run.name, code=2)
        self.assertTrue((outside / "keep").exists())
        self.call("finish", "../outside", code=2)
        state = json.loads((run / "owner.json").read_text())
        state["home"] = "foreign"
        (run / "owner.json").write_text(json.dumps(state))
        self.call("finish", run.name, code=2)

    def test_sweep_dry_run_then_apply(self):
        run = self.new()
        (run / "target").mkdir()
        (run / "target/artifact").touch()
        self.call("sweep", "--older-than-hours", "0")
        self.assertTrue((run / "target/artifact").exists())
        self.call("sweep", "--older-than-hours", "0", "--apply", "--run", run.name)
        self.assertFalse((run / "target").exists())

    def test_sweep_requires_selection_and_preserves_other_runs_and_shared_seed(self):
        mine = self.new()
        other = self.new()
        for run in (mine, other):
            (run / "target").mkdir()
            (run / "target/keep").touch()
        seed = mine.parent.parent / "seeds" / ("b" * 64)
        seed.mkdir()
        (seed / "complete").touch()
        os.utime(seed / "complete", (0, 0))
        self.call("sweep", "--older-than-hours", "0", "--apply", code=2)
        self.assertTrue((mine / "target/keep").exists())
        self.call("sweep", "--older-than-hours", "0", "--apply", "--run", mine.name)
        self.assertFalse((mine / "target").exists())
        self.assertTrue((other / "target/keep").exists())
        self.assertTrue(seed.exists())

    def test_dependency_copy_reuses_seed_without_writable_hardlinks(self):
        module = runpy.run_path(str(self.tool))
        run = self.new()
        base = run.parent.parent
        env = module["environment"](run)
        builds = []

        def build(command, repo, env, log, descriptors):
            builds.append(command)
            target = Path(env["CARGO_TARGET_DIR"])
            target.mkdir()
            (target / "dependency").write_text("cached")
            return 0

        fn = module["seed"]
        with patch.dict(fn.__globals__, seed_key=lambda *a: "a" * 64, supervised=build):
            with module["lock"](run / "lock") as owner:
                fn(base, self.repo, run, env, owner.fileno())
            second = self.new()
            env2 = module["environment"](second)
            with module["lock"](second / "lock") as owner:
                fn(base, self.repo, second, env2, owner.fileno())
        self.assertEqual(len(builds), 1)
        self.assertNotIn("komori", builds[0])
        source = base / "seeds" / ("a" * 64) / "target/dependency"
        self.assertNotEqual(source.stat().st_ino, (second / "target/dependency").stat().st_ino)
        (second / "target/dependency").write_text("changed")
        self.assertEqual(source.read_text(), "cached")
        self.assertEqual((run / "target/dependency").read_text(), "cached")

    def test_seed_key_changes_with_flags_lock_and_compiler(self):
        module = runpy.run_path(str(self.tool))
        fn = module["seed_key"]
        (self.repo / "Cargo.toml").write_text("manifest")
        with patch.object(subprocess, "check_output", return_value=b"compiler-one"):
            original = fn(self.repo, {"CARGO_TARGET_DIR": "a"})
            self.assertEqual(original, fn(self.repo, {"CARGO_TARGET_DIR": "b"}))
            self.assertNotEqual(original, fn(self.repo, {"RUSTFLAGS": "-C opt-level=1"}))
            (self.repo / "Cargo.lock").write_text("new lock")
            self.assertNotEqual(original, fn(self.repo, {}))
            (self.repo / "Cargo.lock").unlink()
        with patch.object(subprocess, "check_output", return_value=b"compiler-two"):
            self.assertNotEqual(original, fn(self.repo, {}))

    def test_sweep_reloads_state_after_acquiring_lock(self):
        run = self.new()
        (run / "target").mkdir()
        (run / "target/keep").write_text("fresh command output")
        module = runpy.run_path(str(self.tool))
        state = json.loads((run / "owner.json").read_text())
        state["updated"] = 0
        (run / "owner.json").write_text(json.dumps(state))
        original = module["lock"]

        @contextlib.contextmanager
        def race(path):
            with original(path) as owner:
                if path == run / "lock":
                    fresh = json.loads((run / "owner.json").read_text())
                    fresh["updated"] = time.time()
                    (run / "owner.json").write_text(json.dumps(fresh))
                yield owner

        fn = module["main"]
        with patch.dict(fn.__globals__, ROOT=self.repo, lock=race):
            with patch.dict(os.environ, self.env):
                with patch.object(sys, "argv", [str(self.tool), "sweep", "--apply", "--run", run.name]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        fn()
        self.assertEqual((run / "target/keep").read_text(), "fresh command output")

    def test_check_evidence_survives_disposable_run(self):
        check = self.repo / "dev/check"
        shutil.copyfile(TOOL.with_name("check"), check)
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        cargo = fake_bin / "cargo"
        cargo.write_text("#!/bin/sh\nprintf 'test observed ... ok\\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\\n'\n")
        cargo.chmod(0o755)
        self.env["PATH"] = str(fake_bin) + os.pathsep + self.env["PATH"]
        result = self.call("run", "check", "--", "bash", str(check), "lib", "observed")
        run = Path(json.loads(result.stdout)["evidence"]).parent
        detail = next((run / "evidence").glob("check.*/focused.log"))
        self.assertIn("1 passed", detail.read_text())
        self.assertFalse((run / "tmp").exists())

    def test_ci_evidence_survives_disposable_run(self):
        ci = self.repo / "dev/ci"
        shutil.copyfile(TOOL.with_name("ci"), ci)
        rows = runpy.run_path(str(TOOL.with_name("test_ci.py")))["CONTROL_ROWS"]
        controls = self.repo / "dev/check-u1"
        controls.write_text("#!/bin/sh\ncat <<'ROWS'\n" + "\n".join(rows) + "\nROWS\n"
                            'touch "$TMPDIR/scratch-marker" "$CARGO_TARGET_DIR/build-marker"\n')
        gate = self.repo / "dev/test_ci.py"
        for exit_code in (0, 67):
            gate.write_text("print('Ran 10 tests in 0.1s\\nOK')\n"
                            f"raise SystemExit({exit_code})\n")
            self.git("add", ".")
            self.git("commit", "-m", f"CI retention fixture {exit_code}")
            result = self.call("run", "ci", "--", sys.executable, str(ci), "--controls",
                               code=0 if exit_code == 0 else 1)
            run = Path(json.loads(result.stdout)["evidence"]).parent
            retained = list((run / "evidence").glob("komori-ci-*"))
            self.assertEqual(len(retained), 1, "CI logs lost during wrapper cleanup")
            self.assertIn("Ran 10 tests", (retained[0] / "gate.log").read_text())
            self.assertEqual((retained[0] / "controls.log").exists(), exit_code == 0)
            self.assertFalse((retained[0] / "passed").exists())
            self.assertFalse((retained[0] / "SHA256SUMS").exists())
            self.assertFalse(list(retained[0].rglob("*-marker")))
            self.assertFalse((run / "tmp").exists())
            self.assertFalse((run / "target").exists())

    def test_full_ci_receipt_and_late_failure_survive_disposable_run(self):
        ci = self.repo / "dev/ci"
        shutil.copyfile(TOOL.with_name("ci"), ci)
        runner = self.repo / "retention.py"
        runner.write_text('''import os, pathlib, runpy, sys
ci = runpy.run_path('dev/ci')
namespace = ci['main'].__globals__
stage = ci['stage']
failure = sys.argv.pop()
# Synthetic producers exercise retention only, never product validation.
def validate(name, log):
    if log != 'retention observation\\n':
        raise ValueError('unexpected retention fixture output')
namespace['validate'] = validate
namespace['check_environment'] = lambda dest: None
def produce(dest, name, command, env):
    code = ("import os,pathlib; print('retention observation'); "
            "pathlib.Path(os.environ['TMPDIR'],'scratch-marker').touch(); "
            "p=pathlib.Path(os.environ['CARGO_TARGET_DIR']); "
            "p.mkdir(parents=True,exist_ok=True); (p/'build-marker').touch(); "
            + ('raise SystemExit(67)' if name == failure else ''))
    return stage(dest, name, [sys.executable, '-c', code], env)
namespace['stage'] = produce
ci['main']()
''')
        self.git("add", ".")
        self.git("commit", "-m", "Synthetic CI retention producers")
        for failure in ("none", "desktop"):
            result = self.call("run", "ci-full", "--", sys.executable, str(runner), failure,
                               code=0 if failure == "none" else 1)
            run = Path(json.loads(result.stdout)["evidence"]).parent
            retained = list((run / "evidence").glob("komori-ci-*"))
            self.assertEqual(len(retained), 1)
            dest = retained[0]
            expected = ("gate", "release", "native", "desktop")
            if failure == "none":
                expected += ("mutations",)
            self.assertEqual(sorted(p.name for p in dest.glob("*.log")),
                             sorted([*(name + ".log" for name in expected), "source.log"]))
            for name in expected:
                self.assertEqual((dest / (name + ".log")).read_text(), "retention observation\n")
            if failure == "none":
                verified = subprocess.run([sys.executable, str(ci), "--verify", str(dest)],
                                          cwd=self.repo, env=self.env, text=True, capture_output=True)
                self.assertEqual(verified.returncode, 0, verified.stderr)
                self.assertIn(self.git("rev-parse", "HEAD"), verified.stdout)
            else:
                self.assertFalse((dest / "passed").exists())
                self.assertFalse((dest / "SHA256SUMS").exists())
            self.assertFalse(list(dest.rglob("*-marker")))
            self.assertFalse((run / "tmp").exists())
            self.assertFalse((run / "target").exists())

    def test_seed_eviction_obeys_live_lock(self):
        run = self.new()
        base = run.parent.parent
        seed = base / "seeds" / ("a" * 64)
        seed.mkdir()
        (seed / "complete").touch()
        module = runpy.run_path(str(self.tool))
        with module["lock"](base / "seeds.lock"):
            self.call("prune-seeds", "--older-than-days", "0", "--apply")
            self.assertTrue(seed.exists())
        self.call("prune-seeds", "--older-than-days", "0")
        self.assertTrue(seed.exists())
        self.call("prune-seeds", "--older-than-days", "0", "--apply")
        self.assertFalse(seed.exists())

    def test_live_lock_survives_killed_wrapper(self):
        run = self.new()
        ready = self.root / "ready"
        child = self.root / "child"
        command = [sys.executable, str(self.tool), "exec", run.name, "--", sys.executable, "-c",
                   "import os,pathlib,time; pathlib.Path(" + repr(str(child)) + ").write_text(str(os.getpid())); "
                   "pathlib.Path(" + repr(str(ready)) + ").touch(); time.sleep(30)"]
        process = subprocess.Popen(command, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(ready.exists())
        pid = int(child.read_text())
        self.addCleanup(lambda: self.kill_if_alive(pid))
        process.kill()
        process.wait()
        rows = json.loads(self.call("sweep", "--older-than-hours", "0", "--apply", "--run", run.name).stdout)
        self.assertTrue(any(r.get("action") == "skip" and "live owner" in r.get("reason", "") for r in rows))
        self.assertTrue((run / "target").exists())

    @staticmethod
    def kill_if_alive(pid):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def test_repeated_signal_reaps_term_ignoring_child(self):
        ready = self.root / "ready-pid"
        p = subprocess.Popen([sys.executable, str(self.tool), "run", "repeated", "--", sys.executable, "-c",
                              "import os,pathlib,signal,time; signal.signal(signal.SIGTERM,signal.SIG_IGN); "
                              "pathlib.Path(" + repr(str(ready)) + ").write_text(str(os.getpid())); time.sleep(30)"],
                             env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(lambda: p.poll() is None and p.kill())
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(ready.exists())
        child = int(ready.read_text())
        self.addCleanup(lambda: self.kill_if_alive(child))
        p.terminate()
        time.sleep(.025)
        p.terminate()
        stdout, stderr = p.communicate(timeout=5)
        self.assertEqual(p.returncode, 2, stderr)
        with self.assertRaises(ProcessLookupError):
            os.kill(child, 0)
        run = Path(json.loads(stdout)["evidence"]).parent
        self.assertFalse((run / "target").exists())

    def test_signal_cleans_target(self):
        ready = self.root / "ready"
        p = subprocess.Popen([sys.executable, str(self.tool), "run", "signal", "--", sys.executable, "-c",
                              "import pathlib,time; pathlib.Path(" + repr(str(ready)) + ").touch(); time.sleep(30)"],
                             env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.monotonic() + 5
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertTrue(ready.exists())
        p.terminate()
        stdout, stderr = p.communicate(timeout=5)
        self.assertEqual(p.returncode, 2, stderr)
        run = Path(json.loads(stdout)["evidence"]).parent
        self.assertFalse((run / "target").exists())
        receipt = json.loads(next((run / "evidence").glob("receipt-*.json")).read_text())
        self.assertIsNone(receipt["exit_code"])
        self.assertEqual(receipt["outcome"], "interrupted-or-setup-failed")


if __name__ == "__main__":
    unittest.main()
