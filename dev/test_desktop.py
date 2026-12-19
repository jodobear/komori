"""Focused inert controls from reviewed desktop v2; no product launch."""
import copy
import json
import os
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import Mock, patch
import desktop_contract as check
ROOT = None

def need(ok, message):
    if not ok:
        raise RuntimeError(message)

def v2_regressions():
    import desktop_contract as check
    import copy
    import tempfile
    import time
    import selectors
    results = []
    def rejects(name, fn):
        try:
            fn()
        except (ValueError, TimeoutError, OSError):
            results.append({'name': name, 'pass': True})
        else:
            raise RuntimeError('accepted regression '+name)
    clock = types.SimpleNamespace(now=0.)
    def fresh():
        p = object.__new__(check.Process)
        p.started, p.deadline = 0., 12.
        p.records, p.buffer, p.buffer_first = [], b'', None
        p.finished, p.closed, p.cleanup_result = False, False, None
        p.selector = Mock()
        p.selector.get_map.return_value = {1: True}
        p.selector.select.return_value = []
        p.process = Mock(pid=765432, returncode=None)
        p.state = {'stdout': {'observed': 0, 'stored': 0, 'eof': False},
                   'stderr': {'observed': 0, 'stored': 0, 'eof': False}}
        p.files = {'stdout': Mock(), 'stderr': Mock()}
        p.journal = Mock()
        p.journal_bytes = 0
        p.output = ROOT/'mocks-unused'
        return p
    def exit_result(status=0):
        return types.SimpleNamespace(si_code=os.CLD_EXITED, si_status=status)
    with patch.object(check.subprocess, 'Popen', side_effect=RuntimeError('live spawn forbidden')), \
         patch.object(check.os, 'killpg', side_effect=RuntimeError('live signal forbidden')), \
         patch.object(check.os, 'kill', side_effect=RuntimeError('live signal forbidden')), \
         patch.object(check.time, 'monotonic', lambda: clock.now):
        for name, first, observed, now, lower, deadline in [
            ('record-before-send', .1, .1, .3, .2, 1),
            ('cached-after-command-deadline', .1, .2, 1.2, 0, 1),
            ('record-observed-too-late', .1, 1.2, .5, 0, 1),
            ('cached-after-case-deadline', .1, .2, 12.1, 0, 20)]:
            clock.now = now
            p = fresh(); p.records = [(first, observed, {})]
            rejects(name, lambda p=p: p.read(deadline, lower))
        clock.now = 0
        for partial in [False, True]:
            p = fresh()
            if partial:
                p.buffer = b'{'
            else:
                p.records = [(0., 0., {})]
            with patch.object(check.os, 'write') as write:
                rejects('prebuffered-partial' if partial else 'prebuffered-future-ack', lambda: p.send('approve A\n'))
                need(not write.called, 'write before prebuffer rejection')
        # Kernel-readable unsolicited prefix, even though Python buffer was empty.
        p = fresh()
        p.selector.select.return_value = [(types.SimpleNamespace(fd=100, data='stdout', fileobj=Mock()), 1)]
        with patch.object(check.os, 'read', return_value=b'{'), patch.object(check.os, 'write') as write:
            rejects('kernel-prebuffered-partial', lambda: p.send('approve A\n'))
            need(not write.called, 'write before kernel prebuffer rejection')
        def late_select(_):
            clock.now = 1.2
            return [(types.SimpleNamespace(fd=100, data='stdout', fileobj=Mock()), 1)]
        p = fresh(); p.selector.select.side_effect = late_select
        with patch.object(check.os, 'read', return_value=b'{}\n'):
            rejects('selector-completion-late', lambda: p.tick(1))
        clock.now = 0
        p = fresh(); p.selector.select.return_value = [(types.SimpleNamespace(fd=100, data='stdout', fileobj=Mock()), 1)]
        def late_read(_fd, _cap):
            clock.now = 1.2
            return b'{}\n'
        with patch.object(check.os, 'read', side_effect=late_read):
            rejects('read-completion-late', lambda: p.tick(1))
        clock.now = 0
        p = fresh(); p.selector.select.return_value = [(types.SimpleNamespace(fd=100, data='stdout', fileobj=Mock()), 1)]
        def late_journal(_row):
            clock.now = 1.2
        p.record = late_journal
        with patch.object(check.os, 'read', return_value=b'{}\n'):
            rejects('delivery-log-completion-late', lambda: p.tick(1))
        clock.now = 0
        p = fresh(); p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        def late_waitid(*args):
            clock.now = 1.2
            return exit_result()
        with patch.object(check.os, 'waitid', side_effect=late_waitid):
            rejects('exit-observation-late', lambda: p.finish(0))
        clock.now = 0
        p = fresh()
        def late_drain(*args, **kwargs):
            p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
            clock.now = 1.2
        p.tick = late_drain
        rejects('EOF-drain-completion-late', lambda: p.finish(0))
        clock.now = 0
        p = fresh(); p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        p.process.stdin.closed = True
        with patch.object(check.os, 'waitid', return_value=exit_result()) as observe:
            p.finish(0)
            need(not p.process.wait.called and observe.call_args.args[2] & os.WNOWAIT,
                 'finish released PID')
        results.append({'name': 'finish-retains-PID-WNOWAIT', 'pass': True})
        p = fresh(); p.process.returncode = 0
        p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        with patch.object(check.os, 'killpg') as signal_call, patch.object(Path, 'write_text'):
            result = p.cleanup()
            need(not signal_call.called and not result['complete'], 'signal/probe reaped ID')
        results.append({'name': 'no-signal-or-probe-reaped-ID', 'pass': True})
        # All acquired resources close even if one close fails.
        p = fresh(); p.selector.close.side_effect = OSError('mock selector close')
        p._dispose()
        need(all(x.close.called for x in [p.journal, *p.files.values(), p.process.stdin, p.process.stdout, p.process.stderr]),
             'resource disposal short circuit')
        results.append({'name': 'dispose-despite-close-failure', 'pass': True})
        # Actual inherited constructor: log-open fault before spawn.
        with patch.object(Path, 'open', side_effect=OSError('mock log open')), \
             patch.object(check.subprocess, 'Popen') as spawn:
            rejects('setup-log-before-spawn', lambda: check.Process(['never'], Path(tempfile.mkdtemp(prefix='mock-log-', dir=ROOT))/'evidence'))
            need(not spawn.called, 'spawn despite log fault')
        # Actual inherited constructor: selector registration fault after fake spawn.
        events = []
        child = Mock(pid=765432, returncode=None)
        def reaped(**kwargs):
            events.append('reap'); child.returncode = -9; return -9
        child.wait.side_effect = reaped
        selector = Mock(); selector.register.side_effect = OSError('mock register')
        def signal_owned(pid, sig):
            need(child.returncode is None, 'post-reap constructor signal')
            events.append('sweep')
        with patch.object(check.subprocess, 'Popen', return_value=child), \
             patch.object(check.os, 'set_blocking'), patch.object(check.os, 'killpg', side_effect=signal_owned), \
             patch.object(check.selectors, 'DefaultSelector', return_value=selector):
            rejects('post-spawn-setup-teardown', lambda: check.Process(['never'], Path(tempfile.mkdtemp(prefix='mock-register-', dir=ROOT))/'evidence'))
        need(events == ['sweep', 'reap'] and selector.close.called, 'post-spawn order')
        # A late descendant may outlive leader exit and keep stdout open.
        # Group sweep must still precede direct-child reap, even with exited leader.
        clock.now = 0
        p = fresh(); events = []
        def sweep(pid, sig):
            need(p.process.returncode is None, 'released group ID signaled')
            events.append('kill-owned-group-with-late-descendant')
        def drain_after_sweep(*args, **kwargs):
            need(bool(events), 'drain before sweep')
            events.append('descendant-pipe-EOF')
            p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        def reap_after_sweep(**kwargs):
            need(events == ['kill-owned-group-with-late-descendant', 'descendant-pipe-EOF'], 'early reap')
            events.append('reap'); p.process.returncode = 0
            return 0
        p.tick = drain_after_sweep
        p.process.wait.side_effect = reap_after_sweep
        with patch.object(check.os, 'waitid', return_value=exit_result()), \
             patch.object(check.os, 'killpg', side_effect=sweep), patch.object(Path, 'write_text'):
            result = p.cleanup()
        need(result['complete'] and not result['forced_live_leader'], 'late descendant cleanup')
        results.append({'name': 'late-descendant-swept-before-reap', 'pass': True, 'events': events})
        clock.now = 0
        p = fresh(); p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        def late_reap(**kwargs):
            clock.now = 1.2; p.process.returncode = 0; return 0
        p.process.wait.side_effect = late_reap
        with patch.object(check.os, 'waitid', return_value=exit_result()), \
             patch.object(check.os, 'killpg'), patch.object(Path, 'write_text'):
            result = p.cleanup()
        need(not result['complete'], 'late cleanup accepted')
        results.append({'name': 'cleanup-reap-completion-late', 'pass': True})
        # Failure in launch journal remains primary, cleanup still sweeps/reaps.
        clock.now = 0
        dest = Path(tempfile.mkdtemp(prefix='mock-journal-', dir=ROOT))/'evidence'
        p = fresh(); p.output = dest
        p.record = Mock(side_effect=OSError('mock launch journal failure'))
        p.state['stdout']['eof'] = p.state['stderr']['eof'] = True
        def mark_reap(**kwargs):
            p.process.returncode = 0; return 0
        p.process.wait.side_effect = mark_reap
        with patch.object(check, 'Process', return_value=p), \
             patch.object(check.os, 'waitid', return_value=exit_result()), \
             patch.object(check.os, 'killpg') as signal_call:
            result = check.run_case([str(ROOT/'check.py')], 'lifecycle', dest)
        need(not result['pass'] and 'mock launch journal failure' in result['error']
             and result['cleanup']['direct_child_reaped'] and signal_call.call_count == 1,
             'launch journal error skipped cleanup')
        results.append({'name': 'launch-journal-error-cleans-owned-child', 'pass': True})
        # Deterministic actual run_case: delayed rejected reconnect must never anchor timeout.
        class Replay:
            def __init__(self, command, output):
                self.started = 0.; self.deadline = 12.; self.finished = False
                self.process = Mock(pid=0)
                self.index = 0
            def record(self, row): pass
            def send(self, wire): return clock.now
            def read(self, deadline, not_before):
                i = self.index; self.index += 1
                row = check.cases()['idle-timeout'][i]
                arrivals = [0., .2, .4, .8, timeout]
                clock.now = arrivals[i] if i < 5 else timeout+(i-4)*.01
                need(not_before <= clock.now <= deadline, 'mock contract interval')
                data = copy.deepcopy(row['expect']); data['elapsed_ms'] = round(clock.now*1000)
                return clock.now, data
            def within(self, deadline):
                check.require(clock.now <= min(deadline, self.deadline), 'modeled deadline')
            def finish(self, code, deadline=None):
                self.within(deadline); self.finished = True
            def cleanup(self): return {'complete': True, 'forced_live_leader': False}
        for timeout, expected in [(5.3, False), (5.9, True)]:
            clock.now = 0.
            with patch.object(check, 'Process', Replay):
                dest = Path(tempfile.mkdtemp(prefix='clock-', dir=ROOT))/'evidence'
                result = check.run_case([str(ROOT/'check.py')], 'idle-timeout', dest)
            need(result['pass'] is expected and result['admission']['seq'] == 3
                 and result['admission']['send'] == .4 and result['admission']['owner_ms'] == 800,
                 'incorrect successful-admission anchor')
            results.append({'name': 'delayed-preadmission-'+('valid' if expected else '4.5s-false-success'),
                            'pass': True, 'accepted': result['pass'], 'evidence': str(dest/'result.json')})
    return results
