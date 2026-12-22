# Rename plan

The project was called Koodu, and its planned toolkit was called nappr. The
runtime is now Komori and the toolkit is Kakko. The documentation uses the new
names. Code, packages, paths and the repository still use `koodu`.

This plan covers the code rename. Each step is a separate pull request that
needs approval.

## Status

| Step | State |
|---|---|
| Documentation | Done in [#63](https://github.com/jodobear/koodu/pull/63), 2026-12-22 |
| 1 to 8 below | Not started |

Start with step 1. Steps 1 to 4 stay inside the repository. Steps 5, 6 and 8
need the owner.

Branches made before #63 may conflict in docs that #63 renamed. Keep the
branch's text and apply the same rename to it, Koodu to Komori and nappr to
Kakko. Leave `koodu` in commands, paths, variables and links, and leave
`CHANGELOG.md` alone. `work/offline-author-c9` has one such conflict, in
`docs/HANDOFF.md`.

## Names

| Old | New | Scope |
|---|---|---|
| Koodu | Komori | The runtime app, its package, binary and window |
| nappr SDK | Kakko SDK | The Rust library |
| `nappr` CLI | `kakko` CLI | The developer command |

## What keeps the old name

- Signed fixtures in `dev/admission/`. Their bytes are signed and hashed,
  including the `koodu-test` d-tag and the `KOODU_FIRST` message inside the
  HTML artifacts. The fixture README forbids regenerating them. They are test
  data, not branding.
- Code that must match those fixtures: the `koodu-test` expectations in
  `tests`, `desktop` and the browser lab, and every `KOODU_FIRST` check in
  `dev/browser`.
- `CHANGELOG.md` entries and links to past revisions.
- Evidence already recorded under old names. New checks read the new names,
  and a reader of old evidence must accept the old ones.

## Steps

### 1. Package and binary

Rename the Cargo package `koodu` to `komori`, `koodu-desktop` to
`komori-desktop`, `koodu-relay-trial` to `komori-relay-trial` and the binary
`koodu` to `komori`. Update every `use koodu::` in `tests`, `examples`,
`desktop` and `dev/relay`, the three lock files, `CARGO_BIN_EXE_koodu` in
`desktop/tests`, and the binary paths in `dev/check-kehto`, `dev/test_ci.py`,
`dev/desktop.py`, `dev/picker.py`, `dev/relay/check` and the docs.

Check: `dev/check` passes, and `komori --help` and `komori --inspect` give
the same output as before apart from the name.

### 2. Application identity

Change the app ID `org.koodu.Inspector`, the window title and the help text in
`desktop/src`. The browser lab uses `org.koodu.Fixture` and
`org.koodu.Observer` in `dev/browser` and `dev/picker.py`. The relay trial
window shows the name in `dev/relay/src/window`. A new app ID
changes the desktop portal identity, so rerun the installed chooser check in
`desktop/README.md`.

### 3. Build and environment variables

Rename the build variables `KOODU_BINDING` and `KOODU_REVISION`, the
environment variables `KOODU_RAW_JOURNAL` and `KOODU_MUTATION_ROOT`, and the
`.koodu-replay.json` evidence file named in `build.rs`, `dev/check-sdk`,
`dev/host_binding.py` and `dev/mutate-host.py`. Rename the agent work
variables `KOODU_EVIDENCE_DIR` and `KOODU_AGENT_HOME` and the `koodu-agent`
directory in `dev/agent-work`, `dev/check`, `dev/test_agent_work.py`,
`AGENTS.md` and `docs/AGENT_WORK.md`. Agents in flight read these names, so
rename them between runs and never keep two names on `master`.

`KOODU_TEST-` is a message prefix shared by `frames.c`, `prepare.mjs`,
`shell.mjs` and `stage.js` in the browser lab. It can change only in all four
at once. `KOODU_FIRST` is inside signed fixtures and stays.

Check: the host evidence checkers and mutation runs pass, and a reader still
accepts evidence recorded before the rename.

### 4. Scripts and temporary paths

Rename the `koodu-*` temporary directory prefixes in `dev/ci`,
`dev/check-desktop`, `dev/check-u1`, `dev/desktop.py`, `dev/browser`,
`proofs/lean/check` and the commands in `docs/host-replay.md`, and
`PATH_TO_KOODU` in `dev/desktop.py`. These are cosmetic, so they can join
step 3.

### 5. CI and runners

`fleet-controls.yml` checks the repository name `jodobear/koodu` and runner
names ending in `-koodu`, such as `poi-koodu`. Change the repository check
together with step 6. Runner names live outside this repository and change
with the runner registration.

### 6. Repository

Rename the GitHub repository `koodu` to `komori`. GitHub redirects old issue
and tree links, so existing links keep working. Update the links in the docs
afterwards.

### 7. Kakko split

Move the core into a `kakko` library crate and the inspector command into a
`kakko-cli` package that installs a `kakko` binary. `komori --inspect` then
becomes `kakko inspect`. ARCHITECTURE.md says to split when a consumer needs
it. This step is a product decision, separate from the rename.

### 8. crates.io

`kakko`, `kakko-cli` and `komori` were free on 2026-12-22. Publishing a
placeholder is permanent and public. Do it only with explicit approval.

## Audit

Checked against `master` at #63 on 2026-12-22. Rerun the inventory before
step 1, because later branches can add new uses of the old name.

- 70 tracked non-Markdown files mention `koodu`. I classified every one.
  Each falls under a step above or under "What keeps the old name".
- 13 of them are signed fixtures in `dev/admission/` and stay unchanged.
- Eight `KOODU_` names are in use. Six are build or environment variables
  (step 3), `KOODU_TEST-` is a lab message prefix (step 3), and
  `KOODU_FIRST` is fixture data.
- No step edits signed bytes or touches a file listed in
  `dev/admission/SHA256SUMS`.
- Steps 1 to 4 need no network or new authority. Steps 5, 6 and 8 change
  things outside the repository and need the owner.
- Risks:
  - The evidence file rename in step 3 can break comparison with older
    recorded runs.
  - The app ID change in step 2 can reset portal permissions on a developer
    machine.
  - Both are covered by the checks named in their steps.
