"""Offline artifact binding controls. Synthetic records prove validation only."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from sdk_replay_evidence import CASES, validate_case, verify_lock
from rank_evidence import host, rank_model


class LockTests(unittest.TestCase):
    def test_only_reviewed_sdk_version_may_change(self):
        sdk = dict(name='applecider', version='1', dependencies=['other'])
        other = dict(name='other', version='1')
        original = [dict(sdk, source='git+test'), other]
        candidate = dict(sdk, version='2')
        verify_lock(original, [sdk, other], sdk)
        verify_lock(original, [candidate, other], candidate, '2')
        for version in [None, '3']:
            with self.assertRaisesRegex(ValueError, 'version mismatch'):
                verify_lock(original, [candidate, other], candidate, version)
        for drift in [[candidate, dict(other, version='2')],
                      [dict(candidate, dependencies=[]), other],
                      [dict(candidate, source='git+test'), other],
                      [sdk, other], [candidate]]:
            with self.assertRaisesRegex(ValueError, 'dependency drift'):
                verify_lock(original, drift, candidate, '2')
        with self.assertRaisesRegex(ValueError, 'single locked Git SDK'):
            verify_lock(original + [sdk], [candidate, other], candidate, '2')


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.app = Path(__file__).resolve().parents[1]
        self.binaries = self.root/'target/native'
        (self.binaries/'debug/examples').mkdir(parents=True)
        self.expected = dict(revision='a'*40, git_inputs='synthetic-inputs', sdk={'sha':'b'*40})
        self.module, self.e5, self.fixtures = host.oracle(self.app)
        cases, _ = self.module.load_inputs()
        self.ranks = cases['conflicting-ranks']['expected']
        self.dirs = {}
        for case,example,trace in CASES:
            directory=self.root/example
            directory.mkdir()
            self.dirs[case]=directory
            binary=self.binaries/'debug/examples'/example
            binary.write_text('synthetic binary, never executed '+example)
            adapter=hashlib.sha256((self.app/f'examples/{example}.rs').read_bytes()
                                  +(self.app/'dev/run-host.py').read_bytes()).hexdigest()
            expected = self.e5 if case == 'e5-runtime' else self.ranks
            rows = host.model(self.fixtures, expected, self.expected['sdk']['sha']) if case == 'e5-runtime' else rank_model(
                self.fixtures, expected, self.expected['sdk']['sha'], {'A1': 1, 'B1': 2})
            files={trace:expected, 'sdk-selection.json':self.expected,
                   'raw.json':dict(provenance=dict(revision='a'*40,adapter='sha256:'+adapter,
                         command=json.dumps([str(binary)]),case=case),observations=rows,complete=True,truncated=False),
                   'binding.json':dict(revision='a'*40,adapter=adapter,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                         watchdog_seconds=10,build_revision='a'*40,build_inputs='synthetic-inputs')}
            for name,value in files.items():
                (directory/name).write_text(json.dumps(value))
            (directory/'observations.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in rows))
            (directory/'runtime.stderr').write_bytes(b'')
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

    def write_raw(self, case, raw):
        directory = self.dirs[case]
        (directory/'raw.json').write_text(json.dumps(raw))
        (directory/'observations.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in raw['observations']))

    def test_forged_content_same_journal_clean_summary_rejects(self):
        # Retain original counterexample: sealed shape/trace oracle accepts it.
        case = 'conflicting-ranks'
        directory = self.dirs[case]
        raw = json.loads((directory/'raw.json').read_text())
        raw['observations'][3]['payload']['input']['content'] = 'forged-content'
        self.write_raw(case, raw)
        self.module.check_raw(raw, case)
        self.module.check_trace(json.loads((directory/'conflicting-ranks.json').read_text()), self.ranks)
        with self.assertRaises(ValueError): self.check(case)

    def test_every_rank_fact_rejects_with_matching_journal(self):
        case = 'conflicting-ranks'
        original = json.loads((self.dirs[case]/'raw.json').read_text())
        count = 0
        for changed in self.module.corruptions(original['observations']):
            self.write_raw(case, {**original, 'observations':changed})
            with self.subTest(control=count):
                with self.assertRaises((ValueError, KeyError, TypeError, IndexError)): self.check(case)
            count += 1
        self.assertGreater(count, 200)
        self.write_raw(case, original)

    def test_rank_renumbering_and_numeric_type_confusion(self):
        case='conflicting-ranks'
        raw=json.loads((self.dirs[case]/'raw.json').read_text())
        def renumber(value):
            if isinstance(value, dict):
                return {k:({1:101,2:202}[v] if k in ['request_id','post_stop_request'] else renumber(v)) for k,v in value.items()}
            if isinstance(value,list): return [renumber(v) for v in value]
            return value
        self.write_raw(case,renumber(raw))
        self.check(case)
        for row, field in [(1,'request_id'),(5,'callbacks'),(8,'control_checks')]:
            for value in [True, float(raw['observations'][row]['payload'][field])]:
                changed=copy.deepcopy(raw)
                changed['observations'][row]['payload'][field]=value
                self.write_raw(case,changed)
                with self.assertRaises(ValueError): self.check(case)

    def test_e5_detail_correlation_not_just_binding(self):
        case = 'e5-runtime'
        raw = json.loads((self.dirs[case]/'raw.json').read_text())
        raw['observations'][3]['payload']['input']['content'] = 'forged-content'
        self.write_raw(case, raw)
        with self.assertRaises(ValueError): self.check(case)

    def test_strict_json_types_and_journal_completion(self):
        for case, _, trace in CASES:
            directory = self.dirs[case]
            for name in ['raw.json', trace, 'binding.json', 'sdk-selection.json', 'observations.jsonl']:
                p = directory/name
                original = p.read_text()
                for value in ['{"duplicate":1,"duplicate":2}', 'NaN', '1e999', '{']:
                    with self.subTest(case=case, file=name, value=value):
                        p.write_text(value+'\n')
                        with self.assertRaises((ValueError, KeyError, TypeError)): self.check(case)
                p.write_text(original)
            for name, key in [('binding.json', 'watchdog_seconds')]:
                p=directory/name; original=p.read_text(); data=json.loads(original)
                for value in [10.0, True]:
                    data[key]=value; p.write_text(json.dumps(data))
                    with self.assertRaises(ValueError): self.check(case)
                p.write_text(original)
            p=directory/'observations.jsonl'; original=p.read_text()
            p.write_text(original.rstrip('\n'))
            with self.assertRaises(ValueError): self.check(case)
            p.write_text(original)
            (directory/'runtime.stderr').write_text('panic')
            with self.assertRaises(ValueError): self.check(case)

    def test_unknown_rows_fields_and_complete_flags_reject(self):
        case='conflicting-ranks'
        original=json.loads((self.dirs[case]/'raw.json').read_text())
        variants=[]
        variants.append({**original, 'unknown':False})
        variants.extend({**original, key:value} for key,value in [('complete',1),('truncated',0)])
        for index in range(len(original['observations'])):
            for operation in ['delete','duplicate']:
                raw=copy.deepcopy(original)
                rows=raw['observations']
                if operation=='delete': rows.pop(index)
                else: rows.insert(index,copy.deepcopy(rows[index]))
                for i,row in enumerate(rows,1): row['seq']=i
                variants.append(raw)
        for raw in variants:
            self.write_raw(case,raw)
            with self.assertRaises(ValueError): self.check(case)

if __name__=='__main__': unittest.main()
