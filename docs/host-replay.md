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
cargo +1.100.1 fmt --check
cargo +1.100.1 clippy --offline --locked --all-targets -- -D warnings
cargo +1.100.1 test --offline --locked --doc
RUSTDOCFLAGS="-D warnings" cargo +1.100.1 doc --offline --locked --no-deps
```

Runner refuses dirty checkout; raw provenance binds actual git revision, adapter
source hash and executed binary command. Raw records retain signed events,
source bindings, public snapshots, revisions, diagnostics, queue/cancellation
observations and callback counts. Trace derives from observed actions, callback
IDs and public snapshots. Same OLD_41 signed ID has contextual labels fresh/b1
bound to distinct authenticated sources. Extra instrumentation remains raw.
Independent raw-to-trace correlation and review required before acceptance.

## Limits and remaining work

Only in-memory scripted transport supported. Frame bytes enter bounded channels
before decoding; oversized records refused before copying. Stores retain at most
eight events, each at most 64 KiB. Alice-only authority bounds ranks to one.
Queue overflow or SDK refusal/eviction stops affected grant before delivery.
Evidence has explicit count/byte ceilings; overflow fails run.
These are serialized-record bounds, not total allocator or platform memory claims.
Wire fragmentation, real socket allocation, suspend/reconnect, broad author/rank
saturation and separate H1 cases remain planned. No browser/NAP conformance claim.
No independent acceptance until parent replay, correlation, review and hosted CI.

Downstream replay: clean checkout, same fixtures/checkers, replace only reviewed
SDK pin on separate branch, record both revisions, build then run same commands.
Never infer candidate parity from identical source or compilation alone.
