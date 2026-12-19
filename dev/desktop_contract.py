"""Independent desktop process contract. Stdlib only; no product import/build."""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time

ROOT = Path(__file__).resolve().parent
FIX = json.loads((ROOT / 'headless/signed-fixtures.json').read_text())
ORDER = {'A': ['OLD_41', 'HIGH_42', 'LOW_42'], 'B': ['HIGH_42', 'LOW_42', 'OLD_41']}
SOURCES = {'A': 'wss://r1.example/', 'B': 'wss://r2.example/'}
ACK_SECONDS = 1.0
TIMEOUT_SECONDS = 6.0


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def decode(raw):
    def nonfinite(value):
        raise ValueError('nonfinite JSON')
    def finite(value):
        number = float(value)
        require(math.isfinite(number), 'nonfinite JSON')
        return number
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=nonfinite, parse_float=finite)


def same(actual, expected):
    return type(actual) is type(expected) and (
        actual.keys() == expected.keys() and all(same(actual[k], expected[k]) for k in actual)
        if isinstance(actual, dict) else
        len(actual) == len(expected) and all(same(a, b) for a, b in zip(actual, expected))
        if isinstance(actual, list) else actual == expected)


def panel(phase='waiting', approved=False, incarnation=None, names=(), terminal=None):
    return {'phase': phase, 'approved': approved, 'incarnation': incarnation,
            'snapshot': None if incarnation is None else {
                'results': [FIX[n]['id'] for n in names],
                'cache': [[FIX[n], [SOURCES[incarnation[0]]]] for n in sorted(set(names), key=lambda n: FIX[n]['id'])],
                'current': FIX[names[-1]]['id'] if names else None,
                'revision': len(names), 'diagnostics': [], 'source': SOURCES[incarnation[0]],
                'caller': incarnation[0], 'pending_read': terminal is None,
                'queued_callbacks': 0, 'terminal': terminal}}


