# Testing Komori

## Local checks

Use Linux, Git, Bash, awk, Python 3.12+ and Rust 1.100.1 with rustfmt and Clippy. Start from the repository root. The scripted examples embed Git and SDK identity using Python at build time. Build a trusted Git checkout. For cold setup, fetch locked dependencies before going offline.

```sh
rustup toolchain install 1.100.1 --profile minimal --component rustfmt --component clippy
cargo +1.100.1 fetch --locked
export CARGO_BUILD_JOBS=2 CARGO_NET_OFFLINE=true
dev/agent-work run --reuse-deps focused -- dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/agent-work run --reuse-deps native -- dev/check
```

[Owned temporary work](AGENT_WORK.md) retains check logs and removes builds and
scratch on exit. Use `new`, repeated `exec` and `finish` to reuse one private
target across several checks. Save required raw evidence outside scratch.

[dev/check](../dev/check) prints a log directory. The focused form requires exactly one named passing test. Try `dev/check test coordinator approval_expiry_boundary` and expect a nonzero exit. Discover names with `cargo +1.100.1 test --locked --test coordinator -- --list`. The full command checks diff whitespace, mutation helper controls, format, strict lint, native tests, doctests, strict docs and example builds. The [native transcript check](../dev/native_results.py) requires a passing revocation case in host, expiry in coordinator signed deadline handling in lifecycle, manifest refusal in admission and stale work rejection in sessions. Extra passes elsewhere cannot cover a missing suite or ignored required case. The full command excludes hosted replay, actual mutations, release fixtures and GUI tests.

The release fixture asks Cargo to clone a temporary local Git repository. Clear offline mode for that command only.

```sh
env -u CARGO_NET_OFFLINE python3 -B dev/test-release.py
```

Run [the isolated relay checks](../dev/relay/) with `dev/relay/check`. Add `--manifest` for a named lookup and exact pin, or `--gtk` for the KWin grant trial. Each mode requires a disposable network namespace.

