# Kehto comparison for the offline author workflow

Use the [pinned web contracts](PROTOCOL.md) to set requirements. Use
[Kehto and Paja](https://github.com/kehto/web/tree/cce65053597a0145130761c2a3689e3a4649d55d/packages)
to find caller expectations and test them. Paths below start at that packages
directory. This comparison introduces no runtime dependency or grants.

## Ownership

| Reference and entry point | Koodu owner and scope |
|---|---|
| Paja, `paja/src/browser-target-frame.ts`, layout contracts in `wm` | Trusted GTK4 and Relm4 inspector already verifies and reloads local pairs. Add run, status, refusal and live session replacement after containment. Exclude development URL fallback, catalogs, workspace persistence and multiwindow policy. |
| Manifest and artifact, `nip/src/5d/current-manifest.ts` | [Rust admission](../src/admission.rs) checks signed local kind 35129 and exact HTML bytes. Applecider verifies events. Keep the original bytes apart from the executable document. No remote resolution or legacy identity conversion. |
| Document admission, `shell/src/browser-admission.ts` | Rust owns the current launch generation, build and supported domains. WebKit adapter must check policy before creating the frame and recheck current generation before assigning prepared bytes. A provisional registration has no dispatch authority. |
| Bootstrap, `shell/src/napplet-namespace.ts`, `napplet-realm-lock.ts`, `napplet-csp.ts` | Test minimum browser code for policy installation, namespace and private port transfer. Fail before author script on missing enforcement. Never expose a generic native command channel. |
| Binding and retirement, `shell/src/nip5d-transport.ts`, `shell-ready.ts` | Authenticate frame, generation and one transferred port before [Sessions::open](../src/sessions.rs). Rust owns expiration. The adapter reports direct loss and closes its resources. Readiness cannot create, select or renew a grant. |
| Routing, `runtime/src/runtime.ts`, `session-registry.ts`, `domain-handlers.ts` | Headless Rust must select the endpoint from the trusted binding, bound input before enqueue and route only installed operations. Current Sessions handles trusted profile reads. No NAP dispatch exists. Start with no web domains. |
| Decisions, `runtime/src/permission-admission.ts`, `approval-coordinator.ts`, `acl`, `firewall`, `rate-limit` | Keep [scopes and deadlines](ARCHITECTURE.md) in Rust. Exposing a domain and authorizing an operation are separate decisions. Test refusal before side effects, bounded queues and cancellation under load. No policy database or generic permission engine needed yet. |
| Effects, `services/src/coordinated-relay.ts`, `runtime/src/service-dispatch.ts` | Koodu checks policy at admission, effect, commit and delivery. Applecider owns reusable relay, verification and store behavior. Keep U6 isolated. No new SDK request or web relay capability follows. |
| `conformance`, `mocks`, `cli` | Borrow caller cases and controlled failures. Keep Koodu's own acceptance expectations, scripted Host and Coordinator, [native sessions tests](../tests/sessions.rs) and independent observers. No need to ship a JS test runner or a daemon. |

Headless means Rust can decide and replay a request with no display. Running
HTML still requires a supervised browser. The native UI observes the same
decisions the tests observe. A UI event cannot stand in for a completed effect.

## Launch and replacement

1. Verify original pair. Reject missing required domains by name before
   assignment. Omit unavailable optional domains. No optional domain needed
   for the first launch. No developer fallback to all available domains.
2. Reserve a fresh generation. While admission is pending, replace the
   document or withdraw the decision. Expect zero assignments, zero calls
   and exactly one cleanup of any provisional state. Repeat with unchanged
   generation as the successful control.
3. Before assignment, check host policy and bind the expected frame to that
   generation. Put child CSP and bootstrap first. Require independent evidence
   of enforcement before author code. Match the first hello and one port.
   Wrong source, malformed hello, timeout or later replacement must never
   give the sender new authority. Observe closure of rejected transfers.
4. For the base case, observe an empty namespace, one handoff and zero
   readiness traffic. Test the optional shell separately. Kehto offers shell
   whenever available, even undeclared. Paja's development workflow requires
   it. Koodu advertises nothing until a domain qualifies.
5. Retire on replacement or direct loss. Invalidate before cancelling, close
   the host port and remove the frame. Independently verify no stale effect,
   commit or delivery while a sibling progresses. Reopening the same build
   requires a new binding. Preserve [silent peer controls](PROTOCOL.md#port-retirement).

## Conformance coverage to require

[Kehto's authority file](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/conformance/src/authority.ts)
matches Koodu's 5D, NAP and relay pins. Recheck on changes. These 26 checks
from [four scenario files](https://github.com/kehto/web/tree/cce65053597a0145130761c2a3689e3a4649d55d/packages/conformance/src/scenarios)
are a selected inventory. None has product credit here.

| Group | Checks to carry forward | Evidence still needed |
|---|---|---|
| Load, 10 | Frame policy, WebRTC isolation, sandbox, provenance, injection order and scope, absent window.nostr, private port, manifest capabilities, strict preflight | First author script and native assignment observer. Require named preflight rejection. Generic manifest check also accepts a warning. |
| Wire, 6 | Source binding, port binding, hello faults, unknown envelope, plain objects, readiness independence | Independent bind, dispatch, close and frame observers. All six may skip without a working non-shell domain. Keep liveness controls test-only and operation claims open. |
| Shell, 7 | Optionality, receiver before ready, one init per lifecycle, source trust, environment scope, retained snapshot, local supports | Withhold init, duplicate ready, deliver stale and fresh init across reload. Inspect actual bound port and caller results. Optionality with another working domain remains open. |
| Isolation, 3 | Broadcast before first request, ACL denial, endpoint isolation | Observe backend calls and two independent recipients. Defer broadcasts until a backed domain needs them. |

Never count skipped, missing, ambiguous or unsupported observations as passes.
Do not add a domain to satisfy a test prerequisite. Keep internal test messages
out of the protocol. Run the [reference comparison](TESTING.md#kehto-reference)
separately from native checks and isolated engine trials.

## Conformance design

Kehto's [engine](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/conformance/src/engine.ts)
runs scenarios with shell present and absent. It gathers observations, evaluates
checks and disposes each session. It combines a static operation inventory with
browser probes and deterministic services. The [mutation suite](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/tests/e2e/conformance-mutations.spec.ts)
checks that the requested defect ran, produced the intended findings and left
unrelated checks passing. A successful summary can include skipped requirements.
These scenarios do not exhaust callback orderings.

Koodu adapts the separation between inputs, observations and expectations.
Run the [pinned component comparison](TESTING.md#kehto-reference) independently
of CI. Keep the no-domain profile. Require exact admission decisions plus
native evidence for observations the reference cannot make. A matching
component trace establishes neither full conformance nor permission to execute.

The pinned [browser admission function](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/shell/src/browser-admission.ts#L128-L180)
retains a permission invalidation listener when abort precedes a late admitted
decision in the controlled registry trial. The provisional session is gone
and nothing commits. Active retirement and replacement release the listener.
Full runtime impact remains unknown. Require zero live listeners in Koodu,
including those acquired as cancellation completes. Recheck generation before
acquisition and release any registration returned after retirement.

## Before implementation

Paja uses [Kehto's preparation step](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/shell/src/napplet-srcdoc.ts#L41-L50)
before author code. In a separate WebKitGTK 2.54.3 lab trial, default preparation
refused static markup, blank, inline, immediately removed and HTML-string child
cases. Matched unlocked controls admitted all five. The inline case stopped at
element creation. The trial ran the pinned preparation code with lab services,
without Paja UI or a native allocation observer.

The checked-in native controls use **unguarded** inputs to prove the observer
can see a short-lived child. They say nothing about failure of Kehto's guards.
Use both together next. Keep the [upstream coverage limits](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/docs/policies/NIP-5D-CONFORMANCE.md#L250-L268)
in scope. Detection and retirement after creation cannot satisfy prevention.
This gates execution of arbitrary builds. It leaves isolated adapter work open.

1. Capture paired controls above. Keep altered evidence and observer failures.
   Use existing [lifecycle histories](VERIFICATION.md) for Rust decisions.
   Extend the model only for new generation or cancellation transitions.
2. Reuse [isolated trials](../dev/browser/README.md). Add independent creation
   and teardown observation with a positive control for a transient child.
   Pair static, blank, inline, transient and HTML-string attempts with
   refusals. An observer that loses the control cannot certify prevention.
   Test failed policy installation, navigation, renderer loss and reload.
3. Require a reviewed argument covering creation paths on the pinned engine,
   including how new engine versions invalidate evidence. Polling, a callback
   after creation and finite negative probes alone cannot close containment.
   Keep execution disabled if coverage or resource ownership remains unknown.
4. Only then connect the no-domain adapter to the existing inspector. Compare
   an unchanged signed showcase build with Paja memory mode on shared visible
   behavior. Opening local HTML in Paja cannot establish signed identity
   equivalence. Qualify optional shell next, then each requested operation.
