# Local verification and remaining acceptance

## What runs

- U2. [Admission](../src/admission.rs) checks a signed manifest up to 64 KiB and exact UTF-8 HTML up to 4 MiB. [Sessions](../src/sessions.rs) owns up to eight verified documents. Each approval covers one native kind-0 scope, one live read at a time and eight input attempts across that grant. Missing authority denies access. [Public tests](../tests/sessions.rs) exercise repeated retirement, stale prompts, held work and cancellation across deadlines. No document can call the trusted API.
- U3. [Transport and nested-context trials](../dev/browser/README.md) use a fixed private probe. The unguarded transient child disappeared before the parent sampled it on WebKitGTK 2.54.3. The [C5 experiment](CONTAINMENT.md#c5-decision) paired five guarded refusals with five observed child windows in unlocked controls. The [C6 trials](../dev/browser/README.md#binding-and-process-ownership) exercise real transfers and a separate Rust test owner. The [C7 lab](CONTAINMENT.md#c7-decision) adds observed child revocation, staged release and a separate rendered demo. The [C8 trial](CONTAINMENT.md#c8-decision) combines native reload with a per-window read witness. [Coverage limits](CONTAINMENT.md#c6-decision) still exclude production launch, renderer resource bounds, arbitrary-content containment and product-owned helper reaping.
- U4. The [native inspector](../desktop/) accepts local paths or requests both files through the desktop portal. The [private picker trial](../dev/picker.py) drives the real inspector through a scripted portal and checks file opens, reported identity and request closure. Test the installed KDE chooser separately. The six-entry decision history excludes payloads. No privileged session exists. External verification of keyboard routing, readable layout at scale and cancellation under load remains open.
- U5. The pinned napplet/web showcase includes direct hash releases of Freeze Frame Response, Stick Brawl and Poly Dogfight. Original signed pairs passed offline inspection. Keep browser execution and Paja runtime-pointer memory mode comparison open. Never rebuild or resign a compatibility input.
- U6. [Isolated relay checks](../dev/relay/) exercise a local WebSocket subscription, scoped results, dropped inserts at EOSE, cancellation after sibling progress and driver shutdown. The client and witness use the same process. No web relay API or permission to contact a public destination follows.
- U7. The [isolated desktop check](../dev/desktop.py) observes the installed inspector. Mapping a focused window does not establish paint or interaction. Full launch, resource and release qualification require a contained application.

## Local gate

Use the [testing environment](TESTING.md#local-checks) and a clean Git checkout.
Set an absolute CARGO_TARGET_DIR per checkout. Keep TMPDIR outside source.
Use CARGO_PROFILE_DEV_DEBUG=0 and CARGO_PROFILE_TEST_DEBUG=0 to limit disk use.

```sh
dev/check-u1
python3 dev/admission/check.py required
python3 dev/run-histories.py --case equal
python3 dev/run-histories.py --case cutoff
python3 dev/run-histories.py --case new-prompt
```

[check-u1](../dev/check-u1) runs native and exact selection checks, the SDK
and dependency boundary, [13 frozen admission cases](../dev/admission/),
history comparison, corrupted evidence controls, E5, conflicting ranks, lifecycle
replay and synthetic controls. To reproduce one [CI job](../.github/workflows/grant-contract.yml),
run `dev/check-u1 controls` for synthetic browser, grant and headless checks or
`dev/check-u1 runtime` for the rest, including three exact retention tests.
The default runs both selections offline. Populate an empty cache first with
`env -u CARGO_NET_OFFLINE cargo +1.100.1 fetch --locked`.

[Local CI](TESTING.md#before-pushing) also runs desktop checks, release controls and 18 named mutations.
Run the following individually for deeper coverage. The unfiltered
mutation command includes eight additional faults.

```sh
env -u CARGO_NET_OFFLINE python3 -B dev/test-release.py
dev/check-sdk "$SDK" f128a7309c110a41964d2fb37a8d98ad0851e971
python3 dev/mutate-host.py
python3 dev/challenge-histories.py
proofs/lean/check --faults
python3 dev/run-histories.py --lean
python3 dev/browser/trial.py all
python3 -B dev/browser/trial.py author --replay
python3 dev/browser/trial.py valid --disable-observer
```

Set SDK to a local Applecider repository containing that commit. See
[Lean prerequisites](../proofs/lean/) and [isolated lab requirements](../dev/browser/).
The browser selection `all` covers the original trials. Run the
[guarded matrix](../dev/browser/README.md#guarded-fixtures) separately with
the pinned Kehto tree. Run [binding trials](../dev/browser/README.md#binding-and-process-ownership) separately too. The last command above must fail at the first-script witness. Keep the printed evidence
directories private. Recheck a history with the same flags and
`--verify DIRECTORY`. Recheck a single browser case with `--verify DIRECTORY`
in its original location. This checks recorded bytes against current inputs,
executables and expectations. It trusts local Git, toolchains and observers.
Digests neither attest execution nor detect a coordinated rewrite of all evidence.

## Unmet acceptance

Run individually against the retained scripted Coordinator. Each exits nonzero at the delayed decision.
A missing driver, unrelated panic or setup failure cannot reproduce this gap.

```sh
python3 dev/run-histories.py --case late-deny
python3 dev/run-histories.py --case late-suspend
python3 dev/run-histories.py --case late-expire
```

The smallest denial case is `Ap An Ay2000 stop`. A prompt captured before
denial must be stale. The reference accepts it. Swap the first two steps and
the new prompt should succeed. Closing or stopping already rejects late approval.
The trusted Coordinator accepts an endpoint and a decision without prompt identity.
It cannot distinguish these histories. The separate Sessions API consumes a single-use prompt bound to the original document, operation, scope and deadline. The scripted driver still exposes the original failure.

## Lifecycle contract

[Expected effects](../dev/histories.py) are independent of the
[Rust driver](../examples/history.rs) and [Lean model](../proofs/lean/Model.lean).
One line creates one host. Prefix local actions with A or B. They use different
scripted sources and the same signed author. Trusted test input only.

| Token | Meaning |
|---|---|
| aN, r | Approve until absolute millisecond N, reconnect |
| p, yN | Capture endpoint for a prompt, apply its delayed approval |
| h, d, l | Hold HIGH_42 and sender, release callback, send LOW_42 on saved sender |
| t, f, g | Queue eight invalid frames then LOW_42 and pump once, deliver OLD_41, deliver LOW_42 |
| n, s, c | Deny, suspend, close |
| tN, stop without prefix | Supply absolute time and pump, stop both endpoints |

A backward tick fails without pumping. At equality, retire expired grants before
read timeout or input. Timeout retains committed data only until approval ends.
Denial and suspension allow fresh approval. Close and stop are terminal.
Fresh work gets its own five seconds. In `cutoff`, A starts again at 2000,
survives the original 5000 cutoff and ends at 7000. B times out at 5000.
In `before` the ninth record actually enters the cache. In `equal` and
`after` no old sender or delivery reaches fresh A. Lower-ranked OLD_41
must succeed there. B advances from OLD_41 to LOW_42 with only B provenance.

The fixed corpus contains 19 scripted paths, all 1,884 words of length one
through three over the 12 listed authority and time actions, and 24 held
callback schedules. Enumeration is deterministic. Each history ends in stop.
The checker compares both phases, effect, grant count and exact visible
snapshots at every step. Lean projects phases and effects only. The three
open prompt cases stay separate. No enumeration of arbitrary input strings,
real scheduling, multi-author eviction, forgotten ranks or transport cleanup.

## Review findings

- Rebinding a callback to today's grant delivered HIGH_42 at `reuse`. Checking
  expiry one tick late left A live at `equal`. Each fault must reach its
  intended step and the restored copy must match throughout.
- Repeated reconnect could relabel held work in a changed model while nine
  declarations and 1,924 histories passed. Check capture and preservation
  through intervening operations. Retain `repeat`, the live sender control
  and `cutoff`. The last fault survived even the expanded proof. Keep Lean
  advisory pending a maintained refactor. Rust equivalence remains open.
- The browser observer once accepted 80 ms of silence, absent listeners and
  an already disconnected request. Require an independently timed interval,
  synthetic listener controls and ordered pending, first stop and disconnect
  observations. A subreaper can collect orphans after client exit. That proves
  lab disposal only. Prove application ownership separately.
- [Retired desktop](DELIVERY.md#retired-desktop-coverage) used nine pipe cases.
  Keep lifecycle, idle timeout, active quit and supervision loss. Malformed
  input, wrong slot, extra field, oversize and truncation become admission and
  cleanup tests at the replacement boundary. Retire pipe syntax and panel
  layout. All seven GUI obligations remain open, including the successor to
  F12 quit, window close and SIGINT. Earlier ownership and reap failures count
  against qualification.

## Reference evidence

The [Kehto comparison](KEHTO.md) maps the remaining work. The [offline
reference tests](TESTING.md#kehto-reference) exercise pinned admission and
namespace code with synthetic host, DOM and port objects. They cannot
demonstrate browser enforcement or Rust integration.

Separate exploratory trials used Kehto's prepareNappletSrcdoc on WebKitGTK
2.54.3 and CEF 158.0.7. Default guards refused five tested cases. The
unlocked transient WebKit child escaped every parent sample. Chromium traces
observed the unlocked controls. These trials used a diagnostic module and
lab receivers. Paja calls admitBrowserDocument. Neither full Paja nor an
exhaustive frame observer ran. CEF helper exits remain unresolved. Retain
the original unguarded browser counterexample.

## Lifecycle and author controls

- [Public session schedules](../tests/sessions.rs) exercise all 24 orderings of
  document replacement, old queued work, held delivery and sibling work.
  Each run reopens the same signed build and commits the same event under
  fresh authority. Check cancellation before disconnect, no stale work, fresh
  delivery and sibling progress. This finite test covers atomic operations,
  not arbitrary interleavings inside one operation or a browser.
- [Picker trial](../dev/picker.py) changes only the signed manifest between
  reloads. Required shell clears identity and refuses. Optional shell shows
  the new ID with no authority. Repeat refusal and restore the original.
  Require matching file-open observations, accessibility labels and shutdown.
- [Native frame controls](../dev/browser/README.md#native-frame-controls)
  preserve a case where sampling alone missed a child. A qualifying observer
  for every allocation, navigation and process transition remains open.

## Remaining application sequence

1. Keep verified builds and single-use prompts in Rust. Drive the host clock independently of the renderer and measure cancellation latency with actual pending work.
2. Follow the [C8 decision](CONTAINMENT.md#remaining-acceptance). Require evidence of
   prevention and cleanup before connecting the adapter to the inspector.
   Direct signals retire immediately. Deadlines establish unresponsiveness.
   Keep idle privileges disabled. Acknowledgements cannot renew authority.
3. Extend the existing GTK4 and Relm4 inspector. Prove keyboard, focus,
   scaling, reload, exit and restart in the target environment. Then compare
   a compatible third-party artifact and named Paja mode.
4. Keep controlled relay work separate. Applecider owns verification and store
   semantics. No SDK change follows from the prompt or port findings. Before
   adoption, separately observe refusal versus retained data at EOSE and last
   driver cleanup. Follow [paired replay](TESTING.md#sdk-replay).
