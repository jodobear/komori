"""Deterministic setup-fault controls. Own temporary processes only; no product run."""
import argparse
import errno
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import sys
import tempfile
from unittest.mock import patch

from adapter_io import Transport
from host_contract import strict_json

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output-root', type=Path, default=Path(tempfile.gettempdir()))
args = parser.parse_args()
ROOT = Path(tempfile.mkdtemp(prefix='setup-controls-', dir=args.output_root))
results = []
real_open, real_spawn = Path.open, subprocess.Popen
real_selector, real_nonblock, real_killpg = selectors.DefaultSelector, os.set_blocking, os.killpg
for fault in ['stdout-open', 'stderr-open', 'journal-open', 'selector-create', 'spawn',
              'stdout-nonblock', 'stderr-nonblock', 'stdin-nonblock',
              'first-register', 'second-register', 'register-after-install', 'selector-close-failure']:
    opened, children, selected, signalled = [], [], [], []
    block_calls = 0
    def open_file(path, *a, **kw):
        target = {'stdout-open':'adapter.stdout','stderr-open':'adapter.stderr','journal-open':'journal.jsonl'}.get(fault)
        if path.name == target:
            raise OSError(errno.ENOSPC, 'injected artifact exhaustion')
        file = real_open(path, *a, **kw); opened.append(file); return file
    def spawn(*a, **kw):
        if fault == 'spawn': raise OSError(errno.EAGAIN, 'injected spawn failure')
        child = real_spawn(*a, **kw); children.append(child); return child
    def selector():
        if fault == 'selector-create': raise OSError(errno.EMFILE, 'injected selector failure')
        value = real_selector(); selected.append(value)
        register = value.register
        def failing_register(*a, **kw):
            call = len(value.get_map()) + 1
            if (fault in ['first-register', 'selector-close-failure'] and call == 1) or (fault == 'second-register' and call == 2):
                raise OSError(errno.ENOMEM, 'injected registration failure')
            result = register(*a, **kw)
            if fault == 'register-after-install':
                raise OSError(errno.ENOMEM, 'injected failure after registration')
            return result
        value.register = failing_register
        if fault == 'selector-close-failure':
            close = value.close
            def failing_close():
                close()
                raise OSError(errno.EIO, 'injected close failure after release')
            value.close = failing_close
        return value
    def nonblock(*a):
        global block_calls
        block_calls += 1
        index = {'stdout-nonblock':1, 'stderr-nonblock':2, 'stdin-nonblock':3}.get(fault)
        if block_calls == index: raise OSError(errno.EIO, 'injected nonblock failure')
        return real_nonblock(*a)
    def killpg(pgid, sig):
        assert children and pgid == children[0].pid
        assert children[0].returncode is None, 'signal attempted after reap'
        signalled.append(pgid)
        return real_killpg(pgid, sig)
    try:
        with patch.object(Path, 'open', open_file), patch('adapter_io.subprocess.Popen', spawn), \
             patch('adapter_io.selectors.DefaultSelector', selector), \
             patch('adapter_io.os.set_blocking', nonblock), patch('adapter_io.os.killpg', killpg):
            try:
                Transport([sys.executable, '-c', 'import time; time.sleep(30)'], ROOT/fault,
                          timeout=.2, cleanup=.5)
            except OSError as error:
                failure = repr(error)
            else: raise AssertionError('setup fault survived')
        for child in children:
            assert child.returncode is not None, 'child not reaped by constructor'
            assert all(pipe.closed for pipe in [child.stdin, child.stdout, child.stderr])
        assert all(file.closed for file in opened), 'artifact handle leaked'
        assert all(value.get_map() is None for value in selected), 'selector leaked'
        assert len(children) == (1 if 'nonblock' in fault or 'register' in fault or fault == 'selector-close-failure' else 0)
        results.append({'case':fault,'error':failure,'children':len(children),'signalled':signalled,
                        'closed_artifacts':len(opened),'reaped':True})
    finally:
        # Control-owned fallback only; assertion above determines constructor success.
        for child in children:
            if child.returncode is None:
                real_killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=1)

# Successful finish leaves child unreaped until group cleanup; no signal on repeated close.
t = Transport([sys.executable, '-c', 'import sys; sys.stdin.readline(); print("{}",flush=True)'],
              ROOT/'finish-order', timeout=2, cleanup=.5)
assert t.call({'op':'test'}, strict_json) == {}
t.finish()
assert t.process.returncode is None, 'finish reaped before group cleanup'
signals = []
def owned_signal(pgid, sig):
    assert t.process.returncode is None, 'signal after reap'
    signals.append(pgid); return real_killpg(pgid, sig)
with patch('adapter_io.os.killpg', owned_signal):
    t.close()
    first = len(signals)
    t.close()
    assert len(signals) == first, 'repeated close signalled reused PGID'
assert t.process.returncode == 0
results.append({'case':'finish-order-and-repeated-close','signals_before_reap':len(signals),
                'signals_after_reap':0,'returncode':t.process.returncode})
(ROOT/'results.json').write_text(json.dumps({'product_executions':0,'controls':results},indent=2)+'\n')
print(ROOT)
print(len(results), 'setup/ownership controls passed; product executions=0')