Run [the local U1 gate](VERIFICATION.md#local-gate) with `dev/check-u1`. Check [unmet acceptance](VERIFICATION.md#unmet-acceptance) separately.

## Kehto reference

For admission, bootstrap or protocol comparisons, use Node 26.15.0 and a local
copy of [kehto/web at cce6505](https://github.com/kehto/web/tree/cce65053597a0145130761c2a3689e3a4649d55d).
Set KEHTO_WEB to the repository root. No package installation or network needed.
Run separately from local CI. No source tree means this comparison is unavailable.

```sh
dev/check-kehto "$KEHTO_WEB"
```

Use the [desktop build prerequisites](../desktop/README.md) and a dedicated
absolute CARGO_TARGET_DIR. [The gate](../dev/check-kehto) verifies frozen fixture
digests, requires nine named passes without skips and builds the locked inspector.
[Four comparisons](../dev/kehto/compare.mjs) use the same manifest declarations
and exact HTML on both sides. The Rust CLI verifies the signature. Kehto receives
the artifact as a trusted host input. Compare only refusal before assignment or
eligibility with no domains. No author code runs.

The comparison checks complete GTK flags and a real Node child spawn before
fixture checks or builds. A reported spawn error remains a refusal even when
the child reports exit status zero. Fix the environment through its existing
approval process; the check does not request broader execution permissions.

The [transport trial](../dev/kehto/tripwire.mjs) checks nine module hashes,
loads them in memory and requires five named outcomes. Run
`node dev/kehto/tripwire.mjs "$KEHTO_WEB"` alone for the synthetic side of
[child detection parity](KEHTO.md#child-context-parity). Run the [browser
cases](../dev/browser/README.md#binding-and-process-ownership) separately.

The [readiness trial](../dev/kehto/ready.mjs) uses the same pinned transport,
generated bootstrap and real Node message ports in a synthetic window. Two
ready messages yield one initialization with shell, zero without it and one
after replacement with shell. A FIFO marker bounds each observation. Require
port closure, empty registries and no effect from the old callback. Repeat
[the WebKit trial](../dev/browser/README.md#shell-readiness) separately to
observe the exchange across real sandboxed frames.

The [registry trial](../dev/kehto/registry.mjs) additionally pins the real session
registry and holds the permission decision. It checks active, replaced and
cancelled lifecycles with a sibling. A successful replay **reproduces a cleanup
failure** in the comparison target. On a new pin, review changed behavior before
updating the expected trace. See [reference limits](KEHTO.md#conformance-design).

For the nine namespace cases, run `node dev/kehto/reference.mjs "$KEHTO_WEB"`. The [loader](../dev/kehto/source.mjs)
checks ten source digests before importing stripped copies in a temporary
directory. A changed input must fail with `Kehto input changed`. Review upstream
changes against [pinned contracts](PROTOCOL.md) before replacing any digest.
The [cases](../dev/kehto/reference.mjs) use a fixed synthetic artifact, a
fake runtime, a minimal document and instrumented ports. Only generated
bootstrap code executes. Observe callback order, refused assignments,
cancellation, empty or shell-only discovery, receiver installation, one bare
ready and the retained first environment. Neither signatures nor actual browser
transport, enforcement or the full Kehto runtime are under test.

## Launch assurance

Review [coverage](CONTAINMENT.md) before interpreting a pass. Run
`proofs/lean/check --faults` with the [pinned Lean toolchain](../proofs/lean/README.md)
and run the [isolated browser matrix](../dev/browser/README.md#guarded-fixtures), [binding trials](../dev/browser/README.md#binding-and-process-ownership)
and [author trials](../dev/browser/README.md#offline-author-trial) separately. Local CI requires synthetic frame, containment, binding and ownership controls. It grants no
browser or Lean credit.

## Hosted CI

[CI](../.github/workflows/ci.yml) runs on every PR. The full gate covers the
release fixtures, synthetic, native and desktop checks and all 26 mutations.
A new push cancels the older PR run. The full jobs check out the PR head and
verify that the checkout stays clean. Hosted jobs check release, runtime and
mutation logs for missing or repeated results.

The base revision can select a guidance-only check for plain prose edits to
root `AGENTS.md` or `CONTRIBUTING.md`. CI checks references and leaves factual
claims to review. Mixed changes, executable examples and uncertain
classification require the full gate. Dependency, workflow and CI tool changes
run full checks on the PR and after merge. The [final result](../.github/workflows/ci.yml)
checks every expected job in the current attempt. Master reuses a passing PR
only when the latest attempt, exact job results, merge parents and tested tree
match. Missing evidence requires fresh checks.

The [shared CI tools](../dev/shared/REVISION) are pinned to an Applecider commit.
Update them with `dev/export-shared` from the matching reviewed Applecider
checkout. Use its `--check` option to compare against that commit. To verify
and test a standalone Komori checkout with no network or sibling checkout, run:

```sh
python3 -IB dev/shared/pin.py
python3 -B dev/test-passed-pr.py
python3 -OB dev/test-passed-pr.py
```

## Before pushing

Run this full local gate when hosted CI is unavailable or to reproduce its
failure. Run [dev/ci](../dev/ci) on a clean commit with the root and [desktop](../desktop/README.md) prerequisites and both locked graphs cached. The command needs no display. The native log must contain each of the ten required focused passes exactly once. Challenge substitutions and duplicates with `python3 -B dev/test_ci.py`. Use a dedicated absolute target directory outside source. A fresh temporary target is the default.

Full CI checks the pinned toolchain and complete GTK compiler/linker flags
before starting its stages. A GTK version lookup alone does not qualify.
CI runs from an independent Git copy of the starting commit. Edits or branch
changes in the caller's checkout cannot change those test inputs. The receipt
names the tested commit; it cannot qualify later edits. Changes within the
test copy still fail revision checks and retain that source for inspection.
Only committed configuration enters the copy; use normal Cargo environment
settings for configuration outside the repository.

```sh
env -u CARGO_NET_OFFLINE cargo +1.100.1 fetch --locked --manifest-path desktop/Cargo.toml
dev/ci
```

The gate runs release fixtures, both U1 selections, desktop checks and 18 mutations. The [workflow](../.github/workflows/grant-contract.yml) runs these and the eight remaining ones. Removing cancellation before disconnect must reverse the observed order and fail the replacement test. It builds locked dependencies once per mutation group and copies only that dependency target. Each mutant must compile its own Komori package and run its own test binary. Without `--warm-deps`, the mutation runner builds each copy from scratch.

Inspect the printed private directory. A complete run writes `passed` with the commit and `SHA256SUMS` for the gate, release, native, desktop and mutation logs plus the commit marker. Verify older receipts with their original checkout. Use `dev/ci --verify DIRECTORY` on the same clean revision to reject incomplete or changed records. This checks consistency only. Retain failed runs. No log proves independent review or real UI behavior. Run affected platform and SDK checks separately.

Under `dev/agent-work`, CI keeps top-level stage logs and full-CI receipts in
`KOMORI_EVIDENCE_DIR`, separate from disposable builds and child scratch.
Failed stages retain their logs. Controls-only runs create no full-CI receipt.
U1, mutation and SDK replay raw observations still need explicit export from
scratch before cleanup when required for review.

## Synthetic controls

The [full CI gate](#hosted-ci) runs `dev/ci --controls`. Run the same
command locally with Bash, Git and Python 3. It checks the CI harness,
frame, chooser and storage trace parsers, and the grant and headless
observers. Both observers run under normal and optimized Python.

This command creates no full CI receipt. Rust, GTK, browser trials and
mutations run separately.

## Independent acceptance

Choose the observable result and forbidden effects before implementation. Freeze the inputs, positive control, failure and cleanup independently. Run the failing case against the old revision. A missing feature stays uncovered until an actual caller demonstrates the result. Distinguish a test runner failure from a behavioral failure. Never calculate expected outputs with the code under test.

| Evidence | Entry point | Limit |
|---|---|---|
| Checker sensitivity | [Grant](grant-acceptance.md) and [headless controls](headless-acceptance.md#commands) | Altered synthetic traces only |
| Scope and cancellation | [Scripted replay](host-replay.md#replay) and [correlation](host-replay.md#independent-correlation) | Verify actual requests, provenance, callbacks and worker shutdown. No sockets |
| Deadlines and permissions | [Native lifecycle](host-replay.md#native-endpoint-lifecycle) | Simulated clock and signed input. No browser scheduling |
| Retention | [Rank cases](scoped-rank-retention.md) | Distinguish SDK history from a grant stopped on loss |
| Desktop and browser | [Desktop isolation and shutdown](DELIVERY.md#desktop-isolation-and-shutdown) and [product cases](DELIVERY.md#product-cases) | [Inspector checks](../desktop/README.md) and [isolated WebKit lab](../dev/browser/README.md) cover different executables |

Use the [local gate](#before-pushing) for the full selection. Start process replay and fault checks on a clean committed checkout. Give each source tree and fault its own Cargo target. For instance, run `python3 -B dev/mutate-host.py approval-expiry-boundary`. The [mutation runner](../dev/mutate-host.py) selects full test names with `--exact`. Every selected case must fail in its own test with the expected diagnostic. The runner repeats that selection on the clean checkout and requires all cases to pass. Inspect the failing assertions. A diagnostic alone cannot identify the cause. Missing cases, build errors and unexpected failures earn no credit. Run without names for all defined faults. Budget a separate build per fault. Local CI selects a subset. Keep raw evidence private and retain failed attempts.

## SDK replay

Paired replay compares two Applecider revisions against one clean Komori commit.
Set `SDK` to the absolute path of a trusted Applecider checkout containing both
commits and `CANDIDATE` to the reviewed full commit. Use a fresh scratch root
as above. For Kakko-only changes, use the [checks for the affected behavior](../CONTRIBUTING.md#checks).

```sh
pin=$(python3 -c 'import tomllib; print(tomllib.load(open("Cargo.toml","rb"))["dependencies"]["applecider"]["rev"])')
dev/check-sdk "$SDK" "$pin"
dev/check-sdk "$SDK" "$CANDIDATE"
```

Default replay rejects any version change. If the reviewed SDK manifest changes its package version, use the following form for the candidate instead. Set `VERSION` independently from the reviewed diff. The runner permits exactly that SDK version with the local path. No other package or dependency changes are allowed.

```sh
dev/check-sdk "$SDK" "$CANDIDATE" --expect-sdk-version "$VERSION"
```

Check each [archived selection](host-replay.md#exact-sdk-downstream-replay) and the same five required native cases. Check both E5 and conflicting-rank journals against their traces and verify lifecycle identity. Missing binding, lock drift or unequal inputs invalidate the result. Archive replay covers native admission, sessions and the scripted host. It excludes the inspector and live transport. Before adoption, separately test the ordinary Git dependency, lock and active CI references. Report differences through [the owning issue](../CONTRIBUTING.md#applecider-feedback).
