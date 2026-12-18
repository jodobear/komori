# Pre-runtime independent acceptance

Contract only. No runtime, SDK change, crypto implementation or product coverage.
Original E5 checker remains permanent. New stdlib checker owns fresh-request
regression and H1 case observations. Future product must run these same checks.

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

Extra cases use ordered arrays `['observe', field, value]`; field order and values
live in [cases.json](../dev/headless/cases.json). Inputs and independent
requirements live in [h1-extra-cases.json](../dev/headless/h1-extra-cases.json). These rows summarize scoped observations, not SDK return
values or implementation calls. Case stimuli come from matching preflight `steps`, or local case `steps`.
Default setup and fixture labels remain preflight-owned. `sdk_*` observations
require separate SDK replay, never continuing stopped host work.
Numeric bound fields preserve preflight names;
values report boundary probes on controlled schedule. Exact equality intentional.
Different valid schedules need separately reviewed expectations, never auto-refresh.
Before/after fields require snapshots at named milestones, not retrospective state.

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

Preflight input files copied byte-for-byte from supplied H2 artifacts.
[inputs.json](../dev/headless/inputs.json) hashes fixtures and case specs. Checker rejects corrupt/missing
inputs. Signed labels are inputs only; future runtime must use SDK verified
ingestion. Python does no signature verification. No handwritten rank comparator.

## Cases and gaps

`cases.json` lists runnable observation contracts, exact ordered expectations and
forbidden behaviors. Controls vary each expected leaf independently,
including zero I/O counts, cache/source leaks, hidden drops and sibling state. It reuses 28 preflight groups plus refusal admission
control and hidden-rank-loss pair. All have executable checker controls. None
has Uzel execution. `ready` means observation contract defined for future adapter;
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
