# Independent headless acceptance

Original E5 checker remains permanent. Stdlib checker owns fresh-request
regression and H1 observations. [Host replay](host-replay.md#limits-and-remaining-work)
owns current tested scope and gaps; synthetic controls alone prove no runtime coverage.

## Commands

From repo root:

```sh
python3 dev/check-grants.py --self-test
python3 -O dev/check-grants.py --self-test
python3 dev/check-headless.py --self-test
python3 -O dev/check-headless.py --self-test
python3 dev/check-headless.py --case e5-runtime --trace /path/e5.json --raw /path/raw.json
python3 dev/check-headless.py --case refused-eose --trace /path/case.json --raw /path/raw.json
```

`--self-test` includes subprocess checks for missing/corrupt evidence and nonzero
exit status. Controls are synthetic; CI establishes checker sensitivity only.

## Trace and raw evidence

E5 runtime trace is JSON array. Reuse original `EXPECTED` unchanged, inserting
exactly `['request','A2','R1']` immediately after reopen, before either old release.
All original 18 rows retain order. Missing, wrong, early/late or duplicate fresh
request fails. Any extra row fails. Never remove observations to pass legacy E5.

Extra cases use ordered arrays `['observe', field, value]`. Pinned
[h1-extra-cases.json](../dev/headless/h1-extra-cases.json) owns shared expectations,
stimuli and forbidden behaviors. [cases.json](../dev/headless/cases.json) owns
statuses, four compact policy groups and three local cases. Policies select
loss/stop or capacity outcomes; unchanged values resolve directly from preflight.
No second copy of shared expectations or forbidden lists. Duplicate IDs, omitted
statuses/additions and missing/repeated policy references fail. Fixture labels
and preflight files remain unchanged. `sdk_*` observations require separate SDK
replay, never continuing stopped host work.

Observed maxima and elapsed times use inclusive integer ranges. Limits come from
resolved preflight expectations. [Checker](../dev/check-headless.py)
`OBSERVED_MINIMA` owns schedule minima. Accepted examples: 8 of 16 rank owners,
4 of 8 inputs between control checks, 100 of 1000 ms cleanup/revoke. Above-bound,
negative, bool, float, string and null measurements fail. Elapsed zero allowed.

Exercised minima: one rank owner, cached event, event, retained byte, input between
control checks and record byte. Host admission opens two grants, exercises one
source/read per grant and one A1 view; B1 read only. Measured counts require those minima. Queue probes
explicitly fill 16 slots, so `max_pending` remains exactly 16. `max_record_bytes`
is measured in 1..65536; fixtures need not fill each record. `wall_watchdog_ms`
remains exact 10000 configuration. Limit values configure tests; observed fields
report actual measurements, never substitute configured ceilings.

Order, categories, empty arrays, zero-loss/post-stop counts, snapshots, fixed
revisions and other schedule/config facts remain exact. Before/after snapshots
must occur at named milestones. No auto-refresh or adapter normalization to pass.

Raw evidence mandatory, separate from trace. JSON object has exactly `provenance`,
`observations`, `complete`, `truncated`. Provenance has exactly nonempty strings
`revision`, `adapter`, `command`, `case`. Case matches selected case. `complete`
is true; `truncated` false. Observations is nonempty ordered array of raw objects.
Retain every request, result, cache, revision, diagnostic, callback, control,
cleanup and I/O attempt, with sequence, incarnation, source and payload. Raw
records have exactly `seq`, `grant`, `source`, `payload`; sequence starts at 1,
contiguous; payload is nonempty object; grant/source nonempty strings. Use `host`
for host-only records. Runner must document absence instrumentation, counters,
source authenticity, raw-to-summary mapping and cleanup drain before integration.
Checker validates evidence presence/structure, not authenticity or completeness.
It cannot infer truthful absence from `complete=true`. Raw extras stay raw;
summary extras fail. Checker does not yet correlate raw payloads with summaries;
independent adapter review remains required. Adapter may normalize labels, never discard forbidden data.

All new JSON inputs use strict decoding, including manifest, policy, specs,
all fixture sets, supplied trace and raw evidence. Recursive duplicate keys,
including decoded escapes, non-finite constants and float overflow fail before
structural checks. Normal and optimized CLI regressions preserve these failures.

Preflight input files copied byte-for-byte from supplied H2 artifacts.
[inputs.json](../dev/headless/inputs.json) hashes fixtures and case specs. Checker rejects corrupt/missing
inputs. Signed labels are inputs only; future runtime must use SDK verified
ingestion. Python does no signature verification. No handwritten rank comparator.

## Cases and gaps

Resolved cases define ordered observations, bounds and forbidden behaviors.
Controls vary exact leaves and exercise below/at/above-bound CLI inputs,
including zero I/O counts, cache/source leaks, hidden drops and sibling state.
Acceptance reuses 28 preflight groups plus refusal admission
control and hidden-rank-loss pair. All have executable checker controls. Current Uzel execution
is limited to the host replay scope linked above. `ready` means observation contract defined for future adapter;
`planned` means extra wire/allocation/scheduler instrumentation still required.
Read status per case; synthetic pass cannot close planned gap.

Conflicting ranks require independent A/B current, source and revision. Eviction
cases select conservative host history-loss/stop before any later A success.
Pinned SDK replay facts remain separate `sdk_*` observations, never host success.
Watched prevention remains preflight replay with explicit dropped inputs. Refused
EOSE distinguishes drop from ordinary empty result; revision unchanged. Refusal
control admits Bob into empty store. Hidden-rank-loss pair holds identical public
revision/cache before replay, varies refused Carol, observes different SDK Alice
winner. Host loss/stop required on refusal before later success. Nearest control
without refusal retains SDK Alice cutoff. Both are isolated SDK replay
observations; neither authorizes host delivery after eviction. No claim stock SDK preserves arbitrary ranks.

Forged ID/signature, undecodable/malformed and unmatched cases require unchanged
snapshot before valid positive input, then valid result and scoped diagnostics.
Authority substitutions and forbidden I/O require local denial, zero attempted
I/O, unchanged scope and B progress. Queue, rank, event/byte and host admission
cases require observable capacity/loss, bounded control and sibling progress.
Revoke/reopen requires fresh request, empty A2 state, old-handle rejection,
zero old/after-clean callbacks. Timeout/cleanup failure cannot emit `clean`.

First caller may stop affected grant on eviction, dropped profile or lost history.
Loss then invalidation must precede further success. No stop alternative permits
B interruption, silent empty success or missing diagnostics. Queue/allocation,
8-input scheduling and full cleanup remain product implementation gates.
