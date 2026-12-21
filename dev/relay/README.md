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

## Koodu effects

Also require a verified Koodu build, native prompt and finite approval per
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
