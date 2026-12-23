#!/usr/bin/env python3
"""Target lifecycle/security rules in isolated copies; require failing regressions."""
import os
from pathlib import Path
import json
import tarfile
import io
import re
import shutil
import sys
from host_binding import binding
import subprocess
import tempfile
ROOT = Path(__file__).resolve().parents[1]
MUTANTS = [
    ('late-disconnect-cancel', 'self.revoke();\n        if let Some(close)',
     'if let Some(close)', {
        'replacement_isolates_old_callbacks_in_every_order': 'right: ["cancel", "close"]',
    }, 'src/sessions.rs', 'sessions'),
    ('approval-expiry-boundary', 'now >= deadline', 'now > deadline', {
        'approval_expiry_boundary_cancels_old_work_and_preserves_sibling': 'h.approval(&a).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-install', 'self.endpoints[i].expires_at = Some(expires_at);', 'self.endpoints[i].expires_at = None;', {
        'approval_expiry_boundary_cancels_old_work_and_preserves_sibling': 'h.approval(&a).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-deadline', 'if expires_at <= self.host.now {', 'if false {', {
        'approval_expiry_without_demand_and_rejected_deadlines': 'right: Err(InvalidBinding)',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-invalidate', 'self.invalidate(i)?;\n                self.endpoints[i].retired = Phase::Expired;', 'self.endpoints[i].expires_at = None;\n                self.endpoints[i].retired = Phase::Expired;', {
        'approval_expiry_boundary_cancels_old_work_and_preserves_sibling': 'h.approval(&a).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('approval-expiry-replacement', 'self.endpoints[i].expires_at = None;\n                self.endpoints[i].approval = Some(Approval {', 'self.endpoints[i].approval = Some(Approval {', {
        'approval_expiry_replacement_and_cancellation_preserve_existing_policy': 'h.approval(&a).unwrap().is_some()',
    }, 'src/lifecycle.rs', 'coordinator'),

    ('approval-author', 'ProfileSlot::new(author).map_err(|_| Error::InvalidBinding)?;', 'let _ = ProfileSlot::new(author);', {
        'approval_rejects_nonhex_fresh': 'right: Err(InvalidBinding)',
        'approval_rejects_nonhex_replacement': 'right: Err(InvalidBinding)',
    }, 'src/lib.rs', 'coordinator'),
    ('approval-canonical-length', 'if source.as_str().len() > 256 {', 'if false {', {
        'reject_oversize_canonical_source_without_replacing_approval': 'right: Err(InvalidBinding)',
    }, 'src/lib.rs', 'coordinator'),
    ('approval-raw-length', 'if source.len() > 256 || author.len() != 64 {', 'if author.len() != 64 {', {
        'approval_rejects_source_bounds_fresh_and_replacement': 'right: Err(InvalidBinding)',
    }, 'src/lib.rs', 'coordinator'),

    ('lifecycle-clock', 'self.host.advance(now)', 'let _ = now; Ok(())', {
        'coordinator_clock_silent_read_expires_at_five_seconds': 'right: Err(InvalidInput)',
        'coordinator_clock_timeout_suppresses_work_preserves_sibling_and_recovers': 'right: 1',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-permission', 'let approval = state.approval.as_ref().ok_or(Error::Revoked)?;', 'let approval = state.approval.clone().unwrap_or(Approval { source: "wss://r1.example/".into(), author: "aa".repeat(32) });', {
        'permission_and_terminal_lifecycle': 'matches!(host.command(&a, CallerCommand::Reconnect), Err(Error::Revoked))',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-deny', 'Decision::Deny => self.invalidate(i)', 'Decision::Deny => Ok(())', {
        'permission_and_terminal_lifecycle': 'host.approval(&a).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-suspend', 'self.invalidate(i)\n    }', 'Ok(())\n    }', {
        'permission_and_terminal_lifecycle': 'host.approval(&a).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-active-allow', 'if self.endpoints[i].incarnation.is_some() {\n                    return Err(Error::Revoked);', 'if false {\n                    return Err(Error::Revoked);', {
        'permission_and_terminal_lifecycle': 'right: Err(Revoked)',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('lifecycle-active-reconnect', 'if self.endpoints[i].incarnation.is_some() {\n            return Ok(None);', 'if false {\n            return Ok(None);', {
        'permission_and_terminal_lifecycle': 'host.command(&a, CallerCommand::Reconnect).unwrap().is_none()',
    }, 'src/lifecycle.rs', 'coordinator'),
    ('loss-stop', 'matches!(error, Error::HistoryLost | Error::Capacity)', 'matches!(error, Error::Capacity)', {
        'retention_loss_invalidates_held_and_queued_sibling_and_fresh_continue': 'right: Some(HistoryLost)',
        'retention_loss_preserves_populated_sibling_history': 'right: Some(HistoryLost)',
    }),
    ('success-after-loss', 'if let Some(e) = self.grants[i].terminal', 'if let Some(e) = self.grants[i].terminal.filter(|e| *e != Error::HistoryLost)', {
        'retention_loss_invalidates_held_and_queued_sibling_and_fresh_continue': 'matches!(host.take_delivery(&a), Err(Error::HistoryLost))',
        'retention_loss_preserves_populated_sibling_history': 'right: Err(HistoryLost)',
    }),
    ('cross-grant-suppression', 'count += 1;', 'count += 1; if g.caller == "caller-b" { continue; }', {
        'conflicting_ranks_are_source_and_revision_isolated': 'called `Option::unwrap()` on a `None` value',
    }),
    ('incarnation', 'g.id == h.id', 'true', {
        'revoke_cancels_pending_and_rejects_queued_delivery_fresh_sibling_succeeds': 'called `Result::unwrap()` on an `Err` value: Capacity',
    }),
    ('original-filter', '!filter.matches(&event)', 'false', {
        'forged_unmatched_then_valid_only_valid_changes_cache': 'right: 0',
    }),
    ('endpoint-owner', '!Rc::ptr_eq(&self.owner, &h.owner)', 'false', {
        'same_numeric_id_from_other_host_has_no_authority': 'right: Err(Revoked)',
    }),
    ('overflow', '.is_some_and(|p| p.overflow.load(Ordering::SeqCst))\n        {\n            return Err(Error::Capacity);', '.is_some_and(|p| false)\n        {\n            return Err(Error::Capacity);', {
        'overflow_invalidates_already_queued_delivery_before_next_turn': 'right: Err(Capacity)',
    }),
    ('overflow-turn', '.is_some_and(|p| p.overflow.load(Ordering::SeqCst))\n            {\n                g.fail(Error::Capacity);', '.is_some_and(|p| false)\n            {\n                g.fail(Error::Capacity);', {
        'overflow_stops_before_success_positive_full_queue_remains_bounded': 'right: Some(Capacity)',
    }),
    ('deadline-overflow', '.checked_add(Duration::from_secs(5))', '.checked_add(Duration::ZERO)', {
        'deadline_overflow_has_no_pending_or_request_boundary_control_times_out': 'right: Err(Capacity)',
    }),
    ('peer-disconnected', 'TrySendError::Disconnected(_) => Error::PeerClosed', 'TrySendError::Disconnected(_) => Error::Capacity', {
        'disconnected_admission_reports_peer_closed_without_affecting_sibling': 'right: Err(PeerClosed)',
    }),
    ('commit-ceiling', 'g.commits >= 8', 'false', {
        'commit_budget_fails_before_later_delivery': 'right: Some(Capacity)',
    }),
]


def mutate(text, old, new, name):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f'mutation anchor count for {name}: {count}; expected 1')
    return text.replace(old, new, 1)


def verify_result(result, suite, expected, *, faulty):
    """Require every selected case once, with its own diagnostic on a faulty run."""
    if result.returncode != (101 if faulty else 0):
        return False
    log = result.stdout
    rows = re.findall(r'^test (\S+) \.\.\. (.+)$', log, re.M)
    status = 'FAILED' if faulty else 'ok'
    if sorted(rows) != sorted((name, status) for name in expected):
        return False
    passed, failed = (0, len(expected)) if faulty else (len(expected), 0)
    summary = f'test result: {status}. {passed} passed; {failed} failed; 0 ignored;'
    summaries = [line for line in log.splitlines() if line.startswith('test result: ')]
    if not expected or len(summaries) != 1 or not summaries[0].startswith(summary):
        return False
    if not faulty:
        return True
    for name, signal in expected.items():
        marker = f'---- {name} stdout ----\n'
        if log.count(marker) != 1:
            return False
        output = log.split(marker)[1].split('\n---- ', 1)[0]
        header = rf"^thread '{re.escape(name)}' (?:\(\d+\) )?panicked at tests/{suite}\.rs:\d+:\d+:\n"
        parts = re.split(header, output, flags=re.M)
        if len(parts) != 2:
            return False
        diagnostic = parts[1].split('\n\n', 1)[0]
        if signal not in [line.strip().removeprefix('assertion failed: ')
                          for line in diagnostic.splitlines()]:
            return False
    return True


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
    cases = {'target': 'right: Err(Revoked)'}
    failed = ("test target ... FAILED\n\n---- target stdout ----\n"
              "thread 'target' (1) panicked at tests/host.rs:12:5:\n"
              "assertion `left == right` failed\n right: Err(Revoked)\n\n"
              "test result: FAILED. 0 passed; 1 failed; 0 ignored;")
    passed = "test target ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored;"
    for code, log, faulty, valid in [
        (101, failed, True, True),
        (101, failed.replace("thread '", "fixture output\n\nthread '"), True, True),
        (101, failed.replace('Revoked', 'Other').replace("thread '", "right: Err(Revoked)\nthread '"), True, False),
        (0, passed, False, True),
        (101, 'could not compile', True, False),
        (1, failed, True, False),
        (101, passed, True, False),
        (101, failed.replace('target', 'target_setup'), True, False),
        (101, 'test target ... ok\n' + failed.replace('target', 'target_setup'), True, False),
        (101, 'test target ... FAILED\n' + failed, True, False),
        (101, failed.replace('Revoked', 'Capacity'), True, False),
        (101, failed.replace('host.rs', 'other.rs'), True, False),
        (101, failed.split('test result:')[0], True, False),
        (0, passed.replace(' ... ok', ' ... ignored'), False, False),
    ]:
        result = subprocess.CompletedProcess([], code, log)
        if verify_result(result, 'host', cases, faulty=faulty) != valid:
            raise AssertionError(log)
    if verify_result(subprocess.CompletedProcess([], 101, failed), 'host',
                     dict(cases, sibling='other'), faulty=True):
        raise AssertionError('missing grouped regression accepted')
    print('mutation controls passed')
    raise SystemExit(0)


def run_revision():
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=ROOT).strip():
        raise SystemExit('mutation checks require a clean checkout')
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


warm = sys.argv[1:2] == ['--warm-deps']
if warm:
    del sys.argv[1]
revision = run_revision()
unknown=set(sys.argv[1:])-{row[0] for row in MUTANTS}
if unknown:
    raise SystemExit(f'unknown mutations: {sorted(unknown)}')
identity=binding()
if identity['revision'] != revision:
    raise SystemExit('mutation revision differs from binding')
base = Path(os.environ['KOMORI_MUTATION_ROOT']).resolve() if 'KOMORI_MUTATION_ROOT' in os.environ else Path(os.environ['TMPDIR']) / 'applecider-coordination/h2c-mutations'
base.mkdir(parents=True, exist_ok=True)
run_dir = Path(tempfile.mkdtemp(prefix='run-', dir=base))
if warm:
    # Build only locked dependencies here. No Komori artifact enters this seed.
    seed = run_dir / 'dependencies'
    subprocess.run(['cargo', '+1.100.1', 'build', '--offline', '--locked',
                    '--target-dir', seed, '-p', 'applecider', '-p', 'bitcoin_hashes@1.2.0',
                    '-p', 'serde', '-p', 'serde_json'], cwd=ROOT, check=True)
archive=subprocess.check_output(['git','archive','--format=tar',revision],cwd=ROOT)
for name, old, new, selected, *location in MUTANTS:
    if len(sys.argv)>1 and name not in sys.argv[1:]:
        continue
    copy=run_dir/name
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(copy,filter='data')
    (copy/'.komori-replay.json').write_text(json.dumps({'mode':'mutation-archive','app_sha':revision,'sdk_sha':identity['sdk']['sha'],'mutation':name}))
    source, suite = location or ['src/lib.rs', 'host']
    path=copy/source
    text=path.read_text()
    path.write_text(mutate(text, old, new, name))
    env=dict(os.environ, CARGO_TARGET_DIR=str(run_dir/(name+'-target')), CARGO_NET_OFFLINE='true')
    env.setdefault('CARGO_BUILD_JOBS', '2')
    if warm:
        shutil.copytree(seed, env['CARGO_TARGET_DIR'])
    command = ['cargo', '+1.100.1', 'test', '--offline', '--locked', '--test', suite,
               '--', '--exact', *selected]
    for faulty, cwd, environment, suffix in [(True, copy, env, '.log'),
                                              (False, ROOT, os.environ, '-clean.log')]:
        result = subprocess.run(command, cwd=cwd, env=environment, capture_output=True, text=True)
        evidence = run_dir / (name + suffix)
        evidence.write_text(result.stdout + result.stderr)
        if faulty and warm:
            # A copied target must compile the altered package and run its own test.
            runners = re.findall(rf'^ +Running tests/{suite}\.rs \((.+)\)$', result.stderr, re.M)
            if ('Compiling komori v' not in result.stderr or f'({copy})' not in result.stderr
                    or len(runners) != 1 or not (copy / runners[0]).resolve(strict=True).is_relative_to(
                        Path(env['CARGO_TARGET_DIR']).resolve())):
                raise SystemExit(f'missing fresh mutation build or test: {evidence}')
        if not verify_result(result, suite, selected, faulty=faulty):
            raise SystemExit(f'unexpected mutation or control result: {name}; see {evidence}')
    if run_revision() != revision:
        raise SystemExit('checkout changed during mutation checks')
    # Keep logs and source. Twenty-six built targets would need about 10 GB.
    shutil.rmtree(env['CARGO_TARGET_DIR'])
    print(f'killed {name}: regression failed, clean control passed; evidence {run_dir}', flush=True)
