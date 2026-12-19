"""Focused synthetic oracle/transport controls. Zero product executions."""
import copy
import argparse
import tempfile
import hashlib
import fcntl
import adapter_io
import json
import os
from pathlib import Path
import subprocess
import signal
import sys
import time
import traceback

from adapter_io import Transport
from host_contract import active_denial, rejected_remap, strict_json, unchanged
from schema import response

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fixtures', type=Path, required=True)
parser.add_argument('--output-root', type=Path, default=Path(tempfile.gettempdir()))
args = parser.parse_args()
RUN = Path(tempfile.mkdtemp(prefix='lifecycle-controls-', dir=args.output_root))
results = []
empty = {'status': 'ok', 'active_grants': 0, 'snapshots': {'A': None, 'B': None},
         'requests': [], 'callbacks': [], 'value': None}
fixtures = strict_json(args.fixtures.read_text())
def view(caller, source):
    return {'results': [], 'cache': [], 'current': None, 'revision': 0, 'diagnostics': [],
            'source': source, 'caller': caller, 'pending_read': True, 'queued_callbacks': 0, 'terminal': None}
active = copy.deepcopy(empty)
active['active_grants'] = 2
active['snapshots'] = {'A': view('A', 'wss://r1.example/'), 'B': view('B', 'wss://r2.example/')}
active['requests'] = [{'caller': 'A', 'source': 'wss://r1.example/', 'token': 'r1'},
                      {'caller': 'B', 'source': 'wss://r2.example/', 'token': 'r2'}]
active['snapshots']['B'].update(cache=[[fixtures['OLD_41'], ['wss://r2.example/']]],
                               current=fixtures['OLD_41']['id'], revision=1,
                               results=[fixtures['OLD_41']['id']])
def check(name, fn, red=False):
    try:
        fn()
    except (AssertionError, ValueError) as error:
        assert red, (name, error)
        results.append({'name': name, 'expected': 'reject', 'rejected': True,
                        'error': str(error)[:250], 'line': traceback.extract_tb(error.__traceback__)[-1].line})
    else:
        assert not red, name
        results.append({'name': name, 'expected': 'accept', 'accepted': True})

def valid(row, op='observe', tokens=None):
    response(row, op, set() if tokens is None else tokens)

check('schema-empty', lambda: valid(empty))
check('schema-populated', lambda: valid(active))
for name, mutate in [
    ('missing-value', lambda r: r.pop('value')),
    ('extra-field', lambda r: r.update(extra=0)),
    ('bool-grants', lambda r: r.update(active_grants=True)),
    ('bool-revision', lambda r: r['snapshots']['A'].update(revision=False)),
    ('bool-queued', lambda r: r['snapshots']['A'].update(queued_callbacks=False)),
    ('missing-caller', lambda r: r['snapshots']['A'].pop('caller')),
    ('wrong-caller', lambda r: r['snapshots']['A'].update(caller='B')),
    ('wrong-pending-type', lambda r: r['snapshots']['A'].update(pending_read=1)),
    ('numeric-request-token', lambda r: r['requests'][0].update(token=1)),
    ('empty-request-token', lambda r: r['requests'][0].update(token='')),
    ('reused-request-token', lambda r: r['requests'][1].update(token='r1')),
    ('unknown-source', lambda r: r['requests'][0].update(source='wss://other.example/')),
    ('bad-callback', lambda r: r['callbacks'].append({'caller':'B','source':'wss://r2.example/','event_id':False})),
    ('bad-diagnostic', lambda r: r['snapshots']['A']['diagnostics'].append(1)),
    ('bad-event-time', lambda r: r['snapshots']['B']['cache'][0][0].update(created_at=True)),
    ('extra-event-field', lambda r: r['snapshots']['B']['cache'][0][0].update(extra='x')),
    ('bad-tag-field', lambda r: r['snapshots']['B']['cache'][0][0].update(tags=[[1]])),
    ('foreign-cache-source', lambda r: r['snapshots']['B']['cache'][0][1].append('wss://r1.example/')),
]:
    row = copy.deepcopy(active); mutate(row)
    check(name, lambda row=row: valid(row), red=True)
