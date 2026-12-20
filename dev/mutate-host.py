#!/usr/bin/env python3
"""Target lifecycle/security rules in isolated copies; require failing regressions."""
import os
from pathlib import Path
import json
import tarfile
import io
import re
import sys
from host_binding import binding
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    ('approval-admission-anchor', 'self.admission_at = Some(admission_at);', 'self.admission_at = None;', 'unbounded_reconnect_preserves_read_timeout_anchor', 'src/bin/desktop-owner.rs', 'desktop-owner', '--bin'),
    ('approval-expiry-sibling', 'self.advance(observed).map_err(|e| e.to_string())?;', 'if i == 0 { self.advance(observed).map_err(|e| e.to_string())?; }', 'reconnect_final_sample_expires_populated_sibling', 'src/bin/desktop-owner.rs', 'desktop-owner', '--bin'),
    ('approval-expiry-admission', 'self.advance(observed).map_err(|e| e.to_string())?;', 'let _ = observed;', 'finite_approval_reconnect_final_sample_boundary', 'src/bin/desktop-owner.rs', 'desktop-owner', '--bin'),
    ('approval-expiry-boundary', 'now >= deadline', 'now > deadline', 'approval_expiry_boundary', 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-install', 'self.endpoints[i].expires_at = Some(expires_at);', 'self.endpoints[i].expires_at = None;', 'approval_expiry_boundary', 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-deadline', 'if expires_at <= self.host.now {', 'if false {', 'approval_expiry_without_demand', 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-invalidate', 'self.invalidate(i)?;\n                self.endpoints[i].retired = Phase::Expired;', 'self.endpoints[i].expires_at = None;\n                self.endpoints[i].retired = Phase::Expired;', 'approval_expiry_boundary', 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-replacement', 'self.endpoints[i].expires_at = None;\n                self.endpoints[i].approval = Some(Approval {', 'self.endpoints[i].approval = Some(Approval {', 'approval_expiry_replacement', 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-source', 'self.sources[i] = None;\n                if before[i] != Phase::Expired {', 'if before[i] != Phase::Expired {', 'finite_approval', 'src/bin/desktop-owner.rs', 'desktop_owner'),

    ('approval-author', 'ProfileSlot::new(author).map_err(|_| Error::InvalidBinding)?;', 'let _ = ProfileSlot::new(author);', 'approval_rejects_nonhex', 'src/lib.rs', 'coordinator'),
    ('approval-canonical-length', 'if source.as_str().len() > 256 {', 'if false {', 'reject_oversize_canonical_source_without_replacing_approval', 'src/lib.rs', 'coordinator'),
    ('approval-raw-length', 'if source.len() > 256 || author.len() != 64 {', 'if author.len() != 64 {', 'approval_rejects_source_bounds', 'src/lib.rs', 'coordinator'),

    ('desktop-refusal-clock', 'let advanced = self.advance(clock());', 'let advanced = if result.is_ok() { self.advance(clock()) } else { Ok(false) };', 'refused_', 'src/bin/desktop-owner.rs', 'desktop-owner', '--bin'),
    ('lifecycle-clock', 'self.host.advance(now)', 'let _ = now; Ok(())', 'coordinator_clock', 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-permission', 'let approval = state.approval.as_ref().ok_or(Error::Revoked)?;', 'let approval = state.approval.clone().unwrap_or(Approval { source: "wss://r1.example/".into(), author: "aa".repeat(32) });', 'permission_and_terminal_lifecycle', 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-deny', 'Decision::Deny => self.invalidate(i)', 'Decision::Deny => Ok(())', 'permission_and_terminal_lifecycle', 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-suspend', 'self.invalidate(i)\n    }', 'Ok(())\n    }', 'permission_and_terminal_lifecycle', 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-active-allow', 'if self.endpoints[i].incarnation.is_some() {\n                    return Err(Error::Revoked);', 'if false {\n                    return Err(Error::Revoked);', 'permission_and_terminal_lifecycle', 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-active-reconnect', 'if self.endpoints[i].incarnation.is_some() {\n            return Ok(None);', 'if false {\n            return Ok(None);', 'permission_and_terminal_lifecycle', 'src/lifecycle.rs', 'coordinator'),
    ('loss-stop', 'matches!(error, Error::HistoryLost | Error::Capacity)', 'matches!(error, Error::Capacity)', 'retention_loss'),
    ('success-after-loss', 'if let Some(e) = self.grants[i].terminal', 'if let Some(e) = self.grants[i].terminal.filter(|e| *e != Error::HistoryLost)', 'retention_loss'),
    ('cross-grant-suppression', 'count += 1;', 'count += 1; if g.caller == "caller-b" { continue; }', 'conflicting_ranks'),
    ('incarnation', 'g.id == h.id', 'true', 'revoke_cancels_pending'),
    ('original-filter', '!filter.matches(&event)', 'false', 'forged_unmatched'),
    ('endpoint-owner', '!Rc::ptr_eq(&self.owner, &h.owner)', 'false', 'same_numeric_id'),
    ('overflow', '.is_some_and(|p| p.overflow.load(Ordering::SeqCst))\n        {\n            return Err(Error::Capacity);', '.is_some_and(|p| false)\n        {\n            return Err(Error::Capacity);', 'overflow_invalidates_already_queued_delivery_before_next_turn'),
    ('overflow-turn', '.is_some_and(|p| p.overflow.load(Ordering::SeqCst))\n            {\n                g.fail(Error::Capacity);', '.is_some_and(|p| false)\n            {\n                g.fail(Error::Capacity);', 'overflow_stops_before_success_positive_full_queue_remains_bounded'),
    ('deadline-overflow', '.checked_add(Duration::from_secs(5))', '.checked_add(Duration::ZERO)', 'deadline_overflow'),
    ('peer-disconnected', 'TrySendError::Disconnected(_) => Error::PeerClosed', 'TrySendError::Disconnected(_) => Error::Capacity', 'disconnected_admission'),
    ('commit-ceiling', 'g.commits >= 8', 'false', 'commit_budget'),
]


def mutate(text, old, new, name):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f'mutation anchor count for {name}: {count}; expected 1')
    return text.replace(old, new, 1)


CANCELLATION = 'test tests::refused_cancellation_advances_sibling_deadline_and_discards_stale_work'
APPROVAL = 'test tests::refused_approval_advances_sibling_nearest_control'


def selected_failed(log, selected):
    if selected == 'refused_':
        rows = log.splitlines()
        return (CANCELLATION + ' ... FAILED' in rows and
                APPROVAL + ' ... ok' in rows)
    return any(selected in match.group(1).split('::')[-1]
               for match in re.finditer(r'^test (\S+) \.\.\. FAILED$', log, re.MULTILINE))


if sys.argv[1:] == ['--self-test']:
    if mutate('abc', 'b', 'x', 'control') != 'axc':
        raise AssertionError('single anchor unchanged')
    for text in ('abc', 'aa'):
        try:
            mutate(text, 'a' if text == 'aa' else 'z', 'x', 'control')
        except SystemExit:
            pass
        else:
            raise AssertionError('missing or duplicate anchor accepted')
    for log, expected in [
        ('test tests::target ... FAILED', True),
        ('test tests::other ... FAILED', False),
        ('test result: FAILED. 0 passed; 0 failed', False),
    ]:
        if selected_failed(log, 'target') != expected:
            raise AssertionError(log)
    for cancel, approve, expected in [
        ('FAILED', 'ok', True),
        ('ok', 'FAILED', False),
        ('FAILED', 'FAILED', False),
        ('FAILED', 'ignored', False),
    ]:
        log = f'{CANCELLATION} ... {cancel}\n{APPROVAL} ... {approve}\n'
        if selected_failed(log, 'refused_') != expected:
            raise AssertionError(log)
    print('mutation controls passed')
    raise SystemExit(0)

base = Path(os.environ['UZEL_MUTATION_ROOT']) if 'UZEL_MUTATION_ROOT' in os.environ else Path(os.environ['TMPDIR']) / 'applecider-coordination/h2c-mutations'
base.mkdir(parents=True, exist_ok=True)
run_dir=Path(tempfile.mkdtemp(prefix='run-',dir=base))
if subprocess.check_output(['git','status','--porcelain'],cwd=ROOT).strip():
    raise SystemExit('mutation archive requires clean checkout')
unknown=set(sys.argv[1:])-{row[0] for row in MUTANTS}
if unknown:
    raise SystemExit(f'unknown mutations: {sorted(unknown)}')
identity=binding()
revision=identity['revision']
archive=subprocess.check_output(['git','archive','--format=tar',revision],cwd=ROOT)
for name, old, new, selected, *location in MUTANTS:
    if len(sys.argv)>1 and name not in sys.argv[1:]:
        continue
    copy=run_dir/name
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(copy,filter='data')
    (copy/'.uzel-replay.json').write_text(json.dumps({'mode':'mutation-archive','app_sha':revision,'sdk_sha':identity['sdk']['sha'],'mutation':name}))
    source, suite, *kind = location or ['src/lib.rs', 'host']
    path=copy/source
    text=path.read_text()
    path.write_text(mutate(text, old, new, name))
    env=dict(os.environ, CARGO_TARGET_DIR=str(run_dir/(name+'-target')), CARGO_BUILD_JOBS='2', CARGO_NET_OFFLINE='true')
    result=subprocess.run(['cargo','+1.100.1','test','--offline','--locked',kind[0] if kind else '--test',suite,selected],cwd=copy,env=env,capture_output=True,text=True)
    log=result.stdout+result.stderr
    (run_dir/(name+'.log')).write_text(log)
    if result.returncode != 101 or not selected_failed(result.stdout, selected):
        raise SystemExit(f'mutant survived or failed before tests: {name}; see {run_dir}')
    print(f'killed {name}: regression failed; evidence {run_dir}', flush=True)
