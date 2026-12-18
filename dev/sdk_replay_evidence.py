"""Bind archived replay artifacts to their actual case, sources and executable.

Trace semantics belong exclusively to unchanged check-headless.py.
"""
import hashlib
import json

CASES = (('e5-runtime', 'e5', 'e5.json'),
         ('conflicting-ranks', 'ranks', 'conflicting-ranks.json'))

def validate_case(directory, case, app, binary_root, expected):
    _, example, trace = next(row for row in CASES if row[0] == case)
    # Require actual trace and journal as well as the case checker's successful exit.
    if not json.loads((directory/trace).read_text()):
        raise ValueError(f'{case}: missing observations')
    actual = json.loads((directory/'sdk-selection.json').read_text())
    if actual != expected:
        raise ValueError(f'{case}: runtime source/SDK binding mismatch')
    binary = binary_root/'debug/examples'/example
    adapter = hashlib.sha256((app/f'examples/{example}.rs').read_bytes()
                             + (app/'dev/run-host.py').read_bytes()).hexdigest()
    raw = json.loads((directory/'raw.json').read_text())
    provenance = dict(revision=expected['revision'], adapter='sha256:'+adapter,
                      command=json.dumps([str(binary)]), case=case)
    if raw['provenance'] != provenance:
        raise ValueError(f'{case}: runtime scenario/adapter binding mismatch')
    journal = [json.loads(line) for line in (directory/'observations.jsonl').read_text().splitlines()]
    if not journal or journal != raw['observations']:
        raise ValueError(f'{case}: raw journal mismatch')
    binding = json.loads((directory/'binding.json').read_text())
    wanted = dict(revision=expected['revision'], adapter=adapter,
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  watchdog_seconds=10, build_revision=expected['revision'],
                  build_inputs=expected['git_inputs'])
    if binding != wanted:
        raise ValueError(f'{case}: compiled binary binding mismatch')
    return dict(case=case, example=example, evidence=str(directory),
                runtime_binding=actual, binding=binding)