CONTRACT_SHA256 = '2d2fee6e646e458a5328b23a14b94003af4115f73f6398d71583be2c0164bad6'

class DesktopControls(unittest.TestCase):
    def setUp(self):
        global ROOT
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        ROOT=Path(self.temp.name)
        (ROOT/'check.py').write_text('inert executable identity, never launched')
        self.addCleanup(self.restore_root)
    def restore_root(self):
        global ROOT
        ROOT=None
    def test_frozen_nine_expectations_and_transport_reuse(self):
        import hashlib
        encoded=json.dumps(check.cases(),sort_keys=True,separators=(',',':')).encode()
        self.assertEqual(hashlib.sha256(encoded).hexdigest(),CONTRACT_SHA256)
        from lifecycle.adapter_io import Transport
        self.assertIs(check.Process.__mro__[1],Transport)
    def test_reviewed_deadlines_setup_and_pid_ownership(self):
        self.assertEqual(len(v2_regressions()),22)
    def test_parent_setup_cleanup_notes(self):
        import subprocess
        child=Mock(pid=765432,returncode=None)
        child.wait.side_effect=subprocess.TimeoutExpired('inert',1)
        selector=Mock()
        selector.register.side_effect=OSError('inert selector failure')
        with patch.object(check.subprocess,'Popen',return_value=child), \
             patch.object(check.os,'set_blocking'),patch.object(check.os,'killpg'), \
             patch.object(check.selectors,'DefaultSelector',return_value=selector):
            result=check.run_case([str(ROOT/'check.py')],'lifecycle',ROOT/'setup')
        self.assertIs(result['pass'],False)
        self.assertIn('TimeoutExpired',json.dumps(result.get('error_notes',[])))
    def test_parent_negative_elapsed_rejected_zero_accepted(self):
        clock=types.SimpleNamespace(now=0.)
        initial=-1
        class Replay:
            def __init__(self,command,output):
                self.started,self.deadline,self.finished,self.index=0.,12.,False,0
                self.process=Mock(pid=0)
            def record(self,row): pass
            def send(self,wire): return clock.now
            def read(self,deadline,not_before):
                row=copy.deepcopy(check.cases()['lifecycle'][self.index]['expect'])
                row['elapsed_ms']=initial if self.index==0 else 0
                self.index+=1;clock.now+=.001
                return clock.now,row
            def within(self,deadline): check.require(clock.now<=min(deadline,self.deadline),'model deadline')
            def finish(self,status,deadline=None): self.finished=True
            def cleanup(self): return dict(complete=True,forced_live_leader=False)
        for initial,accepted in [(-1,False),(0,True)]:
            clock.now=0.
            with patch.object(check,'Process',Replay),patch.object(check.time,'monotonic',lambda:clock.now):
                result=check.run_case([str(ROOT/'check.py')],'lifecycle',ROOT/str(initial))
            self.assertIs(result['pass'],accepted)
    def archive(self):
        from desktop_replay import evidence_files,digest
        binary=ROOT/'desktop-owner';binary.write_bytes(b'inert executable, never launched')
        expected=dict(runtime_binding=dict(revision='a'*40,sdk=dict(sha='b'*40),context=dict(mode='sdk-archive-replay',app_sha='a'*40,sdk_sha='b'*40)),desktop_inputs={'source':'c'*64,'fixture':'d'*64})
        output=ROOT/'archive';output.mkdir()
        for case in ['compiled',*check.cases()]:
            dest=output/case;(dest/'transport').mkdir(parents=True)
            command=[str(binary),*(['--build-binding'] if case=='compiled' else [])]
            now=10.
            events=[dict(launch=command,pid=77,started=now)]
            lines=[];admission=None;timeout=None
            rows=[dict(wire=None,idle=False,expect=expected)] if case=='compiled' else check.cases()[case]
            for row in rows:
                sent=10.
                if row['wire'] is not None:
                    sent=now+.01;now=sent+.001
                    events.append(dict(sent=sent,completed=now,command=row['wire'],written=len(row['wire'].encode())))
                if (case=='eof' and row['expect']['event']=='stopped') or (case=='truncated' and row['wire']):
                    sent=now+.001;now=sent+.001
                    events.append(dict(input_eof=sent,completed=now))
                received=admission['send']+5.1 if row['idle'] else now+.01
                value=copy.deepcopy(row['expect'])
                if case!='compiled':
                    value['elapsed_ms']=round((received-10.)*1000)
                raw=(json.dumps(value)+'\n').encode();lines.append(raw)
                events.append(dict(received=received,first_byte=received,response=value,bytes=len(raw)))
                if case=='idle-timeout' and row['expect']['seq']==3:
                    admission=dict(send=sent,receipt=received,owner_ms=value['elapsed_ms'],seq=3)
                if row['idle']:
                    timeout=dict(send_to_observed_seconds=received-admission['send'],
                        ack_to_observed_seconds=received-admission['receipt'],
                        owner_delta_ms=value['elapsed_ms']-admission['owner_ms'])
                now=received
            streams=dict(stdout=dict(observed=sum(map(len,lines)),stored=sum(map(len,lines)),truncated=False,eof=True),
                         stderr=dict(observed=0,stored=0,truncated=False,eof=True))
            status=0 if case in ['compiled','lifecycle','idle-timeout','quit-active'] else 2
            events.append(dict(exit_observed=now+.01,code=os.CLD_EXITED,status=status,streams=streams))
            cleanup=dict(started=now+.011,reaped_at=now+.012,completed=now+.013,pid=77,exit=status,
                complete=True,direct_child_reaped=True,pipe_eof=True,group_sweep_before_reap=True,forced_live_leader=False,errors=[])
            result=dict(case=case,selected=1,cleanup=cleanup,**{'pass':True})
            if admission is not None:result.update(admission=admission,timeout=timeout)
            files={'selection.json':json.dumps(dict(case=case,command=command)),
                   'binary.json':json.dumps(dict(path=str(binary),sha256=digest(binary))),
                   'result.json':json.dumps(result),'transport/adapter.stderr':'',
                   'transport/journal.jsonl':''.join(json.dumps(v)+'\n' for v in events),
                   'transport/cleanup.json':json.dumps(cleanup)}
            for path,text in files.items():(dest/path).write_text(text)
            (dest/'transport/adapter.stdout').write_bytes(b''.join(lines))
        record=dict(build=expected,binary=str(binary),binary_sha256=digest(binary),
                    cases=list(check.cases()),evidence=evidence_files(output))
        (output/'binding.json').write_text(json.dumps(record))
        return output,binary,expected
    def test_archive_binding_and_all_nine_cases(self):
        from desktop_replay import validate_replay,evidence_files
        output,binary,expected=self.archive()
        record=validate_replay(output,binary,expected)
        self.assertEqual(len(record['cases']),9)
        for path in [('runtime_binding','sdk','sha'),('runtime_binding','revision'),
                     ('runtime_binding','context','mode'),('desktop_inputs','source'),
                     ('desktop_inputs','fixture')]:
            wrong=copy.deepcopy(expected);node=wrong
            for key in path[:-1]:node=node[key]
            node[path[-1]]='wrong'
            with self.assertRaises(ValueError):validate_replay(output,binary,wrong)
        p=output/'binding.json';original=p.read_text();data=json.loads(original);data['cases'].pop();p.write_text(json.dumps(data))
        with self.assertRaises(ValueError):validate_replay(output,binary,expected)
        p.write_text(original)
        binary.write_bytes(b'changed inert executable')
        with self.assertRaises(ValueError):validate_replay(output,binary,expected)
    def test_archive_missing_or_forged_observations_fail_even_with_refreshed_manifest(self):
        from desktop_replay import validate_replay,evidence_files
        output,binary,expected=self.archive()
        p=output/'lifecycle/transport/adapter.stdout';original=p.read_text()
        for text in ['',original.replace('"active": 1','"active": 0',1)]:
            p.write_text(text)
            record=json.loads((output/'binding.json').read_text());record['evidence']=evidence_files(output)
            (output/'binding.json').write_text(json.dumps(record))
            with self.assertRaises(ValueError):validate_replay(output,binary,expected)
        p.write_text(original)

    def test_each_saved_fact_is_required_and_causal(self):
        import shutil
        from desktop_replay import validate_replay,evidence_files
        from desktop_saved import FILES
        output,binary,expected=self.archive()
        serial=0
        def reject(label,case,change):
            nonlocal serial
            serial+=1
            dest=ROOT/('mutation-'+str(serial));shutil.copytree(output,dest)
            before={str(p.relative_to(dest/case)):p.read_bytes() for p in (dest/case).rglob('*') if p.is_file()}
            change(dest/case)
            after={str(p.relative_to(dest/case)):p.read_bytes() for p in (dest/case).rglob('*') if p.is_file()}
            self.assertNotEqual(before,after,'unchanged mutation: '+label)
            record=json.loads((dest/'binding.json').read_text())
            record['evidence']=evidence_files(dest)
            (dest/'binding.json').write_text(json.dumps(record))
            with self.subTest(mutation=label,case=case):
                with self.assertRaises((ValueError,KeyError,TypeError,FileNotFoundError)):
                    validate_replay(dest,binary,expected)
        def edit(file,fn):
            def change(dest):
                p=dest/file;data=json.loads(p.read_text());fn(data);p.write_text(json.dumps(data))
            return change
        def journal(fn):
            def change(dest):
                p=dest/'transport/journal.jsonl'
                data=[json.loads(l) for l in p.read_text().splitlines()]
                fn(data);p.write_text(''.join(json.dumps(v)+'\n' for v in data))
            return change
        rewritten=ROOT/'rewritten-positive';shutil.copytree(output,rewritten)
        for folder in ['compiled',*check.cases()]:
            journal(lambda events:None)(rewritten/folder)
        identity=json.loads((rewritten/'binding.json').read_text())
        identity['evidence']=evidence_files(rewritten)
        (rewritten/'binding.json').write_text(json.dumps(identity))
        self.assertEqual(len(validate_replay(rewritten,binary,expected)['cases']),9)
        for case in ['compiled',*check.cases()]:
            for file in FILES:
                reject('missing '+file,case,lambda dest,file=file:(dest/file).unlink())
            reject('wrong launch',case,journal(lambda e:e[0].update(launch=['/wrong/program'])))
            reject('missing launch',case,journal(lambda e:e.pop(0)))
            reject('extra record',case,journal(lambda e:e.append(e[-1])))
            reject('wrong selection',case,edit('selection.json',lambda x:x.update(command=['/wrong/program'])))
            reject('boolean PID',case,journal(lambda e:e[0].update(pid=True)))
            reject('negative start',case,journal(lambda e:e[0].update(started=-1)))
            reject('ready deadline',case,journal(lambda e:e[1].update(received=11.1,first_byte=11.1)))
            reject('first byte after receipt',case,journal(lambda e:e[1].update(first_byte=11)))
            reject('first byte before launch',case,journal(lambda e:e[1].update(first_byte=0)))
            reject('boolean timestamp',case,journal(lambda e:e[1].update(received=True)))
            reject('wrong response bytes',case,journal(lambda e:e[1].update(bytes=0)))
            reject('boolean response bytes',case,journal(lambda e:e[1].update(bytes=True)))
            reject('observed exit',case,journal(lambda e:e[-1].update(status=99)))
            reject('signal exit',case,journal(lambda e:e[-1].update(code=os.CLD_KILLED)))
            reject('late termination',case,journal(lambda e:e[-1].update(exit_observed=e[-2]['received']+1.1)))
            reject('backward exit',case,journal(lambda e:e[-1].update(exit_observed=0)))
            reject('stream bytes',case,journal(lambda e:e[-1]['streams']['stdout'].update(observed=0)))
            reject('reaped exit',case,edit('transport/cleanup.json',lambda x:x.update(exit=99)))
            reject('late cleanup',case,edit('transport/cleanup.json',lambda x:x.update(completed=x['started']+1.1)))
            reject('reap before exit',case,edit('transport/cleanup.json',lambda x:x.update(reaped_at=0)))
            reject('cleanup PID mismatch',case,edit('transport/cleanup.json',lambda x:x.update(pid=78)))
            reject('boolean selected',case,edit('result.json',lambda x:x.update(selected=True)))
            reject('false pass',case,edit('result.json',lambda x:x.update(**{'pass':False})))
            reject('stderr contradiction',case,lambda dest:(dest/'transport/adapter.stderr').write_bytes(b'bad'))
            reject('raw response contradiction',case,lambda dest:(dest/'transport/adapter.stdout').write_bytes(b'{}\n'))
            reject('truncated journal',case,lambda dest:(dest/'transport/journal.jsonl').write_bytes(b'{}'))
        # Independently corrupt each send/EOF/response, preserving all other facts.
        for case in check.cases():
            events=[json.loads(l) for l in (output/case/'transport/journal.jsonl').read_text().splitlines()]
            for index,event in enumerate(events):
                if 'sent' in event:
                    for field,value in [('command','not-a-command\n'),('written',0),('written',True),
                                        ('completed',event['sent']+1.1),('sent',0)]:
                        reject('send '+str(index)+' '+field,case,journal(lambda e,i=index,f=field,v=value:e[i].update({f:v})))
                    reject('missing write '+str(index),case,journal(lambda e,i=index:e.pop(i)))
                    reject('reordered write '+str(index),case,journal(lambda e,i=index:e.insert(i+1,e.pop(i))))
                if 'input_eof' in event:
                    reject('missing EOF',case,journal(lambda e,i=index:e.pop(i)))
                    reject('late EOF',case,journal(lambda e,i=index:e[i].update(completed=e[i]['input_eof']+1.1)))
                if 'response' in event:
                    reject('missing response '+str(index),case,journal(lambda e,i=index:e.pop(i)))
        reject('false timeout summary','idle-timeout',edit('result.json',lambda x:x['timeout'].update(send_to_observed_seconds=5.99)))
        reject('false admission summary','idle-timeout',edit('result.json',lambda x:x['admission'].update(send=0)))
        reject('early timeout','idle-timeout',journal(lambda e:next(v for v in e if 'response' in v and v['response']['event']=='timeout').update(received=14.,first_byte=14.)))
        reject('late timeout','idle-timeout',journal(lambda e:next(v for v in e if 'response' in v and v['response']['event']=='timeout').update(received=17.,first_byte=17.)))
        for raw in [b'{"case":"compiled","case":"compiled"}',b'{"time":NaN}',b'{"time":1e999}',b'[]',b'null']:
            reject('malformed metadata selection','compiled',lambda dest,raw=raw:(dest/'selection.json').write_bytes(raw))
        reject('oversize stdout','compiled',lambda dest:(dest/'transport/adapter.stdout').write_bytes(b'x'*(2*1024*1024+1)))
        reject('oversize journal','compiled',lambda dest:(dest/'transport/journal.jsonl').write_bytes(b'x'*(8*1024*1024+1)))
        print('saved-evidence mutations checked:',serial)

if __name__=='__main__':
    # Inert suite must never start a child or issue real signals, even under -O.
    import socket
    def forbidden(*args,**kwargs):raise RuntimeError('live operation forbidden in desktop controls')
    with patch.object(check.subprocess,'Popen',forbidden),patch.object(check.os,'killpg',forbidden), \
         patch.object(check.os,'kill',forbidden),patch.object(check.os,'fork',forbidden), \
         patch.object(socket,'socket',forbidden):
        unittest.main()
