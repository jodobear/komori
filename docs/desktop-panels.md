# Qt desktop panels

Trusted Qt6 Widgets shell for two fixed callers. Rust `desktop-owner` retains
all authority. Shell sends fixed intents through private QProcess pipes and
renders current backend observations. Sources are scripted signed fixtures.
No network, credentials, arbitrary commands or editable authority.

## Independent acceptance

Seven frozen parent trials cover approval/delivery, suspend/sibling progress,
renew/terminal close, autonomous timeout, F12, window close and SIGINT.
Parent owns these trials, exact status markers/rows and timing limits.
Pure tests below support this contract; they cannot establish GUI acceptance.
Preserve headless builds and existing checks. Desktop runtime, native regressions,
downstream replay, independent review and isolated GUI acceptance remain gates.

## Local prerequisites and checks

Linux, C++17 compiler, CMake, Make, installed Qt6 Core and Widgets development
packages. No Rust dependency changes. Headless Cargo commands remain unchanged.
Build shell and run only pure QtCore tests, without QApplication, display or child:

```sh
export TMPDIR="$HOME/.cache/tmp" TMP="$HOME/.cache/tmp" TEMP="$HOME/.cache/tmp"
python3 dev/check-qt.py --output "$TMPDIR/uzel-qt-fresh"
python3 dev/mutate-qt.py --output "$TMPDIR/uzel-qt-mutants-fresh"
```

Each output must be fresh, outside checkout; builds use at most two jobs.
The hosted `qt-core` job runs these build/protocol checks without launching GUI.
The check records source/tool/build/binary hashes. It never executes shell or
backend. Native Rust and existing Python gates remain required separately.

## Runtime contract

Shell accepts exactly `--backend ABSOLUTE_EXECUTABLE`. Trusted executable runs
without extra arguments or shell interpretation. Host approve/deny/suspend use
F1/F2/F3 for left caller, F6/F7/F8 for right caller. Caller reconnect/close use
F4/F5 and F9/F10. Next signed fixture uses Ctrl+1/Ctrl+2. F12 stops owner.
Window-local shortcuts activate same buttons. Refusals reach Rust owner.

Current status has one STATUS BEGIN/STATUS END region, ordered sequence/read/
active counts, error, then caller A and B phase/incarnation, source, revision and
12-character current ID. Panel details show actual full IDs and diagnostics.
Qt treats all backend text as plain text. UI has no authority state machine.

Close, F12 and SIGINT share idempotent quit. Clean exit requires actual stopped
observation, empty authority, zero child exit and drain/reap. Missing records,
malformed output, crash, EOF, overload, deadlines and forced cleanup fail closed.
A watchdog kill is failure. Runtime pipe behavior, signal routing, reaping,
layout/OCR, accessibility and isolated cleanup require parent execution.
EOF is only accepted after the final stopped record and actual child exit.
EOF alone proves nothing.

## Fragment ordering and deadlines

QtCore `Flow` owns transport queue, framing and deadlines. Window and pure tests
use the same decisions. A valid partial autonomous timeout defers queued intent.
Stop clears unsent intents, waits for complete record, sends one quit. First byte
anchors a 1000 ms partial-record budget. Later bytes and repeated Stop never
extend deadlines. Malformed/truncated/abandoned records still fail.

Ready and ordinary replies must complete within 1000 ms of launch/send. An
outstanding ordinary reply keeps that deadline when Stop arrives. Stop retains
its original 4000 ms completion budget. Deadline equality is accepted; observed
time greater than deadline fails. This matches frozen inclusive maximum bounds.
Checks run before record state updates, at dispatch/timer, and at child finish
and deferred exit. A late timer cannot erase an expired obligation. Failures stay
sticky. Tests cover both callback orders and before/at/after boundaries without
GUI/process execution. Kernel scheduling and runtime cleanup remain parent gates.

## Debian/KDE delivery acceptance

Use a disposable KWin virtual display with a dedicated HOME, XDG runtime
directory and private D-Bus configuration without service activation. Never
inherit the user's display, bus or settings. Keep every process in the owned
isolation boundary. Input requires verified window ownership and focus; capture
requires that same display connection. Unknown windows or unreaped processes
fail acceptance. Timeout cleanup is failure.

Before delivery, run the seven independent frozen GUI trials against the exact
Qt and Rust binaries: approval/delivery, suspend with sibling progress,
reapproval/reconnect and terminal close, autonomous timeout, F12, window close
and SIGINT. Check actual rendered status, backend observations, normal child
exit and complete disposal. Suspend means the explicit host grant action only.
Synthetic protocol/QtCore tests cannot establish GUI or OS suspend acceptance.
Earlier private launcher results failed ownership/reap checks; do not reuse them
as acceptance. Fresh proofs must bind the real shell, backend, display and reaping.

Host controls reserve their full height. Panel details reserve six styled font
lines so the terminal and diagnostics rows remain visible at the default size.
