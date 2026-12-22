# Rename plan

Koodu became Komori, the Linux runtime. The planned Rust SDK and offline
CLI changed from nappr to Kakko.
[PR #63](https://github.com/jodobear/koodu/pull/63) renamed them in prose.
The packages, inspector command and repository now use `komori`.

## Status

| Step | State |
|---|---|
| 1. Packages and binary | Implemented |
| 2. Desktop identity | Implemented |
| 3. Build and environment variables | Implemented |
| 4. Scripts and temporary paths | Pending |
| 5. Fleet | Verify existing controls. No runner rename required |
| 6. GitHub repository | Renamed to `jodobear/komori` |
| 7. Kakko split | Deferred until a consumer needs it |
| 8. Publication | Disabled |

Start each code change from verified `master`. Use a separate PR and owner
approval for each step. Follow the [checks](../CONTRIBUTING.md#checks),
including `dev/check`, full local CI before push and manual Fleet controls
before merge. This plan grants no approval.

For older branches, compare both sides against their merge base. Preserve
current fixes and reapply only outstanding work. Resolve code and evidence
conflicts before updating prose. Use the commands supported by the target
revision. Never choose a whole side based on the old project name.

## Inventory and exclusions

Run before each step from the repository root.

```sh
git grep -il koodu
git grep -il koodu -- ':!*.md' | wc -l
git grep -inw nappr
(cd dev/admission && sha256sum --check --strict SHA256SUMS)
```

At `6792104`, 70 non-Markdown files mention `koodu`. Of those, 13 are frozen
[admission inputs](../dev/admission/README.md), including refusal cases.
Keep all of `dev/admission/` unchanged, including the digest list.

- Preserve the `koodu-test` identifier in fixture assertions and every
  `KOODU_FIRST` witness and check. Never regenerate signed bytes.
- Keep the wording in `dev/check-grants.py`. The [host evidence checker](../dev/check-host-evidence.py)
  pins its exact digest. A branding edit would invalidate replay.
- Keep the private Wayland display and socket name `koodu-test` too. This
  separate convention ties the launcher to the desktop, browser and relay
  observers. It is independent of the signed identifier.
- Preserve `CHANGELOG.md`, historical links and recorded evidence. Verify old
  receipts with their original checkout and inputs. Never accept an old
  revision or changed digest as evidence for a new build.

## Steps

### 1. Packages and binary

Rename `koodu` to `komori`, `koodu-desktop` to `komori-desktop` and
`koodu-relay-trial` to `komori-relay-trial`. The desktop binary becomes
`komori`. Keep the current package boundaries and `publish = false`.

- Update all three manifests and locks, including path dependencies. Check
  that dependency versions, sources and features stay fixed. Update every
  `koodu::` path in tests, examples, desktop, relay and `dev/browser/demo.rs`.
- Change both the binary substitution and dependency lookup in
  `dev/browser/demo.py`. Its generated target must still be `demo`.
- Update `CARGO_BIN_EXE_koodu` and help expectations in `desktop/tests`.
  Change help and usage in `desktop/src/main.rs`, the launch argument and
  portal fallback command in `desktop/src/window.rs`, and current commands
  in the root and desktop READMEs, architecture and handoff.
- Update executable selection and diagnostics in `dev/check-kehto`,
  `dev/kehto/compare.mjs`, `dev/test_ci.py`, `dev/desktop.py`, `dev/picker.py`
  and `dev/relay/check`. Change `PATH_TO_KOODU` to `PATH_TO_KOMORI` in the
  usage message. Keep the stale executable rejection test.
- Update the fresh compilation check in `dev/mutate-host.py` and the
  dependency seed exclusion in `dev/test_agent_work.py`. Require the
  renamed package to compile in each mutation copy.

Run `dev/check-desktop` separately. Compare help, stdout, stderr and exit
codes against the old binary in a separate target. Use the
[CLI cases](../desktop/tests/inspect.rs). Valid and optional pairs exit 0,
changed bytes and unavailable required domains exit 1, bare `--inspect`
exits 2. Only the command and product names may change.

On a clean commit run `python3 -B dev/mutate-host.py --warm-deps approval-expiry-boundary`.
Require the expected failure and passing clean control. Run the
[Kehto comparison](TESTING.md#kehto-reference), [installed inspector and picker](../desktop/README.md#verification),
[isolated demo](../dev/browser/README.md#isolated-relm4-demo),
[author trials](../dev/browser/README.md#offline-author-trial) and
[loopback relay checks](../dev/relay/README.md) including `--gtk`.
Native tests alone omit these callers.

### 2. Application identity

Change `org.koodu.Inspector`, the window title and remaining UI text together.
Update `/org/koodu/Inspector` in `dev/picker.py` and title checks in
`dev/chooser.py`. Match `org.koodu.Fixture` and `org.koodu.Observer` across
`dev/browser`, D-Bus calls and picker desktop entries. Include the probe,
demo and both relay window titles. Update the description in `dev/native_results.py`.

A new app ID can change portal identity. Rerun the
[installed KDE chooser](../desktop/README.md#installed-kde-chooser) at both
scales, the isolated demo and GTK relay trial. Check focus after cancellation,
successful selection, shutdown and child cleanup.

### 3. Build and environment variables

Switch all six `KOODU_` variables to `KOMORI_` in one change. Finish active
runs first. Preserve access to retained evidence before changing the
`koodu-agent` default directory. Keep one name per variable on `master`.

- Update `KOODU_BINDING` and `KOODU_REVISION` in `dev/host_binding.py`, the Rust examples
  and `dev/check-sdk`. Rename the `.koodu-replay.json` archive marker in
  `build.rs`, the binding reader and both SDK and mutation writers together.
- Update `KOODU_RAW_JOURNAL` in `dev/run-host.py` and the E5 and ranks examples.
  Update `KOODU_MUTATION_ROOT` in `dev/mutate-host.py` and the environment cleanup
  in `dev/ci`.
- Update `KOODU_AGENT_HOME` and `KOODU_EVIDENCE_DIR` in `dev/agent-work`, `dev/check`,
  `dev/test_agent_work.py`, `AGENTS.md` and the [work guide](AGENT_WORK.md).

Run the [host replay](host-replay.md), [SDK replay](TESTING.md#sdk-replay),
mutation checks and work lifecycle tests. Verify that logs survive cleanup
and changed inputs fail verification.

### 4. Scripts and temporary paths

Rename temporary prefixes in `dev/ci`, `dev/check-desktop`, `dev/check-u1`,
`dev/desktop.py`, `dev/picker.py`, `dev/relay/check`, `dev/browser`,
`proofs/lean/check` and the host replay commands. Include the missing path
in `desktop/tests/paths.rs`. Check path redaction and scratch cleanup.

The lab event prefix `KOODU_TEST-` is separate from the signed witness.
If renamed, change `frames.c`, `prepare.mjs`, `shell.mjs` and `stage.js`
together. Run the [browser matrix and disabled observer control](../dev/browser/README.md).

### 5. Fleet verification

[Fleet controls](../.github/workflows/fleet-controls.yml) checks repository
ID, owner and visibility. It reads the current repository name at run time.
The workflow expects a registration ending in `-nappr`. Keep the exact registration
check. The owner verifies [runner enrollment and dispatch](TESTING.md#fleet-controls)
before and after a repository rename. Changing registration would require
separate coordination with the owner.

### 6. GitHub repository

The repository moved to `jodobear/komori`. Update existing Git remotes.
Check old issue and revision links.
[GitHub redirects](https://docs.github.com/en/repositories/creating-and-managing-repositories/renaming-a-repository)
can break if the old name is reused.

### 7. Kakko split

Follow the [consumer criteria](ARCHITECTURE.md#growing-the-kakko-sdk).
A future `kakko` library and `kakko-cli` package could move
`komori --inspect` to `kakko inspect`. Keep inspection available in Komori
until a separately approved migration covers callers, refusals and cleanup.

### 8. Publication

Keep [publication disabled](RELEASING.md). No placeholder uploads.
Recheck registry names and [crates.io policy](https://crates.io/policies)
when a real package is ready. Publishing requires explicit owner approval.
