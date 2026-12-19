"""Replay complete saved observations through the live frozen case driver."""
import math
import os
from pathlib import Path
import desktop_contract as c

FILES={'selection.json','binary.json','result.json','transport/adapter.stdout',
       'transport/adapter.stderr','transport/journal.jsonl','transport/cleanup.json'}

def number(value):
    try:
        valid=type(value) in (int,float) and math.isfinite(value) and value>=0
    except OverflowError:
        valid=False
    c.require(valid, 'invalid observation time')
    return value

def integer(value):
    c.require(type(value) is int and value>=0, 'invalid observation count')
    return value

def load(path, cap):
    c.require(path.is_file() and not path.is_symlink() and path.stat().st_size<=cap, 'missing/oversize evidence')
    return path.read_bytes()

class SavedProcess:
    def __init__(self, command, output, case, binary_hash):
        self.output=Path(output)
        actual={str(p.relative_to(self.output)) for p in self.output.rglob('*') if p.is_file()}
        c.require(actual==FILES,'required evidence set mismatch')
        selection=c.decode(load(self.output/'selection.json',4096))
        c.require(c.same(selection,dict(case=case,command=command)), 'selection mismatch')
        identity=c.decode(load(self.output/'binary.json',4096))
        c.require(c.same(identity,dict(path=command[0],sha256=binary_hash)), 'binary identity mismatch')
        raw=load(self.output/'transport/journal.jsonl',8*1024*1024)
        c.require(raw.endswith(b'\n'),'truncated journal')
        self.events=[c.decode(line) for line in raw.splitlines()]
        self.index=0
        launch=self.event({'launch','pid','started'})
        c.require(c.same(launch['launch'],command),'launch command mismatch')
        self.pid=integer(launch['pid']);c.require(self.pid>0,'invalid child PID')
        self.started=number(launch['started']);self.now=self.started;self.deadline=self.started+12
        self.finished=False
        stdout=load(self.output/'transport/adapter.stdout',2*1024*1024)
        c.require(stdout.endswith(b'\n'),'stdout incomplete')
        self.lines=[line+b'\n' for line in stdout[:-1].split(b'\n')]
        c.require(self.lines and all(l.endswith(b'\n') and len(l)<=16384 for l in self.lines),'stdout framing/size')
        self.stdout_bytes=sum(map(len,self.lines))
        c.require(not load(self.output/'transport/adapter.stderr',65536),'unexpected stderr')
        self.line=0
        self.result=c.decode(load(self.output/'result.json',16384))
        self.cleanup_record=c.decode(load(self.output/'transport/cleanup.json',16384))
    def event(self, keys):
        c.require(self.index<len(self.events),'missing journal event')
        event=self.events[self.index];self.index+=1
        c.require(type(event) is dict and set(event)==keys,'ordered journal event mismatch')
        return event
    def within(self, deadline):
        c.require(self.now<=min(deadline,self.deadline),'saved response deadline')
    def interval(self, start, completed, deadline):
        start,completed=number(start),number(completed)
        c.require(self.now<=start<=completed<=min(deadline,self.deadline),'impossible observation interval')
        self.now=completed
    def send(self, wire):
        event=self.event({'sent','completed','command','written'})
        c.require(event['command']==wire and type(event['command']) is str,'command mismatch')
        c.require(integer(event['written'])==len(wire.encode())<=33,'command byte count mismatch')
        self.interval(event['sent'],event['completed'],number(event['sent'])+c.ACK_SECONDS)
        return event['sent']
    def eof(self):
        event=self.event({'input_eof','completed'})
        self.interval(event['input_eof'],event['completed'],number(event['input_eof'])+c.ACK_SECONDS)
        return event['input_eof']
    def read(self, deadline, not_before):
        event=self.event({'received','first_byte','response','bytes'})
        first,received=number(event['first_byte']),number(event['received'])
        c.require(max(self.now,not_before)<=first<=received<=min(deadline,self.deadline),
                  'response timestamp outside request interval')
        c.require(self.line<len(self.lines),'extra response')
        raw=self.lines[self.line];self.line+=1
        c.require(integer(event['bytes'])==len(raw),'response byte count mismatch')
        c.require(c.same(c.decode(raw),event['response']),'stdout/journal mismatch')
        self.now=received
        return received,event['response']
    def finish(self, expected_exit, deadline=None):
        deadline=min(self.deadline,self.now+1,deadline if deadline is not None else self.deadline)
        event=self.event({'exit_observed','code','status','streams'})
        when=number(event['exit_observed'])
        c.require(self.now<=when<=deadline,'termination deadline')
        c.require(integer(event['code'])==os.CLD_EXITED and integer(event['status'])==expected_exit,'observed exit mismatch')
        c.require(c.same(event['streams'],{
            'stdout':dict(observed=self.stdout_bytes,stored=self.stdout_bytes,truncated=False,eof=True),
            'stderr':dict(observed=0,stored=0,truncated=False,eof=True)}),'stream counters mismatch')
        c.require(self.line==len(self.lines) and self.index==len(self.events),'extra saved records')
        self.now=when;self.finished=True;self.expected_exit=expected_exit
    def cleanup(self):
        r=self.cleanup_record
        c.require(set(r)=={'started','reaped_at','completed','pid','exit','direct_child_reaped',
                         'group_sweep_before_reap','pipe_eof','forced_live_leader','errors','complete'},'cleanup schema')
        start,reaped,end=map(number,[r['started'],r['reaped_at'],r['completed']])
        c.require(self.finished and self.now<=start<=reaped<=end<=start+1,'cleanup observation interval')
        c.require(integer(r['pid'])==self.pid and integer(r['exit'])==self.expected_exit,'reaped exit mismatch')
        for key in ['direct_child_reaped','group_sweep_before_reap','pipe_eof','complete']:
            c.require(r[key] is True,'cleanup incomplete')
        c.require(r['forced_live_leader'] is False and r['errors']==[],'cleanup failed')
        return r
