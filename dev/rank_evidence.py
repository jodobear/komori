"""Conflicting-ranks raw semantics from sealed cases and signed fixtures.

Provenance belongs to sdk_replay_evidence; no runtime or signature attestation.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

SOURCE = {'A1': 'R1', 'B1': 'R2', 'host': 'host'}
URL = {'A1': 'wss://r1.example/', 'B1': 'wss://r2.example/'}
# Reuse the unchanged E5 helper's comparisons and sealed oracle loader.
_spec = spec_from_file_location('host_evidence', Path(__file__).with_name('check-host-evidence.py'))
host = module_from_spec(_spec)
_spec.loader.exec_module(host)
need, same, enc = host.need, host.same, host.enc

def rank_model(fixtures, expected, sdk, ids):
    """Scheduled raw facts from sealed intended behavior, never observed snapshots."""
    wanted = {row[1]: row[2] for row in expected}
    need(set(wanted) == {'current', 'seen_on', 'revision'}, 'unsupported contract fields')
    records = []
    def add(grant, payload):
        records.append(dict(seq=len(records)+1, grant=grant, source=SOURCE[grant], payload=payload))
    def snapshot(grant, populated=False, delivered=False):
        label = wanted['current'][grant]
        event = fixtures[label]
        urls = [URL[grant]]
        same(wanted['seen_on'][grant+'/'+label], [SOURCE[grant]], 'contract source')
        return dict(cache=[[event, urls]] if populated else [],
                    caller='caller-a' if grant == 'A1' else 'caller-b',
                    current=event['id'] if populated else None, diagnostics=[], pending_read=True,
                    queued_callbacks=int(populated and not delivered),
                    results=[event['id']] if delivered else [],
                    revision=wanted['revision'][grant] if populated else 0,
                    source=URL[grant], terminal=None)
    add('host', dict(author=fixtures[wanted['current']['A1']]['pubkey'],
        bindings=[[g, SOURCE[g], URL[g]] for g in ['A1', 'B1']], event_budget=8, sdk=sdk))
    for grant in ['A1', 'B1']:
        add(grant, dict(request_id=ids[grant], snapshot=snapshot(grant)))
    for count, grant in enumerate(['A1', 'B1'], 1):
        event = fixtures[wanted['current'][grant]]
        add(grant, dict(input=event, request_id=ids[grant]))
        add(grant, dict(control_checks=count, snapshot=snapshot(grant, True)))
        add(grant, dict(callback={'Ok': event['id']}, callbacks=count))
        if grant == 'A1':
            add('B1', dict(milestone='before_B_input', snapshot=snapshot('B1')))
    for grant in ['A1', 'B1']:
        add(grant, dict(milestone='final', snapshot=snapshot(grant, True, True)))
    for grant in ['A1', 'B1']:
        add('host', dict(post_stop_request=ids[grant], result={'Err': 'Revoked'}))
    add('host', dict(active_grants=0, callbacks_before=2, callbacks_after=2, drain_turns=32))
    return records


def request_ids(records):
    ids = {grant: records[index]['payload']['request_id'] for grant, index in [('A1', 1), ('B1', 2)]}
    need(all(type(v) is int and 1 <= v < 2**64 for v in ids.values()), 'request ID integer bound')
    need(len(set(ids.values())) == 2, 'request IDs repeated across live requests')
    return ids


def derive(records, fixtures):
    labels = {event['id']: name for name, event in fixtures.items()}
    need(len(labels) == len(fixtures), 'fixture ID ambiguity')
    sources = {url: SOURCE[g] for g, url in URL.items()}
    current, seen, revision = {}, {}, {}
    for index in [10, 11]:
        row = records[index]
        grant, snapshot = row['grant'], row['payload']['snapshot']
        current[grant] = labels[snapshot['current']]
        revision[grant] = snapshot['revision']
        for event, urls in snapshot['cache']:
            key = grant+'/'+labels[event['id']]
            need(key not in seen, 'duplicate cache event')
            seen[key] = [sources[url] for url in urls]
    return [['observe', 'current', current], ['observe', 'seen_on', seen], ['observe', 'revision', revision]]


def correlate(raw, trace, journal, module, fixtures, expected, sdk):
    module.check_raw(raw, 'conflicting-ranks')
    module.check_trace(trace, expected)
    records = raw['observations']
    same(journal, records, 'journal vs raw')
    need(len(records) == 15, '15 raw schedule rows required')
    need(sum(len(enc(r).encode()) for r in records) <= 2097152, 'raw evidence cap')
    need(all(len(enc(r).encode()) <= 65536 for r in records), 'raw record cap')
    wanted = rank_model(fixtures, expected, sdk, request_ids(records))
    for index, (actual, fact) in enumerate(zip(records, wanted), 1):
        same(actual, fact, f'raw row {index}')
    same(derive(records, fixtures), trace, 'trace derivation from observed final snapshots')

