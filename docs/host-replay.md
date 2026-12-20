# Scripted host replay

First slice exposes host-bound Alice profile reads, snapshots, queued callbacks,
revoke and stop. Trusted setup binds caller/source before opaque handles exist.
No socket, arbitrary-author query, publication, signing, file or resource API.
Each grant owns SDK store, pinned Alice profile and request receiver. SDK verifies
signatures, matches original filter, orders profiles and records source provenance.
One synchronous owner checks control between at most eight inputs. Explicit host
clock advances finite deadlines; caller cannot set clock or source bindings.

## Replay

Rust 1.100.1. Build separately from external 10-second runtime watchdog:

```sh
export TMPDIR=$HOME/.cache/tmp TMP=$HOME/.cache/tmp TEMP=$HOME/.cache/tmp
export CARGO_TARGET_DIR=$HOME/.cache/tmp/applecider-coordination/h2b-host/target
export CARGO_BUILD_JOBS=2 CARGO_NET_OFFLINE=true
cargo +1.100.1 build --offline --locked --example e5
python3 dev/run-host.py --output "$HOME/.cache/tmp/applecider-coordination/h2b-host/replay"
python3 dev/check-headless.py --case e5-runtime --trace "$HOME/.cache/tmp/applecider-coordination/h2b-host/replay/e5.json" --raw "$HOME/.cache/tmp/applecider-coordination/h2b-host/replay/raw.json"
cargo +1.100.1 test --offline --locked --all-targets
python3 dev/mutate-host.py --self-test
python3 dev/mutate-host.py
cargo +1.100.1 fmt --check
cargo +1.100.1 clippy --offline --locked --all-targets -- -D warnings
cargo +1.100.1 test --offline --locked --doc
RUSTDOCFLAGS="-D warnings" cargo +1.100.1 doc --offline --locked --no-deps
```

Output directory must be empty. Partial JSONL journal survives assertion failures
and watchdog expiry. Runner refuses dirty checkout; raw provenance binds actual git revision, adapter
source hashes and executed binary command. Binary embeds compile-time revision
and hashes of runtime, adapter, build script, manifest and lock. Runner rejects
mismatches before writing complete evidence. Raw records retain signed events,
source bindings, public snapshots, revisions, diagnostics, queue/cancellation
observations and callback counts. Trace derives from observed actions, callback
IDs and public snapshots. Same OLD_41 signed ID has contextual labels fresh/b1
bound to distinct authenticated sources. Extra instrumentation remains raw.
Independent raw-to-trace correlation and review required before acceptance.

## Limits and remaining work

Only in-memory scripted transport supported. Frame bytes enter bounded channels
before decoding; oversized records refused before copying. Stores retain at most
eight events, each at most 64 KiB. Alice-only authority bounds ranks to one.
At most eight verified commit attempts per incarnation, including duplicates.
This also limits SDK retained change history to eight records. Further commit
attempt reports capacity before delivery. Grant owns one SDK profile watch,
one ingress receiver, at most eight result IDs/callback envelopes and at most
16 diagnostics. Request mailbox holds one sender. Script worker owns one frame;
callback scheduler holds one envelope. Queue overflow or SDK refusal/eviction
stops affected grant before delivery. Overflow invalidates held delivery before
next input turn too.
Evidence has explicit count/byte ceilings; overflow fails run.
These are serialized-record bounds, not total allocator or platform memory claims.
Pending request is actual bounded-channel receiver. Revoke drops receiver;
old source send fails after fresh request admission. SDK public `Filter`,
`VerifiedEvent`, `EventStore::insert`, provenance and profile watch run directly.
No SDK Client/RelayPool driver is created, so cleanup joins only scripted worker
and drops host-owned requests/stores. No SDK driver-cancellation claim.

Tested scope: E5 and conflicting-ranks adapters, public Host regressions including
budget-1 refusal/eviction, stale callbacks and populated sibling isolation. The
`retention_loss_preserves_populated_sibling_history` test seeds B1/R2 OLD_41 and
delivers its callback before A1/R1 invalid input and HIGH_42-to-LOW_42 eviction.
Complete B snapshots stay unchanged through A loss and A2 reopen; B then accepts
its own HIGH_42. This regression is native test evidence, not another H1 adapter.

Wire fragmentation, real socket allocation, broad author/rank saturation and
separate H1 cases remain planned. Native lifecycle commands and signed-burst
regressions are described below. OS lifecycle integration remains unsupported. No SDK driver or real-network support claim. No browser/NAP conformance claim.
Acceptance requires downstream replay, correlation, independent review and hosted CI.

