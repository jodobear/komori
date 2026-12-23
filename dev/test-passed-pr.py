"""Check when CI may reuse a PR result. No network."""
import copy
from pathlib import Path
import runpy
import unittest

decide = runpy.run_path(str(Path(__file__).with_name("passed-pr")))["decide"]
MERGE, HEAD, BEFORE = "m" * 40, "h" * 40, "b" * 40


class PassedPr(unittest.TestCase):
    def setUp(self):
        self.lookup = {"name": "Look for a passing PR run", "conclusion": "skipped"}
        self.checks = [{"name": f"checks / {name}", "conclusion": "success"}
                       for name in ("checker-controls-only", "hosted-slice", "mutations", "offline-inspector")]
        self.association = {"number": 7, "base": {"ref": "master"}, "head": {"sha": HEAD}}
        self.data = {
            f"repos/o/r/compare/{BEFORE}...{MERGE}": {"files": [{"filename": "src/lib.rs"}]},
            f"repos/o/r/git/commits/{MERGE}": {"tree": {"sha": "same"}},
            f"repos/o/r/git/commits/{HEAD}": {"tree": {"sha": "same"}},
            f"repos/o/r/commits/{MERGE}/pulls": [
                {"number": 7, "merged_at": "now", "base": {"ref": "master"}, "head": {"sha": HEAD}}],
            f"repos/o/r/actions/workflows/ci.yml/runs?head_sha={HEAD}&event=pull_request": {
                "workflow_runs": [{"id": 1, "head_sha": HEAD, "conclusion": "success",
                                   "pull_requests": [self.association]}]},
            "repos/o/r/actions/runs/1/jobs?per_page=100": {
                "total_count": 5, "jobs": [self.lookup, *self.checks]},
        }
        self.files, _, self.head, self.pulls, self.runs, self.jobs = self.data

    def passed(self, data=None):
        return decide((data or self.data).__getitem__, "o/r", MERGE, BEFORE)[0]

    def test_identical_passing_pr_is_reused(self):
        self.assertTrue(self.passed())

    def test_any_doubt_runs_everything(self):
        run = self.data[self.runs]["workflow_runs"][0]
        pull = self.data[self.pulls][0]
        for path, value in [
            (self.head, {"tree": {"sha": "other"}}),
            (self.pulls, []),
            (self.pulls, [dict(pull, merged_at=None)]),
            (self.pulls, [dict(pull, base={"ref": "topic"})]),
            (self.runs, {"workflow_runs": []}),
            (self.runs, {"workflow_runs": [dict(run, conclusion=None)]}),
            (self.runs, {"workflow_runs": [dict(run, conclusion="failure"), run]}),
            (self.runs, {"workflow_runs": [dict(run, head_sha="x" * 40)]}),
            (self.files, {"files": [{"previous_filename": "Cargo.lock", "filename": "old.lock"}]}),
            (self.files, {"files": [{"previous_filename": ".github/workflows/ci.yml",
                                     "filename": "disabled.yml"}]}),
            (self.files, {"files": [{"filename": "Cargo.lock"}]}),
            (self.files, {"files": [{"filename": "sub/Cargo.toml"}]}),
            (self.files, {"files": [{"filename": ".github/workflows/ci.yml"}]}),
            (self.files, {"files": [{"filename": "src/lib.rs"}] * 300}),
        ]:
            with self.subTest(path=path, value=str(value)[:80]):
                data = copy.deepcopy(self.data)
                data[path] = value
                self.assertFalse(self.passed(data))

    def test_run_belongs_to_the_merged_pr(self):
        for associations in ([], [dict(self.association, number=42)],
                             [dict(self.association, base={"ref": "topic"})],
                             [dict(self.association, head={"sha": BEFORE})]):
            with self.subTest(associations=associations):
                self.data[self.runs]["workflow_runs"][0]["pull_requests"] = associations
                self.assertFalse(self.passed())

    def test_post_merge_run_keeps_the_called_workflow_ref(self):
        revision = "a" * 40
        path = f"repos/o/r/git/commits/{revision}"
        workflow = {"ref": "refs/pull/7/merge", "sha": revision,
                    "path": f"o/r/.github/workflows/grant-contract.yml@{revision}"}
        run = self.data[self.runs]["workflow_runs"][0]
        run.update(pull_requests=[], referenced_workflows=[workflow])
        parents = [{"sha": BEFORE}, {"sha": HEAD}]
        commit = {"sha": revision, "tree": {"sha": "same"}, "parents": parents}
        self.data[path] = commit
        self.assertTrue(self.passed())
        for refs in ([], [workflow, workflow], [dict(workflow, ref="refs/pull/42/merge")],
                     [dict(workflow, path="other")], [dict(workflow, sha="bad")]):
            with self.subTest(refs=refs):
                run["referenced_workflows"] = refs
                self.assertFalse(self.passed())
        run["referenced_workflows"] = [workflow]
        for bad in (dict(commit, tree={"sha": "other"}), dict(commit, sha=BEFORE),
                    dict(commit, parents=parents[::-1]), dict(commit, parents=parents[:1]),
                    dict(commit, parents=[{"sha": "other"}, {"sha": HEAD}])):
            with self.subTest(commit=bad):
                self.data[path] = bad
                self.assertFalse(self.passed())
        self.data[path] = commit
        run["pull_requests"] = [dict(self.association, number=42)]
        self.assertFalse(self.passed())
        run["pull_requests"] = []
        self.data[self.jobs]["jobs"][-1]["conclusion"] = "skipped"
        self.assertFalse(self.passed())

    def test_complete_named_job_set(self):
        first, *rest = self.checks
        for jobs in (
            [], [self.lookup], self.checks, [self.lookup, first],
            [self.lookup, self.lookup, *self.checks],
            [dict(self.lookup, conclusion="success"), *self.checks],
            [self.lookup, dict(first, name="other"), *rest],
            [self.lookup, *rest, *rest[:1]],
            [self.lookup, *self.checks, dict(first, name="other")],
            *([self.lookup, dict(first, conclusion=result), *rest]
              for result in ("skipped", "failure", None)),
        ):
            with self.subTest(jobs=jobs):
                self.data[self.jobs] = {"total_count": len(jobs), "jobs": jobs}
                self.assertFalse(self.passed())

    def test_incomplete_job_page_is_not_proof(self):
        self.data[self.jobs]["total_count"] += 1
        self.assertFalse(self.passed())

    def test_failed_lookup_raises(self):
        # The workflow treats a failed step as no reuse.
        del self.data[self.pulls]
        with self.assertRaises(KeyError):
            self.passed()


if __name__ == "__main__":
    unittest.main()
