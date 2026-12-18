# First headless caller contract

H1, private Uzel issue #1. Contract for scripted host and future extensions.
[Host replay](host-replay.md#limits-and-remaining-work) owns tested scope and gaps.
[Grant acceptance](grant-acceptance.md) owns existing E5 scenario and literal
trace expectations. Preserve checker, controls and CI unchanged. This contract
adds implementation planning and separate future checks, not new protocol rules.

## Pinned compatibility matrix

Sources below checked against supplied snapshot archives and `SHA256SUMS`.
Status describes pinned content, not current upstream acceptance. Registry
presence does not mean stable standard. Old proof-of-concept designs count as
precedent only, never authority or runtime evidence.

| Source | Pinned contract | First caller treatment |
|---|---|---|
| [Public registry](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/README.md#interfaces-and-conventions) | NAP domains optional; relay/resource entries link to drafts. Neither spec file exists on this registry revision. | Read-only headless experiment; no NAP conformance claim. |
| [NAP-SHELL](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/naps/NAP-SHELL.md#shell-behavior), registry draft | Authenticated endpoint identity precedes domain service. Optional readiness cannot establish identity, grant authority or gate other domains. | Host binds scope before calls. No shell handshake prerequisite. |
| [NAP-IDENTITY](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/naps/NAP-IDENTITY.md#security-considerations), registry draft | Reports shell-user identity, distinct from napplet identity; read-only, no signing or encryption. | Alice profile read is a relay-data scenario, not implementation of shell-user `identity.getProfile`. Identity domain deferred. |
| [NAP-RELAY](https://github.com/napplet/naps/blob/9f30b3505335a52c574ff570576687d6467021ff/naps/NAP-RELAY.md#shell-behavior), PR #2 draft | Subscribe/query, close, matching delivery; host ACL and scoped relay policy. Full domain also includes publication and encryption. | Model read/close behavior only. R1/R2 cache isolation is stricter Uzel policy, not inferred protocol mandate. Publication and crypto deferred. |
| [NAP-RELAY sidecars](https://github.com/napplet/naps/blob/9f30b3505335a52c574ff570576687d6467021ff/naps/NAP-RELAY.md#sidecar-pre-resolution), same draft | Optional pre-resolution defaults OFF. Relay hints advisory, cannot bypass policy; may redact hints. | No byte prefetch. Source hints and diagnostics obey read scope. |
| [NAP-RESOURCE](https://github.com/napplet/naps/blob/8c0645d32ceb159bc3e8bcec1107a92862b7e86a/naps/NAP-RESOURCE.md#api-surface), PR #13 draft | Runtime fetch policy, per-identity resource cache, cancelled-ID late-result suppression; independent bulk items. | Domain unavailable. Profile URLs confer no fetch permission. Resource limits/recommendations are not relay budgets. |
| [Web projection](https://github.com/napplet/naps/blob/005a70fd3e3f80f8221219c298c3a74170735b82/projections/web.md#domain-surfacing), registry mapping | Browser namespace presence signals domain availability; refers to upstream NIP-5D for binding. | No browser, injected namespace or transport implementation. |
| [Proposed NIP-5D](https://github.com/nostr-protocol/nips/blob/c56ab13d448b9995db58885813e9901569a96218/5D.md#identity), PR #2303 | Verified manifest/artifact, document-bound port, teardown/revocation; [transport](https://github.com/nostr-protocol/nips/blob/c56ab13d448b9995db58885813e9901569a96218/5D.md#transport) and [security](https://github.com/nostr-protocol/nips/blob/c56ab13d448b9995db58885813e9901569a96218/5D.md#security-considerations) define browser duties. | Headless authenticated test endpoints exercise policy only. No artifact execution, port binding or web-security claim. |

Pinned mismatch remains open: RESOURCE says `(dTag, aggregateHash)`; proposed
5D uses `(dTag, artifactHash)`. Do not silently equate them or invent wire fields.
RELAY description also attributes network isolation to absent `allow-same-origin`;
proposed 5D security section explicitly requires network controls beyond opaque
origin. Headless experiment proves neither browser isolation nor that assertion.

## Host authority and first boundary

Chosen Uzel policy, derived from [Headless Uzel caller](https://github.com/jodobear/rustic-applesauce/blob/2b7291508ec0dd4a2f0c8bb9010ca3d6ce9b6a10/docs/APPLICATIONS.md#headless-uzel).
First host may use public SDK with per-grant state and scripted peers. Internal
ownership, executor, messaging and storage architecture remain open. No UI,
untrusted code execution, embedded support or web transport in this step.

Host establishes authenticated caller association before issuing each handle.
Trusted test setup may stand in for authentication; caller-supplied identity,
request IDs, manifest declarations and relay hints never grant scope. Record
host-owned caller, grant incarnation, permitted sources, filters, budgets and
lifecycle. Recheck authority at request admission and delivery. Correlation IDs
route replies only within bound incarnation; IDs cannot select another grant.

Expose scoped reads, results, scoped diagnostics and close/stop only. No ambient
cache, raw store, pool, signer, arbitrary network or file access. Host test runner
may read fixtures and write evidence; that grants no caller filesystem authority.
No credential material in caller diagnostics. Unsupported or forbidden operations
fail locally without I/O. No fallback to broader source sets.

## Source-restricted reads and retention

A1 permits R1; B1 permits R2. Read Alice through both public handles. R1 supplies
`p1`; R2 stays silent until `b1`. A1 sees `p1`; B1 sees no result, cached entry or
R1 metadata. Scope covers snapshots, callbacks, errors, source hints, revisions
and other caller-visible diagnostics, not merely outbound requests. Even same
verified event ID elsewhere needs authorized source evidence before visibility.

Start with independent per-grant caches and profile rank history. Winner
selection, admission, eviction and retained ranks use only that grant's verified
inputs. A's newer profile, refusal, eviction or prior winner cannot suppress B's
R2 profile. Eviction of event bytes cannot accidentally erase retained rank and
resurrect an older candidate within same grant. Bound rank retention explicitly;
if history cannot be preserved, report loss/stop affected work rather than claim
continuous history. Fresh A2 starts empty, including ranks and diagnostics.
Sharing requires separate evidence for equivalent permissions and lifecycles.

Use real signed fixture events, original request matching, SDK's verified
ingestion path and observed source provenance. Reject forged IDs/signatures,
malformed frames and out-of-filter events before trusted cache/rank updates.
No custom crypto. E5 labels normalize fixture IDs only after observation; literal
trace data cannot substitute for verification.

## Lifecycle and failure semantics

Grant progresses through active, revoking, retired. Reopen creates fresh A2,
never reactivates A1. Host invalidates A1 before accepting more work, cancels
pending operations, suppresses queued deliveries and retires subscriptions.
Check grant incarnation again after verification and before delivery/cache commit.
Queued and in-flight A1 responses remain old work even when R1 and query match A2.
Old handle returns revoked; neither old response reaches A2 cache, rank, result
or diagnostics. Fresh A2 result succeeds; B1 keeps progressing independently.

Stop rejects new work, invalidates deliveries, cancels owned operations, releases
subscriptions and awaits driver cleanup. Observe callbacks after draining before
claiming `clean`. Repeated close/stop must be safe. Cleanup timeout is failure,
never success. Test suspend/reconnect through public handles before UI work;
reconnect must recheck current grant and cannot revive revoked demand.

Keep ordinary empty local snapshot distinct from timeout, peer failure, invalid
input, admission refusal, eviction/history loss, queue lag, revoked handle and
shutdown failure. Report failures within authorized source scope. EOSE ends stored
response, not proof that local cache retained every event or Alice has no profile;
live reads can continue after EOSE. Preserve partial verified data with per-source
outcome. No silent retries or widened queries. Retry requires explicit caller
policy; first scripted schedule needs none.

## Bounded execution policy

Uzel-only proposed first-run budgets below, not NAP defaults. Confirm public SDK
can enforce them before runtime work; inability is blocker, not unlimited fallback.
Fixture runner records effective values and uses controlled time. These budgets
apply to separate future cases, never change E5 expected trace.

| Resource | First-run bound | At bound / acceptance probe |
|---|---|---|
| Active grants, sources | 2 live grants; 1 approved source each | Retire A1 before A2. Refuse extra grant/source without affecting B1. |
| Demand | 1 live read and 1 view per grant | Extra admission reports capacity; no hidden subscription. |
| Input and cache | 64 KiB per frame/event; 8 events and 512 KiB retained event bytes per grant | Oversize input rejected before unbounded allocation. Refusal/eviction observable. Separate eviction case uses 1-event budget. |
| Profile ranks | 16 author ranks per grant | Preserve rank across byte eviction; saturation reports capacity/history loss, never silent rank reset. |
| Queues and diagnostics | 16 pending records each for ingress, delivery and diagnostics per grant; 64 KiB per record | Overflow reports lag/capacity; revoke/stop bypass saturated data queues. No silent drop with success. |
| Scheduling | At most 8 input events per turn before checking control work | Continuous valid/invalid input cannot starve B1, cancellation or timers. |
| Time | 5 s finite-read deadline; 1 s revoke/stop deadline under virtual time | Silent source reports timeout. Cleanup deadline fails case; external 10 s wall-clock watchdog prevents hung runner. |

Runner also bounds fixture count, transport buffering and evidence bytes. Record
caps before run; fail on truncated observations. Event count alone cannot bound
unknown-author watches, rank history, frames or diagnostics. No claimed memory
bound until runtime accounts for these owners and transport buffering.

## Acceptance and implementation gate

E5 remains [existing independent oracle](grant-acceptance.md#checker-controls-and-coverage-gap).
Current runnable checks from repo root, Python stdlib only:

```sh
python3 dev/check-grants.py --self-test
python3 -O dev/check-grants.py --self-test
```

Each currently expects 1 positive and 32 negative synthetic controls. Reuse this
evidence with exact commit, checker hash, Python version and commands. For future
observed E5 traces use documented `--trace` command only after adapter exists.
Adapter records every request/result/view/callback, queued/in-flight release,
retirement, old-handle error and cleanup. Missing instrumentation cannot become
empty arrays. Keep adapter provenance and raw observations beside normalized trace.

Before runtime implementation, retain E5 unchanged. Separate
[executable acceptance](headless-acceptance.md) now defines independent
fixtures/observations for cases below. Controls cover these contracts; runtime coverage follows the host replay scope:

- Give A and B conflicting Alice ranks. Evict A's winner bytes, replay older A
  candidate; check retained A rank, unaffected B result/rank/revision. Refused
  insert followed by EOSE reports drop, unchanged revision, empty local result.
- Send forged, malformed and out-of-filter input plus valid positive control.
  Check verification and source gating before cache/rank changes.
- Saturate each budget, then revoke/stop during input burst. Check bounded
  cancellation, no later callbacks, sibling progress and observable loss/failure.
- Try caller identity/source substitution, unknown grant, reused request IDs,
  forbidden signer/network/file operations and reconnect after revoke. Observe
  denial without extra I/O or cross-grant diagnostics.

Remaining extensions follow the host replay gaps. Existing scripted setup,
SDK selection, observations and budgets do not establish broader H1 coverage.
Any protocol projection later needs separate compatibility review, including
RESOURCE identity mismatch and full offered-domain duties. This document and
checker controls establish no conforming runtime, SDK parity or platform support.