## Exact SDK downstream replay

From clean app checkout, preserve original manifest pin and lock:

```sh
dev/check-sdk /path/to/public-sdk f128a7309c110a41964d2fb37a8d98ad0851e971
dev/check-sdk /path/to/public-sdk f0e4ad5d59eb73f18efc53b3d61a586fb1cbc7bb
```

Same scratch/Rust/offline env as above. Each command archives exact app HEAD and
full SDK commit into fresh `h2c-sdk` directory. No checkout writes, network or
copied `.git`. Scratch manifest uses archived SDK path. Regenerated scratch lock
must preserve every other selected package/version. Cargo metadata verifies
actual direct SDK selection, archived path and SDK tree digest. Build embeds
selection, source hashes and explicit archive context. Runtime raw evidence retains original app SHA and actual SDK SHA.
`binding.json` owns compiled revision and six Git blob inputs. Full selected-SDK
context, SHA-256 inputs and archive digests live in `sdk-selection.json` and
`summary.json`; metadata and command logs retain selection/build evidence. No fabricated
git history in scratch. Real nonzero host suite, E5 and conflicting-ranks runs and unchanged case checker
must pass. Each adapter has separate trace, raw journal, source/SDK selection and
binary binding. Summary keeps original E5 `runtime_binding`; additive
`runtime_cases` records both scenarios. Replay rejects missing traces/journals,
wrong scenario/adapter/command, source or binary mismatch before success. Runtime alone has external 10-second watchdog; builds excluded.
Evidence under printed fresh directory. Run both against the same released app SHA.
Never infer candidate parity from identical source or compilation alone.

Targeted mutations remove incarnation match, original filter, endpoint owner,
ingress overflow, commit ceiling, checked deadline and disconnected-peer mapping. Each must fail selected nonzero regression
selection. Git archives and fresh empty Cargo targets stay separate under scratch. No
copied `.git` or target reuse. Mutation logs remain under printed fresh
`h2c-mutations` run directory. Optional positional names select mutations. This is regression sensitivity, not independent
security acceptance. Separate H1 revoke/reopen input has no adapter yet; E5 inputs
remain distinct. No H1 expected values or fixture pins changed.

Read admission checks representable deadline before allocation/enqueue. Overflow
returns Capacity with no pending read/request. MAX-5 seconds remains valid,
timeout at MAX. Disconnected request mailbox returns PeerClosed; full mailbox
returns Capacity. Regressions preserve sibling progress and distinct failures.
Unused direct futures-util removed; SDK still owns its transitive dependency.

Runtime `binding.json` retains actual `build_revision` and `build_inputs`.
Queued/inflight milestones and both releases retain original A1/request owner.
Worker reports its actual Request.id at readiness and joined release. Callback
scheduler retains owner beside original delivery envelope. Adapter journals actual
callback IDs/counts before normalization. Unknown IDs retain `unexpected:<id>`;
unchanged oracle rejects them. Failed release assertions preserve attempts/counts
in raw journal. No extra public API added; unchanged independent helper documented below.

## Independent correlation

Adopted `dev/check-host-evidence.py` unchanged, SHA-256
`87015c7b763b72362eb50b0142b86559d3fc65c74371d0ba7b04cf9ab85778f6`.
Use full committed app SHA as `app_sha`, pin as `sdk_sha`, fresh scratch directory:

```sh
app_sha=$(git rev-parse HEAD)
sdk_sha=f128a7309c110a41964d2fb37a8d98ad0851e971
mkdir -p "$TMPDIR/uzel-correlation-controls"
python3 dev/check-host-evidence.py --expected-revision "$app_sha" --expected-sdk-revision "$sdk_sha" --self-test --scratch "$TMPDIR/uzel-correlation-controls"
python3 -O dev/check-host-evidence.py --expected-revision "$app_sha" --expected-sdk-revision "$sdk_sha" --self-test --scratch "$TMPDIR/uzel-correlation-controls"
python3 dev/check-host-evidence.py --expected-revision "$app_sha" --expected-sdk-revision "$sdk_sha" --binary "$CARGO_TARGET_DIR/debug/examples/e5" --evidence /path/to/pinned-replay
python3 -O dev/check-host-evidence.py --expected-revision "$app_sha" --expected-sdk-revision "$sdk_sha" --binary "$CARGO_TARGET_DIR/debug/examples/e5" --evidence /path/to/pinned-replay
```

