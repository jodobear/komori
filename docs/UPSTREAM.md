# Upstream contribution opportunities

Keep reproducible findings and specific requests here until ready to approach
the owner. Recheck the current upstream revision and search existing work
first. Once filed, replace the note with a link to the
[owning issue](../CONTRIBUTING.md#applecider-feedback). Keep raw sessions and
sensitive reports private. No new dependency or protocol pin follows.

## Kehto browser admission

**Reproduced on the [pinned implementation](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/shell/src/browser-admission.ts#L128-L180).**
Run `dev/check-kehto "$KEHTO_WEB"` with the [reference setup](TESTING.md#kehto-reference).
The [registry trial](../dev/kehto/registry.mjs) holds admission, aborts,
then resolves the decision as admitted. No commit occurs. The original
entry disappears but one invalidation listener survives. Normal retirement
and same-window replacement release their listeners. The passing command
currently confirms this counterexample. Full Paja impact remains unknown.

Offer the cancellation regression and a cleanup fix if still present.
Require zero listeners after settlement, no stale commit, no double release
and unchanged sibling and replacement registrations. After an upstream fix,
review the changed trace before updating Komori's expectation.

## WebKitGTK embedding

**Capability question.** Can an embedder permit one sandboxed document and
prevent all descendants before creation, including short-lived children?
Ask for the supported enforcement point, coverage and version guarantees
for the gap in the [C6 review](CONTAINMENT.md#c6-decision).
The reviewed Debian 2.54.3 build documents policy decisions for new-page
navigation and new-window requests. Ask separately whether the embedder
can hold author execution in the same document until installation succeeds
and refuse a failed install without releasing any author code. This is an API
question. The [window signal](https://webkitgtk.org/reference/webkitgtk-web-process-extension/stable/signal.ScriptWorld.window-object-cleared.html)
observes a JavaScript window. Its contract supplies no creation veto.

Use [transport and transient controls](../dev/browser/README.md#native-frame-controls)
on WebKitGTK 2.54.3. Transport shows two windows. The unguarded transient
case shows three while the parent samples zero children. Keep the successful
guarded comparison alongside it. Offer a minimal regression for any supported
policy. Require the direct document to work while the engine prevents the
extra context. These observations alone establish no WebKit defect.

## Web transport draft

**Clarification for the [NIP-5D draft](PROTOCOL.md#4-source-and-version-policy).**
Run `python3 -B dev/browser/trial.py ports` with the [isolated setup](../dev/browser/README.md).
All four peers reply initially. Both the immediate and delayed controls
reply again.
Closed and silent peers produce no distinguishing event over three seconds
on the tested build. The observation interval is not a protocol deadline.

If the ambiguity remains, propose wording and a conformance case separating
explicit host teardown, observed loss and overdue work. Require retirement
on direct signals and preserve [the limits of silence](PROTOCOL.md#port-retirement).
Do not infer the instant of remote close or add a heartbeat to the pinned wire format.

## Applecider

Track [typed address decoding](https://github.com/jodobear/applecider/issues/141),
[original event byte counts](https://github.com/jodobear/applecider/issues/142)
and [typed WebSocket size errors](https://github.com/jodobear/applecider/issues/143)
upstream. The pinned transport reports an oversized message as a generic
read error. Keep route policy and size limits in Komori. Use
[paired replay](TESTING.md#sdk-replay) before adopting an SDK change.

## Kehto installation reporting

Potential contribution for the [pinned realm locks](https://github.com/kehto/web/blob/cce65053597a0145130761c2a3689e3a4649d55d/packages/shell/src/napplet-realm-lock.ts#L222-L229).
The C7 fixed [partial installation trial](../dev/browser/README.md#staged-module)
simulates an unavailable method replacement. A hello still arrives. Komori's
first descriptor check mistook a read-only original for a successful change.
The corrected gate compares method identities and refuses this trial.
This injected condition establishes no failure on a normal browser install.

Discuss a way for strict consumers to distinguish complete installation from
partial hardening before releasing author code. Pair the unavailable-method
case with normal launch and require prevention of early execution, explicit
cleanup and fresh retry. Keep this question separate from the registry issue.
