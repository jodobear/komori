"""Bounded POSIX transport for one owned adapter process group."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import time

RECORD = 65536
STDOUT = 2 * 1024 * 1024
STDERR = 65536
JOURNAL = 8 * 1024 * 1024


class Transport:
    def __init__(self, argv, output, timeout=10, cleanup=1):
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.deadline = time.monotonic() + timeout
        self.cleanup_budget = cleanup
        self.process = self.selector = self.journal = None
        self.files = {}
        self.buffer = b''
        self.calls = self.journal_bytes = 0
        self.state = {'argv': argv, 'pid': None, 'pgid': None,
                      'timeout_s': timeout, 'cleanup_s': cleanup, 'outcome': 'incomplete',
                      'stdout': {'observed': 0, 'stored': 0, 'truncated': False, 'eof': False},
                      'stderr': {'observed': 0, 'stored': 0, 'truncated': False, 'eof': False}}
        try:
            # Acquire fallible artifact/selector resources before starting owned work.
            for name in ['stdout', 'stderr']:
                self.files[name] = (self.output / ('adapter.' + name)).open('xb')
            self.journal = (self.output / 'journal.jsonl').open('xb')
            self.selector = selectors.DefaultSelector()
            if not hasattr(os, 'WNOWAIT') or not hasattr(os, 'waitid'):
                raise RuntimeError('POSIX waitid/WNOWAIT required before adapter spawn')
            self.process = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE, bufsize=0, start_new_session=True)
            self.state.update(pid=self.process.pid, pgid=self.process.pid)
            for pipe, name in [(self.process.stdout, 'stdout'), (self.process.stderr, 'stderr')]:
                os.set_blocking(pipe.fileno(), False)
                self.selector.register(pipe, selectors.EVENT_READ, name)
            os.set_blocking(self.process.stdin.fileno(), False)
        except BaseException as error:
            self.state.update(outcome='failed', error=repr(error)[:1024], phase='setup')
            cleanup_end = time.monotonic() + self.cleanup_budget
            try:
                self._kill_owned_group()
                if self.process is not None:
                    self.process.wait(timeout=max(0.001, cleanup_end - time.monotonic()))
                self.state['cleanup_complete'] = True
            except BaseException as cleanup_error:
                self.state['cleanup_complete'] = False
                error.add_note('setup cleanup failed: ' + repr(cleanup_error))
            finally:
                self._dispose()
                self.state['returncode'] = self.process.returncode if self.process is not None else None
                if self.state.get('resource_errors'):
                    error.add_note('setup resource close errors: ' + repr(self.state['resource_errors']))
                try:
                    (self.output / 'transport.json').write_text(json.dumps(self.state, indent=2) + '\n')
                except OSError as evidence_error:
                    error.add_note('setup evidence unavailable: ' + repr(evidence_error))
            raise

    def _kill_owned_group(self):
        # Never signal a PGID after direct-child reap has released its PID.
        if self.process is not None and self.process.returncode is None:
            self.state['owned_group_kill'] = True
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def _dispose(self):
        resources = [self.selector, self.journal, *self.files.values()]
        if self.process is not None:
            resources += [self.process.stdin, self.process.stdout, self.process.stderr]
        for resource in resources:
            if resource is not None:
                try:
                    resource.close()
                except BaseException as error:
                    self.state.setdefault('resource_errors', []).append(repr(error)[:256])

    def record(self, row):
        data = (json.dumps(row) + '\n').encode()
        if self.journal_bytes + len(data) > JOURNAL:
            raise AssertionError('journal capacity')
        self.journal.write(data)
        self.journal.flush()
        self.journal_bytes += len(data)

    def tick(self, deadline, writing=False):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('adapter deadline')
        events = self.selector.select(remaining)
        if not events:
            raise TimeoutError('adapter deadline')
        writable = False
        for key, _ in events:
            name = key.data
            if name == 'stdin':
                writable = True
                continue
            try:
                data = os.read(key.fd, 8192)
            except BlockingIOError:
                continue
            state = self.state[name]
            if not data:
                state['eof'] = True
                self.selector.unregister(key.fileobj)
                continue
            state['observed'] += len(data)
            cap = STDOUT if name == 'stdout' else STDERR
            retained = data[:max(0, cap - state['stored'])]
            self.files[name].write(retained)  # Raw bytes before framing or JSON parsing.
            self.files[name].flush()
            state['stored'] += len(retained)
            if len(retained) != len(data):
                state['truncated'] = True
                raise AssertionError(name + ' capacity')
            if name == 'stdout':
                self.buffer += data
                if len(self.buffer) > RECORD:
                    raise AssertionError('response size')
        return writable

    def call(self, command, parse):
        self.calls += 1
        assert self.calls <= 512, 'command evidence cap'
        data = (json.dumps(command) + '\n').encode()
        assert len(data) <= RECORD, 'command size'
        assert not self.buffer, 'unsolicited output'
        self.record({'command': command})
        pipe = self.process.stdin
        self.selector.register(pipe, selectors.EVENT_WRITE, 'stdin')
        offset = 0
        self.state['last_command_bytes'] = len(data)
        self.state['last_written_bytes'] = 0
        self.state['write_calls'] = 0
        try:
            while offset < len(data):
                if self.tick(self.deadline, writing=True):
                    try:
                        count = os.write(pipe.fileno(), data[offset:])
                    except BlockingIOError:
                        continue
                    assert count > 0, 'short stdin write'
                    self.state['write_calls'] += 1
                    offset += count
                    self.state['last_written_bytes'] = offset
        finally:
            self.selector.unregister(pipe)
        while b'\n' not in self.buffer:
            assert not self.state['stdout']['eof'], 'adapter EOF / partial response'
            self.tick(self.deadline)
        line, self.buffer = self.buffer, b''
        assert line.count(b'\n') == 1 and line.endswith(b'\n'), 'unsolicited output'
        response = parse(line)
        self.record({'response': response})
        return response

    def finish(self):
        self.process.stdin.close()
        while not all(self.state[n]['eof'] for n in ['stdout', 'stderr']):
            self.tick(self.deadline)
            assert not self.buffer, 'extra adapter output'
        # Observe exit without reaping; retain PID ownership until group cleanup.
        while True:
            result = os.waitid(os.P_PID, self.process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            if result is not None:
                assert result.si_code == os.CLD_EXITED and result.si_status == 0, 'adapter exit'
                break
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('adapter exit deadline')
            time.sleep(min(0.01, remaining))
        self.state['outcome'] = 'passed'

    def close(self, error=None):
        end = time.monotonic() + self.cleanup_budget
        if error is not None:
            self.state['outcome'] = 'failed'
            self.state['error'] = repr(error)[:1024]
        self.state['partial_stdout_bytes'] = len(self.buffer)
        try:
            self._kill_owned_group()
            self.process.wait(timeout=max(0.001, end - time.monotonic()))
            while not all(self.state[n]['eof'] for n in ['stdout', 'stderr']):
                try:
                    self.tick(end)
                except AssertionError as failure:
                    self.state['cleanup_io_error'] = str(failure)
            self.state['cleanup_complete'] = True
        except (TimeoutError, subprocess.TimeoutExpired) as failure:
            self.state['cleanup_complete'] = False
            self.state['cleanup_error'] = str(failure)
        finally:
            if not self.state.get('cleanup_complete') or 'cleanup_io_error' in self.state:
                self.state['outcome'] = 'failed'
            self.state['returncode'] = self.process.returncode
            self.state['journal_bytes'] = self.journal_bytes
            self._dispose()
            if self.state.get('resource_errors'):
                self.state['outcome'] = 'failed'
            (self.output / 'transport.json').write_text(json.dumps(self.state, indent=2) + '\n')
        assert not self.state.get('resource_errors'), 'resource close failure'
        assert self.state['cleanup_complete'], 'owned adapter teardown incomplete'
        assert 'cleanup_io_error' not in self.state, 'output failure during teardown'