Binding retains actual runtime revision and original six compiled Git blob IDs.
Additional SHA-256 inputs, Cargo package selection and archive context remain in
`sdk-selection.json`. Raw SDK field is actual selected SHA. Successful replay
keeps exact 34 records. Nonpanicking normalization preserves unexpected IDs;
failure-only raw records preserve stale-success IDs/counts before assertions.
Helper requires clean Git HEAD and matching Git lock. Use on committed pinned
replay. Sealed helper CLI remains Git-checkout-only. Shared archive validator reuses its
raw semantics under existing archive metadata/provenance binding. Helper CLI does
not validate path overrides.


## Native offline metadata

Both binding owner and SDK replay use shared checked-native metadata command.
Rust 1.100.1 host comes from rustc -vV. Cargo build-script TARGET and requested
CARGO_BUILD_TARGET must match host; foreign target fails explicitly. Metadata
uses --offline --locked --filter-platform with that triple. SDK replay explicitly
builds/tests that same target; runner resolves its native target subdirectory.
No cross-target execution or support claim. sdk-selection.json records target.
Nested metadata removes stale jobserver environment descriptors only.

Focused regression, normal and optimized:

```sh
python3 dev/test_host_binding.py
python3 -O dev/test_host_binding.py
```

Regression rejects missing target filter, foreign target substitution and stale
jobserver descriptor propagation. Reduced-cache trial independently copies Cargo
cache without r-efi 7.2.0, retains unfiltered failure, then runs filtered native
build/runtime. No archive fetch or prefetch. Keep each trial's Cargo target
separate. Original helper, lock, pin and acceptance expectations remain unchanged.


## Scoped rank and retention slice

[Acceptance](scoped-rank-retention.md) defines this local Phase H step. Existing
`bind` keeps eight retained events. Trusted `bind_with_event_budget` accepts 1..8
before allocating any grant. Budget belongs to host setup, never caller handles.
Same Alice/kind-0 filter, SDK verification, watched profile and loss-stop path stay.

From clean committed checkout with separate Cargo target and scratch env:

```sh
cargo +1.100.1 build --offline --locked --examples
python3 dev/run-host.py --case conflicting-ranks --output "$TMPDIR/conflicting-ranks"
python3 dev/check-headless.py --case conflicting-ranks --trace "$TMPDIR/conflicting-ranks/conflicting-ranks.json" --raw "$TMPDIR/conflicting-ranks/raw.json"
cargo +1.100.1 test --offline --locked --test host retention -- --nocapture
python3 dev/mutate-host.py loss-stop success-after-loss cross-grant-suppression
```

Conflicting-ranks adapter reads sealed signed fixtures and calls real public Host.
Raw retains authenticated source binding, admitted request IDs, exact input events,
public cache/current/revision/diagnostic snapshots, actual callback results and
cleanup drain. Summary maps every final cache entry/source, current ID and revision;
unknown IDs/sources remain explicit. B absence snapshot precedes B signed input.
Raw extra observations stay raw. Existing runner provides dirty-checkout rejection,
compile/source/SDK binding, runtime watchdog and partial failed-run journal. Binding
adds ranks adapter SHA-256 while original six Git blob fields remain compatible.
Existing sealed helper accepts E5 only. Shared `sdk_replay_evidence.py` now adds
rank raw semantics and reuses E5 semantics for both hosted and archived evidence.

Native retention regression runs each actual budget-1 refusal and eviction twice,
with queued and held callback schedules. Captured output retains public signed
cache snapshots, actual held release and old-profile replay errors, sibling and
fresh snapshots. HIGH_42 then OLD_41 refuses old input, leaves revision 1. HIGH_42
then LOW_42 evicts HIGH_42, revision 2. Both report terminal HistoryLost before
later A callback. Held/queued work invalidates; request receiver closes. B remains
independent. Revoke then A2 starts empty and accepts signed OLD_41. Budget-8
positive control stores older input without changing current HIGH_42. No separate
SDK replay is presented as host execution; no rank policy added.

These narrower regressions do not execute sealed multi-author eviction,
rank-forgetting, watched-prevention, hidden-rank or refused-EOSE cases. Those need
broader author authority or EOSE support. Alice-only bound retains one rank owner;
16-rank saturation and general retained-rank guarantees remain unsupported. E5,
fixture seals, all independent checkers, SDK pin and lock remain unchanged. CI keeps
native tests, real conflicting-ranks checker and three focused mutation kills.


