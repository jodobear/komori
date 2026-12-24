# Isolated profile read

Each mode uses fixed IPv4 loopback listeners in a fresh network namespace.
Run only the outer command. It checks the locked SDK against the host
pin, verifies fixture digests and builds offline. Missing namespace
support blocks the trial. Caller addresses and relay hints cannot select
destinations. The installed inspector reads local files.

## Run

From the repository root, use Linux with unprivileged user and network
namespaces, util-linux, iproute2, GNU coreutils, Git, Python 3.11+, Rust
1.100.1 and the relay lock's dependencies cached. For `--gtk`, cache
the GTK dependency graph as well. Install GTK 4.12+ development files,
bubblewrap, virtual KWin, D-Bus, AT-SPI and system Python with dbus and PyGObject.

| Command | Use it to check |
|---|---|
| `dev/relay/check` | SDK profile reads, store loss and headless Komori session cancellation. Client and peers share one process. |
| `dev/relay/check --manifest` | Named and exact-pin lookup, per-source limits and incomplete coverage. |
| `dev/relay/check --gtk` | Finite approval, expiry and owner teardown on private KWin with separate peer and client processes. |

The command prints `Logs` followed by the private run directory. The
default target is inside that directory. Give concurrent runs separate
absolute targets. Inspect `log` for the headless modes and each case's
`output`, `log` and `status` for GTK. Keep failed
inputs and logs for diagnosis. After exporting required evidence, remove
only your run directory and any separate target you created for it.

In the default mode, the peer checks the kind-0 author filter and CLOSE
for all seven subscriptions. HIGH_42 followed by EOSE yields one verified
profile from the approved source. Empty EOSE and a changed-body event
yield none. The full-store and allow cases start with Bob in the only
slot. A watch pins Bob in the full store, forcing a reported drop with
unchanged revision. Without the watch, Alice replaces him. The denied
listener sees no connection before its positive accept control. Require
TCP EOF on all seven subscriptions' sockets and a joined pool driver.

## Named manifest lookup

Run `dev/relay/check --manifest` with the same prerequisites. The trial
uses a private list of IPv4 loopback sockets, independent of browser
grants. No address hint can add a socket. The peer checks the exact
kind-35129 filter for a coordinate or an event ID with an optional author.
A missing pin stays missing even when the relay sends a replacement.

Two complete sources feed the offline selector. A silent source leaves
coverage incomplete even if its sibling supplied a valid event. An empty
EOSE, CLOSED, connection failure, timeout and explicit cancellation have
distinct outcomes. The trial waits at most two seconds for a query. It
accepts up to four events and 96 KiB per source, checking the original
64 KiB event limit before deserialization can discard unknown fields.
It discards the batch on overflow. Larger transport failures can still
surface as generic read errors. See [the SDK limitation](../../docs/UPSTREAM.md#applecider).

The peer observes CLOSE for each open subscription and TCP EOF for all
14 connections. CLOSED already ends a subscription. The client also joins
the driver for the refused connection. These observations cover the
controlled trial only. The desktop does not contact a relay.

## Komori effects

The default mode also exercises `Sessions` with a verified fixture and
trusted test approvals. `passed sessions` includes destination refusal
before SDK work, exact ID and source through commit, delivery and profile,
and grant retirement after a dropped insert. Use `--gtk` for native
prompts. Both use test-only callers.

In the cancellation case, the silent read must still be live at its
original source after its sibling delivers. The host denies it before
the five-second read deadline. Timeout would fire the same hook, so hook
invocation alone cannot establish denial. Require the matching CLOSE,
revoked profile lookup, empty host and joined driver.

## GTK grant trial

Run `dev/relay/check --gtk` with the [prerequisites above](#run).
Each case gets a private display, bus, home and loopback namespace.
Separate processes check the exact REQ, matching CLOSE, TCP EOF and exit.
The supervisor verifies window ownership and focus before sending input.

- Use AT-SPI to activate Deny, Ask again, Allow read, Cancel read and Close.
  At each step, compare the six identity and scope fields with the pinned
  manifest, expected author and loopback source. Check the grant status,
  button names, window and control rectangles, and the first and last
  character of each label. Sample the listener after denial and before
  approval. Compare the inspected expiry with the clock interval around
  each prompt. Require a 20-second scope and CLOSE before either the read
  or grant expires. Require one matching request, cancellation, unchanged SDK
  revision, driver exit and cleanup. This checks accessible text and
  geometry on virtual KWin. It cannot establish paint or physical input.
- Expire A's one-second grant while GTK repeatedly verifies B's signed
  response. Require cancellation inside the GLib timer, further successful
  verification after A's CLOSE and delivery from B's original source.
  Disable the timer once. The later scope check still cancels A but fails
  the timer criterion.
- Suspend a silent request through a GTK button signal. Inject a signed
  callback locally before suspension. After fresh approval, reject the old
  decision, operation, grant and callback. Require a new connection and
  delivery from the same source. Bound cancellation from just before read
  admission. Reject a delayed REQ trace where cancellation coincides with
  the five-second deadline, plus missing and duplicate admission records.
- Close that window with another read pending. Exercise scripted quit
  and SIGINT in separate processes. Require cancellation before disconnect,
  joined drivers and no remaining child. For SIGINT, hold a signed callback
  and a decision across shutdown. Send a second signal after matching CLOSE,
  before releasing the driver. Require one cancellation and disconnect,
  rejection of both stale actions and normal owner exit within four seconds
  of the first signal and before the original five-second read limit.
  These bounds belong to the trial. Reject traces with missing or early
  repetition and an exit at the first deadline.
- After the suspended owner closes and exits, restart the trusted GTK
  test owner on the same display, home and loopback listener. Require
  an empty session set. Reject a prompt and check the listener for queued
  connections before approving a new one. Check the new grant has no
  profile. Require a new connection, one verified result, matching CLOSE,
  driver exit and delivery before the owner releases its final document.
- In a separate loss case, first retain a verified profile. After the peer
  observes a second REQ, send SIGKILL through a PID file descriptor for
  the disposable GTK child. Require that exact exit signal, no further
  owner output, an interrupted WebSocket without a close handshake and
  TCP EOF before either deadline. Keep the listener open. Repeat the same
  empty restart, rejection, fresh approval, read and cleanup checks.

The loss case observes process exit and socket teardown. The killed owner
cannot report cancellation, send CLOSE or join its driver. The new owner
must do its own cleanup. This does not test persistent stores, desktop
session restoration or automatic relaunch.

The SDK attempts CLOSE on drop without waiting for a flush. Immediate
pool shutdown can race that CLOSE. The GTK supervisor waits for the peer's
CLOSE observation before releasing shutdown. Real relays need not
acknowledge cancellation.

This trusted test owner has no web input. It exercises a verification burst
across expiry. It cannot date expiry inside one verification or establish
production controls, physical input, OS sleep or system recovery.
