# Scoped rank and retention acceptance

Phase H, issue #1. Local slice from master c4c1294c3d95e0b5b3b2b480ca991d915b669282.

Before implementation, acceptance requires public Host handles, original Alice/kind-0
filter and SDK verified signed inputs. Preserve E5, checker files, fixture seals,
SDK pin and lock. Trusted setup alone chooses per-grant event budget 1..8;
existing bind keeps default 8. Invalid budget allocates no grant.

Executable acceptance:

- A1/R1 HIGH_42 and B1/R2 OLD_41 independently win at revision 1. Inspect
  full public snapshots, callbacks and exact source lists. Before B input,
  B remains empty at revision 0; no cross-sightings.
- At budget 1, HIGH_42 then OLD_41 produces SDK refusal with unchanged revision
  and cache. HIGH_42 then LOW_42 produces actual eviction and revision 2.
  Each stops A1 with HistoryLost before delivery. Held and queued callbacks,
  new reads and signed old-profile replay cannot succeed. B1 still progresses.
  Revoke A1; independently open A2 empty, then deliver OLD_41 successfully.
- Budget 8 positive control accepts HIGH_42 then OLD_41 without loss, retains
  HIGH_42 winner and both authorized cache entries. No custom rank comparator.
- Conflicting-ranks process records signed inputs, actual public snapshots,
  callbacks and absence milestones. Normalize observed IDs/source bindings only.
  Run unchanged dev/check-headless.py with trace and raw. Preserve failed journal,
  checkout/source/binary binding. Separate narrower retention evidence from sealed
  broader cases. No SDK-only replay counts as host execution.
- Focused mutation removes loss stop, bypasses terminal delivery checks, or
  suppresses B using A rank. Each must fail nonzero host regressions. Keep tests
  and process check in CI. Run native fmt/clippy/tests/docs, E5 and unchanged
  independent correlation controls on clean final commit.

Unsupported sealed multi-author eviction/rank-forgetting/refused-EOSE schedules
need wider authorized inputs and EOSE support. This slice grants neither. Rank
capacity 16, socket allocation and general memory bounds remain unproved.

## Archived SDK replay acceptance

Follow-up to released 1c12e5e. Before runner edits, require both e5-runtime and
conflicting-ranks from each archived app/SDK pair. Preserve E5 command/validation,
positive native host count, native target, exact SDK selection and lock controls.
Build both adapters in same isolated archive target. Each gets fresh evidence
folder, unchanged case checker and actual source/binary/SDK/scenario binding.

Offline executable controls must reject missing second trace, wrong scenario,
swapped adapter/command, SDK/revision/source or binary mismatch, and missing or
swapped raw journal. No duplicate trace oracle. Existing summary runtime_binding
remains E5; add per-case evidence without removing existing keys. Retain commands,
metadata and failed journals. Run one exact local pinned archived SDK replay;
parent owns final pinned/candidate replay and independent correlation.


## Raw semantic correlation acceptance

Forged input content with matching journal and unchanged clean trace passes sealed
shape/trace checks alone. Retain that counterexample in `dev/test_sdk_replay.py`.
Shared `sdk_replay_evidence.validate_case` must reject it for hosted and archived
replays. Reuse unchanged sealed E5 helper and signed fixture/expectation sources.
Rank correlation checks every scheduled raw field, actual callbacks, cache/source
bytes, B absence, shutdown and independently derived trace. Strict JSON, scalar
types, journal completion, binary/source/SDK identity remain mandatory.

Run focused Python controls normal/-O before fresh builds. Hosted CI checks both
actual processes; `dev/check-sdk` validates both archived processes through same
owner. Synthetic positives/negatives establish checker sensitivity only. Parent
owns final exact-commit native builds and pinned/candidate downstream replays.
Unsupported wider retention schedules remain unsupported.
