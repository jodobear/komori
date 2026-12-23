# Web napplet compatibility

## 4. Source and version policy

Reviewed 2026-12-20. These are engineering targets for the first web trials.
Draft disagreements stay visible. No web domain is implemented here today.

| Pin | Use |
|---|---|
| [NAP registry](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/README.md), [web projection](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/projections/web.md) | Domain contracts, namespace discovery and host mediation |
| [Proposed NIP-5D](https://github.com/nostr-protocol/nips/blob/c56ab13d448b9995db58885813e9901569a96218/5D.md) | Exact web launch, transport, identity and teardown rules below |
| [NAP-SHELL](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/naps/NAP-SHELL.md) | Optional environment and readiness |
| [NAP-RELAY proposal](https://github.com/napplet/naps/blob/9f30b3505335a52c574ff570576687d6467021ff/naps/NAP-RELAY.md) | Compare read and close semantics. Full domain includes writes and protected content |
| [Paja](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/paja/README.md), [napplet tooling](https://github.com/napplet/web/blob/f9e9af50227a140ae3982ec78283805796fd089a/README.md) | Reference runs and artifact checks. Record actual commands, build and mode |

For web transport follow the detailed 5D draft where the projection summary
describes window messages. Check the sending window at handoff, then bind the
document's port. Paja requires shell readiness in its development workflow.
NAP-SHELL makes that domain optional. Readiness never authenticates the caller.
Paja memory mode omits relay, outbox, count and DM. It cannot establish relay
parity. Compare each mode only on shared behavior.

Before adopting a new pin, diff identity, transport, capabilities and security
rules. Save changed inputs, replay both versions and document intentional
differences before changing expectations. Keep older aggregate-hash identities
separate from artifact hashes. No automatic fallback or migration of approvals.

### First launch profile

Use a signed kind `35129` manifest with one unambiguous `d` and one lowercase
SHA-256 `x` for the single HTML file. Validate required manifest fields,
including plain-text description. Verify signature and exact artifact bytes
with maintained libraries before injection. Reject invalid input and unsupported
kinds explicitly. Ignore unusable optional source metadata, use generic artwork.
A local pair tests execution only. Full resolution from relays and Blossom,
snapshots and kind `15129` need separate evidence.

For a named request, [VerifiedManifest::verify](../src/admission.rs) checks
the signed publisher and literal `d` against the requested values. For a
pinned request it checks the event ID and any supplied publisher. Two
events can share the same HTML and declare different domains. Pin the
event ID to reproduce a specific declaration.

For offline replay, pass a complete, bounded batch of original events to
`VerifiedManifest::select`. Bound the number of records and total bytes
before collecting them. An event over 64 KiB invalidates the batch.
Malformed JSON and events with invalid signatures cannot win.

Named selection matches kind 35129, the publisher and any literal `d`
value. The newest matching signed event wins, with the lowest event ID
breaking ties. A winner with duplicate `d` tags or another invalid manifest
field causes a refusal. Komori never substitutes an older event. A missing
pin or an empty match returns `Ok(None)`. These results describe only the
supplied batch. They say nothing about newer events elsewhere.

Pass the original event JSON, including extensions, within 64 KiB. Check
the result before requesting any artifact. The signed `x` tells the caller
which bytes to retrieve. It grants no network access. Use
`verify_artifact` on the returned manifest to check the exact UTF-8 HTML
within 4 MiB and reject unavailable required domains. Callers with both
inputs can keep using `Build::verify`. These checks perform no I/O and
launch no document.

### Document handoff

1. Establish the embedding document's `frame-src 'none'` policy before creating
   the frame. Refuse launch if enforcement cannot be established.
2. Use `srcdoc` with only `sandbox="allow-scripts"`. Place the draft's restrictive
   CSP first in the child head, including `connect-src 'none'`. Inject the
   namespace and private channel bootstrap ahead of all napplet scripts.
   Preserve the original signed bytes separately. Disable WebRTC for napplet
   frames per the draft. CSP alone cannot enforce this. Never inject
   `window.nostr` or signing and encryption primitives.
3. The bootstrap keeps one port private and transfers the other to the shell.
   Match the first window message to the expected frame. Require
   `napplet.hello` with exactly one transferred port. On malformed handoff,
   close transferred ports and remove that frame immediately. A missing
   handoff times out. Never bind a later message as a replacement.
4. Route subsequent NAP traffic exclusively over the bound port. Ignore
   unknown NAP types silently. A further window message from that frame,
   second load, nested browsing context, port error or observed port closure retires
   the document. Prevent child contexts and unauthorized navigation.
   Apply [retirement](ARCHITECTURE.md#retirement) before any relaunch.

### Port retirement

The [HTML change](https://github.com/whatwg/html/commit/5facb53a8b013f209aa789ea0726e404f12c83d9) removed the peer close event. The WebKitGTK 2.54.3 trial could not distinguish a silent peer from a closed one. Keep both cases. An absent notification is not proof of a live peer.

On a direct retirement signal, invalidate authority immediately, explicitly close the host port, drop held work and remove the frame. On an overdue operation, report unresponsiveness and retire conservatively. A deadline cannot identify the instant of peer closure. An acknowledgement proves only past responsiveness. It cannot grant or renew authority.

Use defined operation deadlines. The pinned shell exchange is one-shot. Do not add heartbeat messages to the wire contract. Keep idle privileged sessions disabled pending a reviewed compatible mechanism and independent Rust-host evidence. If the pinned draft requires an observation we cannot establish, record the gap and withhold that claim.

## 6. Capability policy

Evaluate all required `R` domains before launch. Komori rejects missing required
domains and names them. Missing optional `O` domains leave the build usable.
Expose only backed domain objects before scripts run. Neither declarations,
namespace presence nor routing hints grant an operation. Check each operation.

| Domain or operation | First target | Evidence before exposure |
|---|---|---|
| Base web transport | One local build without required domains | Verified launch, first-script discovery, source and port binding, teardown |
| `shell` | First optional domain | Implement pinned operations. Check ready/init, duplicate ready, absent domain and independence of authorization |
| Profile read | Trusted host exercise only | Scoped verified result, denial, cancellation and sibling progress |
| `relay` | Unavailable | Resolve full draft obligations including publish, encryption and decryption, or adopt an independently specified narrower contract. A query demo cannot advertise this domain |
| Identity, outbox, storage, resources, inter-napplet messages, signing and other domains | Absent | Pin each contract and dependencies, identify caller and policy, pass independent positive, denial and cleanup cases |

Denied operations in a supported domain use its documented failure response.
Do not invent wire errors, claim success for missing handlers or expose a raw
native command interface. A local developer trace may record a scoped reason
without sending a new protocol message.
