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

Wire fragmentation, real socket allocation, suspend/reconnect, broad author/rank
saturation and separate H1 cases remain planned. No browser/NAP conformance claim.
No independent acceptance until parent replay, correlation, review and hosted CI.

Downstream replay: clean checkout, same fixtures/checkers, replace only reviewed
SDK pin on separate branch, record both revisions, build then run same commands.
Never infer candidate parity from identical source or compilation alone.

Targeted mutations remove incarnation match, original filter, endpoint owner,
ingress overflow and commit ceiling. Each must fail selected nonzero regression
selection. Copies and Cargo targets stay separate under scratch. Mutation logs
remain under `h2b-host/mutations`. This is regression sensitivity, not independent
security acceptance. Separate H1 revoke/reopen input has no adapter yet; E5 inputs
remain distinct. No H1 expected values or fixture pins changed.
