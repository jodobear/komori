#!/usr/bin/env python3
"""Correlate E5 raw evidence. Offline consistency check, never runtime attestation.

Requires unchanged H1 oracles and explicit caller/SDK revision selection.
Self-test uses independent constructed evidence, never host output snapshots.
"""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SEALS = {
    'dev/check-headless.py': '8e20ef160c7c514256b59153e99903c45146a567d6c9a2c9f23b15bc8bca538b',
    'dev/check-grants.py': 'c830cf942bec71c82b8b58e099b5db2d600139b5e87a6f37fab4c2ee9e0425a4',
    'dev/headless/inputs.json': 'bc3e29e08098cdaa7a1bbdefda3f04953faa9bfee0facbe716bb493c2405e048',
}
BUILD = ['src/lib.rs', 'src/admission.rs', 'src/sessions.rs', 'examples/e5.rs', 'Cargo.toml', 'Cargo.lock', 'dev/run-host.py', 'build.rs']
LIMITS = dict(grants=2, sources=1, reads=1, profile_owners=1, cache_events=8,
              commits=8, ingress=16, delivery=16, diagnostics=16, record_bytes=65536,
              inputs_per_control=8, evidence_records=256, evidence_bytes=2097152,
              watchdog_ms=10000)
SOURCE = {'A1': 'R1', 'A2': 'R1', 'B1': 'R2', 'host': 'host'}
URL = {'A1': 'wss://r1.example/', 'A2': 'wss://r1.example/', 'B1': 'wss://r2.example/'}
REQUEST = {'A1': 1, 'B1': 2, 'A2': 3}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def enc(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))


def same(actual, expected, where):
    need(enc(actual) == enc(expected), f'{where}: contradictory, missing or extra evidence')


def bounded(value, lower, upper, where):
    need(type(value) is int and lower <= value <= upper, f'{where}: integer outside {lower}..{upper}')


def git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True)
    need(result.returncode == 0, 'git failed: ' + result.stderr.decode(errors='replace'))
    return result.stdout


