# Komori handoff

Keep WebKitGTK at [measured Kehto parity](CONTAINMENT.md#development-decision)
under the [C9 isolation decision](CONTAINMENT.md#c9-decision). The milestone
is the [offline author workflow](PRODUCT.md#3-first-useful-workflow) on
Debian/KDE Wayland. Use [verification results](VERIFICATION.md) to choose
the first unmet outcome. This roadmap grants no implementation or release authority.

Keep arbitrary execution disabled until independent prevention and cleanup
review. Keep public relays, a daemon, signing, publication, a shared task
selector and a second engine outside the milestone. A blocked network
operation leaves offline work available. Use [one issue at the owner](../CONTRIBUTING.md#applecider-feedback)
for a concrete cross-project fix.

## Product roadmap

Recheck affected [U0–U2 controls](#u0-independently-review-architecture-and-verification)
when their inputs change. C numbers record containment investigations within U3.
Use the [delivery matrix](DELIVERY.md#product-cases) for product acceptance.

### U3. Real WebKitGTK execution

Use one GTK4 adapter. Keep native decisions separate from frame messages.
Require the [launch contract](PROTOCOL.md#first-launch-profile) before
admitting untrusted content. Observe containment independently of the page
and outer lab. Record the effective engine version and settings. Block launch
when enforcement is unproven.

| Work | Input | Success | Refusal and cleanup | Status and limits |
|---|---|---|---|---|
| Parser timing and binding | Original signed local pair with no required domains. Compare normal module timing with the delayed [C8 control](CONTAINMENT.md#c8-decision). | Verify exact bytes, bind one document and port to a fresh Rust generation, observe module timing. | Reproduce reference admission failures before execution. On replacement, close the port and observe release. | Fixed prepared builds in the [lab](../dev/browser/README.md#offline-author-trial). Optional shell has a separate U5 gate. |
| Loss and retirement | Healthy, slow, closed, silent and revoked peers with a pending result and an independent sibling. Kill the renderer and suspend scheduling separately. | Drive deadlines from Rust and measure cancellation latency under pending work. Fresh authorization delivers and the eligible sibling progresses. | Retire on direct loss. Use deadlines for silence. Observe explicit close, zero stale callbacks and child removal. | Fixed interruption and replacement trials exist. [Full port retirement](PROTOCOL.md#port-retirement) and product-owned cleanup remain open. The lab's 650 ms threshold sets no product deadline. No implicit heartbeat, authority renewal or privileged idle session. |
| Prevention and limits | Guarded inputs, unlocked child controls, storage across restart, external I/O and process-tree resource controls. | Distinguish prevention, detection and outer isolation. Observe effects at the engine and OS boundaries. | Preserve unobserved cases and counterexamples. Require cleanup under loss, suspension and resource exhaustion. | [Coverage inventory](CONTAINMENT.md#c1-coverage-inventory) covers named cases. General prevention, external effects, storage isolation, process-tree limits and cleanup remain open. |

Continue prevention research alongside isolated integration. Keep the
[Kehto comparison](KEHTO.md) and [upstream opportunities](UPSTREAM.md)
tied to reproducible controls.

### U4. Native author workflow

Use trusted GTK controls with Relm4. Follow the [design principles](DESIGN.md)
and [Aurora Black study](VISUAL_DESIGN.md) within the execution gates.

| Work | Input | Success | Refusal and cleanup | Status and limits |
|---|---|---|---|---|
| Offline inspection | Signed manifest and HTML, or a bare address with its local recording. Include required and optional domain declarations. | Inspect identity and domain availability. Compare exact selections across reload or replay with keyboard, focus and scaling checks. | Check changed bytes, unavailable required domains, chooser cancellation, duplicate rollback and shutdown with pending work. Restart with empty transient state. | [Read-only inspector](../desktop/) and virtual KWin observations exist. Physical input, readable layout, document portal mounts and kernel-blocked reads remain open. |
| Prepared preview and retry | Same pinned pair before and after byte replacement, renderer loss and deadline. | Show identity and bounded redacted decisions. Retry or reload into a fresh binding after cleanup. | A failed reload leaves no previous session. Observe close, quit and clean restart with pending work. | [Isolated author window](../dev/browser/README.md#integrated-author-window). Installed inspector execution stays disabled pending U3. |
| Trusted authority and shutdown | Verified build and scoped pending request with a live sibling. Exercise the [retired desktop obligations](DELIVERY.md#retired-desktop-coverage) under load. | Show identity, required and available domains, active grant and decision in native controls. | Deny or cancel, retire before shutdown and observe zero stale delivery. Test OS sleep, explicit suspension and compositor behavior separately. | Host test prompt review exists in the lab. Production grant controls and repeated stop during integrated shutdown remain open. |

## U5. Independent compatibility

Run an unchanged signed third-party pair under verified lab isolation and
compare equivalent behavior in a named Paja mode. An inlined or locally
signed fixture cannot close this case. Preserve the [canvas initialization
comparison](VERIFICATION.md#compatibility-comparison) when the adapter changes.
Broader behavior remains open. Separately test [optional shell](PROTOCOL.md#6-capability-policy)
absence, one-shot readiness and duplicate readiness. Readiness grants no
authority. Stop and describe the missing contract if no compatible build qualifies.

## U6. Controlled Applecider SDK read

Proceed independently of offline launch, on approved loopback only. Use
a test relay and a denied destination. Observe subscription, verified kind-0
result, scoped cache and source, rejection before contact, timeout, loss,
cancellation, last-driver shutdown and sibling progress. Distinguish an
empty result from a dropped insert followed by EOSE. Keep SDK observations
separate after the host stops on loss. Applecider owns verification and store
semantics. Preserve the [drop, sibling and driver checks](../dev/relay/)
across SDK changes. The trials grant no web relay access.

If blocked, submit the minimal public caller with one working control.
Use [paired replay](TESTING.md#sdk-replay) before adoption. Keep the old pin
until an independently reviewed commit is reachable and the normal locked
build passes.

## U7. Qualification

Measure individual paths early. Qualify the installed workflow after
integration on the named target. Compare optimized launch, visible startup,
reload, idle cost, whole-process memory and shutdown under matched conditions.
Include failed and incomplete runs. [Inspector measurements](VERIFICATION.md#installed-inspector)
cover read-only use. Follow [release limits](RELEASING.md) separately.
Tags and publication require explicit approval.

## Working toward Kakko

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

Keep [shared logic](ARCHITECTURE.md#growing-the-kakko-sdk) in this repo.
Require recurring external use, a compiling SDK example or CLI help, and
evidence of refusal, recovery and cleanup before promotion. Package extraction,
public SDK stability and release need separate decisions.

### Later platforms

Keep Linux first. Use a second port when a consumer needs it. Compare the
same signed inputs and lifecycle cases with independent observers for each
engine and OS. See [SDK extraction criteria](ARCHITECTURE.md#growing-the-kakko-sdk).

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

## Working rhythm

Assign one integrator per overlap. Give the acceptance author the caller contract and holdout cases. Give the builder the failing case. Ask a fresh reviewer to challenge one plausible escaped failure and the complete diff. Keep a single private checkpoint at interruption. Put results in the existing issue or PR, with exact revisions, commands, counts, outstanding gaps and next unmet behavior. No duplicate status ledger.
