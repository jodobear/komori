"""Challenge the checker with copies of real history evidence."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

from admission import check as admission
from boundaries import check, current
from host_binding import ROOT, cargo_metadata, native_target


def reject(action, reason):
    try:
        action()
    except ValueError as error:
        if reason in str(error):
            return
        raise
    raise AssertionError(f"missed {reason}")


def verify(path, reason=None):
    result = subprocess.run(
        [sys.executable, "dev/run-histories.py", "--verify", path],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if reason is None:
        result.check_returncode()
    elif result.returncode != 1 or reason not in result.stderr:
        raise AssertionError(f"expected {reason}, got {result}")


def controls(original):
    identity = current()
    meta = json.loads(cargo_metadata(native_target()))
    (package,) = [p for p in meta["packages"] if p["id"] == meta["resolve"]["root"]]
    check(package, identity)
    with patch.dict(package, dependencies=package["dependencies"] + [{"name": "gtk4"}]):
        reject(lambda: check(package, identity), "direct dependency")
    with patch.dict(identity["sdk"], sha="a" * 40):
        reject(lambda: check(package, identity), "SDK selection")
    admission.check_inputs()
    for case in ("signature", "required"):
        with patch.dict(admission.CASES):
            del admission.CASES[case]
            reject(admission.check_inputs, "incomplete admission selection")
    with patch(
        "subprocess.run",
        return_value=subprocess.CompletedProcess([], 0, b"invalid\n", b""),
    ):
        reject(
            lambda: admission.trial("signature", identity),
            "wrong fixture verifier binding",
        )
    verify(original)
    scratch = Path(tempfile.mkdtemp(prefix="corrupt-history-"))
    print(f"Corrupted copies {scratch}")
    for fault, reason in [
        ("revision", "receipt mismatch"),
        ("binary", "receipt mismatch"),
        ("binding", "unexpected binding"),
        ("input", "changed history input"),
        ("missing", "wrong history count"),
        ("duplicate", "noncanonical"),
        ("boolean", "before step 1"),
        ("teardown", "before step 11"),
        ("source", "before step 2"),
    ]:
        path = shutil.copytree(original, scratch / fault)
        raw = (path / "rust").read_bytes()
        receipt = json.loads((path / "receipt.json").read_bytes())
        if fault == "revision":
            receipt["binding"]["revision"] = "1" * 40
        elif fault == "binary":
            receipt["runs"]["rust"]["binary"] = "0" * 64
        elif fault == "binding":
            (path / "rust.stderr").write_bytes(b"")
        elif fault == "input":
            (path / "scripts").write_bytes(b"stop\n")
        elif fault == "missing":
            raw = raw.split(b"\n", 1)[1]
        elif fault == "duplicate":
            raw = raw.replace(b'"grants":0', b'"grants":0,"grants":0', 1)
        elif fault == "boolean":
            raw = raw.replace(b'"grants":0', b'"grants":false', 1)
        elif fault == "source":
            raw = raw.replace(b"r1.example", b"r2.example", 1)
        else:
            first, rest = raw.split(b"\n", 1)
            raw = json.dumps(json.loads(first)[:-1]).encode() + b"\n" + rest
        (path / "rust").write_bytes(raw)
        receipt["runs"]["rust"]["raw"] = hashlib.sha256(raw).hexdigest()
        (path / "receipt.json").write_text(
            json.dumps(receipt, sort_keys=True, separators=(",", ":"))
        )
        verify(path, reason)
    verify(original)
    print("14 negative controls rejected, restored history passed")


if __name__ == "__main__":
    controls(Path(sys.argv[1]))