def oracle(root):
    for name, seal in SEALS.items():
        need(digest((root / name).read_bytes()) == seal, f'unchanged oracle/input seal differs: {name}')
    spec = importlib.util.spec_from_file_location('headless_oracle', root / 'dev/check-headless.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases, _ = module.load_inputs()
    return module, cases['e5-runtime']['expected'], module.strict_json(
        (root / 'dev/headless/signed-fixtures.json').read_text())


def snapshot(fixtures, grant, labels=(), current=None, results=(), revision=0, pending=True):
    return dict(cache=[[fixtures[x], [URL[grant]]] for x in labels],
                caller='caller-b' if grant == 'B1' else 'caller-a',
                current=fixtures[current]['id'] if current else None,
                diagnostics=[], pending_read=pending, queued_callbacks=0,
                results=[fixtures[x]['id'] for x in results], revision=revision,
                source=URL[grant], terminal=None)


def model(fixtures, trace, sdk, request_ids=None):
    """Derive scheduled facts from independent contract + pinned signed inputs.

    No signature/rank/store algorithm. Tie winner is explicit fixture schedule.
    Timing/control metrics carry separate checked ranges below.
    """
    request_ids = REQUEST if request_ids is None else request_ids
    records = []
    def raw(grant, payload):
        records.append(dict(seq=len(records)+1, grant=grant, source=SOURCE[grant], payload=payload))
    def step(index, observation):
        row = trace[index]
        raw(row[1] if len(row) > 1 else 'host', dict(normalized=row, observation=observation))
    def snap(grant, milestone, **kwargs):
        raw(grant, dict(milestone=milestone, snapshot=snapshot(fixtures, grant, **kwargs)))
    def fid(label):
        return fixtures[label]['id']
    def owner():
        return dict(grant='A1', request_id=request_ids['A1'])
    raw('host', dict(author=fixtures['HIGH_42']['pubkey'], bindings=[
        ['A1', 'R1', URL['A1']], ['B1', 'R2', URL['B1']]], limits=LIMITS, sdk=sdk))
    step(0, dict(request_id=request_ids['A1']))
    step(1, dict(request_id=request_ids['B1']))
    raw('A1', dict(input=fixtures['HIGH_42'], request_id=request_ids['A1']))
    step(2, dict(callback_count=1, callback_id=fid('HIGH_42')))
    snap('A1', 'after_callback', labels=['HIGH_42'], current='HIGH_42', results=['HIGH_42'], revision=1)
    snap('B1', 'absence')
    step(3, dict(revision=0, queued_callbacks=0))
    raw('A1', dict(input=fixtures['LOW_42'], request_id=request_ids['A1']))
    step(4, dict(callback_id=fid('LOW_42'), pending_callbacks=1, owner=owner()))
    step(5, dict(input=fixtures['STRAY_D_44'], worker_ready=True, owner=owner()))
    snap('A1', 'before_revoke', labels=['LOW_42', 'HIGH_42'], current='LOW_42', results=['HIGH_42'], revision=2)
    step(6, dict(pending_before=True))
    step(7, dict(old_snapshot_error='Revoked', revoke_us=0))
    step(8, dict(snapshot=snapshot(fixtures, 'A2', pending=False)))
    step(9, dict(request_id=request_ids['A2']))
    step(10, dict(callback_id=fid('LOW_42'), result={'Err': 'Revoked'}, owner=owner()))
    step(11, dict(input_id=fid('STRAY_D_44'), send_result={'Err': 'Revoked'},
                  worker_joined=True, cancelled_receiver_observed=True, owner=owner()))
    step(12, dict(read_error={'Err': 'Revoked'}))
    raw('host', dict(milestone='old_releases_drained', callbacks_before=1, callbacks_after=1, monitored_turns=32))
    snap('A2', 'absence')
    step(13, dict(revision=0, queued_callbacks=0))
    snap('B1', 'absence')
    step(14, dict(revision=0, queued_callbacks=0))
    for grant, index, count in [('A2', 15, 2), ('B1', 16, 3)]:
        raw(grant, dict(input=fixtures['OLD_41'], request_id=request_ids[grant]))
        step(index, dict(callback_id=fid('OLD_41'), callback_count=count))
        snap(grant, 'after_callback', labels=['OLD_41'], current='OLD_41', results=['OLD_41'], revision=1)
    step(17, dict(active_grants=0))
    for grant in ['A2', 'B1']:
        raw(grant, dict(post_stop_input=fixtures['HIGH_42'], result={'Err': 'Revoked'}))
    step(18, dict(active_grants=0, callbacks_before=3, callbacks_after=3, cleanup_us=0,
                  control_checks=68, drain_turns=32, max_turn_inputs=1, pending_workers=0, worker_joined=True))
    return records


def correlate(raw, trace, journal, expected, fixtures, sdk, module):
    module.check_raw(raw, 'e5-runtime')
    module.check_trace(trace, expected)
    records = raw['observations']
    same(journal, records, 'journal vs raw')
    same([r['payload']['normalized'] for r in records if 'normalized' in r['payload']], trace, 'raw vs trace')
    need(len(records) <= 256 and sum(len(enc(r).encode()) for r in records) <= 2097152, 'raw evidence cap')
    for record in records:
        need(len(enc(record).encode()) <= 65536, 'raw record cap')
    need(len(records) == 34, 'raw schedule missing/extra records')
    request_ids = {}
    for grant, index in [('A1', 1), ('B1', 2), ('A2', 15)]:
        ident = records[index]['payload'].get('observation', {}).get('request_id')
        bounded(ident, 1, 2**64-1, grant+' observed request ID')
        request_ids[grant] = ident
    wanted = model(fixtures, expected, sdk, request_ids)
    # Check every supplied field, including forbidden sightings. Never filter raw.
    actual = copy.deepcopy(records)
    missing = []
    for index in [9, 10, 16, 17]:
        obs = actual[index]['payload'].get('observation', {})
        if 'owner' not in obs:
            missing.append(f'row {index+1}: host-owned grant/request envelope')
            # Compare existing fields first, then fail on absent owner hooks below.
            wanted[index]['payload']['observation'].pop('owner')
    for index, field, lower, upper in [(13, 'revoke_us', 0, 999999),
                                      (33, 'cleanup_us', 0, 999999),
                                      (33, 'control_checks', 68, 68),
                                      (33, 'max_turn_inputs', 1, 8)]:
        obs = actual[index]['payload'].get('observation', {})
        bounded(obs.get(field), lower, upper, f'row {index+1} {field}')
        obs[field] = wanted[index]['payload']['observation'][field]
    for index, (record, fact) in enumerate(zip(actual, wanted), 1):
        same(record, fact, f'raw row {index} scheduled facts')
    need(not missing, 'MISSING HOOKS: ' + '; '.join(missing))


def binding_check(root, revision, sdk, binary, raw, binding, module):
    need(re.fullmatch('[0-9a-f]{40}', revision) is not None, 'expected revision must be full SHA')
    need(re.fullmatch('[0-9a-f]{40}', sdk) is not None, 'expected SDK revision must be full SHA')
    same(git(root, 'rev-parse', 'HEAD').decode().strip(), revision, 'caller HEAD')
    need(not git(root, 'status', '--porcelain', '--untracked-files=all').strip(), 'caller checkout dirty')
    adapter = digest((root/'examples/e5.rs').read_bytes() + (root/'dev/run-host.py').read_bytes())
    command = module.strict_json(raw['provenance']['command'])
    same(command, [str(binary.resolve())], 'recorded binary command')
    same(raw['provenance'], dict(revision=revision, adapter='sha256:'+adapter,
                                command=raw['provenance']['command'], case='e5-runtime'), 'raw provenance')
    for key, value in dict(revision=revision, adapter=adapter, binary_sha256=digest(binary.read_bytes()), watchdog_seconds=10).items():
        same(binding.get(key), value, 'binding '+key)
    # Coordinator selects SDK independently; lock must resolve the same source.
    lock = (root/'Cargo.lock').read_text()
    blocks = lock.split('[[package]]')
    package = [b for b in blocks if re.search(r'^name = "applecider"$', b, re.M)]
    need(len(package) == 1, 'SDK lock package absent/ambiguous')
    need(re.search(r'^source = "git\+[^"\n]+#'+sdk+r'"$', package[0], re.M) is not None, 'selected SDK differs from lock')
    inputs = ','.join(git(root, 'hash-object', *BUILD).decode().splitlines())
    need('build_revision' in binding and 'build_inputs' in binding,
         'MISSING HOOK: retain runtime build_revision/build_inputs in binding.json')
    same(binding, dict(revision=revision, adapter=adapter, binary_sha256=digest(binary.read_bytes()),
                       watchdog_seconds=10, build_revision=revision, build_inputs=inputs), 'compiled source binding')


def read_json(path, module):
    data = path.read_bytes()
    need(len(data) <= 3*1024*1024, 'evidence file cap: '+path.name)
    return module.strict_json(data.decode('utf-8'))


def verify(args, module, expected, fixtures):
    directory = args.evidence
    raw = read_json(directory/'raw.json', module)
    trace = read_json(directory/'e5.json', module)
    journal_bytes = (directory/'observations.jsonl').read_bytes()
    need(len(journal_bytes) <= 3*1024*1024 and journal_bytes.endswith(b'\n'), 'journal cap/final newline')
    journal = [module.strict_json(line.decode('utf-8')) for line in journal_bytes.splitlines()]
    need((directory/'runtime.stderr').read_bytes() == b'', 'runtime stderr nonempty')
    correlate(raw, trace, journal, expected, fixtures, args.expected_sdk_revision, module)
    binding_check(args.checkout, args.expected_revision, args.expected_sdk_revision,
                  args.binary, raw, read_json(directory/'binding.json', module), module)


def self_test(args, module, expected, fixtures):
    """Construct facts independently. CLI controls use scratch-only fake Git checkout."""
    sdk = args.expected_sdk_revision
    records = model(fixtures, expected, sdk)
    raw = dict(provenance=dict(revision=args.expected_revision, adapter='synthetic',
                              command='["synthetic"]', case='e5-runtime'),
               observations=records, complete=True, truncated=False)
    correlate(raw, expected, records, expected, fixtures, sdk, module)
    renumbered = model(fixtures, expected, sdk, {'A1': 101, 'B1': 102, 'A2': 103})
    correlate({**raw, 'observations': renumbered}, expected, renumbered, expected, fixtures, sdk, module)
    count = 0
    def reject(action, label):
        nonlocal count
        try:
            action()
        except (ValueError, OSError, KeyError, TypeError, IndexError):
            count += 1
            return
        raise RuntimeError('negative control accepted: '+label)
    # Every raw leaf: catches contradictory fields even with matching journal.
    def leaves(value, path=()):
        if type(value) is dict:
            for key, child in value.items():
                yield from leaves(child, path+(key,))
        elif type(value) is list:
            if not value:
                yield path, ['forbidden-sighting']
            for key, child in enumerate(value):
                yield from leaves(child, path+(key,))
        else:
            replacement = not value if type(value) is bool else 'contradiction'
            yield path, replacement
    for path, value in leaves(records):
        changed = copy.deepcopy(records)
        owner = changed
        for key in path[:-1]:
            owner = owner[key]
        owner[path[-1]] = value
        bad = {**raw, 'observations': changed}
        reject(lambda: correlate(bad, expected, changed, expected, fixtures, sdk, module), str(path))
    for index in range(len(records)):
        for kind in ['delete', 'repeat', 'late']:
            if kind == 'late' and index == len(records)-1:
                continue
            changed = copy.deepcopy(records)
            row = changed.pop(index)
            if kind == 'repeat':
                changed[index:index] = [row, row]
            elif kind == 'late':
                changed.append(row)
            for seq, record in enumerate(changed, 1):
                record['seq'] = seq
            bad = {**raw, 'observations': changed}
            reject(lambda: correlate(bad, expected, changed, expected, fixtures, sdk, module), kind)
    for index in range(len(expected)):
        bad = expected[:index] + expected[index+1:]
        reject(lambda: correlate(raw, bad, records, expected, fixtures, sdk, module), 'summary deletion')
    reject(lambda: correlate(raw, expected, records[:-1], expected, fixtures, sdk, module), 'journal mismatch')
    for index in [9, 10, 16, 17]:
        changed = copy.deepcopy(records)
        del changed[index]['payload']['observation']['owner']
        reject(lambda: correlate({**raw, 'observations': changed}, expected, changed, expected, fixtures, sdk, module), 'missing owner')
    for text in ['{"a":1,"\\u0061":1}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e999}']:
        reject(lambda: module.strict_json(text), 'strict JSON')
    print(f'PASS synthetic correlation controls: 2 positives, {count} negatives; no product execution')
    cli_controls(args, module, expected, records)


def cli_controls(args, module, expected, records):
    # Deliberately invented binary/attestation. This checks validation plumbing,
    # not whether bytes came from a compiler or execution.
    with tempfile.TemporaryDirectory(prefix='controls-', dir=args.scratch) as temp:
        directory = Path(temp)
        original = args.checkout
        root = directory/'caller'
        names = set(BUILD) | set(SEALS) | {'dev/headless/'+name for name in [
            'cases.json', 'h1-extra-cases.json', 'signed-fixtures.json',
            'rank-fixtures.json', 'rank-old-fixtures.json']}
        for name in names:
            path = root/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git(original, 'show', args.expected_revision+':'+name))
        args = copy.copy(args)
        args.checkout = root
        # Synthetic subprocess substitutes only read-only Git metadata. No Git
        # repository created; no caller mutations; production CLI unchanged.
        build_inputs = ','.join(git(original, 'rev-parse', args.expected_revision+':'+name).decode().strip()
                                for name in BUILD)
        replies = [args.expected_revision+'\n', '', build_inputs.replace(',', '\n')+'\n']
        driver = ('import importlib.util,sys; sys.dont_write_bytecode=True; '
                  's=importlib.util.spec_from_file_location("checker",sys.argv[1]); '
                  'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); '
                  'replies='+repr(replies)+'; '
                  'm.git=lambda root,*a: replies[0 if a==("rev-parse","HEAD") else '
                  '1 if a==("status","--porcelain","--untracked-files=all") else '
                  '2 if a==("hash-object",*m.BUILD) else 99].encode(); '
                  'sys.argv=sys.argv[1:]; sys.exit(m.main())')
        binary = directory/'synthetic-binary'
        binary.write_bytes(b'synthetic, never executed')
        adapter = digest((args.checkout/'examples/e5.rs').read_bytes() + (args.checkout/'dev/run-host.py').read_bytes())
        binding = dict(revision=args.expected_revision, adapter=adapter,
                       binary_sha256=digest(binary.read_bytes()), watchdog_seconds=10,
                       build_revision=args.expected_revision,
                       build_inputs=build_inputs)
        raw = dict(provenance=dict(revision=args.expected_revision, adapter='sha256:'+adapter,
                                  command=enc([str(binary.resolve())]), case='e5-runtime'),
                   observations=records, complete=True, truncated=False)
        saved = {'raw.json': enc(raw), 'e5.json': enc(expected), 'binding.json': enc(binding),
                 'observations.jsonl': ''.join(enc(r)+'\n' for r in records), 'runtime.stderr': ''}
        def reset():
            for name, data in saved.items():
                (directory/name).write_text(data)
        command = [sys.executable] + (['-O'] if sys.flags.optimize else []) + ['-c', driver,
            str(Path(__file__).resolve()), '--checkout', str(args.checkout),
            '--expected-revision', args.expected_revision, '--expected-sdk-revision', args.expected_sdk_revision,
            '--binary', str(binary), '--evidence', str(directory)]
        count = 0
        def run(code, extra=()):
            nonlocal count
            result = subprocess.run(command+list(extra), capture_output=True, text=True)
            need(result.returncode == code, f'CLI expected {code}, got {result.returncode}: {result.stderr}')
            count += 1
        reset()
        run(0)
        for name in saved:
            reset()
            (directory/name).unlink()
            run(1)
        for field in binding:
            reset()
            bad = dict(binding)
            bad[field] = 'tampered'
            (directory/'binding.json').write_text(enc(bad))
            run(1)
        for field in ['build_revision', 'build_inputs']:
            reset()
            bad = dict(binding)
            del bad[field]
            (directory/'binding.json').write_text(enc(bad))
            run(1)
        for field in raw['provenance']:
            reset()
            bad = copy.deepcopy(raw)
            bad['provenance'][field] = 'tampered'
            (directory/'raw.json').write_text(enc(bad))
            run(1)
        for field in ['complete', 'truncated']:
            reset()
            (directory/'raw.json').write_text(enc({**raw, field: not raw[field]}))
            run(1)
        for name in ['raw.json', 'e5.json', 'binding.json', 'observations.jsonl']:
            for text in ['{"a":1,"\\u0061":1}', '{"a":NaN}', '{"a":Infinity}', '{"a":1e999}']:
                reset()
                (directory/name).write_text(text+'\n')
                run(1)
        for extra in [('--expected-revision', '0'*40), ('--expected-sdk-revision', '0'*40)]:
            reset()
            run(1, extra)
        reset()
        binary.write_bytes(b'tampered binary')
        run(1)
        binary.write_bytes(b'synthetic, never executed')
        reset()
        changed = copy.deepcopy(records)
        changed[3]['payload']['input']['content'] = 'forbidden-sighting'
        # Contradiction persists in both raw and journal. Trace unchanged.
        (directory/'raw.json').write_text(enc({**raw, 'observations': changed}))
        (directory/'observations.jsonl').write_text(''.join(enc(r)+'\n' for r in changed))
        run(1)
        preserved = args.scratch/'counterexample-contradictory-input'
        preserved.mkdir(exist_ok=True)
        # Retain a synthetic contradiction and its unchanged trace. No binary or
        # origin claim accompanies this counterexample.
        for name in ['raw.json', 'e5.json', 'observations.jsonl']:
            (preserved/name).write_bytes((directory/name).read_bytes())
        (preserved/'ORIGIN.txt').write_text('Synthetic control only. Input content contradicts pinned signed fixture; trace unchanged. Never executed.\n')
        reset()
        (directory/'observations.jsonl').write_text(saved['observations.jsonl'].splitlines()[0]+'\n')
        run(1)
        # Timing/control ranges: exercise type/boundary behavior via actual CLI.
        for index, field, low, high in [(13, 'revoke_us', 0, 999999),
                                        (33, 'cleanup_us', 0, 999999),
                                        (33, 'control_checks', 68, 68),
                                        (33, 'max_turn_inputs', 1, 8)]:
            for value, code in [(low, 0), (high, 0), (low-1, 1), (high+1, 1),
                                (True, 1), (False, 1), (float(low), 1), (str(low), 1), (None, 1)]:
                reset()
                changed = copy.deepcopy(records)
                changed[index]['payload']['observation'][field] = value
                (directory/'raw.json').write_text(enc({**raw, 'observations': changed}))
                (directory/'observations.jsonl').write_text(''.join(enc(r)+'\n' for r in changed))
                run(code)
        print(f'PASS CLI controls: {count} exits checked; synthetic binary never executed')


def main():
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--expected-revision', required=True)
    parser.add_argument('--expected-sdk-revision', required=True)
    parser.add_argument('--binary', type=Path)
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--scratch', type=Path)
    args = parser.parse_args()
    if args.self_test and not args.scratch:
        parser.error('--self-test requires --scratch')
    if args.self_test and (args.binary or args.evidence):
        parser.error('--self-test takes no binary/evidence')
    if not args.self_test and not (args.binary and args.evidence):
        parser.error('--binary and --evidence required')
    try:
        module, expected, fixtures = oracle(args.checkout)
        if args.self_test:
            self_test(args, module, expected, fixtures)
        else:
            verify(args, module, expected, fixtures)
            print('PASS offline E5 correlation and binding; source authenticity/completeness require independent review')
    except (OSError, ValueError, KeyError, TypeError, IndexError, UnicodeError) as error:
        print('FAIL: '+str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
