# Offline launch assurance

C0 through C5 cover controlled experiments only. Keep the [inspector](../desktop/)
unable to run author code. The [launch requirements](PROTOCOL.md#first-launch-profile)
apply even if the development host or author requests fewer checks.

## C0. Trust and failure contract

An author opens a signed local build. Show its identity and either a verified
no-domain session or a refusal. Trust the signature for provenance only. Treat
every document, script, message, callback and claimed time as untrusted. Trust
the installed host, engine, OS sandbox and reviewed bootstrap within the recorded
versions. Require a working observer before making an assurance claim. Compromise
of that trusted base, availability under arbitrary resource exhaustion and
identity resolution beyond the local pair remain outside this experiment.

The trusted host owns time, generation, permissions and effects. The adapter
owns one opaque script-only document, its port and teardown. Provisioning grants
nothing. Check policy before assignment and installation in that document
before the first author instruction. No child below the napplet may come into
existence, even briefly. No direct external I/O, native bridge, inherited
storage, device access, WebRTC, navigation or domain dispatch. The host must
refuse missing or uncertain enforcement. An observed violation retires the
generation and fails acceptance even when recovery succeeds.

Replace, cancel, expire, lose the renderer or fail installation and the old
generation becomes unusable. Invalidate before cancelling. Close each acquired
endpoint, remove the frame, release callbacks and reclaim resources exactly
once. Discard late decisions and held work. Opening the identical build requires
a fresh generation and independent installation. A sibling keeps its own
authority. Silence cannot prove closure. Keep privileged idle sessions disabled.

## C1. Coverage inventory

Scope each claim to its observer. Revisit this table on engine, bootstrap,
protocol, SDK or sandbox changes. Revalidate input hashes, effective settings,
positive controls and teardown on the changed build. An unsupported, skipped
or ambiguous observation leaves that row open.

| Contract | Enforcement owner | Required evidence and limit |
|---|---|---|
| Original bytes and domain eligibility | Rust admission, Applecider signature check | Signed success, changed byte, missing required and absent optional domain. Inspector and frozen fixtures only. No third-party execution claim. |
| Host policy before assignment | Adapter | Actual blocked request and allowed control, sandbox flags, private origin and effective settings. Test unavailable policy before assignment. A policy string alone is insufficient. |
| Initial markup | Kehto scan before assignment | Static refusal with host window only, paired positive child. Fixed input cannot establish general parser equivalence. |
| Dynamic creation and HTML parsing | Kehto realm locks, CSP, Trusted Types | Pair blank, inline, transient and HTML string trials with unlocked controls. Count windows outside the page. Inline stops at the element factory. No independent coverage of subsequent assignment or every parser and document API. |
| Bootstrap precedes author code | Adapter and child bootstrap | First-script witness, empty namespace, capability checks. Omitted and incomplete installation must both refuse. Fixed instrumentation cannot attest arbitrary code. |
| Single binding | Adapter and Rust generation | Expected frame, opaque origin, one hello and one port. Require rejected transfers closed, malformed and missing handoff retired and no dispatch or readiness traffic. Controlled transport alone covers only success. |
| Storage, I/O and devices | Engine sandbox, adapter and host policy | [Existing lab](../dev/browser/README.md) checks a blocked fetch, allowed control, local storage denial, permission handler and media settings. No complete system I/O, persistence or device audit. |
| Navigation and extra windows | Engine and adapter | Prevent unauthorized navigation and auxiliary browsing contexts. No general prevention evidence. An after-the-fact notification cannot satisfy this requirement. |
| Same-build replacement and recovery | Host generation, adapter | Hold old callbacks while replacing. Check fresh installation, close, removal and sibling progress. Separate [Rust histories](VERIFICATION.md) from browser evidence. |
| Process loss and suspension | Host deadline and supervisor | Terminate or pause actual renderer, observe pending work, bounded shutdown and clean reaping. Supervisor cleanup alone cannot qualify application cleanup. |
| Resource lifetime | Adapter, Rust and OS | Check listeners, subscriptions, ports, child ownership and memory after repeated replacement, crash and shutdown. Native wrapper disposal does not establish core destruction. |

[Kehto's preparation](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/shell/src/napplet-srcdoc.ts#L41-L50)
combines initial checks and early injection. Its [coverage statement](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/docs/policies/NIP-5D-CONFORMANCE.md#L250-L268)
bounds what Koodu can infer. The [WebKit signal](https://webkitgtk.org/reference/webkitgtk-web-process-extension/stable/signal.ScriptWorld.window-object-cleared.html)
reports JavaScript window initialization. It supplies no allocation veto or
proof that all allocations emit a signal.

## C3. Frozen experimental acceptance

Use the signed first-script fixture under the existing disposable supervisor.
Keep the original bytes separate. Test diagnostics and synthetic markup change
the lab document. Give it no services. Count the host, permitted document and
any extra native window. Require matching releases and separate evidence for
the first instruction. Pair ordinary launch and all five named child controls
with Kehto's default policy and the unlocked lab profile.

- Ordinary launch must produce one hello, one first-script observation,
  explicit close and removal. Repeat with a second fresh frame.
- Guarded static markup must stop before assignment. Dynamic cases must report
  the named refusal. Each unlocked child control must produce an extra native
  window. Immediate removal must leave zero at the final parent sample.
- Missing prelude must give no port or first instruction. Partial installation
  with a valid hello must still refuse, close the acquired port and remove the
  frame. Repeat with a successful second generation.
- Remove the observer, lose a marker, repeat a generation, change a count,
  omit cleanup or corrupt the transcript. Each must fail. Never count a
  refused launch as a successful transport control.