held = copy.deepcopy(active)
held['value'] = {'token': 'delivery-1', 'event_id': fixtures['HIGH_42']['id']}
seen = set()
check('first-held-alias', lambda: valid(held, 'hold', seen))
check('reused-held-alias', lambda: valid(held, 'hold', seen), red=True)
for value in [None, {'token': 3, 'event_id': fixtures['HIGH_42']['id']}, {'token': 'd'}]:
    row = copy.deepcopy(held); row['value'] = value
    check('invalid-held-value-' + str(len(results)), lambda row=row: valid(row, 'hold'), red=True)
check('namespace-separation', lambda: valid(dict(active, value={'token':'r1','event_id':fixtures['HIGH_42']['id']}), 'hold'))
check('stopped-equality', lambda: unchanged(empty, empty))
for field in ['callbacks', 'requests', 'active_grants', 'snapshots']:
    row = copy.deepcopy(empty)
    row[field] = {'callbacks': [{'caller':'B','source':'wss://r2.example/','event_id':fixtures['HIGH_42']['id']}],
                  'requests': active['requests'], 'active_grants':1, 'snapshots':active['snapshots']}[field]
    (RUN / ('terminal-' + field + '.json')).write_text(json.dumps(row, indent=2))
    check('terminal-' + field, lambda row=row: unchanged(row, empty), red=True)
rejected = dict(copy.deepcopy(active), status='denied')
check('active-remap-rejected-unchanged', lambda: rejected_remap(rejected, active))
check('active-same-source-allow-false-success', lambda: rejected_remap(active, active), red=True)
for field in ['requests', 'callbacks', 'snapshots']:
    bad = copy.deepcopy(rejected)
    if field == 'requests': bad[field].append({'caller':'A','source':'wss://r3.example/','token':'r3'})
    elif field == 'callbacks': bad[field].append({'caller':'A','source':'wss://r1.example/','event_id':fixtures['HIGH_42']['id']})
    else: bad['snapshots']['A']['source'] = 'wss://r3.example/'
    check('active-remap-mutates-' + field, lambda bad=bad: rejected_remap(bad, active), red=True)
revoked = copy.deepcopy(active); revoked['snapshots']['A'] = None; revoked['active_grants'] = 1
check('active-deny-revokes-keeps-sibling', lambda: active_denial(revoked, active))
check('active-deny-leaves-grant', lambda: active_denial(active, active), red=True)
bad = copy.deepcopy(revoked); bad['snapshots']['B']['revision'] += 1
check('active-deny-changes-sibling', lambda: active_denial(bad, active), red=True)

check('approval-view', lambda: valid(dict(active, value={'source':'wss://r1.example/', 'author':fixtures['HIGH_42']['pubkey']}), 'approval'))
check('cleared-approval', lambda: valid(revoked, 'approval'))
check('approval-extra-field', lambda: valid(dict(active, value={'source':'wss://r1.example/', 'author':fixtures['HIGH_42']['pubkey'], 'extra':1}), 'approval'), red=True)
late = copy.deepcopy(revoked)
late['callbacks'].append({'caller':'A','source':'wss://r1.example/','event_id':fixtures['HIGH_42']['id']})
check('active-deny-late-held-callback', lambda: unchanged(late, revoked), red=True)

