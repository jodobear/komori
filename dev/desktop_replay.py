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

def check_metadata(process, expected):
    received, observed = process.read(process.started+1,process.started)
    oracle.require(oracle.same(observed,expected),'compiled desktop source/SDK binding mismatch')
    process.finish(0,deadline=received+1)

def compiled_binding(binary, output, expected):
    output.mkdir(parents=True,exist_ok=False)
    command=[str(binary),'--build-binding']
    (output/'selection.json').write_text(json.dumps(dict(case='compiled',command=command))+'\n')
    (output/'binary.json').write_text(json.dumps(dict(path=str(binary),sha256=digest(binary)))+'\n')
    process = oracle.Process(command, output)
    error = None
    try:
        process.record(dict(launch=command,pid=process.process.pid,started=process.started))
        check_metadata(process,expected)
    except BaseException as caught:
        error = caught
    finally:
        cleanup = process.cleanup()
    if error is not None:
        error.add_note('compiled binding cleanup: '+repr(cleanup)[:1024])
        raise error
    oracle.require(cleanup['complete'] and process.finished and not cleanup['forced_live_leader'],
                   'compiled binding cleanup failed')
    (output/'result.json').write_text(json.dumps(dict(case='compiled',selected=1,**{'pass':True},cleanup=cleanup))+'\n')

def validate_replay(output, binary, expected):
    output, binary = Path(output), Path(binary)
    from desktop_saved import SavedProcess, FILES, load
    record = oracle.decode(load(output/'binding.json',1024*1024))
    required={folder+'/'+file for folder in ['compiled',*oracle.cases()] for file in FILES}
    oracle.require(set(record['evidence'])==required,'complete replay evidence required')
    oracle.require(oracle.same(record['build'], expected), 'desktop source/SDK/archive binding mismatch')
    oracle.require(record['binary'] == str(binary.resolve()) and record['binary_sha256'] == digest(binary),
                   'desktop binary mismatch')
    oracle.require(oracle.same(record['evidence'], evidence_files(output)), 'desktop evidence manifest mismatch')
    metadata=SavedProcess([str(binary.resolve()),'--build-binding'],output/'compiled','compiled',record['binary_sha256'])
    check_metadata(metadata,expected)
    cleanup=metadata.cleanup()
    oracle.require(oracle.same(metadata.result,dict(case='compiled',selected=1,**{'pass':True},cleanup=cleanup)),
                   'metadata result mismatch')
    oracle.require(record['cases']==list(oracle.cases()),'all nine desktop cases required')
    for case in oracle.cases():
        process=SavedProcess([str(binary.resolve())],output/case,case,record['binary_sha256'])
        recomputed=dict(case=case,selected=1)
        recomputed.update(oracle.check_case(process,case))
        recomputed['cleanup']=process.cleanup()
        oracle.require(oracle.same(process.result,recomputed),'case result/observation mismatch')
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
