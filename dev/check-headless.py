#!/usr/bin/env python3
"""Independent headless observation contracts. Controls only, no product coverage."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'headless'


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_inputs(directory=DATA):
    hashes = json.loads((directory / 'inputs.json').read_text())
    names = {'cases.json', 'h1-extra-cases.json', 'signed-fixtures.json',
             'rank-fixtures.json', 'rank-old-fixtures.json'}
    require(set(hashes) == names, 'input inventory differs')
    for name, digest in hashes.items():
        require(hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest,
                f'input hash differs: {name}')
    cases = json.loads((directory / 'cases.json').read_text())
    vectors = json.loads((directory / 'h1-extra-cases.json').read_text())
    fixtures = json.loads((directory / 'signed-fixtures.json').read_text())
    require({'HIGH_42', 'OLD_41', 'BOB_50', 'CAROL_50'} <= set(fixtures),
            'required signed labels absent')
    require({c['id'] for c in vectors['cases']} <= {c['id'] for c in cases},
            'preflight case omitted')
    spec = importlib.util.spec_from_file_location('legacy_grants', ROOT / 'check-grants.py')
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    # Reuse all original observations. Never filter supplied observations.
    expected = copy.deepcopy(legacy.EXPECTED)
    index = expected.index(['reopen', 'A2', 'R1']) + 1
    expected.insert(index, ['request', 'A2', 'R1'])
    cases.append({'id': 'e5-runtime', 'status': 'ready', 'expected': expected})
    return {c['id']: c for c in cases}, legacy


def check_trace(trace, expected):
    require(encode(trace) == encode(expected), 'ordered observations differ')


def check_raw(raw, case):
    require(type(raw) is dict and set(raw) == {
        'provenance', 'observations', 'complete', 'truncated'}, 'raw evidence fields')
    require(raw['complete'] is True and raw['truncated'] is False,
            'incomplete or truncated evidence')
    provenance = raw['provenance']
    require(type(provenance) is dict and set(provenance) == {
        'revision', 'adapter', 'command', 'case'}, 'provenance fields')
    require(all(type(v) is str and v.strip() for v in provenance.values()),
            'missing provenance')
    require(provenance['case'] == case, 'raw case mismatch')
    records = raw['observations']
    require(type(records) is list and bool(records), 'raw observations absent')
    for seq, record in enumerate(records, 1):
        require(type(record) is dict and set(record) == {
            'seq', 'grant', 'source', 'payload'}, 'raw record fields')
        require(type(record['seq']) is int and record['seq'] == seq,
                'raw sequence missing, duplicated or reordered')
        require(all(type(record[k]) is str and record[k].strip()
                    for k in ['grant', 'source']), 'raw scope absent')
        require(type(record['payload']) is dict and bool(record['payload']),
                'raw payload absent')


def corruptions(value):
    """Vary each observed leaf independently; leaks stay visible as extra values."""
    if type(value) is dict:
        for key in value:
            for replacement in corruptions(value[key]):
                changed = copy.deepcopy(value)
                changed[key] = replacement
                yield changed
    elif type(value) is list:
        yield value + ['forbidden-leak']
        for index, item in enumerate(value):
            for replacement in corruptions(item):
                changed = copy.deepcopy(value)
                changed[index] = replacement
                yield changed
    elif type(value) is bool:
        yield not value
        yield int(value)  # JSON bool/number confusion must fail under -O too.
    elif type(value) is int:
        yield value + 1
        yield value - 1
    elif value is None:
        yield 'OLD_41'
    else:
        yield 'forbidden-observation'


def rejects(action):
    try:
        action()
    except (OSError, ValueError):
        return
    raise RuntimeError('negative control accepted')


def self_test(cases, legacy):
    positives = negatives = 0
    for case in cases.values():
        expected = case['expected']
        check_trace(copy.deepcopy(expected), expected)
        positives += 1
        bad = [[], None, {}, expected + [['callback', 'A1', 'late']]]
        for index in range(len(expected)):
            bad.append(expected[:index] + expected[index + 1:])
            bad.append(expected[:index] + [expected[index]] + expected[index:])
        for index in range(len(expected) - 1):
            changed = copy.deepcopy(expected)
            changed[index:index + 2] = reversed(changed[index:index + 2])
            bad.append(changed)
        bad.extend(corruptions(expected))
        for trace in bad:
            rejects(lambda: check_trace(trace, expected))
        negatives += len(bad)
        print(f"{case['id']}: 1 positive, {len(bad)} negative, {case['status']}")
    # Preserve counterexample: old red/new green; old green/new red.
    strict = cases['e5-runtime']['expected']
    rejects(lambda: legacy.check(strict))
    legacy.check(legacy.EXPECTED)
    rejects(lambda: check_trace(legacy.EXPECTED, strict))
    # Explicit fresh admission controls: missing, wrong, before reopen,
    # after first release, duplicated. Full original controls still run in CI.
    index = strict.index(['request', 'A2', 'R1'])
    missing = strict[:index] + strict[index + 1:]
    wrong = copy.deepcopy(strict)
    wrong[index] = ['request', 'A2', 'R2']
    early = copy.deepcopy(missing)
    early.insert(index - 1, strict[index])
    late = copy.deepcopy(missing)
    late.insert(index + 1, strict[index])
    duplicate = strict[:index] + [strict[index]] + strict[index:]
    for trace in [missing, wrong, early, late, duplicate]:
        rejects(lambda: check_trace(trace, strict))
    print('E5 old/new: fresh request red/green; legacy green/red; '
          '5 focused fresh-request negatives PASS')
    # Evidence is separate; synthetic origin is explicit.
    raw = {'provenance': {'revision': 'synthetic', 'adapter': 'self-test',
                         'command': '--self-test', 'case': 'e5-runtime'},
           'complete': True, 'truncated': False,
           'observations': [{'seq': 1, 'grant': 'host', 'source': 'host',
                             'payload': {'synthetic': True}}]}
    check_raw(raw, 'e5-runtime')
    raw_bad = [None, {}, {**raw, 'complete': False}, {**raw, 'truncated': True},
               {**raw, 'observations': []}, {**raw, 'provenance': {}},
               {**raw, 'observations': raw['observations'] * 2}]
    for field in ['seq', 'grant', 'source', 'payload']:
        changed = copy.deepcopy(raw)
        del changed['observations'][0][field]
        raw_bad.append(changed)
    for field, value in [('seq', True), ('seq', 2), ('grant', ''),
                         ('source', ''), ('payload', {})]:
        changed = copy.deepcopy(raw)
        changed['observations'][0][field] = value
        raw_bad.append(changed)
    for field in raw:
        changed = copy.deepcopy(raw)
        del changed[field]
        raw_bad.append(changed)
    for evidence in raw_bad:
        rejects(lambda: check_raw(evidence, 'e5-runtime'))
    # End-to-end CLI exit behavior. Same interpreter preserves -O testing.
    with tempfile.TemporaryDirectory(prefix='headless-controls-') as temp:
        directory = Path(temp)
        trace_path, raw_path = directory / 'trace.json', directory / 'raw.json'
        trace_path.write_text(json.dumps(strict))
        raw_path.write_text(json.dumps(raw))
        command = [sys.executable] + (['-O'] if sys.flags.optimize else []) + [
            str(Path(__file__).resolve()), '--case', 'e5-runtime',
            '--trace', str(trace_path), '--raw', str(raw_path)]
        def run(exit_code):
            result = subprocess.run(command, capture_output=True, text=True)
            require(result.returncode == exit_code,
                    f'CLI exit {result.returncode}, expected {exit_code}: {result.stderr}')
        run(0)
        raw_path.unlink()
        run(1)
        raw_path.write_text('{')
        run(1)
        for evidence in raw_bad:
            raw_path.write_text(json.dumps(evidence))
            run(1)
        raw_path.write_text(json.dumps(raw))
        trace_path.write_text('{')
        run(1)
        trace_path.unlink()
        run(1)
        # Missing/corrupt pinned inputs must also fail, without changing repo.
        for source in DATA.glob('*.json'):
            (directory / source.name).write_bytes(source.read_bytes())
        load_inputs(directory)
        fixture = directory / 'signed-fixtures.json'
        fixture.write_text('{}')
        rejects(lambda: load_inputs(directory))
        fixture.unlink()
        rejects(lambda: load_inputs(directory))
    print(f'PASS: {positives} case positives, {negatives} trace negatives; '
          f'{len(raw_bad)} raw negatives; CLI missing/corrupt evidence rejects. '
          'COVERAGE GAP: no product or adapter tested.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--case')
    parser.add_argument('--trace', type=Path)
    parser.add_argument('--raw', type=Path)
    args = parser.parse_args()
    if args.self_test and any([args.case, args.trace, args.raw]):
        parser.error('--self-test takes no evidence arguments')
    if not args.self_test and not all([args.case, args.trace, args.raw]):
        parser.error('--case, --trace and --raw required together')
    try:
        cases, legacy = load_inputs()
        if args.self_test:
            self_test(cases, legacy)
        else:
            require(args.case in cases, 'unknown case')
            check_raw(json.loads(args.raw.read_text()), args.case)
            check_trace(json.loads(args.trace.read_text()), cases[args.case]['expected'])
            print(f'Supplied {args.case} observations match; raw evidence retained. '
                  'Origin/completeness unverified; no product coverage claim.')
    except (OSError, ValueError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