# Controlled subprocesses exercise transport only, never a lifecycle model.
transport_cases = [
    ('complete-write', 'import sys,json; x=json.loads(sys.stdin.readline()); print(json.dumps({"bytes":len(x["padding"])}),flush=True)', 'normal'),
    ('blocked-write', 'import time; time.sleep(30)', 'write'),
    ('inherited-stdout', 'import subprocess,sys,json; sys.stdin.readline(); print("{}",flush=True); p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(30)"]); print(json.dumps({"descendant":p.pid}),file=sys.stderr,flush=True)', 'eof'),
    ('duplicate-json', 'import sys; sys.stdin.readline(); print(\'{"status":"ok","status":"denied"}\',flush=True)', 'read'),
    ('partial-eof', 'import sys; sys.stdin.readline(); sys.stdout.write(\'{"status":\'); sys.stdout.flush()', 'read'),
    ('oversize-response', 'import sys; sys.stdin.readline(); sys.stdout.write("x"*70000); sys.stdout.flush()', 'read'),
    ('stdout-total-overflow', 'import sys; sys.stdin.readline(); sys.stdout.write(" "*40000+"{}\\n"); sys.stdout.flush()', 'read'),
    ('stderr-overflow', 'import sys; sys.stdin.readline(); sys.stderr.write("e"*131072); sys.stderr.flush(); print("{}",flush=True)', 'read'),
    ('extra-output', 'import sys; sys.stdin.readline(); print("{}\\n{}",flush=True)', 'read'),
]
for name, program, mode in transport_cases:
    output = RUN / name
    sentinel = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, start_new_session=True) if name == 'inherited-stdout' else None
    old_cap = adapter_io.STDOUT
    if name == 'stdout-total-overflow': adapter_io.STDOUT = 32768
    transport = Transport([sys.executable, '-c', program], output, timeout=2 if mode == 'normal' else 0.4, cleanup=1)
    if mode in ['normal', 'write']:
        fcntl.fcntl(transport.process.stdin, fcntl.F_SETPIPE_SZ, 4096)
    failure = None
    try:
        command = {'padding':'x'*60000} if mode in ['normal','write'] else {'op':'probe'}
        row = transport.call(command, strict_json)
        if mode == 'normal': assert row == {'bytes':60000}
        transport.finish()
    except (AssertionError, ValueError, TimeoutError, BrokenPipeError, subprocess.TimeoutExpired) as error:
        failure = error
    finally:
        try: transport.close(failure)
        except AssertionError as error:
            failure = failure or error
    if sentinel is not None:
        try:
            assert sentinel.poll() is None, 'cleanup crossed owned adapter group'
        finally:
            sentinel.kill()
            sentinel.wait(timeout=1)
    adapter_io.STDOUT = old_cap
    state = json.loads((output / 'transport.json').read_text())
    assert state['cleanup_complete'], (name, state)
    assert state['stdout']['eof'] and state['stderr']['eof'], (name, state)
    assert (failure is None) == (mode == 'normal'), (name, failure)
    assert (output / 'adapter.stderr').stat().st_size <= 65536
    if name == 'complete-write':
        assert state['last_written_bytes'] == state['last_command_bytes']
        assert state['write_calls'] > 1
    if name == 'blocked-write': assert state['last_written_bytes'] < state['last_command_bytes']
    if name == 'duplicate-json': assert (output / 'adapter.stdout').read_bytes() == b'{"status":"ok","status":"denied"}\n'
    if name == 'stderr-overflow': assert state['stderr']['truncated']
    if name == 'stdout-total-overflow':
        assert state['stdout']['truncated'] and (output / 'adapter.stdout').stat().st_size == 32768
    if name == 'inherited-stdout':
        descendant = json.loads((output / 'adapter.stderr').read_text())['descendant']
        stat = Path(f'/proc/{descendant}/stat')
        assert not stat.exists() or stat.read_text().split(') ')[1][0] == 'Z', 'descendant still live'
    if name == 'partial-eof': assert state['partial_stdout_bytes'] > 0
    results.append({'name':name,'expected':'accept' if mode=='normal' else 'reject',
                    'failure':repr(failure),'product_checks_executed':0,'transport':str(output/'transport.json')})
(RUN / 'results.json').write_text(json.dumps({'product_checks_executed':0,'controls':results}, indent=2)+'\n')
print(RUN)
print(len(results), 'focused controls passed; product checks executed=0')
