# Headless grant acceptance

Scenario from [Headless Uzel](https://github.com/jodobear/rustic-applesauce/blob/master/docs/APPLICATIONS.md#headless-uzel). [Host replay](host-replay.md#limits-and-remaining-work) owns current tested scope and gaps. No TS observation. Source-restricted reads chosen for this scenario. Internal architecture remains open; host retains authority.

Use fixed Alice fixtures: R1 profile `p1`, R2 silent until `b1`. Grant A1 permits R1, B1 permits R2. Read Alice through both public handles. A1 sees `p1`; B1 sees no result, cache entry or R1 metadata. Requests must stay within each grant's source permission.

Queue R1 reply `queued` for A1. Revoke A1 with another reply `late` in flight. Observe cancellation/retirement of A1 pending work. Reopen A as A2 with same R1 permission. Release queued and late old replies. Neither may appear in A2 results, cache or diagnostics; old handle must fail. Then fresh A2 reply `fresh` succeeds. Deliver R2 `b1`; B1 still progresses. Stop all handles; observe cleanup and no later callbacks.

Tiny normalized acceptance example, ordered observations:

```text
request A1 R1; request B1 R2
result A1 R1 p1; empty B1
queued A1 R1 queued; inflight A1 R1 late
revoke A1; retired A1; reopen A2
release A1 queued; release A1 late; rejected A1
result A2 R1 fresh; result B1 R2 b1
stop; clean
```

Negative examples: B1 result/cache/diagnostic containing R1 or `p1`; A2 receiving `queued` or `late`; any A1 delivery after revoke; missing B1 progress; callback after cleanup. Each must fail independently. Keep fixture identity and expected observations outside implementation. Future adapter must capture requests, cache/results, diagnostics, cancellation and callbacks without hiding forbidden observations.

Before implementation, make acceptance executable independently. A normalized trace checker can validate supplied observations; synthetic controls prove checker behavior only. Broader runtime gaps remain explicit in host replay.

## Checker controls and coverage gap

Run from repo root with Python 3 stdlib only:

```sh
python3 dev/check-grants.py --self-test
python3 -O dev/check-grants.py --self-test
python3 dev/check-grants.py --trace /path/to/observed.json
```

`--trace` reads externally supplied JSON array of observation arrays. Exact fixed order and fixture labels required. Schema and literal expected observations in `EXPECTED` in [checker](../dev/check-grants.py). `view` fields are handle, visible result IDs, cached IDs, diagnostic source/event labels. Empty arrays mean complete observed absence, never missing instrumentation. Legacy E5 trace has 18 fixed observations. It omits fresh A2 request; therefore it cannot represent complete runtime observations. Preserve every raw observation separately. Use stricter runtime expectation below for fresh admission. Unknown/extra/missing/reordered observations fail. Adapter may normalize grant/fixture/source labels only; it must not drop disallowed records. Fixed scenario order constrains this test schedule, not internal implementation.

Use external observation hooks to record queued/inflight/release milestones. `retired` requires observed pending-work cancellation; `rejected` requires old-handle error. After both old releases, snapshot A2 and B1 through their public result/cache/diagnostic interfaces. Drain callbacks after stop before `clean`. Future adapter must document how each absence and cleanup is observed. Trace checker cannot prove adapter honesty, completeness, signature verification or app provenance.

CI runs positive and negative synthetic controls under normal Python and `-O`. These controls check oracle sensitivity, including cache/diagnostic leaks and deleted milestones. These synthetic controls run no Uzel implementation. Hosted runtime checks run separately under the linked host replay scope. Do not count literal examples or self-tests as SDK parity or runtime evidence. Keep independent acceptance permanent when app execution arrives.


## Independent acceptance

[H1 executable acceptance](headless-acceptance.md) owns stricter E5 runtime
expectation, extra-case inputs, evidence format, commands and remaining gaps.
Original `EXPECTED`, checker controls and original CI step stay unchanged.
Legacy 18 rows remain checker compatibility only. Runtime uses stricter E5 expectation.