Archived replay binding controls, no builds or network:

```sh
python3 dev/test_sdk_replay.py
python3 -O dev/test_sdk_replay.py
```

Synthetic controls bind both adapters and reject missing second trace, wrong
scenario, swapped adapter evidence, revision/SDK/source/binary mismatches and
missing/changed journals. Missing trace and misbinding also exercise nonzero
process exits. Controls retain forged-content raw with matching journal and unchanged clean
trace as permanent regression. Shared validator checks sealed trace plus complete
raw semantics for both cases. Unchanged `dev/check-headless.py` owns trace values;
unchanged E5 helper owns E5 raw correlation, `rank_evidence.py` owns rank raw facts. Each runtime retains
its own 10-second watchdog. Archive build/test target and lock controls unchanged.


Hosted semantic evidence check, after genuine executions from clean committed
checkout, with same target root used by runner:

```sh
python3 dev/sdk_replay_evidence.py --case e5-runtime --evidence /path/to/e5 --binary-root "$CARGO_TARGET_DIR"
python3 dev/sdk_replay_evidence.py --case conflicting-ranks --evidence /path/to/ranks --binary-root "$CARGO_TARGET_DIR"
```

Repeat with `python3 -O`. CLI reuses existing Cargo selection/source binding and
clean-checkout gate. Archived runner calls same validator with its checked archive
binding. Validation never launches binaries. Exact callbacks, signed fixture
bytes, snapshots, absence, lifecycle and derived trace must match, including extra
records and forbidden sightings. Strict JSON rejects duplicate keys/nonfinite
values; comparisons preserve boolean/integer distinction. Journal requires final
newline; stderr must be empty. Both case processes still run independently.
Offline agreement does not attest execution authenticity or signature verification.


## Native endpoint lifecycle

`lifecycle::Coordinator` owns two endpoint slots above existing `Host`. Trusted
setup registers authenticated identities, receives opaque `Endpoint` capabilities.
Registration creates no approval, store or read. Trusted `decide` owns source/author
approval. Callers submit `CallerCommand::Reconnect` or `Close` through host routing;
neither command accepts identity or approval claims. Keep coordinator mutable access
in trusted host code. Endpoint capabilities alone do not authenticate a network peer.

Allow validates source and author together before changing approval. Sources must
fit 256 bytes both raw and canonical; authors must be exactly 64 lowercase hex
digits, using SDK `ProfileSlot::new`. Invalid fresh or replacement approval
returns `InvalidBinding` unchanged. Host admission uses the same validation.
Allow alone creates no demand or store. First authorized reconnect creates one fresh grant
and bounded read. Repeated reconnect preserves that incarnation. Active allow,
including identical approval, fails unchanged; remap requires suspend then fresh
approval and reconnect. Deny and suspend clear approval, remove grant/store/watch,
drop pending and queued work. Held delivery and old sender still reach original
`Host` checks and fail after replacement. Close is terminal for endpoint; stop is
terminal for coordinator. Two slots remain bounded across repeated renewal.

Trusted owner must drive `Coordinator::advance(now)` with absolute monotonic elapsed
`Duration` since host's zero epoch. Time starts at zero; reads receive five-second
deadlines relative to last supplied time. Advance to current time before starting
new reads and at timer wakeups. The coordinator starts no timer or clock task.
`turn()` pumps input at last supplied time, without advancing it. Equal-time advance
is valid and pumps one bounded turn; backward time fails unchanged with `InvalidInput`.
Advance checks deadlines before processing queued frames and returns only after
that turn's effects. Hold mutable coordinator access in trusted host code; caller
commands carry no time. Driver must schedule advances while peers stay silent,
alongside bounded input turns during bursts. No wall-clock scheduling guarantee.

