"""Challenge the local gate without running Cargo or trusting its selection."""
from pathlib import Path
import contextlib
import hashlib
import io
import runpy
import sys
import tempfile
import unittest

DEV = Path(__file__).resolve().parent
ci = runpy.run_path(str(DEV / "ci"))


CONTROL_ROWS = [
    "Native frame controls passed",
    "Containment controls passed",
    "Binding controls passed",
    "Request review controls passed",
    "Sibling close controls passed",
    "Replacement controls passed",
    "Ownership controls passed",
    "Shutdown controls passed",
    "Recovery controls passed",
    "Chooser controls passed",
    "Window controls passed",
    "Sessions controls passed",
    "Storage controls passed",
    "Bound storage receipt controls passed",
    "check-grants.py python-opt=0",
    "Checker controls PASS: 1 positive, 32 negative. Coverage gap",
    "check-grants.py python-opt=1",
    "Checker controls PASS: 1 positive, 32 negative. Coverage gap",
    "check-headless.py python-opt=0",
    "PASS: 32 case positives, 1639 trace negatives; 20 raw negatives; checked",
    "check-headless.py python-opt=1",
    "PASS: 32 case positives, 1639 trace negatives; 20 raw negatives; checked",
]


class Gate(unittest.TestCase):
    def test_replay_oracles_match_reviewed_inputs(self):
        host = runpy.run_path(str(DEV / "check-host-evidence.py"))
        host["oracle"](DEV.parent)

    def test_inspector_must_be_the_single_cargo_artifact(self):
        select = runpy.run_path(str(DEV / "check-kehto"))["inspector"]
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            binary = target / "triple/debug/komori"
            stale = target / "debug/komori"
            for file in (binary, stale):
                file.parent.mkdir(parents=True)
                file.touch()
            row = dict(reason="compiler-artifact", executable=str(binary),
                       manifest_path=str(DEV.parent / "desktop/Cargo.toml"),
                       target=dict(name="komori", kind=["bin"]))
            self.assertEqual(select([row], target), binary.resolve())
            for records in ([], [row, row], [dict(row, executable=None)],
                            [dict(row, manifest_path="other")], [dict(row, executable=__file__)],
                            [dict(row, target=dict(name="other", kind=["bin"]))]):
                with self.assertRaises(ValueError):
                    select(records, target)

    def test_selection(self):
        workflow = (DEV.parent / ".github/workflows/grant-contract.yml").read_text()
        self.assertEqual(
            workflow.split("on:\n", 1)[1].split("permissions:", 1)[0],
            "  workflow_call:\n"
            "    inputs:\n"
            "      guidance:\n"
            "        type: boolean\n"
            "        default: false\n",
        )
        self.assertIn("KOMORI_REVISION: ${{ github.event.pull_request.head.sha || github.sha }}", workflow)
        self.assertEqual(workflow.count("ref: ${{ env.KOMORI_REVISION }}"), 4)
        self.assertEqual(workflow.count('dev/ci --check-source "$KOMORI_REVISION"'), 5)
        mutation_job = workflow.split("  mutations:\n", 1)[1].split("  offline-inspector:", 1)[0]
        self.assertIn("CARGO_TARGET_DIR: ${{ runner.temp }}/mutation-clean-target", mutation_job)
        # The cache action joins targets to each Cargo workspace.
        jobs = workflow.split("\njobs:\n")[1]
        for job, root in (("hosted-slice", "."), ("offline-inspector", "desktop")):
            steps = jobs.split(f"  {job}:\n")[1].split("\n\n  ", 1)[0]
            mapping = steps.split("workspaces: ", 1)[1].splitlines()[0]
            workspace, target = mapping.split(" -> ")
            self.assertEqual(workspace, root)
            self.assertFalse(Path(target).is_absolute())
            self.assertNotIn("$", target)
            checkout = Path("/work/repo")
            cached = (checkout / workspace / target).resolve()
            self.assertFalse(cached.is_relative_to(checkout))
            cargo = steps.split("CARGO_TARGET_DIR: ", 1)[1].splitlines()[0]
            self.assertEqual(cached, Path(cargo.replace("${{ github.workspace }}", str(checkout))).resolve())
        # Hosted CI names no mutation, so it runs every one, including FAULTS.
        self.assertEqual([line.strip() for line in workflow.splitlines() if "mutate-host.py" in line],
                         ['python3 -B dev/mutate-host.py --warm-deps 2>&1 | tee "$RUNNER_TEMP/mutations.log"'])
        for name in ("release", "runtime", "all-mutations"):
            self.assertEqual(workflow.count(f"dev/ci --check-log {name} "), 1)
        self.assertEqual(len(set(ci["FAULTS"])), 18)
        source = (DEV / "mutate-host.py").read_text()
        self.assertEqual(len(set(ci["ALL_FAULTS"])), 26)
        for name in ci["ALL_FAULTS"]:
            self.assertEqual(source.count(f"('{name}',"), 1, name)
        caller = (DEV.parent / ".github/workflows/ci.yml").read_text()
        self.assertIn("uses: ./.github/workflows/grant-contract.yml", caller)

    def test_missing_repeated_or_wrong_mutations(self):
        rows = [f"killed {name}: regression failed, clean control passed; evidence dir\n"
                for name in ci["FAULTS"]]
        check = ci["validate"]
        check("mutations", "".join(rows))
        full = [f"killed {name}: regression failed, clean control passed; evidence dir\n"
                for name in ci["ALL_FAULTS"]]
        check("all-mutations", "".join(full))
        for bad in (rows, full[:-1], full[1:] + full[1:2], full + full[:1]):
            with self.assertRaises(ValueError):
                check("all-mutations", "".join(bad))
        for bad in (rows[:-1], rows + rows[:1], rows + ["test result: FAILED. 1 failed"], rows[1:] + rows[1:2], [], ["killed other:"]):
            with self.assertRaises(ValueError):
                check("mutations", "".join(bad))

    def test_controls_are_complete_without_native_credit(self):
        check = ci["validate"]
        rows = CONTROL_ROWS
        log = "\n".join(rows)
        check("controls", log)
        with self.assertRaises(ValueError):
            check("native", log)
        for row in rows:
            for altered in (log.replace(row, "", 1), log + "\n" + row):
                with self.assertRaises(ValueError):
                    check("controls", altered)
        for bad in ("", log.replace("1639", "0"), log + "\nFAILED",
                    log + "\nPASS: 0 case positives, 0 trace negatives; 0 raw negatives; nothing",
                    log.replace("python-opt=1", "python-opt=0")):
            with self.assertRaises(ValueError):
                check("controls", bad)

    def test_native_focused_selection(self):
        names = [line.split()[-1] for line in (DEV / "check-u1").read_text().splitlines()
                 if line.startswith("dev/check test ")]
        self.assertEqual(len(names), 10)
        self.assertEqual(len(set(names)), 10)
        other = (
            "PASS e5-runtime: sealed\n"
            "PASS conflicting-ranks: sealed\n"
            "PASS offline E5 correlation and binding checked\n"
        ) * 2 + (
            "\n".join(CONTROL_ROWS) + "\n"
            "test tests::prompt_and_newline_share_one_write ... ok\n"
            "Passed 59, ignored 0\n"
            "rust matched 1927 histories, 7745 steps\n"
            "14 negative controls rejected, restored history passed\n"
            "PASS native lifecycle, checked\n"
            "Scripted checks passed. Product acceptance open.\n"
            "valid allow\noptional allow\nindependent allow\nrequired deny shell\n"
            "signature deny signature\nchanged deny bytes\nduplicate deny hash\n"
            "ambiguous deny identifier\nblank deny description\nuppercase deny hash\n"
            "kind deny kind\nmissing deny hash\nmalformed deny declaration\n"
        )

        def check(selected, extra=""):
            ci["validate"]("native", other + "".join(f"Passed {name}\n" for name in selected) + extra)

        check(names)
        runtime = other.replace("\n".join(CONTROL_ROWS) + "\n", "")
        passes = "".join(f"Passed {name}\n" for name in names)
        ci["validate"]("runtime", runtime + passes)
        for bad in (runtime, runtime + passes + passes, passes, runtime + passes.replace(names[0], "other")):
            with self.assertRaises(ValueError):
                ci["validate"]("runtime", bad)
        with self.assertRaises(ValueError):
            ci["validate"]("native", runtime + passes)
        for row in ("Native frame controls passed", "test tests::prompt_and_newline_share_one_write ... ok"):
            with self.subTest(missing=row), self.assertRaises(ValueError):
                ci["validate"]("native", other.replace(row + "\n", "")
                               + "".join(f"Passed {name}\n" for name in names))
            with self.subTest(duplicate=row), self.assertRaises(ValueError):
                check(names, row + "\n")
        for name in names:
            rest = [n for n in names if n != name]
            for fault, selected in (("missing", rest), ("substitution", rest + ["unrelated"]),
                                    ("duplicate", names + [name])):
                with self.subTest(fault=fault, name=name), self.assertRaises(ValueError):
                    check(selected)
        with self.subTest(fault="extra"), self.assertRaises(ValueError):
            check(names + ["unrelated"])
        with self.subTest(fault="unrelated"), self.assertRaises(ValueError):
            check([f"unrelated_{i}" for i in range(len(names))])
        with self.subTest(fault="ignored"), self.assertRaises(ValueError):
            check(names, f"test {names[0]} ... ignored\n")

    def test_desktop_requires_each_named_pass_once(self):
        names = ci["DESKTOP"]
        self.assertEqual(len(set(names)), 54)
        self.assertIn("choose::tests::closing_between_file_prompts_retires_the_owner", names)
        self.assertIn("window::tests::recording_choice_keeps_the_pair_until_commit", names)
        self.assertIn("replay::recording::tests::exact_selection_keeps_open_directory_and_never_falls_back", names)
        self.assertIn("address::tests::reject_malformed_identity_and_tlvs", names)
        self.assertIn("address_argument_count_errors_exit_before_gtk", names)
        self.assertIn("window::tests::local_operations_exclude_address_edits_and_retire_after_replacement", names)
        self.assertIn("window::tests::replacing_and_refusing_an_address_clears_the_previous_identity", names)

        def suite(cases):
            rows = "".join(f"test {name} ... ok\n" for name in cases)
            return rows + f"test result: ok. {len(cases)} passed; 0 failed; 0 ignored;\n"

        self.assertIn("json_preserves_a_pin_across_hash_and_policy_refusals", names)
        self.assertIn("replay_pins_the_selected_event_even_when_another_has_identical_html", names)
        groups = (names[:12], names[12:16], names[16:19], names[19:-9], names[-9:])
        log = "".join(suite(group) for group in groups)
        with self.assertRaisesRegex(ValueError, "incomplete desktop suites"):
            ci["validate"]("desktop", "".join(suite(group) for group in (*groups[:3], names[19:])))
        with self.assertRaises(ValueError):
            ci["validate"]("desktop", "".join(suite(group) for group in groups[:-1]))
        ci["validate"]("desktop", log)
        with self.assertRaisesRegex(ValueError, "unexpected desktop"):
            ci["validate"]("desktop", log + suite(["unregistered"]))
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            ci["validate"]("desktop", log.replace("12 passed", "1 passed"))
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            ci["validate"]("desktop", log.replace("4 passed", "3 passed").replace("12 passed", "13 passed"))
        with self.assertRaises(ValueError):
            ci["validate"]("desktop", suite(names))
        for name in names:
            row = f"test {name} ... ok\n"
            for replacement in ("", row * 2, "test unrelated ... ok\n"):
                with self.subTest(name=name, replacement=replacement), self.assertRaisesRegex(ValueError, name):
                    ci["validate"]("desktop", log.replace(row, replacement))

    def test_no_empty_stages_or_skips(self):
        ci["validate"]("gate", "Ran 10 tests in 1s\nOK")
        for bad in ("Ran 9 tests in 1s\nOK", "Ran 10 tests in 1s\nOK (skipped=1)",
                    "Ran 2 tests in 0.1s\nOK (skipped=1)\nRan 10 tests in 1s\nOK"):
            with self.assertRaises(ValueError):
                ci["validate"]("gate", bad)
        for name in ("gate", "controls", "native", "release", "desktop", "mutations"):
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
            for name in ("gate", "release", "native", "desktop", "mutations"):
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
            with (self.assertRaisesRegex(SystemExit, "exit 67"),
                  contextlib.redirect_stdout(io.StringIO()),
                  contextlib.redirect_stderr(io.StringIO())):
                ci["stage"](Path(tmp), "release", [sys.executable, "-c",
                    "print('Ran 14 tests in 1s\\nOK'); raise SystemExit(67)"], {})
            self.assertIn("OK", (Path(tmp) / "release.log").read_text())


if __name__ == "__main__":
    unittest.main()
