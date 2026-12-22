# Temporary work and build reuse

Use `dev/agent-work` for new temporary work. Requires Linux, Python 3.12+,
Git, GNU `cp`, pinned Rust toolchain. No network, daemon or scheduled job.
Each repository gets its own storage namespace. Default parent is
`$TMPDIR/komori-agent`, or system temp when TMPDIR is unset. Set absolute
`KOMORI_AGENT_HOME` to choose persistent storage outside every checkout.
Keep that setting stable across commands and worktrees.

Finish active runs with their original checkout before moving the repository
or switching tool versions. The storage key includes the absolute path of
the shared Git directory. Record retained evidence paths before the move.
New runs use a fresh namespace. Leave previous receipts in place.

## One command

From the checkout under test:

```sh
dev/agent-work run check -- dev/check
```

`run` creates a private Cargo target and scratch directory, runs the command,
then removes both on success, failure, SIGINT, SIGTERM or SIGHUP. Command exit
code survives when teardown succeeds; cleanup errors remain failures. Command stdout and stderr go to a retained log. JSON on stdout
names the retained evidence directory. Errors go to stderr; setup errors exit 2.
The command's process group receives TERM then KILL at teardown. Do not launch
detached services or run another writer in the same checkout.

`KOMORI_EVIDENCE_DIR` names retained storage. Put required raw observations there
before finishing. Files left under TMPDIR are scratch and will be deleted.
Evidence includes command logs and receipts bound to starting HEAD; a receipt
does not certify passing tests or an unchanged tree. Run normal provenance checks.
Evidence is private and retained until reviewed retirement. Never publish it wholesale.

## Several checks or an isolated worktree

```sh
dev/agent-work new task --base HEAD --branch work/task
# Read JSON run name and checkout. Assign one writer to that checkout.
dev/agent-work exec RUN_NAME -- dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/agent-work exec RUN_NAME -- dev/check
# After delivery, use the ref containing the reviewed commits:
dev/agent-work finish RUN_NAME --delivered-to master
```

`exec` retains its private target between checks. `finish` removes target and
scratch, then removes the owned worktree only when clean, without ignored files,
and HEAD is an ancestor of the delivery ref. Dirty files, untracked files,
ignored evidence and undelivered commits keep the worktree. Branches stay.
Delivery must name a retained local or remote branch. Missing refs, bare commit
IDs and HEAD refuse worktree removal. Detached work needs delivery too.
For an existing checkout use `new task` without `--base`; finish never removes it.

Finish runs before final handoff. Report retained paths and why. On interruption,
keep the required private checkpoint in evidence, outside disposable scratch.

## Dependency reuse

Options precede RUN_NAME or task name:

```sh
dev/agent-work run --reuse-deps check -- dev/check
dev/agent-work exec --reuse-deps RUN_NAME -- dev/check
```

The first call builds only Applecider, bitcoin_hashes, serde and serde_json into
a seed. Key includes compiler identity, manifests, locks, local Cargo config and
Cargo/Rust environment. Seeds never receive Komori build outputs. Concurrent seed
creation/copy refuses with a lock error; retry after the owner finishes.

Empty private targets receive a reflink copy where supported, ordinary copy
otherwise. Writable hard links are never used. Cargo checks fingerprints in the
actual checkout and builds project code. A cache hit never reuses test results.
Desktop-only dependencies are not prebuilt by this seed. Cargo downloads already
share its normal package cache. Tool defaults build jobs to 2 and dev/test debug
info to 0; explicit environment settings win.

Keep mutation targets separate. Existing `dev/mutate-host.py --warm-deps` keeps
its dependency-only copy and fresh mutated-package compilation checks.

## Stale runs

At task start, inspect the dry run. Clean only runs created by this task or
explicitly assigned for cleanup. Age and an idle lock do not grant ownership.

```sh
dev/agent-work sweep
dev/agent-work sweep --apply --run RUN_NAME
```

Default age is 24 hours since the last operation. `--older-than-hours` changes
it. `--apply` requires one or more explicit `--run` handles. Unselected runs and
shared seeds stay untouched. Live run locks block cleanup, including after
wrapper death while its direct child retains the inherited lock. Finished runs
retain evidence. No scheduled task is installed.

Shared cache maintenance requires separate authorization. Inspect
`dev/agent-work prune-seeds`, then use `prune-seeds --apply` only when assigned
that maintenance. Default unused age is 7 days; `--older-than-days` changes it.
Seed eviction uses the same lock as build/copy. Routine task cleanup never
prunes shared seeds.

SIGKILL and machine failure cannot run exit cleanup. Sweep handles unlocked
leftovers. Runs must use this wrapper for lock protection. It cannot identify
unmanaged external users or clean historical temp paths. Never use broad temp
globs or force worktree removal. Keep cache storage private to its owner.

Check lifecycle behavior with `python3 -B dev/test_agent_work.py`. Tests use real
files, Git worktrees and child processes. They do not qualify product behavior.
