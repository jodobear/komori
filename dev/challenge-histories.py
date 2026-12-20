"""Inject late expiry and stale delivery into disposable local copies only."""

import json
import os
from pathlib import Path
import subprocess
import tempfile

from histories import CASES, FIX, expected
from host_binding import ROOT, run

# For a single client, accidentally consult today's handle instead of the
# original callback's handle. Unlike reusing all IDs, this reaches delivery.
FAULTS = [
    (
        "rebind",
        "src/lib.rs",
        "self.active(&d.handle)?",
        "self.active(&Handle { owner: d.handle.owner, id: self.next - 1 })?",
        "reuse",
        "Ad",
        "effect",
        FIX["HIGH_42"]["id"],
    ),
    (
        "expiry",
        "src/lifecycle.rs",
        "now >= deadline",
        "now > deadline",
        "equal",
        "t2000",
        "A",
        "active",
    ),
]


def trial(root, name, file, old, new, case, token, key, forbidden):
    tree = root / name
    subprocess.run(
        [
            "git",
            "clone",
            "--quiet",
            "--no-hardlinks",
            "--single-branch",
            "--no-tags",
            str(ROOT),
            str(tree),
        ],
        check=True,
    )
    if run(["git", "rev-parse", "HEAD"], tree) != run(["git", "rev-parse", "HEAD"]):
        raise ValueError("copy revision differs")
    path = tree / file
    clean = path.read_text()
    if clean.count(old) != 1:
        raise ValueError("bad anchor")
    script = CASES[case]
    index = script.split().index(token)
    good = list(expected(script))
    if good[index][key] == forbidden:
        raise ValueError("control permits fault")
    target = root / (name + "-target")
    for faulty in (True, False):
        label = name + ("-fault" if faulty else "-clean")
        path.write_text(clean.replace(old, new) if faulty else clean)
        with (root / (label + ".build")).open("wb") as log:
            subprocess.run(
                [
                    "cargo",
                    "+1.100.1",
                    "build",
                    "--locked",
                    "--offline",
                    "--example",
                    "history",
                ],
                cwd=tree,
                check=True,
                env=dict(os.environ, CARGO_TARGET_DIR=str(target)),
                stderr=log,
            )
        with (root / (label + ".binding")).open("wb") as log:
            raw = subprocess.check_output(
                [target / "debug/examples/history"],
                input=(script + "\n").encode(),
                stderr=log,
                timeout=10,
            )
        (root / (label + ".json")).write_bytes(raw)
        rows = json.loads(raw)
        if len(rows) != len(good) or rows[-1] != good[-1]:
            raise ValueError("missing steps or cleanup")
        if faulty:
            if rows[:index] != good[:index] or rows[index][key] != forbidden:
                raise ValueError(f"{name} missed intended effect")
        elif rows != good:
            raise ValueError("restored control differs")
    print(f"{name} exposed at {case} {token}, restored control passed", flush=True)


if __name__ == "__main__":
    if run(["git", "status", "--porcelain"]):
        raise SystemExit("clean checkout required")
    root = Path(tempfile.mkdtemp(prefix="history-faults-"))
    print(root, flush=True)
    for fault in FAULTS:
        trial(root, *fault)
