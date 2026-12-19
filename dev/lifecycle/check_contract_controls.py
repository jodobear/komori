"""Synthetic negative oracle controls only. No product implementation or replay."""
import copy
import argparse
import tempfile
import importlib.util
import json
from pathlib import Path
import traceback

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--fixtures', type=Path, required=True)
parser.add_argument('--output-root', type=Path, default=Path(tempfile.gettempdir()))
args = parser.parse_args()
RUN = Path(tempfile.mkdtemp(prefix='denial-controls-', dir=args.output_root))
spec = importlib.util.spec_from_file_location('host_contract', ROOT / 'host_contract.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fixtures = module.strict_json(args.fixtures.read_text())
empty = {'status': 'ok', 'active_grants': 0, 'snapshots': {'A': None, 'B': None},
         'requests': [], 'callbacks': [], 'value': None}
leaked = copy.deepcopy(empty)
leaked.update(status='denied', active_grants=1)
leaked['snapshots']['A'] = {'results': [], 'cache': [], 'current': None, 'revision': 0,
                            'diagnostics': [], 'source': module.R1, 'caller': 'A',
                            'pending_read': True, 'queued_callbacks': 0, 'terminal': None}
leaked['requests'] = [{'caller': 'A', 'source': module.R1, 'token': 'unapproved-request'}]
success = copy.deepcopy(leaked)
success['status'] = 'ok'
controls = [
    {'name': 'unapproved-demand-succeeds',
     'responses': [empty, success],
     'failure_line': "assert row['status'] in DENIED"},
    {'name': 'denied-demand-still-issues-request',
     'responses': [empty, leaked, success],
     'failure_line': "assert row[name] == expected[name], ('unexpected effect', name)"},
]
results = []
for control in controls:
    responses = iter(copy.deepcopy(control['responses']))
    commands = []
    def replay(channel, op, **fields):
        commands.append({'channel': channel, 'op': op, **fields})
        return next(responses)
    try:
        module.contract(replay, fixtures)
    except AssertionError as error:
        actual = traceback.extract_tb(error.__traceback__)[-1].line
        if actual != control['failure_line']:
            raise RuntimeError(('unexpected rejection', actual)) from error
        results.append({'name': control['name'], 'commands': commands,
                        'rejected_at': actual, 'product_checks_executed': 0})
    else:
        raise RuntimeError('synthetic counterexample survived')
(RUN / 'contract-counterexamples.json').write_text(json.dumps(controls, indent=2) + '\n')
(RUN / 'contract-negative-results.json').write_text(json.dumps(results, indent=2) + '\n')
print(RUN)
print('2 synthetic counterexamples rejected at intended assertions; product checks executed=0')
