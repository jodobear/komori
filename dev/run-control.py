"""Run a sealed self-test and report its interpreter mode in the same process."""
from pathlib import Path
import runpy
import sys

_, checker = sys.argv
if checker not in ("dev/check-grants.py", "dev/check-headless.py"):
    raise SystemExit("unknown control")
print(f"{Path(checker).name} python-opt={sys.flags.optimize}", flush=True)
sys.argv = [checker, "--self-test"]
runpy.run_path(checker, run_name="__main__")