At timeout, pending receiver and queued callbacks drop; late sender returns `Revoked`,
held delivery returns `Timeout`. Committed cache/results remain in terminal snapshot;
unbounded approval and slot remain until explicit suspend, close or stop. Reconnect
alone preserves terminal incarnation. Recovery requires suspend, fresh approval,
reconnect. A finite `approve_until` instead removes approval, store and incarnation
at its absolute host deadline, even when its read timed out earlier. It starts no
demand and cannot renew an active grant. Invalid deadlines/bindings fail unchanged.
At expiry, queued/held/late work cannot reach fresh same-source reapproval; fresh
approval and reconnect start empty with no inherited cutoff. See
[finite approval process acceptance](desktop-owner.md#explicit-finite-approval) for
command-driven ACK versus idle `expired` events and real restart coverage.
Coordinator regressions cover silent reads immediately before/at five seconds,
backward rejection, queued/held/input suppression, later-start sibling progress and
recovery deadlines measured from advanced time. Existing signed-burst tests still
exercise `Host` directly. OS timer/cancellation integration remains a desktop gate.

Test-only `examples/lifecycle.rs` routes trusted local JSONL commands to coordinator,
retains actual request/delivery objects, logs actual admissions and successful
callbacks. JSON channel labels are test routing, never authentication. No public
approval override or raw-host access added. Frozen native tests and six Python
files under `dev/lifecycle` adopted unchanged from independent v4 acceptance.

From clean committed checkout, with fresh output paths:

```sh
export TMPDIR=$HOME/.cache/tmp TMP=$HOME/.cache/tmp TEMP=$HOME/.cache/tmp
export PYTHONDONTWRITEBYTECODE=1 CARGO_BUILD_JOBS=2 CARGO_NET_OFFLINE=true
lifecycle_run=$(mktemp -d "$TMPDIR/uzel-lifecycle.XXXXXXXX")
export CARGO_TARGET_DIR="$lifecycle_run/target"
cargo +1.100.1 build --offline --locked --examples
cargo +1.100.1 test --offline --locked --test lifecycle --test coordinator
python3 dev/lifecycle/setup_controls.py --output-root "$TMPDIR"
python3 dev/lifecycle/controls.py --fixtures dev/headless/signed-fixtures.json --output-root "$TMPDIR"
python3 dev/lifecycle/check_contract_controls.py --fixtures dev/headless/signed-fixtures.json --output-root "$TMPDIR"
python3 dev/run-lifecycle.py --output "$lifecycle_run/evidence"
python3 dev/mutate-host.py lifecycle-clock lifecycle-permission lifecycle-deny lifecycle-suspend lifecycle-active-allow lifecycle-active-reconnect incarnation
```

Runner uses existing Cargo/source/SDK binding, requires clean revision and newer
binary, compares executing adapter's compiled binding, records binary SHA-256 and
raw evidence hashes. Frozen transport preserves raw stdout/stderr, command journal,
cleanup records. Frozen oracle owns expectations. Runtime deadline 10 seconds,
cleanup budget 1 second; 512 commands, 64 KiB per command/response, 2 MiB stdout,
64 KiB stderr, 8 MiB journal. Ordinary filesystem operations have no real-time
bound. Adapter emits compiled binding on stderr; stdout contains protocol only.
Lifecycle evidence uses `binding.json`, not E5 trace schema. Existing E5/rank checks
remain unchanged. `dev/check-sdk` also builds/tests lifecycle and runs same oracle
against archived app and SDK with original source/lock selection safeguards.

Native regressions exercise queued/held callbacks, stale senders, denied renewal,
same-source/remap rejection, fresh ranks, sibling progress, repeated renewal and
terminal close/stop. Signed-ready bursts exercise existing eight-input turn budget
and explicit virtual-clock deadlines. These checks prove no scheduler preemption,
OS suspend, GUI, browser, real socket transport, total allocator bound or general
multi-author rank behavior. Acceptance requires paired SDK replay, independent
adapter/evidence review and hosted CI. Offline hashes and JSON cannot attest execution.

## Same-source diagnostics and retention acceptance

`cargo +1.100.1 test --locked --test host headless_h` runs three public Host
cases: active revoke, budget-1 refusal of OLD_41 after HIGH_42, and budget-1
eviction by LOW_42. Literal complete snapshots require A's InvalidInput and
B's Unmatched diagnostics, retained signed events with distinct R1/R2 sources,
rank/revision, pending reads, queued callbacks and terminal state. B already
holds OLD_41 before A changes. Each case reopens A on R1, rejects the old held
delivery and late sender, accepts OLD_41 in the fresh store, then advances B.
The active case also revokes with unread newer STRAY_D_44 and a queued callback.
A2 has a pending read before stale work is released; its complete snapshot stays
empty before OLD_41 and unchanged after B progresses. Stop
invalidates both grants and senders. Existing all-target CI and SDK replay run
these native tests without changing sealed E5, ranks or lifecycle cases.

This closes the combined same-source diagnostics/retention Host check only.
It complements worker/lifecycle witnesses; wider H1, GUI, real socket and OS
lifecycle limits above remain.
