#!/usr/bin/env python3
"""Future contract oracle. Synthetic controls are not app coverage."""
import argparse
import copy
import json
from pathlib import Path
import sys

# Literal expected observations, independent of any app/SDK implementation.
# Fixed scenario order is intentional. Adapter must retain every observation.
EXPECTED = [
    ["request", "A1", "R1"],
    ["request", "B1", "R2"],
    ["result", "A1", "R1", "p1"],
    ["view", "B1", [], [], []],
    ["queued", "A1", "R1", "queued"],
    ["inflight", "A1", "R1", "late"],
    ["revoke", "A1"],
    ["retired", "A1"],
    ["reopen", "A2", "R1"],
    ["release", "A1", "queued"],
    ["release", "A1", "late"],
    ["rejected", "A1", "revoked"],
    ["view", "A2", [], [], []],
    ["view", "B1", [], [], []],
    ["result", "A2", "R1", "fresh"],
    ["result", "B1", "R2", "b1"],
    ["stop"],
    ["clean"],
]


def check(trace):
    # Exact JSON encoding also rejects bool/number substitutions and extra fields.
    if json.dumps(trace, sort_keys=True) != json.dumps(EXPECTED, sort_keys=True):
        raise ValueError("trace differs from fixed future grant contract")


def self_test():
    check(copy.deepcopy(EXPECTED))
    bad = [[], None, {}, EXPECTED + [["callback", "A2", "late"]]]
    for i in range(len(EXPECTED)):
        bad.append(EXPECTED[:i] + EXPECTED[i + 1:])
    # Source/cache/diagnostic leaks, old deliveries, missing sibling progress,
    # wrong source request, lost retirement and reordered lifecycle.
    for index, replacement in [
        (1, ["request", "B1", "R1"]),
        (3, ["view", "B1", ["p1"], [], []]),
        (3, ["view", "B1", [], ["p1"], []]),
        (3, ["view", "B1", [], [], ["R1"]]),
        (12, ["view", "A2", ["queued"], [], []]),
        (12, ["view", "A2", [], ["late"], []]),
        (12, ["view", "A2", [], [], ["late"]]),
        (14, ["result", "A1", "R1", "fresh"]),
        (15, ["result", "B1", "R1", "b1"]),
    ]:
        trace = copy.deepcopy(EXPECTED)
        trace[index] = replacement
        bad.append(trace)
    reordered = copy.deepcopy(EXPECTED)
    reordered[7], reordered[8] = reordered[8], reordered[7]
    bad.append(reordered)
    for index, trace in enumerate(bad):
        try:
            check(trace)
        except ValueError:
            continue
        raise RuntimeError(f"negative control {index} accepted")
    print(f"Checker controls PASS: 1 positive, {len(bad)} negative. python-opt={sys.flags.optimize} "
          "COVERAGE GAP: no Koodu runtime or trace adapter tested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--self-test", action="store_true")
    choice.add_argument("--trace", type=Path, help="external normalized JSON array")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    try:
        check(json.loads(args.trace.read_text()))
    except (OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
    print("Supplied trace matches future contract. COVERAGE GAP: origin and "
          "completeness unverified; no Koodu runtime tested by this checker.")


if __name__ == "__main__":
    main()
