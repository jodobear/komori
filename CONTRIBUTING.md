# Contributing to Koodu

Start from verified `master`. Keep a change small enough to review and reverse with its test and guide. State who observes success and how to disprove it. A changed implementation may retire obsolete internals. Preserve behavioral guarantees, show the migration and name any lost coverage. The scripted harness has no public compatibility promise. The [wire contracts](docs/PROTOCOL.md) have independent version pins.

## Checks

Run [native and focused checks](docs/TESTING.md#local-checks). Run [local CI](dev/ci) on the committed head before pushing. Require independent review of that head, base and evidence. Recheck after changes. GitHub push and PR workflows are off. [Manual Fleet controls](docs/TESTING.md#fleet-controls) supplement local CI. Keep publication separate. Apply every relevant row.

| Change | Additional evidence |
|---|---|
| Judgment or docs | Check affected links, paths, stated support and runnable commands. |
| Rust behavior | Record the failing input, same input after correction, nearest passing control and teardown. |
| Grant, deadline or retention | Exercise the public handle, expired and fresh generations, sibling progress and actual late delivery. Kill a targeted fault at the intended assertion. |
| Checker or build | Prove rejection of missing, stale and contradictory observations. Rebind source, executable, target, fixtures and SDK after changes. |
| Desktop or web | Require independent process and effect observers. Run on the named target. Keep unsupported cases visible. |
| SDK or dependency | Review manifest, lock, feature and source changes. Follow [paired replay](docs/TESTING.md#sdk-replay). |
| Performance | Compare identical outcomes and workloads before timing. Alternate runs, include warmup policy, samples, spread, resource cost and failures. |

## Review

Use the [PR outline](.github/pull_request_template.md). Inspect status, untracked files, `git diff --check HEAD` and complete base-to-head diff. Record both commits. Recheck changed portions and affected interactions after any revision. Reuse results only for identical inputs and conditions.

Require independent review of changed expectations, removed gates, permission changes and exceptions. Compare the same input under old and new rules. Identify an escaped failure or missing observation for each blocker. Separate blockers from follow-ups. Report a verdict of merge, merge with follow-ups, request changes or blocked pending evidence. Review grants no permission to merge.

For authorized delivery only, verify the remote pair, feedback and required checks on the actual head before merging. Verify the merged tree. Never ship private logs, credentials, unredacted events or machine paths. Keep [publication](docs/RELEASING.md) separate.

## Applecider feedback

Record potential contributions with a reproducer and expected result in
[upstream opportunities](docs/UPSTREAM.md). Replace each filed note with a link.

Use one GitHub issue in the repository that owns the fix. Search first. Either team's agents can file actionable reports within their granted scope.

- [Applecider issues](https://github.com/jodobear/rustic-applesauce/issues) own failures reproducible through the public SDK or a missing reusable operation. Supply the smallest public caller and a passing control. Avoid a local SDK fork.
- [Koodu issues](https://github.com/jodobear/koodu/issues) own browser behavior, policy, integration, tooling and adoption work. Keep sensitive reports private.

Include exact revisions, command, expected and observed effects, cleanup and what is blocked. Link the fixing PR. Return the paired result on that issue or PR. Close after verification. A second linked issue needs a separate action. Use direct coordination for a time-sensitive blocker. Skip status mirrors, routine cross-posts and unrelated SDK updates.
