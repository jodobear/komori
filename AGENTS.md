# Working on Komori

Start with [current status](README.md), [product scope](docs/PRODUCT.md) and [the handoff](docs/HANDOFF.md). Follow [contributing](CONTRIBUTING.md) and [Rust style](STYLE.md). A roadmap grants no authority to start implementation, push, merge, publish or change permissions.

Agents develop Komori and are primary users of the planned Kakko SDK and CLI.
Follow the [engineering playbook](CONTRIBUTING.md#developing-with-agents)
when a workflow is hard to discover, use or verify.

## Before changing anything

- Check worktrees, branch, diff, actual base and outstanding review. Preserve unrelated edits. State the caller result, forbidden effect, cleanup and smallest check.
- Trace the caller through its owner, existing contracts and tests. Identify which layer can actually observe failure. Define [independent acceptance](docs/TESTING.md) before feature work. Preserve a failure and nearest success. Measure first for performance work.
- Keep browser code out of the Rust policy core. Trust neither a document nor its claims about identity, time or grants. Do not expand capabilities, contact public relays, introduce a daemon or change protocol pins implicitly.

## During delivery

- Use [owned temporary work](docs/AGENT_WORK.md) for agent builds and worktrees.
  Reuse one private target per run, seed dependencies with `--reuse-deps`.
  Save required evidence in `KOMORI_EVIDENCE_DIR` before cleanup. Finish owned
  runs before handoff; report retained work. Inspect `dev/agent-work sweep` at
  task start. Clean only this task's runs or explicitly assigned cleanup, with
  `sweep --apply --run RUN_NAME`. Age and idle locks grant no ownership. Shared
  seed pruning needs separate maintenance authority. Never delete another task's
  work or force removal of dirty source.
- One writer per checkout, separate Cargo targets including mutation copies. Give overlapping edits to one integrator. Delegate a specific outcome, allowed paths, input revisions, expected observations and stopping point. Recheck the combined tree.
- Use exact focused checks, then `dev/check` and [affected gates](CONTRIBUTING.md#checks). Never credit an empty selection or synthetic controls as product behavior. Inspect failures before retrying. Never weaken an oracle to obtain a pass.
- On every confirmed regression, retain a deterministic case. For recurrence, remove the cause at its owner, use types or static checks when sufficient, otherwise test the actual effect. Show that the defense detects the original fault. Document only judgment the checks cannot encode.
- Continue routine fixes within the assignment. Stop on conflicting evidence, missing authority or a consequential change in trust. For interruptions keep one private checkpoint outside source with revisions, edits, failing input, commands, results, review state and next action.
- Report what changed, tests, missing observations and remaining decisions. Follow [dependency feedback](CONTRIBUTING.md#applecider-feedback) only when another project has an action.
