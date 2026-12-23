"""CI source isolation controls. Synthetic stages establish tooling behavior only."""
from pathlib import Path
import contextlib
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

DEV = Path(__file__).resolve().parent


class SourceIsolation(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='ci-source-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'caller'
        self.repo.mkdir()
        self.git(self.repo, 'init', '--initial-branch=master')
        self.git(self.repo, 'config', 'user.name', 'Test')
        self.git(self.repo, 'config', 'user.email', 'test@example.invalid')
        (self.repo / 'input').write_text('original\n')
        (self.repo / '.gitignore').write_text('ignored-marker\n')
        self.git(self.repo, 'add', '.')
        self.git(self.repo, 'commit', '-m', 'Committed source')
        self.head = self.git(self.repo, 'rev-parse', 'HEAD')
        self.ci = runpy.run_path(str(DEV / 'ci'))
        self.namespace = self.ci['main'].__globals__
        self.namespace['ROOT'] = self.repo
        self.scratch = self.base / 'scratch'
        self.dest = self.base / 'evidence'
        self.scratch.mkdir()
        self.dest.mkdir()
        prior = Path.cwd()
        self.addCleanup(os.chdir, prior)
        os.chdir(self.repo)

    def git(self, repo, *args):
        return subprocess.check_output(['git', '-C', str(repo), *args], text=True,
                                       stderr=subprocess.DEVNULL).strip()

    def checkout(self):
        return self.ci['frozen_checkout'](self.head, self.scratch, self.dest)

    def test_hosted_checkout_requires_exact_clean_source(self):
        def check(revision):
            with patch.object(sys, 'argv', ['dev/ci', '--check-source', revision]):
                self.ci['main']()
        check(self.head)
        with self.assertRaises(SystemExit):
            check('0' * 40)
        for name in ('input', 'ignored-marker', 'untracked'):
            path = self.repo / name
            original = path.read_bytes() if path.exists() else None
            path.write_text('changed')
            with self.subTest(name=name), self.assertRaises(SystemExit):
                check(self.head)
            if original is None:
                path.unlink()
            else:
                path.write_bytes(original)
        check(self.head)

    def test_caller_edit_and_new_commit_do_not_mix_stage_inputs(self):
        self.run_pipeline('caller')
        self.assertEqual((self.dest / 'passed').read_text(), self.head + '\n')
        self.ci['verify'](self.dest, self.head)
        self.assertNotEqual(self.git(self.repo, 'rev-parse', 'HEAD'), self.head)
        self.assertEqual((self.repo / 'input').read_text(), 'replacement\n')
        self.assertEqual((self.repo / 'untracked').read_text(), 'keep this work\n')
        self.assertFalse((self.scratch / 'source').exists())
        self.assertEqual(Path.cwd(), self.repo)

    def test_main_keeps_pinned_source_when_caller_moves_during_gate(self):
        self.run_pipeline('caller', use_main=True)
        self.assertEqual(self.main_observations, ['original\n'] * 5)
        self.assertEqual((self.dest / 'passed').read_text(), self.head + '\n')
        self.ci['verify'](self.dest, self.head)
        self.assertNotEqual(self.git(self.repo, 'rev-parse', 'HEAD'), self.head)
        self.assertFalse((self.scratch / 'source').exists())

    def test_dirty_snapshot_refuses_receipt_and_preserves_changed_source(self):
        with self.assertRaisesRegex(SystemExit, 'clean committed checkout'):
            self.run_pipeline('dirty')
        self.assertFalse((self.dest / 'passed').exists())
        self.assertFalse((self.dest / 'SHA256SUMS').exists())
        self.assertEqual((self.dest / 'source-changed/input').read_text(), 'tampered\n')
        self.assertEqual((self.repo / 'input').read_text(), 'original\n')

    def test_committed_snapshot_change_refuses_receipt_and_is_preserved(self):
        with self.assertRaisesRegex(SystemExit, 'checkout changed during local CI'):
            self.run_pipeline('commit')
        self.assertFalse((self.dest / 'passed').exists())
        self.assertFalse((self.dest / 'SHA256SUMS').exists())
        retained = self.dest / 'source-changed'
        self.assertTrue(retained.is_dir(), 'changed committed source was deleted')
        self.assertNotEqual(self.git(retained, 'rev-parse', 'HEAD'), self.head)
        self.assertEqual((retained / 'input').read_text(), 'tampered\n')

    def test_dirty_initial_checkout_refuses_before_clone_or_stage(self):
        (self.repo / 'input').write_text('uncommitted\n')
        with patch.dict(self.namespace, frozen_checkout=lambda *args: self.fail('cloned dirty source')):
            with patch.object(sys, 'argv', ['ci']):
                with self.assertRaisesRegex(SystemExit, 'clean committed checkout'):
                    self.ci['main']()
        self.assertFalse(any(self.scratch.iterdir()))
        self.assertFalse(any(self.dest.iterdir()))

    def test_source_object_retirement_cannot_break_clone(self):
        with self.checkout():
            source_object = self.repo / '.git/objects' / self.head[:2] / self.head[2:]
            snapshot_object = Path('.git/objects') / self.head[:2] / self.head[2:]
            self.assertNotEqual(source_object.stat().st_ino, snapshot_object.stat().st_ino)
            self.assertFalse(Path('.git/objects/info/alternates').exists())
            (self.repo / 'input').write_text('replacement\n')
            self.git(self.repo, 'add', '.')
            self.git(self.repo, 'commit', '--amend', '-m', 'Replace caller head')
            self.git(self.repo, 'reflog', 'expire', '--expire=now', '--all')
            self.git(self.repo, 'prune', '--expire=now')
            self.assertEqual(self.git(Path.cwd(), 'show', self.head + ':input'), 'original')
            self.assertEqual(self.ci['revision'](), self.head)

    def test_interrupt_cleans_clean_clone_and_restores_caller(self):
        with self.assertRaises(SystemExit):
            with self.checkout():
                raise SystemExit(130)
        self.assertEqual(Path.cwd(), self.repo)
        self.assertFalse((self.scratch / 'source').exists())
        self.assertFalse((self.dest / 'source-changed').exists())

    def test_borrowed_source_objects_are_copied_before_upstream_retirement(self):
        borrower = self.base / 'borrower'
        subprocess.run(['git', 'clone', '--shared', '--quiet', str(self.repo), str(borrower)],
                       check=True)
        self.namespace['ROOT'] = borrower
        with self.checkout():
            self.assertFalse(Path('.git/objects/info/alternates').exists())
            (self.repo / 'input').write_text('replacement\n')
            self.git(self.repo, 'add', '.')
            self.git(self.repo, 'commit', '--amend', '-m', 'Retire upstream source')
            self.git(self.repo, 'reflog', 'expire', '--expire=now', '--all')
            self.git(self.repo, 'prune', '--expire=now')
            self.assertEqual(self.git(Path.cwd(), 'show', self.head + ':input'), 'original')

    def test_ignored_observations_survive_cleanup(self):
        with self.checkout():
            Path('ignored-marker').write_text('required observation\n')
        self.assertEqual((self.dest / 'source-changed/ignored-marker').read_text(),
                         'required observation\n')

    def test_ignored_stage_changes_refuse_receipt_and_preserve_source(self):
        with self.assertRaisesRegex(SystemExit, 'clean committed checkout'):
            self.run_pipeline('ignored')
        self.assertFalse((self.dest / 'passed').exists())
        self.assertEqual((self.dest / 'source-changed/ignored-marker').read_text(), 'keep\n')

    def run_pipeline(self, fault, use_main=False):
        stage = self.ci['stage']
        self.main_observations = []

        def validate(name, log):
            self.assertEqual(log, 'synthetic source control\n')

        def produce(dest, name, command, env):
            if use_main:
                self.main_observations.append(Path('input').read_text())
            # Actual main stage/receipt machinery, synthetic producers only.
            script = '''from pathlib import Path
import subprocess,sys
caller=Path(sys.argv[1]); stage=sys.argv[2]; fault=sys.argv[3]
if sys.argv[4] == 'assert': assert Path('input').read_text() == 'original\\n'
if stage == 'gate':
    if fault == 'caller':
        (caller/'input').write_text('replacement\\n')
        subprocess.run(['git','-C',str(caller),'add','.'],check=True,stdout=subprocess.DEVNULL)
        subprocess.run(['git','-C',str(caller),'commit','--amend','-m','Replacement source'],check=True,stdout=subprocess.DEVNULL)
        if sys.argv[4] == 'assert': (caller/'untracked').write_text('keep this work\\n')
    elif fault == 'ignored':
        Path('ignored-marker').write_text('keep\\n')
    else:
        Path('input').write_text('tampered\\n')
        if fault == 'commit':
            subprocess.run(['git','add','.'],check=True,stdout=subprocess.DEVNULL)
            subprocess.run(['git','-c','user.name=Test','-c','user.email=test@example.invalid','commit','--amend','-m','Changed snapshot'],check=True,stdout=subprocess.DEVNULL)
print('synthetic source control')
'''
            # Tamper discovered after release; do not let fixture's input assertion
            # replace the actual revision oracle intended for this control.
            if name != 'gate' and fault != 'caller':
                script = "print('synthetic source control')"
            return stage(dest, name, [sys.executable, '-c', script, str(self.repo), name, fault, 'observe' if use_main else 'assert'], env)

        env = dict(os.environ)
        with patch.dict(self.namespace, stage=produce, validate=validate, check_environment=lambda dest: None):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                if use_main:
                    with patch.object(sys, 'argv', ['ci']):
                        with patch.dict(os.environ, KOMORI_EVIDENCE_DIR=str(self.dest), CARGO_TARGET_DIR=str(self.base / 'target')):
                            with patch.object(self.namespace['tempfile'], 'mkdtemp', side_effect=[str(self.scratch), str(self.dest)]):
                                self.ci['main']()
                else:
                    with self.checkout():
                        self.ci['run_checks'](self.head, self.dest, self.base / 'target', env, False)


if __name__ == '__main__':
    unittest.main()
