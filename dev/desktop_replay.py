"""Trusted native desktop replay and offline archive evidence gate."""
import hashlib
import json
import os
from pathlib import Path
from desktop_binding import desktop_binding
from host_binding import ROOT, run
import desktop_contract as oracle

def digest(path):
    oracle.require(path.is_file() and path.stat().st_size <= 128*1024*1024, 'bounded file required')
    return hashlib.sha256(path.read_bytes()).hexdigest()

def evidence_files(output):
    return {str(p.relative_to(output)): digest(p) for p in sorted(output.rglob('*'))
            if p.is_file() and p != output/'binding.json'}

def compiled_binding(binary, output, expected):
    process = oracle.Process([str(binary), '--build-binding'], output)
    error = None
    try:
        _, observed = process.read(process.started+1, process.started)
        oracle.require(oracle.same(observed, expected), 'compiled desktop source/SDK binding mismatch')
        process.finish(0)
    except BaseException as caught:
        error = caught
    finally:
        cleanup = process.cleanup()
    if error is not None:
        error.add_note('compiled binding cleanup: '+repr(cleanup)[:1024])
        raise error
    oracle.require(cleanup['complete'] and process.finished and not cleanup['forced_live_leader'],
                   'compiled binding cleanup failed')

def validate_replay(output, binary, expected):
    output, binary = Path(output), Path(binary)
    record = oracle.decode((output/'binding.json').read_bytes())
    oracle.require(oracle.same(record['build'], expected), 'desktop source/SDK/archive binding mismatch')
    oracle.require(record['binary'] == str(binary.resolve()) and record['binary_sha256'] == digest(binary),
                   'desktop binary mismatch')
    oracle.require(oracle.same(record['evidence'], evidence_files(output)), 'desktop evidence manifest mismatch')
    compiled = oracle.decode((output/'compiled/transport/adapter.stdout').read_bytes())
    oracle.require(oracle.same(compiled, expected), 'compiled desktop source/SDK binding mismatch')
    setup_cleanup = oracle.decode((output/'compiled/transport/cleanup.json').read_bytes())
    oracle.require(setup_cleanup['complete'] is True and setup_cleanup['direct_child_reaped'] is True
                   and setup_cleanup['pipe_eof'] is True and setup_cleanup['group_sweep_before_reap'] is True
                   and setup_cleanup['forced_live_leader'] is False and not setup_cleanup['errors'],
                   'compiled binding cleanup incomplete')
    cases = oracle.cases()
    oracle.require(record['cases'] == list(cases), 'all nine desktop cases required')
    for case, rows in cases.items():
        dest = output/case
        result = oracle.decode((dest/'result.json').read_bytes())
        cleanup = oracle.decode((dest/'transport/cleanup.json').read_bytes())
        oracle.require(result['pass'] is True and result['selected'] == 1 and
                       type(result['selected']) is int and result['case'] == case, 'desktop case failed')
        oracle.require(oracle.same(cleanup,result['cleanup']) and cleanup['complete'] is True and
                       cleanup['direct_child_reaped'] is True and cleanup['pipe_eof'] is True and
                       cleanup['group_sweep_before_reap'] is True and
                       cleanup['forced_live_leader'] is False and not cleanup['errors'], 'desktop cleanup incomplete')
        identity = oracle.decode((dest/'binary.json').read_bytes())
        oracle.require(identity == dict(path=str(binary.resolve()),sha256=record['binary_sha256']),
                       'desktop case binary mismatch')
        raw = (dest/'transport/adapter.stdout').read_bytes()
        oracle.require(raw.endswith(b'\n') and not (dest/'transport/adapter.stderr').read_bytes(),
                       'desktop framing/stderr mismatch')
        observed = [oracle.decode(line) for line in raw.splitlines()]
        journal = [oracle.decode(line) for line in (dest/'transport/journal.jsonl').read_bytes().splitlines()]
        responses = [j['response'] for j in journal if 'response' in j]
        oracle.require(oracle.same(observed,responses) and len(observed)==len(rows), 'desktop journal/record mismatch')
        last_ms, admission_ms = 0, None
        previous = None
        for row, value in zip(rows,observed):
            elapsed = value.pop('elapsed_ms',None)
            oracle.require(type(elapsed) is int and elapsed>=last_ms, 'monotonic elapsed_ms required')
            last_ms=elapsed
            oracle.require(oracle.same(value,row['expect']), 'desktop frozen observation mismatch')
            if case=='idle-timeout' and previous is not None and admission_ms is None and oracle.admission_transition(previous,value):
                admission_ms=elapsed
            if row['idle']:
                oracle.require(admission_ms is not None and 5000<=elapsed-admission_ms<=6000, 'desktop timeout mismatch')
                oracle.require(4.98<=result['timeout']['send_to_observed_seconds']<=6, 'desktop external timeout mismatch')
            previous=value
    return record

def replay(output, binary_root=None):
    expected = desktop_binding()
    runtime = expected['runtime_binding']
    if runtime['context']['mode']=='git-checkout':
        oracle.require(not run(['git','status','--porcelain']), 'commit before desktop replay')
    target=Path(os.environ.get('CARGO_TARGET_DIR',ROOT/'target')).resolve()
    if binary_root is None:
        binary_root=target/runtime['target'] if os.environ.get('CARGO_BUILD_TARGET') else target
    binary=Path(binary_root)/'debug/desktop-owner'
    before=digest(binary)
    for p in [*runtime['inputs'],*expected['desktop_inputs']]:
        oracle.require((ROOT/p).stat().st_mtime_ns<=binary.stat().st_mtime_ns, 'desktop binary older than inputs')
    output=Path(output).resolve()
    output.mkdir(exist_ok=False,parents=True)
    compiled_binding(binary,output/'compiled',expected)
    for case in oracle.cases():
        result=oracle.run_case([str(binary)],case,output/case)
        oracle.require(result['pass'] is True,'desktop case failed: '+case)
    oracle.require(digest(binary)==before,'desktop binary changed during replay')
    record=dict(build=expected,binary=str(binary.resolve()),binary_sha256=before,
                cases=list(oracle.cases()),evidence=evidence_files(output))
    (output/'binding.json').write_text(json.dumps(record,indent=2)+'\n')
    return validate_replay(output,binary,expected)
