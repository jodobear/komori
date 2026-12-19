#!/usr/bin/env python3
"""Replay frozen lifecycle oracle; bind actual process to compiled app/SDK inputs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from host_binding import ROOT, binding, run


def replay(output, binary_root=None, expected=None):
    expected = expected or binding()
    if expected['context']['mode'] == 'git-checkout' and run(['git', 'status', '--porcelain']):
        raise ValueError('commit before lifecycle replay')
    target = Path(os.environ.get('CARGO_TARGET_DIR', ROOT/'target')).resolve()
    if binary_root is None:
        binary_root = target/expected['target'] if os.environ.get('CARGO_BUILD_TARGET') else target
    binary = binary_root/'debug/examples/lifecycle'
    if any((ROOT/p).stat().st_mtime_ns > binary.stat().st_mtime_ns for p in expected['inputs']):
        raise ValueError('binary older than bound inputs')
    output = output.resolve()
    if output.exists():
        raise ValueError('fresh output required')
    before = hashlib.sha256(binary.read_bytes()).hexdigest()
    # Frozen transport owns execution deadline, pipe bounds, cleanup and raw journal.
    result = subprocess.run(['python3', str(ROOT/'dev/lifecycle/host_contract.py'),
                             '--fixtures', str(ROOT/'dev/headless/signed-fixtures.json'),
                             '--output', str(output), '--adapter', str(binary)],
                            cwd=ROOT, capture_output=True)
    output.mkdir(parents=True, exist_ok=True)
    (output/'oracle.stdout').write_bytes(result.stdout)
    (output/'oracle.stderr').write_bytes(result.stderr)
    if result.returncode:
        raise ValueError(f'lifecycle oracle failed: {output}')
    actual = json.loads((output/'adapter.stderr').read_text())
    if actual != expected or hashlib.sha256(binary.read_bytes()).hexdigest() != before:
        raise ValueError('runtime app/SDK/input/binary binding mismatch')
    record = dict(runtime_binding=actual, binary=str(binary), binary_sha256=before,
                  oracle_exit=result.returncode,
                  evidence={p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in sorted(output.iterdir()) if p.is_file()})
    (output/'binding.json').write_text(json.dumps(record, indent=2)+'\n')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    replay(args.output)
    print('PASS native lifecycle, frozen oracle and runtime source/SDK/binary binding')
