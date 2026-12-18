#!/usr/bin/env python3
"""Target lifecycle/security rules in isolated copies; require failing regressions."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    ('incarnation', 'g.id == h.id', 'true', 'revoke_cancels_pending'),
    ('original-filter', '!filter.matches(&event)', 'false', 'forged_unmatched'),
    ('endpoint-owner', '!Rc::ptr_eq(&self.owner, &h.owner)', 'false', 'same_numeric_id'),
    ('overflow', 'p.overflow.load(Ordering::SeqCst)', 'false', 'overflow'),
    ('commit-ceiling', 'g.commits >= 8', 'false', 'commit_budget'),
]
base = Path(os.environ['TMPDIR']) / 'applecider-coordination/h2b-host/mutations'
base.mkdir(parents=True, exist_ok=True)
for name, old, new, selected in MUTANTS:
    with tempfile.TemporaryDirectory(prefix=name+'-', dir=base) as temp:
        copy = Path(temp)
        for entry in ['Cargo.toml','Cargo.lock','build.rs','src','tests','examples','dev/run-host.py','dev/headless','.git']:
            source = ROOT/entry
            dest = copy/entry
            dest.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source,dest)
            else:
                shutil.copy2(source,dest)
        path=copy/'src/lib.rs'
        text=path.read_text()
        if old not in text:
            raise SystemExit(f'mutation anchor absent: {name}')
        path.write_text(text.replace(old,new))
        subprocess.run(['cp','-a','--reflink=auto',os.environ['CARGO_TARGET_DIR'],str(copy/'target')],check=True)
        env=dict(os.environ, CARGO_TARGET_DIR=str(copy/'target'), CARGO_BUILD_JOBS='2', CARGO_NET_OFFLINE='true')
        result=subprocess.run(['cargo','+1.100.1','test','--offline','--locked','--test','host',selected],cwd=copy,env=env,capture_output=True,text=True)
        log=result.stdout+result.stderr
        (base/(name+'.log')).write_text(log)
        if result.returncode == 0 or 'test result: FAILED' not in log or '0 passed; 0 failed' in log:
            raise SystemExit(f'mutant survived or failed before tests: {name}; see log')
        print(f'killed {name}: regression failed', flush=True)
