"""Run the shared CI controls and check Komori's workflow inventory offline."""

from pathlib import Path
import re
import runpy
import unittest

from shared.passed_pr import decide
from shared.test_passed_pr import BASE, JOBS, MERGE, PassedPr, receipt
from shared.test_scope import Guidance

DEV = Path(__file__).resolve().parent
POLICY = runpy.run_path(str(DEV / "passed-pr"))

# Recorded on PR 110 before adding the guidance route.
FULL_JOBS = (
    "checks / checker-controls-only",
    "checks / hosted-slice",
    "checks / mutations",
    "checks / offline-inspector",
)
GUIDANCE_JOB = "checks / Guidance"


class Komori(unittest.TestCase):
    def test_workflow_inventory(self):
        workflows = DEV.parent / ".github/workflows"
        self.assertIn("uses: ./.github/workflows/grant-contract.yml", (workflows / "ci.yml").read_text())
        workflow = (workflows / "grant-contract.yml").read_text()
        jobs = workflow.split("\njobs:\n", 1)[1]
        sections = re.split(r"^  ([a-z][a-z-]*):\n", jobs, flags=re.MULTILINE)
        names = []
        self.assertEqual(sections[0], "")
        for job, body in zip(sections[1::2], sections[2::2], strict=True):
            label = re.search(r"^    name: (.+)$", body, re.MULTILINE)
            names.append(f"checks / {label[1] if label else job}")
        self.assertCountEqual(names, [*FULL_JOBS, GUIDANCE_JOB])

    def test_exact_jobs_for_both_selections(self):
        for guides in ((), ("AGENTS.md",)):
            with self.subTest(guides=guides):
                facts = receipt("grant-contract.yml", FULL_JOBS, prose=bool(guides))

                def passes():
                    return decide(facts.__getitem__, "o/r", MERGE, BASE,
                                  POLICY["WORKFLOW"], POLICY["CHECKS"], guides=guides)[0]

                self.assertTrue(passes())
                substantive_job = GUIDANCE_JOB if guides else "checks / mutations"
                jobs = facts[JOBS]["jobs"]
                jobs[:] = [job for job in jobs if job["name"] != substantive_job]
                facts[JOBS]["total_count"] = len(jobs)
                self.assertFalse(passes())


if __name__ == "__main__":
    unittest.main()