def cases():
    """Explicit expected observations. No implementation-derived trace normalization."""
    suites = {}
    for case in ['lifecycle', 'idle-timeout', 'quit-active', 'eof', 'malformed', 'wrong-slot',
                 'extra-field', 'oversize', 'truncated']:
        rows = []
        state = {'A': panel(), 'B': panel()}
        admitted = 0
        ack = 0

        def add(wire=None, event='ack', error=None, stopped=False, deliveries=None, idle=False):
            nonlocal ack
            if wire is not None and event == 'ack' or wire == 'quit\n':
                ack += 1
            rows.append({'wire': wire, 'idle': idle, 'expect': {
                'v': 1, 'seq': len(rows), 'ack': ack if event == 'ack' or wire == 'quit\n' else None,
                'event': event, 'error': error, 'stopped': stopped,
                'active': sum(p['incarnation'] is not None for p in state.values()),
                'admitted': admitted, 'panels': copy.deepcopy(state), 'deliveries': deliveries or []}})

        add(event='ready')
        if case in ['lifecycle', 'idle-timeout', 'quit-active', 'eof']:
            add('reconnect A\n', error='Revoked')
            state['A'] = panel('approved', True)
            add('approve A\n')
            admitted = 1
            state['A'] = panel('active', True, 'A1')
            add('reconnect A\n')
        if case == 'quit-active':
            state['B'] = panel('approved', True)
            add('approve B\n')
            admitted = 2
            state['B'] = panel('active', True, 'B1')
            add('reconnect B\n')
        if case == 'lifecycle':
            add('reconnect A\n')
            add('approve A\n', error='Revoked')
            state['B'] = panel('approved', True)
            add('approve B\n')
            admitted = 2
            state['B'] = panel('active', True, 'B1')
            add('reconnect B\n')
            state['A'] = panel('active', True, 'A1', ['OLD_41'])
            add('next A\n', deliveries=[{'slot': 'A', 'incarnation': 'A1', 'id': FIX['OLD_41']['id']}])
            state['B'] = panel('active', True, 'B1', ['HIGH_42'])
            add('next B\n', deliveries=[{'slot': 'B', 'incarnation': 'B1', 'id': FIX['HIGH_42']['id']}])
            state['A'] = panel('suspended')
            add('suspend A\n')
            add('reconnect A\n', error='Revoked')
            add('next A\n', error='Revoked')
            state['A'] = panel('denied')
            add('deny A\n')
            add('reconnect A\n', error='Revoked')
            state['B'] = panel('active', True, 'B1', ['HIGH_42', 'LOW_42'])
            add('next B\n', deliveries=[{'slot': 'B', 'incarnation': 'B1', 'id': FIX['LOW_42']['id']}])
            state['A'] = panel('approved', True)
            add('approve A\n')
            admitted = 3
            state['A'] = panel('active', True, 'A2')
            add('reconnect A\n')
            state['A'] = panel('active', True, 'A2', ['OLD_41'])
            add('next A\n', deliveries=[{'slot': 'A', 'incarnation': 'A2', 'id': FIX['OLD_41']['id']}])
            state['A'] = panel('closed')
            add('close A\n')
            add('close A\n')
            add('approve A\n', error='Revoked')
            add('reconnect A\n', error='Revoked')
            add('next A\n', error='Revoked')
            # OLD_41 enters B cache but cannot replace LOW_42 or emit a callback.
            state['B']['snapshot']['cache'] = sorted(
                state['B']['snapshot']['cache'] + [[FIX['OLD_41'], [SOURCES['B']]]], key=lambda item: item[0]['id'])
            state['B']['snapshot']['revision'] = 3
            add('next B\n')
            add('next B\n', error='FixtureExhausted')
        if case == 'idle-timeout':
            state['A'] = panel('timed_out', True, 'A1', terminal='Timeout')
            add(event='timeout', idle=True)
            add('reconnect A\n')
            add('next A\n', error='Timeout')
            state['A'] = panel('suspended')
            add('suspend A\n')
            state['A'] = panel('approved', True)
            add('approve A\n')
            admitted = 2
            state['A'] = panel('active', True, 'A2')
            add('reconnect A\n')
            state['A'] = panel('active', True, 'A2', ['OLD_41'])
            add('next A\n', deliveries=[{'slot': 'A', 'incarnation': 'A2', 'id': FIX['OLD_41']['id']}])
        state = {'A': panel('stopped'), 'B': panel('stopped')}
        bad = {'malformed': ('wat\n', 'InvalidCommand'), 'wrong-slot': ('approve C\n', 'InvalidCommand'),
               'extra-field': ('approve A author\n', 'InvalidCommand'),
               'oversize': ('x'*33, 'CommandTooLong'), 'truncated': ('approve A', 'TruncatedCommand')}
        if case in bad:
            wire, error = bad[case]
            add(wire, event='stopped', stopped=True, error=error)
        elif case == 'eof':
            add(event='stopped', stopped=True, error='InputEof')
        else:
            add('quit\n', event='stopped', stopped=True)
        suites[case] = rows
    return suites


from lifecycle.adapter_io import Transport

