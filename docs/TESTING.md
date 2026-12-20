# Testing Koodu

## Local checks

Use Linux, Git, Bash, awk, Python 3.12+ and Rust 1.100.1 with rustfmt and Clippy. Start from the repository root. The scripted examples embed Git and SDK identity using Python at build time. Build a trusted Git checkout. For cold setup, fetch locked dependencies before going offline.

```sh
rustup toolchain install 1.100.1 --profile minimal --component rustfmt --component clippy
cargo +1.100.1 fetch --locked
export TMPDIR="$(mktemp -d)" CARGO_BUILD_JOBS=2
export CARGO_TARGET_DIR="$TMPDIR/target" CARGO_NET_OFFLINE=true
dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/check
```

[dev/check](../dev/check) prints a log directory. The focused form requires exactly one named passing test. Try `dev/check test coordinator approval_expiry_boundary` and expect a nonzero exit. Discover names with `cargo +1.100.1 test --locked --test coordinator -- --list`. The full command checks diff whitespace, mutation helper controls, format, strict lint, native tests, doctests, strict docs and example builds. The [native transcript check](../dev/native_results.py) requires a passing revocation case in host, expiry in coordinator signed deadline handling in lifecycle, manifest refusal in admission and stale work rejection in sessions. Extra passes elsewhere cannot cover a missing suite or ignored required case. The full command excludes hosted replay, actual mutations, release fixtures and GUI tests.

The release fixture asks Cargo to clone a temporary local Git repository. Clear offline mode for that command only.

```sh
env -u CARGO_NET_OFFLINE python3 -B dev/test-release.py
```

Run [the local U1 gate](VERIFICATION.md#local-gate) with `dev/check-u1`. Check [unmet acceptance](VERIFICATION.md#unmet-acceptance) separately.

## Independent acceptance

Choose the observable result and forbidden effects before implementation. Freeze the inputs, positive control, failure and cleanup independently. Run the failing case against the old revision. A missing feature stays uncovered until an actual caller demonstrates the result. Distinguish a test runner failure from a behavioral failure. Never calculate expected outputs with the code under test.

| Evidence | Entry point | Limit |
|---|---|---|
| Checker sensitivity | [Grant](grant-acceptance.md) and [headless controls](headless-acceptance.md#commands) | Altered synthetic traces only |
| Scope and cancellation | [Scripted replay](host-replay.md#replay) and [correlation](host-replay.md#independent-correlation) | Verify actual requests, provenance, callbacks and worker shutdown. No sockets |
| Deadlines and permissions | [Native lifecycle](host-replay.md#native-endpoint-lifecycle) | Simulated clock and signed input. No browser scheduling |
| Retention | [Rank cases](scoped-rank-retention.md) | Distinguish SDK history from a grant stopped on loss |
| Desktop and browser | [Desktop isolation and shutdown](DELIVERY.md#desktop-isolation-and-shutdown) and [product cases](DELIVERY.md#product-cases) | [Inspector checks](../desktop/README.md) and [isolated WebKit lab](../dev/browser/README.md) cover different executables |

Use [CI](../.github/workflows/grant-contract.yml) for the full commands. Start process replay and fault checks on a clean committed checkout. Give each source tree and fault its own Cargo target. For instance, run `python3 -B dev/mutate-host.py approval-expiry-boundary`. The [mutation runner](../dev/mutate-host.py) selects full test names with `--exact`. Every selected case must fail in its own test with the expected diagnostic. The runner repeats that selection on the clean checkout and requires all cases to pass. Inspect the failing assertions. A diagnostic alone cannot identify the cause. Missing cases, build errors and unexpected failures earn no credit. Run without names for all defined faults. Budget a separate build per fault. Hosted checks select a subset. Keep raw evidence private and retain failed attempts.

## SDK replay

Choose a trusted SDK checkout containing both commits. Set `SDK` to its absolute path and `CANDIDATE` to a reviewed full commit. Use the same clean Koodu commit and a fresh scratch root as above.

```sh
pin=$(python3 -c 'import tomllib; print(tomllib.load(open("Cargo.toml","rb"))["dependencies"]["applecider"]["rev"])')
dev/check-sdk "$SDK" "$pin"
dev/check-sdk "$SDK" "$CANDIDATE"
```

Default replay rejects any version change. If the reviewed SDK manifest changes its package version, use the following form for the candidate instead. Set `VERSION` independently from the reviewed diff. The runner permits exactly that SDK version with the local path. No other package or dependency changes are allowed.

```sh
dev/check-sdk "$SDK" "$CANDIDATE" --expect-sdk-version "$VERSION"
```

Check each [archived selection](host-replay.md#exact-sdk-downstream-replay) and the same five required native cases. Check both E5 and conflicting-rank journals against their traces and verify lifecycle identity. Missing binding, lock drift or unequal inputs invalidate the result. Archive replay covers native admission, sessions and the scripted host. It excludes the inspector and live transport. Before adoption, separately test the ordinary Git dependency, lock and active CI references. Report differences through [the owning issue](../CONTRIBUTING.md#applecider-feedback).
