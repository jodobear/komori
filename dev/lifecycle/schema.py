"""Exact observation schema; aliases identify retained test objects, not authority."""
import re

ERRORS = {'Revoked', 'Capacity', 'InvalidBinding', 'InvalidInput', 'Unmatched',
          'HistoryLost', 'Timeout', 'PeerClosed', 'Stopped'}
SOURCES = {'wss://r1.example/', 'wss://r2.example/', 'wss://r3.example/'}


def keys(value, names):
    assert type(value) is dict and set(value) == set(names.split()), ('fields', value)


def integer(value, maximum):
    assert type(value) is int and 0 <= value <= maximum, ('integer', value)


def text(value, limit=65536):
    assert type(value) is str and len(value.encode('utf-8')) <= limit, 'string'


def hexstr(value, length):
    assert type(value) is str and re.fullmatch('[0-9a-f]{' + str(length) + '}', value), 'hex'


def token(value):
    assert type(value) is str and re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value), 'token'


def event(row):
    keys(row, 'id pubkey created_at kind tags content sig')
    for name, size in [('id', 64), ('pubkey', 64), ('sig', 128)]:
        hexstr(row[name], size)
    integer(row['created_at'], 2**64 - 1)
    integer(row['kind'], 65535)
    text(row['content'])
    assert type(row['tags']) is list
    for tag in row['tags']:
        assert type(tag) is list
        for value in tag:
            text(value)


def snapshot(row, caller):
    keys(row, 'results cache current revision diagnostics source caller pending_read queued_callbacks terminal')
    assert row['caller'] == caller and type(row['caller']) is str
    assert type(row['source']) is str and row['source'] in SOURCES
    integer(row['revision'], 2**64 - 1)
    integer(row['queued_callbacks'], 16)
    assert type(row['pending_read']) is bool
    assert row['terminal'] is None or type(row['terminal']) is str and row['terminal'] in ERRORS
    for name, cap in [('results', 16), ('cache', 8), ('diagnostics', 16)]:
        assert type(row[name]) is list and len(row[name]) <= cap
    for value in row['results']:
        hexstr(value, 64)
    for value in row['diagnostics']:
        assert type(value) is str and value in ERRORS
    if row['current'] is not None:
        hexstr(row['current'], 64)
    ids = []
    for entry in row['cache']:
        assert type(entry) is list and len(entry) == 2
        event(entry[0])
        ids.append(entry[0]['id'])
        assert type(entry[1]) is list and entry[1] == [row['source']]
    assert len(set(ids)) == len(ids), 'duplicate cache ID'


def response(row, op, held_tokens):
    keys(row, 'status active_grants snapshots requests callbacks value')
    assert type(row['status']) is str and row['status'] in {'ok', 'active', 'capacity', 'denied', 'revoked', 'closed', 'stopped'}
    integer(row['active_grants'], 2)
    keys(row['snapshots'], 'A B')
    for caller, view in row['snapshots'].items():
        if view is not None:
            snapshot(view, caller)
    assert row['active_grants'] == sum(v is not None for v in row['snapshots'].values())
    for name in ['requests', 'callbacks']:
        assert type(row[name]) is list and len(row[name]) <= 512
        for item in row[name]:
            keys(item, 'caller source token' if name == 'requests' else 'caller source event_id')
            assert type(item['caller']) is str and item['caller'] in {'A', 'B'}
            assert type(item['source']) is str and item['source'] in SOURCES
            token(item['token']) if name == 'requests' else hexstr(item['event_id'], 64)
    aliases = [req['token'] for req in row['requests']]
    assert len(set(aliases)) == len(aliases), 'reused request token'
    if op == 'hold' and row['status'] == 'ok':
        keys(row['value'], 'token event_id')
        token(row['value']['token'])
        hexstr(row['value']['event_id'], 64)
        assert row['value']['token'] not in held_tokens, 'reused delivery token'
        held_tokens.add(row['value']['token'])
    elif op == 'approval' and row['status'] == 'ok':
        if row['value'] is not None:
            keys(row['value'], 'source author')
            assert type(row['value']['source']) is str and row['value']['source'] in SOURCES
            hexstr(row['value']['author'], 64)
    else:
        assert row['value'] is None, 'unexpected value'