class Process(Transport):
    """Reuse reviewed setup, owned-group signaling, resource disposal only.

    Never poll/wait before group sweep. WNOWAIT retains direct-child PID.
    Desktop framing/deadlines replace synchronous JSON call/finish/close.
    """
    def __init__(self, command, output):
        self.started = time.monotonic()
        self.records = []
        self.buffer_first = None
        self.finished = False
        self.closed = False
        self.cleanup_result = None
        super().__init__(command, output/'transport', timeout=12, cleanup=1)
        self.deadline = self.started + 12

    def within(self, deadline):
        require(time.monotonic() <= min(deadline, self.deadline), 'response deadline')

    def _retain(self, name, data):
        state = self.state[name]
        state['observed'] += len(data)
        cap = 2*1024*1024 if name == 'stdout' else 65536
        retained = data[:max(0, cap-state['stored'])]
        self.files[name].write(retained)
        self.files[name].flush()
        state['stored'] += len(retained)
        if len(retained) != len(data):
            state['truncated'] = True
            raise ValueError(name+' limit')

    def tick(self, deadline, nonblocking=False, cleanup=False):
        if not cleanup:
            self.within(deadline)
        remaining = deadline-time.monotonic()
        require(remaining > 0, 'cleanup deadline' if cleanup else 'response deadline')
        events = self.selector.select(0 if nonblocking else remaining)
        # Retain raw failure bytes even if select/read completed late.
        for key, _ in events:
            try:
                data = os.read(key.fd, 4096)
            except BlockingIOError:
                continue
            observed = time.monotonic()
            name = key.data
            if not data:
                self.state[name]['eof'] = True
                self.selector.unregister(key.fileobj)
                if not cleanup:
                    self.within(deadline)
                continue
            try:
                self._retain(name, data)
            except BaseException as error:
                if not cleanup:
                    raise
                self.state.setdefault('cleanup_io_errors', []).append(repr(error)[:256])
            if cleanup:
                continue
            self.within(deadline)
            if name == 'stdout':
                if not self.buffer:
                    self.buffer_first = observed
                self.buffer += data
                while b'\n' in self.buffer:
                    line, _, rest = self.buffer.partition(b'\n')
                    require(len(line)+1 <= 16384, 'response line limit')
                    first = self.buffer_first
                    self.buffer = rest
                    self.buffer_first = observed if rest else None
                    record = decode(line)
                    self.record({'received': observed, 'first_byte': first, 'response': record, 'bytes': len(line)+1})
                    self.within(deadline)
                    self.records.append((first, observed, record))
                require(len(self.buffer) <= 16384, 'response line limit')
        if not cleanup:
            self.within(deadline)
        elif time.monotonic() > deadline:
            raise TimeoutError('cleanup deadline')
        return bool(events)

    def before_input(self):
        self.within(self.deadline)
        require(not self.records and not self.buffer, 'unsolicited prebuffered output')
        # Check currently readable kernel bytes too, including partial records.
        while self.selector.get_map() and self.tick(self.deadline, nonblocking=True):
            require(not self.records and not self.buffer, 'unsolicited prebuffered output')
        require(not self.state['stdout']['eof'], 'EOF before input')

    def send(self, wire):
        self.before_input()
        data = wire.encode()
        require(len(data) <= 33, 'command evidence bound')
        sent = time.monotonic()
        deadline = min(self.deadline, sent+ACK_SECONDS)
        # Commands are <=33 bytes on an empty private pipe. EAGAIN/partial fails.
        count = os.write(self.process.stdin.fileno(), data)
        self.within(deadline)
        self.record({'sent': sent, 'completed': time.monotonic(), 'command': wire, 'written': count})
        self.within(deadline)
        require(count == len(data), 'partial command write')
        return sent

    def eof(self):
        self.before_input()
        sent = time.monotonic()
        self.process.stdin.close()
        self.within(sent+ACK_SECONDS)
        self.record({'input_eof': sent, 'completed': time.monotonic()})
        self.within(sent+ACK_SECONDS)
        return sent

    def read(self, deadline, not_before):
        self.within(deadline)
        while not self.records:
            require(not self.state['stdout']['eof'], 'early EOF / partial response')
            self.tick(min(deadline, self.deadline))
        first, observed, record = self.records.pop(0)
        self.within(deadline)
        require(not_before <= first <= observed <= min(deadline, self.deadline),
                'response timestamp outside request interval')
        return observed, record

    def observe_exit(self, deadline):
        while True:
            self.within(deadline)
            result = os.waitid(os.P_PID, self.process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            self.within(deadline)
            if result is not None:
                return result
            remaining = min(deadline, self.deadline)-time.monotonic()
            require(remaining > 0, 'exit deadline')
            time.sleep(min(.01, remaining))
            self.within(deadline)

    def finish(self, expected_exit, deadline=None):
        deadline = min(self.deadline, time.monotonic()+1, float("inf") if deadline is None else deadline)
        if not self.process.stdin.closed:
            self.process.stdin.close()
        self.within(deadline)
        while not all(self.state[n]['eof'] for n in ['stdout', 'stderr']):
            self.tick(deadline)
        self.within(deadline)
        require(not self.buffer and not self.records, 'trailing/partial output')
        result = self.observe_exit(deadline)
        require(result.si_code == os.CLD_EXITED and result.si_status == expected_exit, 'exit mismatch')
        require(self.state['stderr']['observed'] == 0, 'unexpected stderr')
        self.within(deadline)
        self.record({'exit_observed': time.monotonic(), 'code': result.si_code,
                     'status': result.si_status,
                     'streams': {n: dict(self.state[n]) for n in ['stdout', 'stderr']}})
        self.within(deadline)
        self.finished = True
        # No wait/poll/reap here. Direct child anchors group cleanup.

    def cleanup(self):
        if self.closed:
            return self.cleanup_result
        self.closed = True
        cleanup_started = time.monotonic()
        end = cleanup_started+1
        reaped_at = None
        errors = []
        reaped = False
        forced = False
        anchored = self.process.returncode is None
        try:
            require(anchored, 'child reaped before owned group sweep')
            exited = os.waitid(os.P_PID, self.process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            forced = exited is None
            # Reviewed helper signals only while direct-child PID remains owned.
            self._kill_owned_group()
            require(time.monotonic() <= end, 'cleanup deadline')
            while not all(self.state[n]['eof'] for n in ['stdout', 'stderr']):
                self.tick(end, cleanup=True)
            self.process.wait(timeout=max(.001, end-time.monotonic()))
            reaped_at = time.monotonic()
            reaped = self.process.returncode is not None
            require(time.monotonic() <= end, 'cleanup deadline')
        except BaseException as error:
            errors.append(repr(error)[:1024])
            # A failed read/log must not skip wait. Never signal after this wait.
            if self.process.returncode is None:
                try:
                    self.process.wait(timeout=max(.001, end-time.monotonic()))
                    reaped = self.process.returncode is not None
                except BaseException as wait_error:
                    errors.append(repr(wait_error)[:256])
        finally:
            try:
                self._dispose()
            except BaseException as error:
                errors.append('dispose: '+repr(error)[:256])
        errors += self.state.get('resource_errors', []) + self.state.get('cleanup_io_errors', [])
        completed = time.monotonic()
        if completed > end:
            errors.append('cleanup deadline')
        self.cleanup_result = {'started': cleanup_started, 'reaped_at': reaped_at, 'completed': completed, 'pid': self.process.pid, 'exit': self.process.returncode,
            'direct_child_reaped': reaped, 'group_sweep_before_reap': anchored and self.state.get('owned_group_kill', False),
            'pipe_eof': all(self.state[n]['eof'] for n in ['stdout', 'stderr']),
            'forced_live_leader': forced, 'errors': errors, 'complete': reaped and not errors}
        # No PID/PGID signal or probe after wait. Metadata failures fail verdict.
        try:
            (self.output/'cleanup.json').write_text(json.dumps(self.cleanup_result, indent=2)+'\n')
        except BaseException as error:
            errors.append('cleanup evidence: '+repr(error)[:256])
            self.cleanup_result['complete'] = False
        return self.cleanup_result


def admission_transition(previous, observed):
    return (previous['admitted'] == 0 and observed['admitted'] == 1
            and observed['panels']['A']['incarnation'] == 'A1'
            and observed['panels']['A']['phase'] == 'active'
            and observed['panels']['A']['snapshot']['pending_read'] is True
            and observed['error'] is None)


def check_case(process, case, outcome=None):
    """Single frozen semantic/timing driver for live and saved observations."""
    outcome = {} if outcome is None else outcome
    last_ms = 0
    admission_send = admission_receipt = admission_ms = None
    previous = None
    last_receipt = process.started
    for row in cases()[case]:
        eof_row = case == 'eof' and row['expect']['event'] == 'stopped'
        sent = process.started
        if row['wire'] is not None:
            sent = process.send(row['wire'])
        request_start = sent
        if eof_row or case == 'truncated' and row['wire']:
            eof_sent = process.eof()
            request_start = eof_sent
            if eof_row:
                sent = eof_sent
        if row['idle']:
            require(admission_send is not None, 'idle admission anchor missing')
            deadline, not_before = admission_send+TIMEOUT_SECONDS, last_receipt
        else:
            deadline, not_before = sent+ACK_SECONDS, request_start
        received, observed = process.read(deadline, not_before)
        require(type(observed) is dict, 'record object required')
        observed = copy.deepcopy(observed)
        elapsed = observed.pop('elapsed_ms', None)
        require(type(elapsed) is int and elapsed >= last_ms, 'monotonic elapsed_ms required')
        last_ms = elapsed
        require(same(observed, row['expect']), 'observation mismatch at seq '+str(row['expect']['seq']))
        if (case == 'idle-timeout' and previous is not None and admission_send is None
                and row['wire'] == 'reconnect A\n' and admission_transition(previous, observed)):
            admission_send, admission_receipt, admission_ms = sent, received, elapsed
            outcome['admission'] = {'send': sent, 'receipt': received, 'owner_ms': elapsed,
                                     'seq': observed['seq']}
        if row['idle']:
            external = received-admission_send
            require(4.98 <= external <= 6, 'real idle timeout outside [4.98,6] seconds')
            require(5000 <= elapsed-admission_ms <= 6000, 'owner timeout outside [5000,6000] ms')
            outcome['timeout'] = {'send_to_observed_seconds': external,
                                  'ack_to_observed_seconds': received-admission_receipt,
                                  'owner_delta_ms': elapsed-admission_ms}
        process.within(deadline)
        previous, last_receipt = observed, received
    process.finish(0 if case in ['lifecycle', 'idle-timeout', 'quit-active'] else 2, deadline=last_receipt+1)
    process.within(process.deadline)
    outcome['pass'] = True
    return outcome


def run_case(command, case, output):
    output.mkdir(parents=True, exist_ok=False)
    process = None
    outcome = {'case': case, 'pass': False, 'selected': 1}
    try:
        (output/'selection.json').write_text(json.dumps({'case': case, 'command': command}, indent=2)+'\n')
        executable = Path(command[0]).resolve(strict=True)
        require(executable.is_file() and executable.stat().st_size <= 128*1024*1024, 'executable size limit')
        binary_hash = hashlib.sha256(executable.read_bytes()).hexdigest()
        (output/'binary.json').write_text(json.dumps({'path': str(executable), 'sha256': binary_hash}, indent=2)+'\n')
        process = Process(command, output)
        process.record({'launch': command, 'pid': process.process.pid, 'started': process.started})
        check_case(process, case, outcome)
    except BaseException as error:
        outcome['error'] = repr(error)[:2048]
        if notes := getattr(error, '__notes__', ()):
            outcome['error_notes'] = [str(note)[:1024] for note in notes[:4]]
    finally:
        if process is not None:
            try:
                cleanup = process.cleanup()
                outcome['cleanup'] = cleanup
                if not cleanup['complete'] or not process.finished or cleanup['forced_live_leader']:
                    outcome['pass'] = False
            except BaseException as error:
                outcome['cleanup_error'] = repr(error)[:1024]
                outcome['pass'] = False
        else:
            outcome['setup_failure'] = True
        try:
            (output/'result.json').write_text(json.dumps(outcome, indent=2)+'\n')
        except BaseException as error:
            outcome['pass'] = False
            outcome['evidence_error'] = repr(error)[:512]
    return outcome


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', choices=cases(), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    require(bool(command), 'child command required')
    result = run_case(command, args.case, args.output)
    print(json.dumps(result))
    return 0 if result['pass'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
