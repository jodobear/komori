"""Offline artifact binding controls. Synthetic records prove validation only."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from sdk_replay_evidence import CASES, validate_case

class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = self.root/'app'
        self.binaries = self.root/'target/native'
        (self.app/'examples').mkdir(parents=True)
        (self.app/'dev').mkdir()
        (self.app/'dev/run-host.py').write_bytes(b'runner')
        (self.binaries/'debug/examples').mkdir(parents=True)
        self.expected = dict(revision='a'*40, git_inputs='actual-inputs', sdk={'sha':'b'*40})
        self.dirs = {}
        for case,example,trace in CASES:
            directory=self.root/example
            directory.mkdir()
            self.dirs[case]=directory
            (self.app/f'examples/{example}.rs').write_text(example)
            binary=self.binaries/'debug/examples'/example
            binary.write_text('compiled '+example)
            adapter=hashlib.sha256(example.encode()+b'runner').hexdigest()
            rows=[{'seq':1,'payload':{'observed':example}}]
            files={trace:[['synthetic',example]], 'sdk-selection.json':self.expected,
                   'raw.json':dict(provenance=dict(revision='a'*40,adapter='sha256:'+adapter,
                         command=json.dumps([str(binary)]),case=case),observations=rows),
                   'binding.json':dict(revision='a'*40,adapter=adapter,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                         watchdog_seconds=10,build_revision='a'*40,build_inputs='actual-inputs')}
            for name,value in files.items():
                (directory/name).write_text(json.dumps(value))
            (directory/'observations.jsonl').write_text(json.dumps(rows[0])+'\n')
    def check(self,case):
        return validate_case(self.dirs[case],case,self.app,self.binaries,self.expected)
    def test_both_cases_bind_separate_adapters(self):
        results=[self.check(case) for case,_,_ in CASES]
        self.assertEqual([r['example'] for r in results],['e5','ranks'])
        self.assertNotEqual(results[0]['binding']['adapter'],results[1]['binding']['adapter'])
    def run_validation(self, directory):
        code='from sdk_replay_evidence import validate_case; import json,pathlib,sys; validate_case(*[pathlib.Path(x) if i in [0,2,3] else x for i,x in enumerate(sys.argv[1:5])],json.loads(sys.argv[5]))'
        return subprocess.run([sys.executable,'-c',code,str(directory),'conflicting-ranks',str(self.app),str(self.binaries),json.dumps(self.expected)],cwd=Path(__file__).parent,capture_output=True)
    def test_misbound_second_case_exits_nonzero(self):
        directory=self.dirs['conflicting-ranks']
        p=directory/'raw.json';data=json.loads(p.read_text())
        data['provenance']['case']='e5-runtime';p.write_text(json.dumps(data))
        result=self.run_validation(directory)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'scenario/adapter binding mismatch',result.stderr)
    def test_missing_second_trace_exits_nonzero(self):
        directory=self.dirs['conflicting-ranks']
        (directory/'conflicting-ranks.json').unlink()
        result=self.run_validation(directory)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(b'FileNotFoundError',result.stderr)
    def test_corrupt_or_swapped_bindings_reject(self):
        for case,_,_ in CASES:
            directory=self.dirs[case]
            changes=[('raw.json',['provenance',key],'wrong') for key in ['case','revision','adapter','command']]
            changes += [('sdk-selection.json',['sdk','sha'],'c'*40),('sdk-selection.json',['revision'],'c'*40),('sdk-selection.json',['git_inputs'],'wrong')]
            changes += [('binding.json',[key],'wrong') for key in ['adapter','binary_sha256','build_revision','build_inputs']]
            for file,path,value in changes:
                with self.subTest(case=case,file=file,path=path):
                    p=directory/file;original=p.read_text();data=json.loads(original);node=data
                    for key in path[:-1]: node=node[key]
                    node[path[-1]]=value;p.write_text(json.dumps(data))
                    try:
                        with self.assertRaises(ValueError): self.check(case)
                    finally: p.write_text(original)
            p=directory/'observations.jsonl';original=p.read_text()
            for invalid in ['', json.dumps({'seq':1,'payload':{'observed':'other adapter'}})]:
                p.write_text(invalid)
                with self.assertRaises(ValueError): self.check(case)
            p.write_text(original)
            other=self.dirs['conflicting-ranks' if case=='e5-runtime' else 'e5-runtime']
            for name in ['raw.json','binding.json']:
                p=directory/name;original=p.read_text();p.write_text((other/name).read_text())
                try:
                    with self.assertRaises(ValueError): self.check(case)
                finally: p.write_text(original)

if __name__=='__main__': unittest.main()
