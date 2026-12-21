# Runtime boundaries

## 5. Security model

Treat the artifact, its author, every relay, incoming messages and all rendered
content as untrusted. A valid signature establishes provenance. The user
decides whether a particular build may perform a particular operation.

The trusted host includes the Rust core, native decision UI and the minimum
browser adapter needed to enforce [web binding](PROTOCOL.md#first-launch-profile).
Keep browser code outside the core. Authenticate the local adapter before accepting
its events. Never give the frame a generic native bridge. Browser process
isolation, document sandboxing and Rust authorization are separate requirements.

| Threat | Required control | Observation |
|---|---|---|
| Substituted build or sender | Bind verified publisher, manifest reference and `(dTag, artifactHash)` to one document and port. Mint a fresh host generation | A claimed identity, request ID or reused window cannot select an existing grant |
| Ambient access | Deny direct networking including WebRTC, local files, native commands, credentials, unrestricted storage, popups and device access. Enforce at the engine and OS boundary as needed | Independent observers see no unauthorized activity. Failure to establish containment blocks execution |
| Leaked data | Isolate browser state and SDK views. Scope cache, source provenance, rank history and diagnostics to the grant | Restricted B cannot infer A's results, sources or decisions |
| Unbounded work | Admit by count, bytes and deadline before queuing. Keep cancellation runnable under load | Saturation produces a visible bounded failure. Another authorized caller keeps progressing |
| Stale approval | Tie decisions to current build, document, action, source, filter, budget and expiry | A prompt resolved after reload has no effect. Recheck at admission, cache commit and delivery |

No approval by timeout, disconnection or missing UI. No automatic permission
carryover across builds. Values already delivered cannot be recalled. For
scripted budgets use the [headless contract](headless-contract.md#bounded-execution-policy).
Before running browser cases, set separate finite limits for artifact and
message bytes, outstanding calls, diagnostics, document startup, renderer
memory, execution time and teardown. Record effective enforcement and boundary
tests. Scripted frame limits do not bound browser memory.

## 7. Runtime architecture

| Owner | Responsibility |
|---|---|
| Rust core | Verified build selection, policy, grants, lifecycle, timers, scoped work and terminal outcomes. Runs without GTK or a display |
| Trusted execution adapter | Create isolated document, bind browser source and port to an opaque endpoint, validate envelopes, report replacement or failure, destroy resources |
| Native client | Launch, render trusted identity and decisions, request cancellation, display scoped results. No independent grant state |
| Napplet | Render its own UI and request advertised operations. No control over host identity, time, routing or policy |

Use the existing [Host](../src/lib.rs) and [Coordinator](../src/lifecycle.rs)
only as a scripted reference. Their two endpoint slots and single-author bindings
are fixture constraints. The runtime needs a new document generation on every
launch, including repeated replacement while a sibling stays live. Caller labels,
a reused window and pipe messages cannot authenticate a document.

Target one local application, separate authority and rendering. A trusted
adapter submits a request with an endpoint assigned by the host. Resolve scope
from the current binding, check grant and limits, start permitted work, then
recheck the generation before exposing anything. Return only the requested
projection. Native approval prompts travel separately from napplet messages.

### nappr and the runtime

The nappr SDK holds the Rust core from the table above. The `nappr` CLI and
each runtime version call it. The trusted execution adapter and native client
belong to the runtime version for each OS.

```text
nappr SDK          rules, no engine, no UI
├── nappr CLI      inspect, validate, later test
├── Koodu Linux    GTK UI, WebKitGTK, Linux containment
├── Koodu Android  Android UI, WebView, Android containment
└── other hosts    built by third parties on the SDK
```

Place new code with one test. Code that needs a browser engine or trusted UI
belongs to a runtime version. A rule about bytes, identity or grant state
belongs to the SDK. A developer workflow that needs no engine belongs to the
CLI.

Today the core lives in the `koodu` crate, and `koodu --inspect` hosts the
first CLI workflow. Both move to nappr when it splits out. Koodu's command
line then keeps only runtime options.

### Growing the nappr SDK

Keep one implementation of each rule. The [inspector](../desktop/src/inspect.rs)
already shares [Build::verify](../src/admission.rs) between GTK and
`koodu --inspect`. A future `nappr` command should consume typed results
directly. Keep presentation and command parsing with their callers.

Today verification also rejects every required domain because Koodu
supports none. When a caller needs to inspect a valid build that Koodu
cannot launch, report artifact validity and host compatibility separately.
Preserve refusal before execution. Neither result grants authority.

Start with concrete modules. Split a crate when a consumer needs a smaller
dependency set or a separate distribution. Before distributing nappr or
cross-compiling for Android, isolate [native replay checks](../dev/host_binding.py)
from consumer builds. Preserve source and target checks on replay itself.

Use the Linux and Android ports to identify which platform operations vary.
Run the same signed inputs and lifecycle cases on both, with independent
observers for each engine and OS. Before stabilizing the SDK, exercise it in
a host outside Koodu to expose assumptions both ports share.

### Native authority

[Sessions](../src/sessions.rs) uses private reference-counted identities for
each document, prompt, grant and read. A live stale handle keeps only its
identity allocation alive. It cannot acquire a new binding when the owner
drops the original document. Replacing a prompt stales the previous decision.
Expiry sweeps all documents. Cancellation may itself take time, so sweep
again after each pass that cancelled work. Every repeated pass consumes a
live operation and no callback can reenter the exclusive owner.

The trusted adapter must validate the actual handoff before registering a
port, drive the clock independently and close the port on disposal. These
remain execution requirements. The offline inspector binds no browser port.

### Retirement

On denial of an active grant, expiry, suspension or revocation, invalidate the
grant before cancelling demand. Drop pending sends, queued and held callbacks,
watches and private state. Ignore late results. Reconnect cannot restore
revoked authority. A read timeout can leave committed data visible only while
approval remains valid. Preserve [approval expiry behavior](host-replay.md#native-endpoint-lifecycle).

On document replacement, crash or close, retire the endpoint first. Explicitly close
ports, remove the frame and discard its session. A reload starts a fresh launch.
At shutdown stop admission, retire every endpoint, await owned drivers and
processes, then check for late callbacks. Report incomplete cleanup as failure.
Loss of trusted supervision retires the session. Keep deadlines in Rust, independent
of renderer scheduling. See [port retirement](PROTOCOL.md#port-retirement).

A later daemon may support zero or more attached clients. Before remote use,
decide where code executes, how the host authenticates clients and binds a
document across that boundary, who can approve, and what survives disconnect.
Test last-client detach, reconnect, concurrent revocation and explicit shutdown.
Headless policy tests prove no ability to execute web napplets without a UI.

## 8. Applecider boundary

Use the pinned public [Applecider dependency](../Cargo.toml). The library
verifies Nostr events and owns matching, retention, rank and source tracking.
The SDK coordinates relay work and cancellation. Koodu chooses permitted
sources and views, drives operations, invalidates handles and checks delivery.
Start with separate stores per restricted grant. Share only with evidence of
equivalent visibility, budgets, lifetime and failure behavior.

The [current replay](host-replay.md#limits-and-remaining-work) uses scripted
transport. A real relay trial must observe subscription start, outcomes, stop
and driver cleanup. Keep timeout, refusal, loss, empty result and end of
stored events distinct. Never widen a request or retry without explicit policy.

For a missing SDK operation, save the smallest failing public caller and its
positive control. Change the owning SDK rule separately, then replay the
unchanged app against both pins. Keep web APIs and desktop dependencies here.
