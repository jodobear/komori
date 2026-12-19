# Desktop owner backend

First Rust backend for two trusted fixed panels. No Qt, sockets or untrusted
caller authentication. `desktop-owner` uses private inherited stdin/stdout pipes
on Linux. Coordinator alone owns approval, demand, retirement and snapshots.
A/B use scripted R1/R2 provenance and existing signed Alice fixtures.

Build with `cargo +1.100.1 build --offline --locked --bin desktop-owner`.
Use a separate `CARGO_TARGET_DIR`, jobs at most two. SDK pin and lock unchanged.

Protocol v1 accepts exact LF-terminated `approve`, `deny`, `suspend`, `reconnect`,
`close`, `next` plus space and A/B; `quit` has no argument. Input cap 32 bytes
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
input open, including partial command bytes; committed profiles survive expiry.
Released Coordinator/Host tests retain exact virtual deadlines and stale aliases.

Output queue holds at most sixteen records, each at most 16 KiB. Nonblocking
writes retain partial offsets. No output progress for 200 ms fails with
`OutputBlocked`; final output also has an absolute 200 ms drain budget. Failed
output stops Coordinator before nonzero exit, reports stderr error where writable.
A blocked pipe can prevent final JSON receipt. Input queue overflow emits final
`QueueFull` and exits 2. Admission sample older than 20 ms after public admission
stops authority, reports `ClockSampleExpired`, exits 2. No implicit retry.
