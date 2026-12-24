# Contributing to Komori

Start from verified `master`. Keep a change small enough to review and reverse with its test and guide. State who observes success and how to disprove it. A changed implementation may retire obsolete internals. Preserve behavioral guarantees, show the migration and name any lost coverage. The scripted harness has no public compatibility promise. The [wire contracts](docs/PROTOCOL.md) have independent version pins.

## Developing with agents

Use [owned temporary work and dependency reuse](docs/AGENT_WORK.md). Finish
owned runs before handoff. Preserve required raw evidence outside scratch.

Use the same entry points we expect other agents to discover. For a new
workflow, start with a real task and a small input. Keep one working example
and the nearest refusal. Replay them after a fix. When testing discoverability,
give a fresh agent the task, public interface, user docs and unlabeled inputs.
The evaluator keeps the expected results private. Use any guesses or need
for private source to identify gaps in the interface or docs.

Fix recurring friction where it starts. Use Rust types to prevent invalid
states, give errors enough context to choose a safe next action and turn repeated
command sequences into one reproducible check. Keep the shortest useful
command beside the behavior it checks. Remove instructions made redundant
by a check. Use the existing issue or review to record evidence.

Promote a development tool into Kakko when another project can use it for
a recurring task. Try it outside this checkout with ordinary project inputs.
For a Kakko SDK operation, supply a compiling example that handles failure and
cleanup. For a CLI command, document inputs, limits and exit codes in help.
Offer noninteractive use, bounded structured results on stdout, stable error
codes and redacted diagnostics on stderr. Treat napplet text as untrusted
data, including in advice shown to agents.

Keep the independent check separate. A CLI report can help diagnose a refusal.
Only an independent observer can establish that no script ran. Keep mutation
controls and checkout provenance checks in development tooling.

## Checks

Run [native and focused checks](docs/TESTING.md#local-checks). Then push and let [hosted CI](.github/workflows/ci.yml) select the gate for the PR. Most changes run the full gate on the PR head. Require it to pass before merging, along with independent review of that head, base and evidence. Recheck after changes. Use [local CI](dev/ci) when hosted CI is unavailable or you need to reproduce a failure. Keep publication separate. Apply every relevant row.

| Change | Additional evidence |
|---|---|
| Judgment or docs | Check affected links, paths, stated support and runnable commands. |
| Rust behavior | Record the failing input, same input after correction, nearest passing control and teardown. |
| Grant, deadline or retention | Exercise the public handle, expired and fresh generations, sibling progress and actual late delivery. Kill a targeted fault at the intended assertion. |
| Checker or build | Prove rejection of missing, stale and contradictory observations. Rebind source, executable, target, fixtures and Applecider revision after changes. |
| Desktop or web | Require independent process and effect observers. Run on the named target. Keep unsupported cases visible. |
| Dependency | Review manifest, lock, feature and source changes. For Applecider SDK changes, run [paired replay](docs/TESTING.md#sdk-replay). |
| Performance | Compare identical outcomes and workloads before timing. Alternate runs, include warmup policy, samples, spread, resource cost and failures. |

## Review

Use the [PR outline](.github/pull_request_template.md). Inspect status, untracked files, `git diff --check HEAD` and complete base-to-head diff. Record both commits. Recheck changed portions and affected interactions after any revision. Reuse results only for identical inputs and conditions.

Require independent review of changed expectations, removed gates, permission changes and exceptions. Compare the same input under old and new rules. Identify an escaped failure or missing observation for each blocker. Separate blockers from follow-ups. Report a verdict of merge, merge with follow-ups, request changes or blocked pending evidence. Review grants no permission to merge.

For authorized delivery only, verify the remote pair, feedback and required checks on the actual head before merging. Verify the merged tree. Never ship private logs, credentials, unredacted events or machine paths. Keep [publication](docs/RELEASING.md) separate.

## Applecider feedback

Record potential contributions with a reproducer and expected result in
[upstream opportunities](docs/UPSTREAM.md). Replace each filed note with a link.

Follow the shared [cross-project coordination rules](https://github.com/jodobear/applecider/blob/master/CONTRIBUTING.md#cross-project-coordination)
for Applecider, Kili, Pipsqueak and Komori. An authorized task includes its
necessary issue reports, technical comments, cross-links and scoped fixing PRs
across these four repositories. Use each project's existing owner and continue
within the approved scope without requesting the same permission again.

When an issue is needed, use one in the repository that owns the fix. Search first.

- [Applecider issues](https://github.com/jodobear/applecider/issues) cover failures reproducible through Applecider's public library or SDK and missing reusable Nostr operations. Supply the smallest public caller and a passing control. Avoid a local Applecider fork.
- [Komori issues](https://github.com/jodobear/komori/issues) cover the Kakko SDK and CLI, browser behavior, policy, integration and adoption. Keep sensitive reports private.

Include exact revisions, command, expected and observed effects, cleanup and what is blocked. Link the fixing PR. Return verification results on that issue or PR, including paired replay for Applecider adoption. Close after verification. A second linked issue needs a separate action. Use direct coordination for a time-sensitive blocker. Skip status mirrors, routine cross-posts and unrelated SDK updates.

When merge is authorized, require independent review and
required CI to pass on the current head, then verify the merged tree. Publish only
project facts and redacted evidence. Third-party repositories, tags, releases,
public network trials and permission changes retain separate approval requirements.
Resolve tool approval failures through the normal approval process.
