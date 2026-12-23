"""Frozen, offline 35129 acceptance fixtures. No resolution, launch or grants."""

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from boundaries import current

CASES = {
    "valid": "allow",
    "optional": "allow",
    "independent": "allow",
    "required": "deny shell",
    "signature": "deny signature",
    "changed": "deny bytes",
    "duplicate": "deny hash",
    "ambiguous": "deny identifier",
    "blank": "deny description",
    "uppercase": "deny hash",
    "kind": "deny kind",
    "missing": "deny hash",
    "malformed": "deny declaration",
}


def check_inputs():
    files = {p.name for p in ROOT.iterdir() if p.suffix in (".json", ".html")} | {
        "LICENSE"
    }
    files.update(str(p.relative_to(ROOT)) for p in (ROOT / "replay").glob("*.json"))
    if set(CASES) != {p.stem for p in ROOT.glob("*.json")} | {"changed"}:
        raise ValueError("incomplete admission selection")
    for row in (ROOT / "SHA256SUMS").read_text().splitlines():
        digest, name = row.split()
        files.remove(name)
        if digest != hashlib.sha256((ROOT / name).read_bytes()).hexdigest():
            raise ValueError(f"changed fixture {name}")
    if files:
        raise ValueError(f"unbound inputs {files}")


def decide(raw, html, identity):
    binary = Path(os.environ["CARGO_TARGET_DIR"]) / "debug/examples/verify_fixture"
    result = subprocess.run(
        [binary], input=raw, capture_output=True, check=True, timeout=5
    )
    if (
        result.stderr
        != (json.dumps(identity, sort_keys=True, separators=(",", ":")) + "\n").encode()
    ):
        raise ValueError("wrong fixture verifier binding")
    if result.stdout == b"invalid\n":
        return "deny signature"
    event = json.loads(raw)
    if result.stdout != (event["id"] + "\n").encode():
        raise ValueError("wrong verified event")
    if event["kind"] != 35129:
        return "deny kind"
    if not event["content"].strip():
        return "deny description"

    def values(key):
        return [row[1:] for row in event["tags"] if row[:1] == [key]]

    ids, hashes = values("d"), values("x")
    if len(ids) != 1 or len(ids[0]) != 1 or not ids[0][0].strip():
        return "deny identifier"
    if (
        len(hashes) != 1
        or len(hashes[0]) != 1
        or not re.fullmatch("[0-9a-f]{64}", hashes[0][0])
    ):
        return "deny hash"
    if hashlib.sha256(html).hexdigest() != hashes[0][0]:
        return "deny bytes"
    if any(len(v) != 1 or not v[0].strip() for v in values("R") + values("O")):
        return "deny declaration"
    if required := values("R"):
        return "deny " + required[0][0]
    return "allow"


def trial(name, identity):
    if name not in CASES:
        raise ValueError("unknown fixture")
    manifest = "valid" if name == "changed" else name
    artifact = name if name in ("changed", "independent") else "index"
    result = decide(
        (ROOT / f"{manifest}.json").read_bytes(),
        (ROOT / f"{artifact}.html").read_bytes(),
        identity,
    )
    if result != CASES[name]:
        raise ValueError(f"{name} expected {CASES[name]}, got {result}")
    return result


if __name__ == "__main__":
    check_inputs()
    identity = current()
    if len(sys.argv) == 2:
        print(trial(sys.argv[1], identity))
    elif len(sys.argv) == 1:
        for case in CASES:
            print(case, trial(case, identity))
    else:
        raise SystemExit("usage: check.py [case]")
