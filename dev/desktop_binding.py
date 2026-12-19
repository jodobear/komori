"""Separate desktop build binding; existing adapter binding stays unchanged."""
import hashlib
import json
from host_binding import ROOT, binding

INPUTS = [
    'src/bin/desktop-owner.rs', 'dev/desktop_binding.py',
    'dev/desktop_contract.py', 'dev/desktop_saved.py', 'dev/desktop_replay.py', 'dev/run-desktop.py', 'dev/test_desktop.py',
    'dev/check-sdk', '.github/workflows/grant-contract.yml',
]
def desktop_binding():
    return dict(runtime_binding=binding(), desktop_inputs={
        p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in INPUTS})

if __name__ == '__main__':
    print('UZEL_DESKTOP_BINDING=' + json.dumps(desktop_binding(),sort_keys=True,separators=(',',':')))
