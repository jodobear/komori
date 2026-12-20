# Uzel

A native Linux developer runtime for signed web napplets. First goal is to open a local build, inspect its identity and capabilities, run it unchanged, reload and close safely.

The current checkout contains a scripted Rust host and independent acceptance tools. No application binary, browser integration, real relay or supported web domain. WebKitGTK 6 is selected for GTK4. The engine experiment ran outside this repository. Implementation awaits review of the [handoff](docs/HANDOFF.md).

## Start here

With the [prerequisites](docs/TESTING.md#local-checks) installed, run one real deadline test and then the native suite.

```sh
dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/check
```

| Question | Owner |
|---|---|
| What can an author do first? | [Product](docs/PRODUCT.md) |
| Which drafts, capabilities and launch rules apply? | [Protocol](docs/PROTOCOL.md) |
| Who owns authority and cleanup? | [Architecture](docs/ARCHITECTURE.md) |
| What evidence would establish support? | [Acceptance and delivery](docs/DELIVERY.md) |
| What can I run today? | [Testing](docs/TESTING.md) and [scripted coverage](docs/host-replay.md#limits-and-remaining-work) |
| How do I change it? | [Contributing](CONTRIBUTING.md), [Rust style](STYLE.md) and [release limits](docs/RELEASING.md) |

Repository and Cargo package remain `applecider-uzel`. Uzel owns its product and delivery. Applecider is a [pinned dependency](Cargo.toml).
