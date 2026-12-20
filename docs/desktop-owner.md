# Desktop owner backend

First Rust backend for two trusted fixed panels. No Qt, sockets or untrusted
caller authentication. `desktop-owner` uses private inherited stdin/stdout pipes
on Linux. Coordinator alone owns approval, demand, retirement and snapshots.
A/B use scripted R1/R2 provenance and existing signed Alice fixtures.

Build with `cargo +1.100.1 build --offline --locked --bin desktop-owner`.
Use a separate `CARGO_TARGET_DIR`, jobs at most two. SDK pin and lock unchanged.

Protocol v1 accepts exact LF-terminated `approve`, `deny`, `suspend`, `reconnect`,
`close`, `next`, optional `approve-expiring` plus space and A/B; `quit` has no argument. Input cap 32 bytes
including LF, pending cap 16 commands. Malformed input stops both grants, exits 2.
EOF stops both grants, exits 2. Quit stops both grants, exits 0. stdout contains
ordered JSON records only. Actual public snapshots and successful delivery IDs
form each observation. Fixed fixture order A old/high/low, B high/low/old.

Linux pipe descriptors reopen through `/proc/self/fd` with O_NONBLOCK. One thread
owns input, output, Coordinator and real monotonic clock. No blocking reader or
writer workers survive shutdown. Input and output storage have explicit bounds.
Output pressure stops authority; bounded final output failure exits nonzero.
A missing final record never proves shutdown. Direct process signals use default
OS termination; graceful shutdown requires quit or EOF. No descendant is spawned.

Independent frozen nine-case checker, source review, integrated immutable replays,
SDK pair, hosted CI and actual Qt lifecycle remain parent gates. This slice makes
no GUI, live relay, OS suspend, hostile caller or total allocator claim.

Run permanent checks with `cargo +1.100.1 test --offline --locked --bin
desktop-owner --test desktop_owner`, then shared native checks. Pipe tests launch
only the compiled backend through owned private pipes, retain actual output,
require bounded graceful exit and kill/reap on test failure. Timeout tests keep
input open, including partial command bytes; committed profiles survive read
timeout while approval remains valid. Finite approval expiry drops the grant.
Released Coordinator/Host tests retain exact virtual deadlines and stale aliases.

Output queue holds at most sixteen records, each at most 16 KiB. Nonblocking
writes retain partial offsets. No output progress for 200 ms fails with
`OutputBlocked`; final output also has an absolute 200 ms drain budget. Failed
output stops Coordinator before nonzero exit, reports stderr error where writable.
A blocked pipe can prevent final JSON receipt. Input queue overflow emits final
`QueueFull` and exits 2. Admission sample older than 20 ms after public admission
stops authority, reports `ClockSampleExpired`, exits 2. No implicit retry. The final reconnect sample also advances finite approval
deadlines before exposing a peer or incrementing admission. Crossing expiry
within the 20 ms sample budget refuses admission and removes stale state.
A successful new-read ACK keeps `elapsed_ms` at the read-start sample so its
five-second deadline retains that anchor. Both panels include the final sample
expiry sweep, even when a sibling expires between admission and ACK. The owner
and Coordinator keep the final clock for later turns; they never roll it back.

## Durable acceptance

dev/desktop_contract.py preserves all nine independent v2 expectations and
timing bounds, with reviewed parent repairs for negative elapsed time and setup
cleanup notes. Existing dev/lifecycle/adapter_io.py owns setup, pipe acquisition
and anchored group cleanup. Existing signed fixtures stay in dev/headless.
Focused inert controls pin canonical expectations and exercise ownership,
deadlines, setup failures and archive identity without starting product.

Run offline controls with python3 dev/test_desktop.py and
python3 -O dev/test_desktop.py. Native CI runs
python3 dev/run-desktop.py --output FRESH_DIRECTORY after native builds. This
launches trusted compiled backend only, through bounded private pipes.
It provides no namespace isolation or GUI support. Parent owns first isolated
live proof before accepting this implementation.

desktop-owner --build-binding returns compiled metadata separately from private
stdin protocol. No time, source or event commands added. Normal invocation
retains exact ready/ack protocol. Build metadata includes desktop source,
checker, runner, fixture, manifest/lock, SDK selection, app/archive identity and
native target. Every replay records executable SHA-256, all nine case results
and hashes of raw output, journals and cleanup evidence. CI logs retain build
and case identities. dev/check-sdk runs same cases from each archived app
against its selected SDK, then validates evidence with archive-local helpers.
No SDK-pair or live checker run implied by inert controls or native tests.

Refused cancellation still advances sibling deadlines after attempt.
Successful cancellation invalidates receiver before next clock pump.
Native regression checks immediately before/at expiry, held callback and stale
sender. python3 dev/mutate-host.py desktop-refusal-clock restores erroneous
success-only clock gate and must fail regression while nearest refused
approval control passes. Source/runner changes require rebuilding and rebinding.

## Saved observations

Live and saved desktop evidence use one frozen case driver for expected rows,
command/EOF order, successful-admission anchor and deadline checks. Saved process
adapter supplies recorded observations only. It never starts a process.
Metadata selection uses same bounded read/exit checks and complete cleanup facts.

Each case and metadata query require selection, binary identity, complete ordered
journal, raw stdout/stderr, observed exit/stream counts, reaped exit/cleanup times
and final result. Gate recomputes admission/timeout summaries from observations.
Raw response bytes, counts, journal responses and results must agree. Exact
evidence set, sizes, numeric types, finite times and duplicate-free JSON checked.
Refreshed hashes cannot make contradictory facts pass.

Old archives lacking exit/byte-count observations fail closed. Preserve original
evidence; rebuild/rebind and capture new observations instead of filling gaps.
Parent frozen live-case evidence remains evidence of that original checker run;
it does not supply missing facts for this new saved-evidence format.

## Explicit finite approval

Trusted `approve-expiring A\n` or `approve-expiring B\n` installs a one-second
approval from the owner's monotonic sample. Existing `approve` stays unbounded.
No caller command supplies a deadline, identity or extension. Coordinator's
trusted `approve_until` accepts an absolute future deadline in its own epoch;
invalid bindings/deadlines and active renewal fail unchanged.

At or beyond that deadline, approval and grant are removed before queued input
is pumped. Held callbacks and late senders cannot reach a same-source fresh
grant. Reconnect alone is refused; fresh approval/reconnect starts empty, with
no inherited cutoff. This also applies to approved endpoints without demand.
A longer finite approval may outlive the five-second read timeout; its terminal
snapshot then remains only until approval expiry or explicit cancellation.

The idle owner emits `event: expired`, null ack/error and an `expired` panel with
false approval, null incarnation and null snapshot. If expiry is observed while
processing a command, its normal ack carries the resulting state/refusal instead.
Read timeout retains its existing `timeout` event and snapshot semantics.
Qt renders this observation; its buttons still use existing unbounded approvals.
Restart starts both callers waiting with no permissions, cache or demand.
No OS suspend, lease persistence or cache across grants is provided.

`cargo +1.100.1 test --locked --test coordinator approval_expiry` covers exact
boundaries, stale work, sibling isolation and timeout distinction.
`cargo +1.100.1 test --locked --test desktop_owner finite_approval` exercises
idle/active expiry, partial input, reapproval and real process restart.
