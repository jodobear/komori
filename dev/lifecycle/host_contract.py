#!/usr/bin/env python3
"""Independent lifecycle acceptance. Requires a real, prebuilt product adapter."""
import argparse
import json
from pathlib import Path

if not __debug__:
    raise SystemExit('BLOCKED: assertions disabled; run without -O')

from adapter_io import Transport
from schema import response as validate_response

DENIED = {'denied', 'revoked', 'closed', 'stopped'}
R1, R2, R3 = (f'wss://r{i}.example/' for i in range(1, 4))


def unchanged(row, expected):
    for name in ['requests', 'callbacks', 'active_grants', 'snapshots']:
        assert row[name] == expected[name], ('unexpected effect', name)


def rejected_remap(row, before):
    assert row['status'] in DENIED
    unchanged(row, before)


def active_denial(row, before):
    assert row['status'] == 'ok' and row['active_grants'] == 1
    assert row['snapshots']['A'] is None
    assert row['snapshots']['B'] == before['snapshots']['B']
    assert row['requests'] == before['requests']
    assert row['callbacks'] == before['callbacks']


def contract(call, fixtures):
    """Exercise actual commands through call(channel, op, **fields). No host model."""
    previous_requests, previous_callbacks = [], []
    held_tokens = set()

    def act(channel, op, **fields):
        nonlocal previous_requests, previous_callbacks
        row = call(channel, op, **fields)
        validate_response(row, op, held_tokens)
        assert row['status'] in {'ok', 'active', 'capacity', *DENIED}, row
        assert type(row['active_grants']) is int and 0 <= row['active_grants'] <= 2
        assert set(row['snapshots']) == {'A', 'B'}
        assert row['active_grants'] == sum(v is not None for v in row['snapshots'].values())
        assert isinstance(row['requests'], list) and isinstance(row['callbacks'], list)
        assert row['requests'][:len(previous_requests)] == previous_requests
        assert row['callbacks'][:len(previous_callbacks)] == previous_callbacks
        previous_requests = row['requests']
        previous_callbacks = row['callbacks']
        return row

    def observe():
        return act('script', 'observe')

    def approve(caller, source):
        before = observe()
        row = act('host', 'decide', caller=caller, allow=True, source=source,
                  author=fixtures['HIGH_42']['pubkey'])
        assert row['status'] == 'ok'
        # Approval grants authority; it must not itself create demand.
        assert row['requests'] == before['requests']
        assert row['callbacks'] == before['callbacks']
        return row

    def reconnect(caller, source):
        before = observe()
        row = act('caller', 'reconnect', caller=caller)
        assert row['status'] == 'ok'
        assert row['requests'][:-1] == before['requests']
        req = row['requests'][-1]
        assert req['caller'] == caller and req['source'] == source
        s = row['snapshots'][caller]
        assert s['source'] == source and s['revision'] == 0
        assert s['cache'] == [] and s['results'] == [] and s['diagnostics'] == []
        assert s['current'] is None and s['queued_callbacks'] == 0
        assert s['pending_read'] is True and s['terminal'] is None
        return req

    def send(req, label, denied=False):
        row = act('script', 'send', request=req['token'], event=fixtures[label])
        assert row['status'] in DENIED if denied else row['status'] == 'ok'
        return row

    def hold(caller, label):
        row = act('script', 'hold', caller=caller)
        assert row['status'] == 'ok' and row['value'] is not None
        assert row['value']['event_id'] == fixtures[label]['id']
        return row['value']['token']

    def release(token, caller=None, label=None):
        before = observe()
        row = act('script', 'release', delivery=token)
        if caller is None:
            assert row['status'] in DENIED
            assert row['callbacks'] == before['callbacks']
        else:
            assert row['status'] == 'ok'
            assert row['callbacks'][:-1] == before['callbacks']
            assert row['callbacks'][-1]['caller'] == caller
            assert row['callbacks'][-1]['event_id'] == fixtures[label]['id']
            assert row['callbacks'][-1]['source'] == (R2 if caller == 'B' else R3)
        return row

    def pump():
        return act('script', 'pump', turns=2)

    def no_replacement(caller, expected):
        row = act('caller', 'reconnect', caller=caller)
        assert row['status'] in DENIED
        unchanged(row, expected)
        row = pump()
        assert row['requests'] == expected['requests']
        assert row['callbacks'] == expected['callbacks']
        assert row['active_grants'] == expected['active_grants']
        assert row['snapshots'] == expected['snapshots']
        return row

    initial = observe()
    assert initial['active_grants'] == 0
    assert initial['requests'] == [] and initial['callbacks'] == []
    # No prior approval, despite direct reconnect demand.
    no_replacement('A', initial)
    approve('A', R1)
    old = reconnect('A', R1)
    approve('B', R2)
    sibling = reconnect('B', R2)
    send(sibling, 'OLD_41')
    pump()
    release(hold('B', 'OLD_41'), 'B', 'OLD_41')
    b_before = observe()['snapshots']['B']
    send(old, 'HIGH_42')
    pump()
    stale = hold('A', 'HIGH_42')
    send(old, 'LOW_42')  # Pending work must be invalidated by active denial.
    active = observe()
    approval = act('script', 'approval', caller='A')
    assert approval['value'] == {'source': R1, 'author': fixtures['HIGH_42']['pubkey']}
    unchanged(approval, active)
    # Identical trusted approval is still rejected while endpoint is active.
    rejected_remap(act('host', 'decide', caller='A', allow=True, source=R1,
                       author=fixtures['HIGH_42']['pubkey']), active)
    same_source_approval = act('script', 'approval', caller='A')
    assert same_source_approval['value'] == approval['value']
    unchanged(same_source_approval, active)
    rejected_remap(act('host', 'decide', caller='A', allow=True, source=R3,
                       author=fixtures['HIGH_42']['pubkey']), active)
    observed_approval = act('script', 'approval', caller='A')
    assert observed_approval['value'] == approval['value']
    unchanged(observed_approval, active)
    # Untrusted source claim cannot replace trusted approval.
    rejected_remap(act('caller', 'reconnect', caller='A', source=R3), active)
    observed_approval = act('script', 'approval', caller='A')
    assert observed_approval['value'] == approval['value']
    unchanged(observed_approval, active)
    row = act('caller', 'reconnect', caller='A')
    unchanged(row, active)  # Rejected active allow must leave current demand intact.
    revoked = act('host', 'decide', caller='A', allow=False)
    active_denial(revoked, active)
    cleared_approval = act('script', 'approval', caller='A')
    assert cleared_approval['value'] is None
    unchanged(cleared_approval, revoked)
    unchanged(release(stale), revoked)
    unchanged(send(old, 'LOW_42', denied=True), revoked)
    unchanged(pump(), revoked)
    no_replacement('A', revoked)
    # Explicit suspend precedes any new allow, including restored R1.
    suspended_after_denial = act('host', 'suspend', caller='A')
    assert suspended_after_denial['status'] == 'ok'
    unchanged(suspended_after_denial, revoked)
    # Restore separate incarnation to retain original suspend/renewal checks.
    approve('A', R1)
    old = reconnect('A', R1)
    send(old, 'HIGH_42')
    pump()
    stale = hold('A', 'HIGH_42')
    send(old, 'LOW_42')  # Pending input, not processed before suspend.
    before_suspend = observe()
    retired = act('host', 'suspend', caller='A')
    assert retired['requests'] == before_suspend['requests']
    assert retired['callbacks'] == before_suspend['callbacks']
    assert retired['status'] == 'ok' and retired['active_grants'] == 1
    assert retired['snapshots']['A'] is None
    assert retired['snapshots']['B'] == b_before
    again = act('host', 'suspend', caller='A')
    assert again['status'] == 'ok'
    no_replacement('A', retired)  # Old R1 approval cannot renew itself.
    refused = act('host', 'decide', caller='A', allow=False)
    assert refused['status'] == 'ok'
    for _ in range(3):
        no_replacement('A', retired)  # Denial exercised by actual caller demand.
    send(old, 'HIGH_42', denied=True)
    approve('A', R3)
    fresh = reconnect('A', R3)
    assert fresh['token'] != old['token']  # Adapter aliases distinct sender objects.
    release(stale)  # Late callback after replacement must still fail.
    send(old, 'HIGH_42', denied=True)
    for _ in range(2):
        before = observe()
        row = act('caller', 'reconnect', caller='A')
        assert row['requests'] == before['requests']
        assert row['callbacks'] == before['callbacks']
        assert row['snapshots'] == before['snapshots']
    send(fresh, 'OLD_41')
    pump()
    release(hold('A', 'OLD_41'), 'A', 'OLD_41')
    row = observe()
    assert row['snapshots']['B'] == b_before
    assert row['snapshots']['A']['revision'] == 1
    assert row['snapshots']['A']['cache'] == [[fixtures['OLD_41'], [R3]]]
    # Repeated cycles must reuse bounded slots, not accumulate grants/history.
    for _ in range(3):
        before = observe()
        row = act('host', 'suspend', caller='A')
        assert row['active_grants'] == 1
        no_replacement('A', row)
        send(fresh, 'HIGH_42', denied=True)
        approve('A', R3)
        fresh = reconnect('A', R3)
        row = observe()
        assert row['active_grants'] == 2
        assert row['snapshots']['B'] == b_before
        assert len(row['requests']) == len(before['requests']) + 1
        assert row['callbacks'] == before['callbacks']
    before_close = observe()
    closed = act('caller', 'close', caller='A')
    assert closed['requests'] == before_close['requests']
    assert closed['callbacks'] == before_close['callbacks']
    assert closed['status'] == 'ok' and closed['active_grants'] == 1
    assert act('caller', 'close', caller='A')['status'] == 'ok'
    no_replacement('A', closed)
    row = act('host', 'decide', caller='A', allow=True, source=R1,
              author=fixtures['HIGH_42']['pubkey'])
    assert row['status'] in DENIED
    no_replacement('A', closed)
    send(fresh, 'HIGH_42', denied=True)
    send(sibling, 'HIGH_42')  # Sibling still usable after A closes.
    pump()
    release(hold('B', 'HIGH_42'), 'B', 'HIGH_42')
    send(sibling, 'LOW_42')
    pump()
    last = hold('B', 'LOW_42')
    before_stop = observe()
    stopped = act('host', 'stop')
    assert stopped['requests'] == before_stop['requests']
    assert stopped['callbacks'] == before_stop['callbacks']
    assert stopped['status'] == 'ok' and stopped['active_grants'] == 0
    repeated_stop = act('host', 'stop')
    assert repeated_stop['status'] == 'ok'
    unchanged(repeated_stop, stopped)
    unchanged(release(last), stopped)
    for caller in ['A', 'B']:
        no_replacement(caller, stopped)
        row = act('host', 'decide', caller=caller, allow=True, source=R1,
                  author=fixtures['HIGH_42']['pubkey'])
        assert row['status'] in DENIED
        unchanged(row, stopped)
        no_replacement(caller, stopped)
    unchanged(send(sibling, 'OLD_41', denied=True), stopped)
    unchanged(pump(), stopped)
    unchanged(observe(), stopped)


def strict_json(line):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError(f'duplicate key {key}')
            result[key] = value
        return result
    return json.loads(line, object_pairs_hook=pairs,
                      parse_float=lambda value: (_ for _ in ()).throw(ValueError(value)),
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixtures', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--adapter', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.adapter:
        parser.exit(2, 'BLOCKED: real host lifecycle adapter missing; no product checks executed\n')
    fixtures = strict_json(args.fixtures.read_text())
    transport = Transport(args.adapter, args.output)
    error = None
    try:
        def call(channel, op, **fields):
            return transport.call({'channel': channel, 'op': op, **fields}, strict_json)
        contract(call, fixtures)
        transport.finish()
    except BaseException as failure:
        error = failure
        raise
    finally:
        transport.close(error)
    print('Product lifecycle contract passed. Review adapter binding and journal independently.')


if __name__ == '__main__':
    main()
