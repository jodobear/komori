# Isolated profile read

Use a fresh network namespace containing only loopback. No relay URL comes
from the caller. The controlled WebSocket listener must see the exact author
and kind-0 filter and a corresponding CLOSE. The denied listener must see no
connection until a separate observer control proves it can accept one.

- Send the frozen HIGH_42 event followed by EOSE. Expect one accepted
  result and only the connected source. An empty EOSE leaves no result.
- With the same input and no room, require a reported drop, unchanged
  revision and no matching local profile. EOSE alone cannot prove success.
- Keep a silent request live while its sibling completes. Require separate
  timeout and explicit cancellation trials. Confirm both requests close,
  await the pool driver and observe socket disposal from the peer.

This checks the pinned public SDK and a trusted test caller. It grants no
browser capability. The production host must stop delivery on loss.

## Run

On Linux with util-linux, iproute2, GNU coreutils, Python 3.11+, Git, Rust
1.100.1 and the locked crates cached, run `dev/relay/check` at repository
root. Requires unprivileged user and network namespaces. The command uses
a temporary Cargo target unless given a separate absolute CARGO_TARGET_DIR.
It verifies the fixture digest and resolved SDK, builds offline and refuses
the trial if namespace creation fails. It prints the evidence directory.
The client and relay run in one process. The network observer checks the
wire filter, CLOSE and TCP EOF for all seven subscriptions. A changed-body
event must fail verification. The denied listener is a separate TCP socket.

The full and allowed stores each begin with Bob in the only slot. Watching
Bob pins that slot and forces a drop. Without the watch Alice displaces him.
Both relays send the same signed bytes and EOSE. The probe checks the
report, exact event, revision and observed source independently.

Keep this trial local. It cannot establish behavior under OS sleep, real
relay latency, application grant revocation or browser isolation.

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

Also require a verified Komori build, native prompt and finite approval per
document. Check every requested destination against the active read scope
before SDK work. After the signed reply require the exact event ID and
source through Sessions::commit, deliver and profile. A reported drop must
retire the grant without exposing a result. Keep one silent read open
while a sibling delivers. Require the silent operation to remain live at
its original source after delivery. Deny it before the five-second host
timeout and check the hook on both sides of denial. An early timeout
also fires the hook and cannot count as explicit cancellation. Require
the registered hook to cancel the SDK read and observe CLOSE. Require no
retired profile, no surviving document and no ambient approval.

## GTK grant trial

Run `dev/relay/check --gtk` with cached GTK dependencies, GTK 4.12+,
Bubblewrap, virtual KWin, D-Bus, the AT-SPI registry and system Python with dbus and PyGObject.
Each run gets a private display, bus, home and loopback namespace.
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

Immediate pool shutdown raced the queued NIP-01 CLOSE in the first trial.
The SDK attempts CLOSE on drop without waiting for a flush. The supervisor
therefore releases pool shutdown only after the peer observes CLOSE. This
barrier belongs to the lab. Real relays need not acknowledge cancellation.

This trusted test owner has no web input. It exercises a verification burst
across expiry. It cannot date expiry inside one verification or establish
production controls, physical input, OS sleep or system recovery.
