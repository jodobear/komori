"""Bind archived replay artifacts to their actual case, sources and executable.

Sealed trace contracts plus independent E5/rank raw correlation are mandatory.
"""
import hashlib
import json
from rank_evidence import host, correlate as correlate_ranks

CASES = (('e5-runtime', 'e5', 'e5.json'),
         ('conflicting-ranks', 'ranks', 'conflicting-ranks.json'))


def verify_lock(original, replay, candidate, expected_version=None):
    """Only the archived SDK may change source and, by explicit request, version."""
    packages = [p for p in original if p['name'] == 'applecider']
    if len(packages) != 1 or not packages[0].get('source', '').startswith('git+'):
        raise ValueError('expected a single locked Git SDK')
    pinned = packages[0]
    version = pinned['version'] if expected_version is None else expected_version
    if candidate['name'] != 'applecider' or candidate['version'] != version:
        raise ValueError(f"SDK version mismatch: expected {version}, archive has {candidate['version']}")
    selected = dict(pinned, version=version)
    del selected['source']
    if replay != [selected if row is pinned else row for row in original]:
        raise ValueError('unexpected dependency drift')


def validate_case(directory, case, app, binary_root, expected):
    _, example, trace = next(row for row in CASES if row[0] == case)
    module, e5, fixtures = host.oracle(app)
    cases, _ = module.load_inputs()
    raw = host.read_json(directory/'raw.json', module)
    observed_trace = host.read_json(directory/trace, module)
    actual = host.read_json(directory/'sdk-selection.json', module)
    host.same(actual, expected, f'{case}: runtime source/SDK binding mismatch')
    journal_bytes = (directory/'observations.jsonl').read_bytes()
    host.need(len(journal_bytes) <= 3*1024*1024 and journal_bytes.endswith(b'\n'),
              f'{case}: journal cap/final newline')
    journal = [module.strict_json(line.decode('utf-8')) for line in journal_bytes.splitlines()]
    host.need((directory/'runtime.stderr').read_bytes() == b'', f'{case}: runtime stderr nonempty')
    binary = binary_root/'debug/examples'/example
    adapter = hashlib.sha256((app/f'examples/{example}.rs').read_bytes()
                             + (app/'dev/run-host.py').read_bytes()).hexdigest()
    provenance = dict(revision=expected['revision'], adapter='sha256:'+adapter,
                      command=json.dumps([str(binary)]), case=case)
    host.same(raw['provenance'], provenance, f'{case}: runtime scenario/adapter binding mismatch')
    binding = host.read_json(directory/'binding.json', module)
    wanted = dict(revision=expected['revision'], adapter=adapter,
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  watchdog_seconds=10, build_revision=expected['revision'],
                  build_inputs=expected['git_inputs'])
    host.same(binding, wanted, f'{case}: compiled binary binding mismatch')
    if case == 'e5-runtime':
        host.correlate(raw, observed_trace, journal, e5, fixtures, expected['sdk']['sha'], module)
    else:
        correlate_ranks(raw, observed_trace, journal, module, fixtures,
                        cases[case]['expected'], expected['sdk']['sha'])
    return dict(case=case, example=example, evidence=str(directory),
                runtime_binding=actual, binding=binding)


def main():
    """Validate hosted evidence using the same binding owner as archived replay."""
    import argparse
    from pathlib import Path
    from host_binding import ROOT, binding, run
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=[row[0] for row in CASES], required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--binary-root', type=Path, required=True)
    args = parser.parse_args()
    expected = binding()
    if expected['context']['mode'] == 'git-checkout' and run(['git', 'status', '--porcelain']):
        raise ValueError('app checkout must be clean')
    validate_case(args.evidence, args.case, ROOT, args.binary_root.resolve(), expected)
    print(f'PASS {args.case}: sealed trace, raw semantics, journal and runtime binding; no execution attestation')


if __name__ == '__main__':
    main()
