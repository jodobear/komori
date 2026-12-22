# Offline launch assurance

C0 through C8 cover controlled experiments only. Keep the [inspector](../desktop/)
unable to run author code. The [launch requirements](PROTOCOL.md#first-launch-profile)
apply even if the development host or author requests fewer checks.

## Development decision

Keep WebKitGTK 6, GTK4 and Relm4. Match [pinned Kehto behavior](KEHTO.md#child-context-parity)
first. Improve local enforcement and measure the remaining gaps. Investigate
unconditional guarantees separately. This decision supersedes earlier
instructions to wait for a universal guarantee before isolated integration.

For child handling, retain the five guarded refusals and unlocked controls,
revocation at hello, load, port input and deferred release, plus one delivery
on two clean release attempts. Require independent observation and cleanup.
Compare other behavior separately against the same reference mode and inputs.
Missing evidence stays open. A regression blocks the affected path.

Continue isolated Rust session, desktop and compatibility trials without
waiting for a universal allocation veto. Keep the C8 timing difference visible.
Report what the adapter prevents, what it detects after creation, what the
outer lab enforces and what the observer can miss. Never credit an observed
child as prevention. Retire on detection and reject stale effects.

C0 remains the stronger assurance target. Keep the production inspector
read-only pending independent prevention and cleanup review. Changing trust,
permissions, supported artifacts or engine still requires explicit approval.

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
bounds what Komori can infer. The [WebKit signal](https://webkitgtk.org/reference/webkitgtk-web-process-extension/stable/signal.ScriptWorld.window-object-cleared.html)
reports JavaScript window initialization. It supplies no allocation veto or
proof that all allocations emit a signal.

## C2. Launch and callback order

[Lean](../proofs/lean/README.md) checks arbitrary finite histories of one slot.
Each accepted callback requires verified installation, launch and first script,
in that order, within the same generation. Invalidation excludes all older
tags forever. A fresh generation can still complete the sequence.
The host must serialize decisions, tag callbacks immutably, filter obsolete
loss notifications and advance generations without reuse. The model assumes
a truthful installation report and complete mediation of execution. It cannot
supply those facts. A hello alone establishes neither.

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

## C4. Experimental adapter

[Run the matrix](../dev/browser/README.md#guarded-fixtures) with ephemeral
WebKitGTK 2.54.3. [Preparation](../dev/browser/prepare.mjs) accepts one fixed
signed input. It calls the pinned Kehto preparation code with no domains.
The harness replaces the one known classic script with a gate. It samples
the first CSP declaration, empty namespace, absence of selected globals,
the default Trusted Types policy and two locked factories. It inserts the
instrumented script only on success. No general HTML rewrite or independent
attestation of all locks follows from these samples.

[Host](../dev/browser/guarded.html) checks source and opaque origin. It counts
the first-script message separately from the native frame's script-entry event.
Each lab listener emits a constant label and its own frame ID. It exposes no
host command. The fixed script generates those events. Other code could fake
them. The control profile disables both nested-context and resource-hint locks.
This comparison cannot isolate the contribution of either lock alone.

## C5. Decision

**Keep arbitrary execution disabled.** Default preparation refused all five
named child cases. Each unlocked counterpart produced a third native window.
Immediate removal left zero children at the parent sample. A missing prelude
and a partial install both stopped the script. The partial case still delivered
a port. A fresh generation worked after refusal. These are results for the
fixed adapter only. Separate renderer death, suspension and silent port trials
cannot establish cleanup in a combined guarded session.

Before enabling author code, account for every allowed creation and navigation
path on the selected engine. Require evidence that enforcement applies before
allocation and survives failed installation. Review coverage again on version
changes. Test actual adapter cancellation, stale callbacks, rejected handoffs,
resource ownership, repeated replacement and process loss with independent
observers. Compare the same signed build with Paja once these checks pass.
No change to the no-child rule.

## C6 plan

Can the supported engine and bootstrap enforce
the [launch contract](PROTOCOL.md#first-launch-profile) for an unchanged
signed build? Keep the inspector read-only. Start with an isolated, no-domain
adapter and independent tests. No production Run action follows from this plan.

### 1. Establish prevention before expanding the adapter

Use the [inventory](#c1-coverage-inventory) as the checklist. For each row
record the exact engine build, effective settings, enforcement point, when
it acts, what it covers and what the independent observer can miss. Separate
the one permitted document from any descendant, a new top-level window and
a navigation of an existing document.

Require a supported mechanism or a reviewable argument that every permitted
path reaches a mandatory check before the forbidden effect. Cover initial
parsing, subsequent document changes, new realms and document replacement.
An unknown path leaves the row open. [CSP frame-src](https://www.w3.org/TR/CSP3/#directive-frame-src)
restricts loads. A blocked request cannot prove no window existed. Keep the
transient positive control even if every parent sample reads zero.

If this argument fails, document the exact missing guarantee and keep
execution off. Seek a supported [upstream capability](UPSTREAM.md) first.
Reopen engine selection only by separate decision. Do not silently narrow
the artifact contract, weaken the no-child rule or take on a permanent fork.

### 2. Prove installation and binding on the same document

Define acceptance before writing adapter code. Use a compatible signed input
with no test edits to its author script. Verify the original bytes, preserve
them separately and apply only the [required bootstrap](PROTOCOL.md#first-launch-profile).
Bind trusted evidence to the exact build, frame, document generation and
policy version. Show that execution stays held until installation succeeds.
A host log saying it requested installation, a page marker and a valid hello
are each insufficient. If the adapter cannot hold execution or establish
effective policy independently, refuse launch.

Keep the C5 diagnostics confined to the lab. [The fixture host](../dev/browser/guarded.html)
accepts extra window messages for script and verdict observations. The real
adapter must retire on a second message from the bound frame. Observe the
handoff outside the document. Require one expected source, one valid hello
and one transferred port. Exercise missing, malformed, duplicate, wrong-source
and stale handoffs. Close rejected transfers, never replace a binding and
keep an unrelated live session intact. No shell readiness or domain traffic.

### 3. Verify effects and retirement together

- Check network, filesystem, device, storage and native effects outside the
  page. For each observer require a known permitted control it can see,
  a denied operation and a broken-observer test. Use only disposable local
  resources. Verify fresh storage on reopen. The outer lab sandbox can mask
  missing application controls. Attribute each denial to its actual owner.
- Hold work across reload, cancellation, renderer loss and suspension in
  the same guarded session. Compare actual host decisions with the
  [ordering model](#c2-launch-and-callback-order). Invalidate before
  cancellation. Require zero late effects, one close per acquired host port,
  no retained listener or pending decision, continuing sibling progress and
  a fresh same-build launch. Check repeated shutdown against the original
  deadline. Require application-owned cleanup before supervisor intervention.
- Pair a responsive peer with slow, silent and closed peers. Drive deadlines
  in Rust while the renderer cannot run. Follow [port retirement](PROTOCOL.md#port-retirement).
  Preserve the distinction between an observed closure and a timeout.

### 4. Review the decision

Keep the [16 paired and lifecycle cases](../dev/browser/README.md#guarded-fixtures)
as regressions. For new cases preserve failures and nearest successes. Bind
evidence to the tested revision and runtime. Challenge missing cases, wrong
refusals, premature release, stale evidence and absent observers. Require a
fresh reviewer to reconcile each inventory row against the running adapter,
including [resource limits](ARCHITECTURE.md#5-security-model) and
[shutdown](DELIVERY.md#desktop-isolation-and-shutdown).
Recheck affected rows on any engine, bootstrap or policy change.

One unaccounted path or missing observation blocks execution. Independent
lifecycle work can continue on fixed fixtures. Only a positive review of
all rows permits proposing no-domain integration. Third-party comparison,
optional shell and relay support retain [separate gates](HANDOFF.md#u5-independent-compatibility).

## C6 decision

**Withhold integration.** The reviewed contracts do not establish a
mandatory pre-creation check for every descendant or a trusted way to hold
author execution until installation succeeds in that document. No new
failure of Kehto's default guards follows from this finding. Keep the
inspector separate from the fixed lab. Pursue the [embedding questions](UPSTREAM.md#webkitgtk-embedding)
before changing engines or considering a fork.

### Scope of the evidence

All rows below refer to Debian amd64 `libwebkitgtk-6.0-4` version
`2.54.3-1~deb13u1`, ephemeral network session, WebRTC and media stream
disabled, permission requests denied, private KWin Wayland and loopback only.
The [launcher](../dev/browser/trial.py) binds the library hash, settings,
fixture, preparation, observer and revision to each run. Check the matching
WebKitGTK 6 introspection files when repeating this review.

| C1 obligation | C6 evidence and disposition |
|---|---|
| Original bytes and eligibility | Rust checks signature and bytes before preparation. Kehto inserts its head before the independent fixture's attributed html tag. The authored module remains intact. Module execution and unchanged third-party behavior remain unobserved |
| Host policy | Parent observes a blocked frame load before assignment. Server sees the permitted control and no forbidden GET. This cannot attest all policy installation failures |
| Initial markup | Kehto scans before insertion. The fixed static refusal remains covered. Parser equivalence remains open |
| Dynamic creation | C5 pairs still apply. A parent sample can miss a transient child. No mandatory veto established for all creation paths across realms |
| Installation before first script | Document-start injection specifies placement. No trusted result holds execution on failed installation. C5 markers and C6 handoff cannot discharge the Lean assumption |
| Binding | [Thirteen controls](../dev/browser/README.md#binding-and-process-ownership) cover real window transfers, rejected ports and generation order. Native observation counts ports. Host instrumentation supplies identity, close and removal evidence. No independent proof of payload validity, author execution or port lifetime |
| Storage, I/O and devices | The loopback witness sees requests and cookies. Permission settings and the original storage trial cover selected operations. No full filesystem, device, persistent storage or native effect observation. The outer namespace also restricts I/O |
| Navigation and extra windows | Policy decisions can reject requested new-page and new-window actions. Coverage of all document replacements and allocation remains unestablished |
| Replacement | The test host invalidates old slots before closing ports. Held transfers and local Promise completions distinguish stale, fresh and sibling progress. No Rust domain dispatch or implementation equivalence |
| Loss and suspension | Rust test timer expires while the renderer is stopped. Separate termination run requires GTK loss notification. Both begin with a bound frame and pending host request. No port-level retirement observation after loss or proof of indefinite suspension cleanup |
| Lifetime | Rust test owner waits for GTK and adopted helpers. The outer supervisor must adopt none. No application integration, leak bound, listener census or proof of resource stability under repeated use |

### Contract review and next decision

In `WebKit-6.0.gir`, review `PolicyDecisionType` and `WebView::decide-policy`
for navigation decisions, `UserScriptInjectionTime` and
`UserContentManager.add_script` for insertion. In
`WebKitWebProcessExtension-6.0.gir`, compare `WebPage::send-request` with
[window-object-cleared](https://webkitgtk.org/reference/webkitgtk-web-process-extension/stable/signal.ScriptWorld.window-object-cleared.html).
A request cancellation and a notification about an existing JavaScript window
cover different operations. Neither documents a universal allocation guard.
[Kehto also bounds its enumeration](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/docs/policies/NIP-5D-CONFORMANCE.md#L250-L268).

The original binding experiment read `contentWindow` immediately after
insertion. The observer recorded two window initializations for one frame
ID. Resolve the sender at message arrival instead. Preserve duplicate
rejection. Two initializations alone cannot establish a second child.

For reconsideration, first identify a supported enforcement point with
explicit scope and failure semantics. Map it back to each open row, require
positive and denied controls and challenge the observer independently.
Do not infer permission to run from the number of passing fixtures.

## C7 decision

**Kehto parity for four observed child checks in the lab. Keep the inspector
read-only.** Start with this local comparison. Improving the evidence needs
no upstream change, engine migration or permanent patch.

The [pinned draft](https://github.com/nostr-protocol/nips/blob/c56ab13d448b9995db58885813e9901569a96218/5D.md#L92)
prohibits napplets from creating children. Shells must treat an observed
child as replacement and should prevent creation. Komori retains the
[C0 requirement](#c0-trust-and-failure-contract) that even transient
children never exist. The [Kehto comparison](KEHTO.md#child-context-parity)
qualifies specific outcomes. No universal veto follows from those outcomes.

### What changed since C6

| Question | Evidence | Limit |
|---|---|---|
| Do observed children revoke the binding? | Pinned Kehto transport with synthetic peers and a separate Komori host on WebKitGTK agree at hello, load, port input and deferred release. Clean held work completes. | The lab deliberately permits persistent children in disposable peers. An unobserved transient child still escapes sampling. |
| Can we hold a module until installation? | [Staging](../dev/browser/README.md#staged-module) removes one known module before parsing. A window-local gate compares installed methods with originals. Missing bootstrap, either disabled lock and one failed method installation with a valid hello refuse entry. | The fixture has one known script. The lab adds diagnostics, changes scheduling and trusts its extension and bootstrap. No general parser, independent author-code monitor or proof of the behavior of every installed method. |
| Does revocation survive recovery? | One held callback is retried after replacement. The old generation stays retired. A new local callback progresses. [Lean](../proofs/lean/README.md#observed-children) proves the modeled rule. | No Rust domain execution. The model assumes truthful observations. |
| What can an author see? | The [Relm4 demo](../dev/browser/README.md#isolated-relm4-demo) shows a signed fixture with the original module body, real frame replacement and retirement. | Automated test client, separate from staging and from the inspector. Visible markup alone cannot show that a module executed. |
| Does cleanup repeat? | Eight consecutive generations in one view require distinct native window identities, matching wrapper releases, endpoint closes and frame removals. The owner checks process teardown. | No general memory bound, listener census or proof of cleanup under indefinite suspension. |

### Next acceptance decision

Use one signed, independently authored input to combine installation, binding
and visible reload without a diagnostic protocol. Require unchanged module
semantics and an independent execution witness. Close the C6 inventory for
the selected engine and allowed artifact contract, including storage,
navigation, external effects and bounded cleanup. Keep detecting observed
children even where prevention should already apply. Refuse uncertain
coverage. Any change to accepted artifacts or the no-child rule needs an
explicit product decision.

## C8 decision

**Keep general execution disabled.** The [author trial](../dev/browser/README.md#offline-author-trial)
combines the C7 controls on WebKitGTK 2.54.3 for one locally signed
[napplet/web fixture](../dev/admission/). The lab inlined the independent
module before signing. This cannot qualify a
third-party release or change the allowed artifact contract.

| C6 question | Observation and limit |
|---|---|
| Installation and binding | The verified input stays separate. Only Kehto's bootstrap parses as executable code. After load and one authenticated hello the fixed parent can consume the current frame's gate once. A missing bootstrap times out. Either missing lock group or a locked original method refuses even with a valid transfer. These checks cover selected methods in this document. |
| Execution | JavaScriptCore reports the module caller at the conditional storage lookup. The extension checks the script text at that read. The inert control has the same heading and handoff with zero reads. The empty namespace short-circuits the fixture's only conditional. Dynamic insertion after load changes scheduling. This module has no timing dependency. No claim about other modules, completion after arbitrary instructions or an uninstrumented engine. |
| Children and navigation | The installed factory throws before it returns an iframe. The parent keeps C7's live child checks. Another native window fails the run. GTK refuses a parent navigation and the server sees no corresponding request. The initial document and both srcdocs load. Neither decision signals nor window notifications establish a universal veto before allocation. Keep the transient counterexample. |
| Storage and external effects | The parent starts with empty local and session storage and can write both. Child writes throw SecurityError. Child cookie reads stay empty after a write. A connect-src violation precedes release. The server sees only the allowed requests and original control cookie. The private network allows loopback only. This misses persistence across real profiles, other stores, non-HTTP traffic, filesystem, devices and native effects. |
| Replacement and teardown | Invalidation, port close and removal precede a fresh frame. One held local callback fails after reload. Two attempts on fresh work deliver once. Failed reload leaves no live slot. GTK and renderer resource samples, native wrapper releases, disconnect and owner reaping cover a bounded run. No NAP calls, memory ceiling, full listener count or combined loss and suspension claim. |

### Remaining acceptance

Before widening execution, establish a supported pre-creation check for
every allowed child path and prove it still holds during document replacement.
Require trusted installation and execution evidence for the supported script
semantics. Keep the [C1 inventory](#c1-coverage-inventory) open for all
unobserved effects, resource bounds and cleanup during loss or suspension.
Keep the inspector read-only until those checks pass.

## C9 decision

**Unconditional guarantees remain unproven.** Independent review
of matching Debian WebKitGTK 2.54.3 GIR contracts found no supported universal
pre-creation veto or installation-success hold. This establishes missing
guarantees, not impossibility of every future adapter. Inspector stays read-only.

| Contract reviewed | Supported observation and remaining gap |
|---|---|
| `PolicyDecisionType`, `WebView::decide-policy` | Decisions precede page navigation or new-window requests. No documented mandatory check before every descendant allocation, including blank contexts and replacement. Unresolved decisions default to use on final release; refusal requires an explicit ignore. |
| `WebView::create` | Requests a new WebView. No universal descendant allocation contract. |
| `ScriptWorld::window-object-cleared` | Notification after window clearing; returns void. Installation point, no creation veto. |
| `WebPage::send-request` | Cancels resource loads. No allocation veto or author-execution hold. |
| `UserScriptInjectionTime.START`, `UserContentManager.add_script` | Specifies insertion placement. No success acknowledgement that holds all author execution on failed installation. |

C8 still releases one known module **after load**. The gate requires
`document.readyState === 'complete'`, then dynamically appends the original
module text. Text preservation does not preserve parser/module scheduling.
The fixed module has no timing dependency. Arbitrary compatible signed builds
cannot inherit that conclusion.

On local implementation head `00cd50f`, independent transport and transient
trials passed with immediate receipt replay. Transport recorded two native
windows; transient recorded three while parent sampled zero children.
`transport --disable-observer` refused with
`transport or containment observation mismatch`. Reproduce with the
[existing isolated commands](../dev/browser/README.md#native-frame-controls).
These controls preserve the sampling counterexample. They establish no new
failure of enabled Kehto guards. The outer supervisor adopted helpers in
these original trials; no application-owned cleanup credit follows.

Continue [isolated development](#development-decision). Revisit the universal claim only
with supported pre-creation coverage and failure semantics, including
replacement, plus trusted installation before author code under existing
execution semantics. Existing [upstream capability question](UPSTREAM.md#webkitgtk-embedding)
remains unfiled. Engine changes, artifact restrictions, relaxed no-child rules
or a maintained fork need separate approval.

At C9, restart, external effects, resource limits, combined loss and
suspension, Paja compatibility and matched performance were still open.
[Later trials](VERIFICATION.md#isolated-execution-limits) cover specific
cases in isolation. Namespaces and whole-process limits belong to the lab.
Production enforcement and cleanup remain open.
