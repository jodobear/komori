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
| 4. Scripts and temporary paths | Implemented |
| 5. Fleet | Verify existing controls. No runner rename required |
| 6. GitHub repository | Renamed to `jodobear/komori` |
| 7. Kakko split | Deferred until a consumer needs it |
| 8. Publication | Disabled |

## Migration

Use `komori --inspect MANIFEST HTML` for offline inspection. Rust callers
import `komori`. The GTK inspector now uses `org.komori.Inspector`.

Change the prefix of `KOODU_AGENT_HOME`, `KOODU_EVIDENCE_DIR`,
`KOODU_MUTATION_ROOT`, `KOODU_RAW_JOURNAL`, `KOODU_BINDING` and
`KOODU_REVISION` to `KOMORI_`. The last two come from the build.
No aliases remain. See [temporary work](AGENT_WORK.md) before moving a
checkout. New replay archives use `.komori-replay.json`.

## Inventory and exclusions

Check remaining names and frozen inputs from the repository root.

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

The lab sends `KOMORI_TEST-` events. Run the [browser matrix and disabled
observer control](../dev/browser/README.md) after changes to this prefix.

## Repository and release decisions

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
