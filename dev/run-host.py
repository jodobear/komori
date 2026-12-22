#!/usr/bin/env python3
"""Run built scripted host with external watchdog and exact revision binding."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess

from host_binding import binding
ROOT = Path(__file__).resolve().parents[1]
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--output', type=Path, required=True)
p.add_argument('--case', choices=['e5-runtime', 'conflicting-ranks'], default='e5-runtime')
a = p.parse_args()
example = 'e5' if a.case == 'e5-runtime' else 'ranks'
def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
actual = binding()
if actual['context']['mode'] == 'git-checkout' and git('status', '--porcelain'):
    raise SystemExit('dirty checkout: commit before evidence replay')
revision = actual['revision']
adapter = hashlib.sha256((ROOT / f'examples/{example}.rs').read_bytes() + Path(__file__).read_bytes()).hexdigest()
target = Path(os.environ.get('CARGO_TARGET_DIR', ROOT / 'target'))
binary_root = target.resolve()
if os.environ.get('CARGO_BUILD_TARGET'):
    binary_root /= actual['target']
command = [str(binary_root / f'debug/examples/{example}')]
# Build separately. Require binary newer than all source/lock inputs.
inputs = [ROOT/'Cargo.lock', ROOT/'Cargo.toml', *ROOT.glob('src/**/*.rs'), *ROOT.glob('examples/**/*.rs')]
if any(x.stat().st_mtime_ns > Path(command[0]).stat().st_mtime_ns for x in inputs):
    raise SystemExit('binary older than source: rebuild locked example')
a.output.mkdir(parents=True, exist_ok=True)
if any(a.output.iterdir()):
    raise SystemExit('evidence output must be empty; preserve previous replay')
env = dict(os.environ, KOMORI_RAW_JOURNAL=str(a.output.resolve()/'observations.jsonl'))
try:
    result = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, timeout=10)
except subprocess.TimeoutExpired as error:
    (a.output/'runtime.stderr').write_bytes(error.stderr or b'')
    raise SystemExit('external 10-second runtime watchdog expired; partial journal retained')
(a.output/'runtime.stderr').write_bytes(result.stderr)
if result.returncode:
    raise SystemExit(f'host exited {result.returncode}; partial journal retained')
if len(result.stdout) > 3*1024*1024 or result.stderr:
    raise SystemExit('oversized output or unexpected stderr')
data = json.loads(result.stdout)
if data['build_binding'] != actual or data['build_revision'] != revision:
    raise SystemExit('binary source/SDK/revision binding mismatch: rebuild')
raw = {'provenance': {'revision':revision, 'adapter':f'sha256:{adapter}', 'command':json.dumps(command), 'case':a.case},
       'observations':data['observations'], 'complete':True, 'truncated':False}
a.output.mkdir(parents=True, exist_ok=True)
(a.output/'raw.json').write_text(json.dumps(raw,indent=2)+'\n')
(a.output/('e5.json' if example == 'e5' else 'conflicting-ranks.json')).write_text(json.dumps(data['trace'],indent=2)+'\n')
(a.output/'binding.json').write_text(json.dumps({'revision':revision,'adapter':adapter,'binary_sha256':hashlib.sha256(Path(command[0]).read_bytes()).hexdigest(),'watchdog_seconds':10,'build_revision':data['build_revision'],'build_inputs':data['build_inputs']},indent=2)+'\n')
(a.output/'sdk-selection.json').write_text(json.dumps(actual,indent=2)+'\n')
print(f'host observations written: {len(data["observations"])} raw, {len(data["trace"])} trace; revision {revision}')
