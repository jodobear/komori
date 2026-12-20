#!/usr/bin/env python3
"""Independent headless observation contracts. Controls only, no product coverage."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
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


# Observed maxima/times, not configured values or required exact queue fill.
# Positive minima reflect exercised schedules; zero elapsed time remains valid.
OBSERVED_MINIMA = {
    'max_record_bytes': 1, 'cleanup_elapsed_ms_lte': 0,
    'input_events_between_control_checks_lte': 1, 'revoke_elapsed_ms_lte': 0,
    'rank_owners_lte': 1, 'cache_event_count_lte': 1, 'event_count_lte': 1,
    'retained_event_bytes_lte': 1, 'cleanup_ms_lte': 0,
    'live_grants_lte': 2, 'sources_per_grant_lte': 1,
    'reads_per_grant_lte': 1, 'views_per_grant_lte': 1,
}


def strict_json(text):
    def object_pairs(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, f'duplicate JSON key: {key}')
            result[key] = value
        return result

    def constant(value):
        raise ValueError(f'non-finite JSON constant: {value}')

    def finite_float(value):
        number = float(value)
        require(math.isfinite(number), 'JSON float overflow')
        return number

    return json.loads(text, object_pairs_hook=object_pairs,
                      parse_constant=constant, parse_float=finite_float)


def unique_cases(cases):
    result = {}
    for case in cases:
        require(case['id'] not in result, f"duplicate case ID: {case['id']}")
        result[case['id']] = case
    return result


def resolve_cases(policy, vectors):
    cases = unique_cases(vectors['cases'])
    require(set(policy) == {'statuses', 'policies', 'additions'}, 'policy fields')
    require(set(policy['statuses']) == set(cases), 'status inventory differs')
    for ident, case in cases.items():
        require(policy['statuses'][ident] in ['ready', 'planned'], 'unknown status')
        case['status'] = policy['statuses'][ident]
    patched = set()
    for change in policy['policies']:
        require(set(change) <= {'cases', 'remove', 'prepend', 'replace'}, 'override fields')
        for ident in change['cases']:
            require(ident in cases and ident not in patched, 'missing or repeated policy reference')
            patched.add(ident)
            values = cases[ident]['expect'].copy()
            for key in change.get('remove', []):
                require(key in values, 'missing removal reference')
                del values[key]
            for key, value in change.get('replace', {}).items():
                require(key in values, 'missing replacement reference')
                values[key] = value
            prefix = change.get('prepend', {})
            require(not set(prefix) & set(values), 'override shadows existing field')
            cases[ident]['expect'] = {**prefix, **values}
    for case in cases.values():
        case['expected'] = [['observe', key, value] for key, value in case['expect'].items()]
    for case in policy['additions']:
        require(case['id'] not in cases and case['id'] != 'e5-runtime', 'duplicate addition ID')
        cases[case['id']] = case
    require({c['id'] for c in policy['additions']} == {
        'refusal-admitted-control', 'hidden-rank-nearest-control', 'hidden-rank-loss'},
        'local addition inventory differs')
    return cases


def load_inputs(directory=DATA):
    hashes = strict_json((directory / 'inputs.json').read_text())
    names = {'cases.json', 'h1-extra-cases.json', 'signed-fixtures.json',
             'rank-fixtures.json', 'rank-old-fixtures.json'}
    require(set(hashes) == names, 'input inventory differs')
    for name, digest in hashes.items():
        require(hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest,
                f'input hash differs: {name}')
    # Parse every pinned input, including both rank fixture sets.
    inputs = {name: strict_json((directory / name).read_text()) for name in hashes}
    cases = resolve_cases(inputs['cases.json'], inputs['h1-extra-cases.json'])
    fixtures = inputs['signed-fixtures.json']
    require({'HIGH_42', 'OLD_41', 'BOB_50', 'CAROL_50'} <= set(fixtures),
            'required signed labels absent')
    spec = importlib.util.spec_from_file_location('legacy_grants', ROOT / 'check-grants.py')
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    # Reuse all original observations. Never filter supplied observations.
    expected = copy.deepcopy(legacy.EXPECTED)
    index = expected.index(['reopen', 'A2', 'R1']) + 1
    expected.insert(index, ['request', 'A2', 'R1'])
    require('e5-runtime' not in cases, 'reserved E5 ID')
    cases['e5-runtime'] = {'id': 'e5-runtime', 'status': 'ready', 'expected': expected}
    return cases, legacy


def check_trace(trace, expected):
    require(type(trace) is list and len(trace) == len(expected), 'ordered observations differ')
    for actual, wanted in zip(trace, expected):
        if len(wanted) == 3 and wanted[0] == 'observe' and wanted[1] in OBSERVED_MINIMA:
            require(type(actual) is list and len(actual) == 3 and
                    encode(actual[:2]) == encode(wanted[:2]), 'ordered observations differ')
            require(type(actual[2]) is int and
                    OBSERVED_MINIMA[wanted[1]] <= actual[2] <= wanted[2],
                    f'observed bound differs: {wanted[1]}')
        else:
            require(encode(actual) == encode(wanted), 'ordered observations differ')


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


def cli_regressions(cases, directory, raw):
    trace_path, raw_path = directory / 'trace.json', directory / 'raw.json'
    command = [sys.executable] + (['-O'] if sys.flags.optimize else []) + [
        str(Path(__file__).resolve()), '--trace', str(trace_path), '--raw', str(raw_path)]
    count = 0

    def run(case, code):
        nonlocal count
        result = subprocess.run(command + ['--case', case], capture_output=True, text=True)
        require(result.returncode == code,
                f'CLI {case}: {result.returncode}, expected {code}: {result.stderr}')
        count += 1

    for ident, case in cases.items():
        expected = case['expected']
        raw['provenance']['case'] = ident
        raw_path.write_text(encode(raw))
        for index, row in enumerate(expected):
            if len(row) != 3 or row[0] != 'observe':
                continue
            field, upper = row[1:]
            if field in OBSERVED_MINIMA:
                minimum = OBSERVED_MINIMA[field]
                # At/below bound, exercised minimum, above/below range, types.
                samples = [(upper, 0), (minimum, 0), (upper + 1, 1),
                           (minimum - 1, 1), (-1, 1), (True, 1), (False, 1),
                           (float(upper), 1), (str(upper), 1), (None, 1)]
                if minimum < upper:
                    samples.append((max(minimum, upper // 2), 0))
            elif field in ['max_pending', 'wall_watchdog_ms']:
                # Scheduled queue fill and configured watchdog remain exact.
                samples = [(upper, 0), (upper - 1, 1), (upper + 1, 1),
                           (0, 1), (True, 1), (float(upper), 1)]
            else:
                continue
            for value, code in samples:
                trace = copy.deepcopy(expected)
                trace[index][2] = value
                trace_path.write_text(encode(trace))
                run(ident, code)

    ident = 'forged-id'  # Nested revision object lets duplicate final value match.
    trace_text = encode(cases[ident]['expected'])
    trace_path.write_text(trace_text)
    raw['provenance']['case'] = ident
    raw_text = encode(raw)
    bad_json = [
        raw_text.replace('"complete": true', '"complete": false, "comple\\u0074e": true'),
        raw_text.replace('"seq": 1', '"seq": 9, "seq": 1'),
        raw_text.replace('"synthetic": true', '"synthetic": false, "synthetic": true'),
    ]
    for token in ['NaN', 'Infinity', '-Infinity', '1e999', '-1e999']:
        bad_json.append(raw_text.replace('"synthetic": true', '"synthetic": ' + token))
    for text in bad_json:
        require(text != raw_text, 'JSON regression failed to alter input')
        raw_path.write_text(text)
        run(ident, 1)
    raw_path.write_text(raw_text)
    trace_bad = trace_text.replace('"revision": 0', '"revision": 9, "revi\\u0073ion": 0')
    require(trace_bad != trace_text, 'trace JSON regression did not alter input')
    trace_path.write_text(trace_bad)
    run(ident, 1)
    for token in ['NaN', 'Infinity', '-Infinity', '1e999', '-1e999']:
        trace_path.write_text(trace_text.replace('"revision": 0', '"revision": ' + token))
        run(ident, 1)
    print(f'CLI bound/type/strict-JSON regressions PASS: {count}')


def input_regressions(directory):
    for source in DATA.glob('*.json'):
        (directory / source.name).write_bytes(source.read_bytes())
    hashes = strict_json((directory / 'inputs.json').read_text())
    for name in ['inputs.json', *hashes]:
        path = directory / name
        saved = path.read_text()
        # Last decoded value matches original: permissive parsing would hide duplicate.
        texts = ['{"x": 0, "\\u0078": 0}', '{"x": NaN}', '{"x": 1e999}']
        for text in texts:
            path.write_text(text)
            if name != 'inputs.json':
                changed = {**hashes, name: hashlib.sha256(path.read_bytes()).hexdigest()}
                (directory / 'inputs.json').write_text(encode(changed))
            rejects(lambda: load_inputs(directory))
            (directory / 'inputs.json').write_text(encode(hashes))
        path.write_text(saved)
    policy = strict_json((DATA / 'cases.json').read_text())
    vectors = strict_json((DATA / 'h1-extra-cases.json').read_text())
    duplicate = copy.deepcopy(vectors)
    duplicate['cases'].append(copy.deepcopy(duplicate['cases'][0]))
    rejects(lambda: resolve_cases(copy.deepcopy(policy), duplicate))
    for change in ['missing-status', 'unknown-status', 'duplicate-addition',
                   'missing-addition', 'missing-reference', 'duplicate-policy']:
        bad = copy.deepcopy(policy)
        if change == 'missing-status':
            bad['statuses'].pop(next(iter(bad['statuses'])))
        elif change == 'unknown-status':
            bad['statuses']['unknown'] = 'ready'
        elif change == 'duplicate-addition':
            bad['additions'].append(copy.deepcopy(bad['additions'][0]))
        elif change == 'missing-addition':
            bad['additions'].pop()
        elif change == 'missing-reference':
            bad['policies'][0]['cases'].append('unknown')
        else:
            bad['policies'].append(copy.deepcopy(bad['policies'][0]))
        rejects(lambda: resolve_cases(bad, copy.deepcopy(vectors)))
    print('Pinned strict JSON, duplicate IDs, omissions and policy references PASS')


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
        # Bound decreases are valid; test them separately below. Keep every
        # other leaf mutation strict, including schedule/config values.
        for index, row in enumerate(expected):
            for mutation in corruptions(row):
                if len(row) == 3 and row[0] == 'observe' and row[1] in OBSERVED_MINIMA and mutation == row[:2] + [row[2] - 1]:
                    continue
                bad.append(expected[:index] + [mutation] + expected[index + 1:])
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
        cli_regressions(cases, directory, copy.deepcopy(raw))
        input_regressions(directory)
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
          f'{len(raw_bad)} raw negatives; python-opt={sys.flags.optimize} CLI missing/corrupt evidence rejects. '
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
            check_raw(strict_json(args.raw.read_text()), args.case)
            check_trace(strict_json(args.trace.read_text()), cases[args.case]['expected'])
            print(f'Supplied {args.case} observations match; raw evidence retained. '
                  'Origin/completeness unverified; no product coverage claim.')
    except (OSError, ValueError) as error:
        print(f'FAIL: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
