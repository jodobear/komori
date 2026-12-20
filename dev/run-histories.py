#!/usr/bin/env python3
"""Compare public Rust effects and optional Lean projections to frozen expectations."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from histories import OPEN, expected, histories
from host_binding import ROOT, run
from boundaries import current


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def projection(row):
    effect = row["effect"]
    if len(effect) == 64:
        effect = "delivered"
    return f"{row['A']},{row['B']},{effect}"


def compare(cases, data, model):
    lines = data.splitlines(keepends=True)
    if len(lines) != len(cases) or not lines:
        raise ValueError("wrong history count")
    steps = 0
    for (name, script), line in zip(cases.items(), lines, strict=True):
        rows = list(expected(script))
        if not rows or script.split()[-1] != "stop":
            raise ValueError("missing teardown")
        wanted = " ".join(map(projection, rows)).encode() if model else encode(rows)
        # Exact wire bytes reject duplicate fields, bool/int aliases and suffixes.
        if line != wanted + b"\n":
            actual = line.decode().split() if model else json.loads(line)
            for i, row in enumerate(rows):
                want = projection(row) if model else row
                got = actual[i] if i < len(actual) else None
                if encode(want) != encode(got):
                    raise ValueError(
                        f"{name} step {i + 1} {script.split()[i]} expected {want}, got {got}"
                    )
            raise ValueError(f"{name} extra or noncanonical evidence")
        steps += len(rows)
    return steps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case")
    parser.add_argument("--lean", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path)
    group.add_argument("--verify", type=Path)
    args = parser.parse_args()
    cases = dict(histories())
    if len(cases) != 1927:
        raise ValueError("changed history selection")
    if args.case is not None:
        if args.case not in cases | OPEN:
            parser.error("unknown case")
        cases = {args.case: (cases | OPEN)[args.case]}
    if run(["git", "status", "--porcelain"]):
        raise ValueError("clean checkout required")
    folder = args.verify or args.output or Path(tempfile.mkdtemp(prefix="history-"))
    if args.output:
        folder.mkdir()
    print(f"Evidence {folder}", flush=True)
    binaries = {"rust": Path(os.environ["CARGO_TARGET_DIR"]) / "debug/examples/history"}
    if args.lean:
        subprocess.run([ROOT / "proofs/lean/check"], check=True)
        binaries["lean"] = ROOT / "proofs/lean/.lake/build/bin/history"
    inputs = "".join(line + "\n" for line in cases.values()).encode()
    identity = current()
    receipt = {
        "binding": identity,
        "observer": digest(Path(__file__).read_bytes()),
        "scripts": digest(inputs),
        "runs": {},
    }
    if not args.verify:
        (folder / "scripts").write_bytes(inputs)
    if (folder / "scripts").read_bytes() != inputs:
        raise ValueError("changed history input")
    for name, binary in binaries.items():
        raw, err = folder / name, folder / (name + ".stderr")
        sha = digest(binary.read_bytes())
        if not args.verify:
            with raw.open("xb") as out, err.open("xb") as log:
                subprocess.run(
                    [binary],
                    input=inputs,
                    stdout=out,
                    stderr=log,
                    check=True,
                    timeout=60,
                )
        diagnostic = err.read_bytes()
        if diagnostic != (encode(identity) + b"\n" if name == "rust" else b""):
            raise ValueError(f"{name} unexpected binding or diagnostic")
        data = raw.read_bytes()
        steps = compare(cases, data, name == "lean")
        receipt["runs"][name] = dict(binary=sha, raw=digest(data), exit=0, steps=steps)
        print(f"{name} matched {len(cases)} histories, {steps} steps")
    path = folder / "receipt.json"
    if not args.verify:
        path.write_bytes(encode(receipt))
    if path.read_bytes() != encode(receipt):
        raise ValueError("receipt mismatch")
    if {p.name for p in folder.iterdir()} != {
        "scripts",
        "receipt.json",
        *binaries,
        *(n + ".stderr" for n in binaries),
    }:
        raise ValueError("unexpected evidence set")


if __name__ == "__main__":
    main()
