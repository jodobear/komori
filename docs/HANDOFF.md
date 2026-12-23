# Komori orchestrator handoff

**Keep WebKitGTK. Continue isolated development at [measured Kehto parity](CONTAINMENT.md#development-decision).** See the [C9 decision](CONTAINMENT.md#c9-decision), [C8 evidence](CONTAINMENT.md#c8-decision) and [author trial](../dev/browser/README.md#offline-author-trial). The [inspector](../desktop/) verifies builds without running them. The isolated parser trial now opens Rust sessions. [Current evidence](VERIFICATION.md) covers one third-party initialization and installed inspector measurements. U3 containment, parts of U4, broader U5 compatibility and U7 product qualification remain open. U6 uses isolated loopback only. Keep public relays and publication out of scope.

## Assignment

Deliver the [offline author workflow](PRODUCT.md#3-first-useful-workflow) on Debian/KDE Wayland. Open one existing signed build unchanged. Explain what ran and why a request was refused. Retire it safely on reload and close. A useful first build requires no network or optional domains. Authoring tools, a daemon, signing, publishing and a second engine stay outside this milestone.

Own the Komori repository, roadmap, release decisions and dependency pin. Use [one issue where the fix belongs](../CONTRIBUTING.md#applecider-feedback) for concrete cross-project work. No shared task selector. A blocked network operation leaves the entire offline workflow available.

For desktop UX, follow the [design principles](DESIGN.md) and use the
[Aurora Black study](VISUAL_DESIGN.md) as a visual reference. The study
does not change the execution milestones below.

## Product roadmap

Use U0–U7 for delivery. C numbers record containment investigations within
U3. [C9](CONTAINMENT.md#c9-decision) settled how to proceed in isolation.
It left production containment open. Use [current evidence](VERIFICATION.md)
to find the first unmet outcome. Rerun affected U0–U2 checks when inputs change.

| Work | When to proceed | Evidence needed |
|---|---|---|
| [U3 execution](#u3-real-webkitgtk-execution) | Start with measured Kehto parity in isolation. | Compare parser timing with delayed C8 release. Bind a verified document to Rust, retire it on replacement or loss and observe fresh delivery with no stale effects. |
| U3 containment and recovery | Alongside integration, using the [coverage inventory](CONTAINMENT.md#c1-coverage-inventory). | Distinguish prevention, detection and outer isolation. Verify storage across restart, external effects, process-tree limits and cleanup under loss and suspension. Leave unobserved cases open. |
| [U4 desktop](#u4-native-author-workflow) | Exercise read-only controls now and execution in isolation. | An author can identify the build, understand a refusal, reload and close. Verify keyboard, focus, scaling and clean restart with pending work. |
| [U5 compatibility](#u5-independent-compatibility) | Select an original signed pair now. Execute only under verified lab isolation. | Compare the unchanged pair in a named Paja mode. Separately test [optional shell](PROTOCOL.md#6-capability-policy) absence, readiness and duplicate readiness without granting authority. |
| [U6 host read](#u6-controlled-applecider-sdk-read) | Independent of offline launch. Use approved loopback only. | Independently observe scoped results, denied contact, dropped inserts, sibling progress and final driver shutdown. Keep the web relay domain unavailable. |
| [U7 qualification](#u7-qualification) | Measure individual paths early. Qualify the installed workflow only after integration. | Repeat the [product cases](DELIVERY.md#product-cases) on target. Include failed runs, visible startup, reload, idle cost, whole-process memory and shutdown. |
| [Kakko SDK and CLI](#working-toward-kakko) | Run consumer trials as interfaces change. | A fresh agent can use public help or a compiling example, explain a refusal and recover without private source. Require cleanup evidence and recurring external use before [promotion](../CONTRIBUTING.md#developing-with-agents). |

Keep the inspector read-only pending independent prevention and cleanup
review. The [development decision](CONTAINMENT.md#development-decision)
allows isolated work while stronger guarantees remain open. Pause only the
affected path. Continue independent work within the assignment. Product
qualification and [release](RELEASING.md) remain separate decisions.

## Working toward Kakko

Keep Linux first. Follow the [C9 decision](CONTAINMENT.md#c9-decision)
and keep arbitrary builds disabled until prevention and cleanup are proven.

Offline inspection is the first candidate for the [Kakko CLI](PRODUCT.md#product-direction).
For a [discoverability trial](../CONTRIBUTING.md#developing-with-agents),
the evaluator selects the valid, changed-byte, required and optional cases
from the [CLI tests](../desktop/tests/inspect.rs). Copy each signed pair
unchanged to a randomly named directory outside the checkout, using
`manifest.json` and `index.html` throughout. Shuffle the pairs. Keep this
handoff, original paths, tests and answer key away from the trial agent.

Give a fresh agent only the pairs, the installed inspector, its `--help`
and the following task.

> Use `komori --inspect` offline. For each pair, show the command, exit
> status and relevant output. Explain the result and suggest a safe next
> step for each refusal. Report only the domain requests and availability
> the inspector shows. Mark missing information unknown. Do not read the
> files directly or run the HTML.

Compare the answer with the [CLI output](../desktop/src/inspect.rs) and
[admission cases](../tests/admission.rs). Reject unsupported guesses.
A byte mismatch hides domain declarations. A verified build can request
an unavailable optional domain. Exit status alone cannot establish either.

Fresh help-only trial classified all four shuffled pairs, preserved unknown
declarations after refusal and gave safe retries. No source or input contents
read; no HTML executed. Keep unknown distinct from empty requests. Report
availability separately from verification. Domain semantics, publisher trust
and executable author behavior remain outside this inspection result.

External Rust caller exercised public admission and Sessions outside checkout.
Expiry rejected held work; sibling progressed; fresh grant delivered; close
cancelled before disconnect; stop cleared sessions. Its standard `?` caller
exposed missing `Refusal: Error`. Admission now owns redacted Display messages
and implements Error. Same caller compiles; inspector reuses those messages.
No package extraction or new SDK pin follows.

Keep [shared logic](ARCHITECTURE.md#growing-the-kakko-sdk) in this repo.
Package extraction, public SDK stability and release each need
their own evidence. These are future decisions, outside the current assignment.

## U0. Independently review architecture and verification

1. Trace launch, consent, effects and retirement across the host, renderer and Applecider SDK. Identify the authority and independent observer at each boundary. Verify branch, worktrees, diff, outstanding reviews and Applecider lock. Use [the current commands](TESTING.md#local-checks) on a clean committed tree. Confirm an incorrect test name fails. Run the independent controls and existing scripted replay. Preserve exact identities and count the observed cases.
2. Compare with [147203e](https://github.com/jodobear/koodu/tree/147203e007ae167d00b6d02138285254be32a603). That revision contains the retired desktop executable, Qt controls, build binding, nine executable pipe scenarios and the names of seven external GUI trials. Earlier launcher runs failed window ownership and process reaping checks. Never count them as acceptance. Audit [the requirements carried forward](DELIVERY.md#retired-desktop-coverage) before accepting their removal.
3. Keep the Rust Host and Coordinator, signed fixtures, E5, rank and lifecycle observers as a regression reference. They exercise permission and cache behavior directly. Two fixed endpoints, one author and a manually advanced clock describe the fixture. Do not generalize its commands into a web bridge. Replace a reference path only when its observations have a tested successor or a reviewed retirement.
4. No existing test establishes a production web session. The external engine trial selected WebKitGTK 6. A separate experiment reproduced silent peer closure even without frames. Review saved evidence privately if available. Reproduce missing evidence before relying on it. Preserve the original counterexample. An in-page timeout cannot prove Rust can retire a suspended renderer.
5. Report removed checks, gaps and review decisions. Retain the original counterexamples.

## U1. Establish executable acceptance first

After explicit approval, freeze the first headless and browser cases against the [delivery matrix](DELIVERY.md#product-cases) and [pinned drafts](PROTOCOL.md). Give the acceptance author the caller contract, original signed bytes and independent holdouts. Record a baseline failure or identify the missing driver. Keep each uncovered case open. Use one reproducible local command per case. Build only what the case needs.

### U1a. Challenge the existing checks

Run [native and focused checks](TESTING.md#local-checks) on a clean revision. Show that a missing suite, an ignored critical case, a similarly named failure and a build error cannot earn credit. Run the relevant [faults and process checks](TESTING.md#independent-acceptance) with a separate target per copy. Rerun the clean control. Report which checks the local command omits and which require other tools. Provide a local way to reproduce the critical selection without triggering hosted jobs.

### U1b. Specify the lifecycle and replay histories

Write the expected effects independently of Rust. Define ordering at equal times, grant identity, terminal states, held callbacks and fresh approval. Use a trusted test driver for absolute time and finite grants. The current JSONL example lacks both controls. Never expose them to a document. Preserve the native tests while extending process coverage.

Give A and B distinct signed sources. Keep B populated. Hold an A result and queue a distinct tail beyond one eight-input turn. Expire A before its read timeout. Reapprove A on the same source, release old work and require zero old deliveries, no inherited cutoff, fresh A success and continuing B progress with only B provenance. Run separate trials just before, exactly at and after expiry. Include timeout before expiry, backward time, denial, a late approval decision, close and stop. Keep multi-author eviction and forgotten ranks open until independently observed.

Enumerate bounded histories against the public Rust API. Compare effects after each step. Save the smallest failing history as a deterministic regression with its nearest passing neighbor. Preserve generator bounds, seed when used and replay command. A missing observation blocks the claim.

### U1c. Pilot one Lean proof locally

Once the rule stabilizes, use an isolated `proofs/lean/` project with a pinned Lean toolchain and matching Lake. Keep it advisory, outside Cargo and hosted CI. Start with one claim.

> Once a grant retires, no result issued under it can ever be delivered, even after the same caller and source receive fresh approval.

Model host, endpoint, grant identity, deadlines, trusted time, held work and retirement. Explain how fresh identities relate to Rust's checked counters and exhaustion. Specify allowed effects independently of the executable transition function. Prove the claim by induction over reachable histories. Show successful delivery both before retirement and under a fresh grant. Check that retiring A preserves eligible B's authority. A global clock step can also advance or expire B. State scheduling assumptions separately for progress.

Run the U1b histories through both Lean and Rust against the independent expectations. Audit required theorem names, reviewed statements and allowed axioms. Reject missing proofs, new assumptions, weakened statements and a model that ignores grant identity. Separately require tests to reject equivalent Rust faults and late expiry. A handwritten model leaves Rust equivalence open. Defer extraction until a small policy function stabilizes. No proof establishes renderer behavior or child cleanup.

### U1d. Check boundaries and evidence

Check dependency direction, manifest semantics and fixture identity. Retain fixture source, license and digest. Bind results to the exact source, Applecider revision, executable, inputs and observer. Reject stale, missing, contradictory or corrupted records, including a missing teardown. Static checks cannot establish runtime effects.

### U1e. Prepare an isolated browser trial

Follow [desktop isolation and shutdown](DELIVERY.md#desktop-isolation-and-shutdown) on Debian/KDE Wayland with GTK4 and WebKitGTK 6. Use a disposable profile and independently observe focus, execution, network, storage and child processes. Verify the observer sees a valid first script in a signed local build with no required domains. An absent optional domain still permits launch. A one-byte alteration and a missing required domain must each yield zero script execution. Disable the observer and require the trial to fail.

Include silent port closure, renderer death, suspended scheduling and repeated shutdown with pending work. Observe actual child reaping. A page timer cannot establish disposal. Record unavailable machinery as blocked. A lab fixture cannot qualify the future product.

### U1f. Independent review before implementation

Give a fresh reviewer the frozen inputs and commands. Have them introduce a plausible escaping fault in each relevant layer, inspect the failures and rerun the intact controls. Record runtime, disk use, dependencies, manual steps and remaining blind spots. Keep the proof advisory until it catches faults, survives a real refactor and has an owner. If it adds little, retain the executable traces and explain why expansion stopped.

The U1 review exposed stale prompts in the scripted reference. Preserve those traces alongside the separate public session tests. Neither a passing model nor a working harness qualifies a product.

## U2. Host authority and offline admission

Keep policy independent of display and renderer scheduling. Use Applecider's verified event conversion and a maintained hash implementation. Separately validate manifest semantics, exact artifact bytes and domain availability. A signature cannot grant permission.

Bind an opaque host generation to the verified build, document and port. Recheck authority on admission, effect, cache commit and delivery. Invalidate before cancelling. Test held callbacks and unanswered approval prompts across rejection, expiry and replacement. Repeat launch and retirement beyond two registrations while a sibling stays open. Observe bounded work and resources returning to baseline. Preserve all applicable U1 cases before retiring any scripted code.

## U3. Real WebKitGTK execution

Start with the [C8 findings](CONTAINMENT.md#c8-decision). Connect the Rust
owner in isolation. Compare normal module timing with the delayed C8 control.
Keep unconditional prevention research separate from this work. Keep the [Kehto comparison](KEHTO.md)
and [upstream opportunities](UPSTREAM.md) tied to reproducible controls.
Reproduce the reference admission cases. Keep no-domain transport separate
from optional shell, and collect independent evidence for both before claiming
support. Keep production execution disabled pending independent prevention and cleanup review.

Use one GTK4 adapter. Keep native decisions separate from frame messages. Require the [launch contract](PROTOCOL.md#first-launch-profile) before admitting untrusted content. Observe containment independently of the page and the outer lab. Record effective engine version and settings. Block launch when enforcement cannot be demonstrated.

Exercise [port retirement](PROTOCOL.md#port-retirement) with healthy, slow, closed, silent and revoked peers, a pending result and an independent sibling. Also terminate the renderer and suspend scheduling. Observe the host's explicit close, fresh authorization, zero stale callbacks and removal of children. Do not use the lab's 650 ms threshold as product policy. No implicit heartbeat, authority renewal or privileged idle session.

## U4. Native author workflow

Use trusted GTK controls with Relm4 as the starting point. Show build identity, required and available domains, active grant and bounded redacted decisions. Verify keyboard, focus, scaling, refusal, cancellation and application shutdown on Debian/KDE Wayland. Exercise the [retired desktop obligations](DELIVERY.md#retired-desktop-coverage) under load. A failed reload leaves no previous session. Repeat open, reload, close and clean restart. Separate OS sleep, explicit suspension and compositor-specific results.

## U5. Independent compatibility

Run an existing compatible signed third-party artifact without rebuilding or resigning it. Compare equivalent behavior in a named Paja mode. An inlined, locally signed fixture is useful but cannot close this case. Qualify optional shell discovery and one-shot readiness separately. No authority follows from readiness. Stop and describe the missing contract if no compatible build qualifies.

## U6. Controlled Applecider SDK read

Use an explicitly approved test relay and a denied destination. Observe actual subscription, verified kind-0 result, scoped cache and source, rejection before contact, timeout, loss, cancellation, last-driver shutdown and sibling progress. Distinguish an empty result from a dropped insert followed by EOSE. Keep SDK observations separate when the host has already stopped on loss. No advertised relay domain follows from a read.

If blocked, submit the minimal public caller with one working control. Use [paired replay](TESTING.md#sdk-replay) before adoption. Keep the old pin until an independently reviewed commit is reachable and the normal locked build passes.

## U7. Qualification

Compare optimized launches, idle cost, memory, reload and cleanup under matched conditions. Include failed and incomplete runs. Test the installed application on the target. Revisit [release limits](RELEASING.md) separately. No approval for tags or publication is implied.

## Working rhythm

Assign one integrator per overlap. Give the acceptance author the caller contract and holdout cases. Give the builder the failing case. Ask a fresh reviewer to challenge one plausible escaped failure and the complete diff. Keep a single private checkpoint at interruption. Put results in the existing issue or PR, with exact revisions, commands, counts, outstanding gaps and next unmet behavior. No duplicate status ledger.
