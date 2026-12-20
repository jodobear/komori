# Koodu

A native Linux developer runtime for signed web napplets. First goal is to open a local build, inspect its identity and capabilities, run it unchanged, reload and close safely.

The [GTK4 and Relm4 inspector](desktop/) opens a local manifest and HTML file, verifies exact bytes, reports missing domains and supports reload. Pass `--inspect` to run without a display. It grants no authority and never runs the HTML.

**Execution is blocked.** [WebKitGTK 6 trials](dev/browser/README.md) detected a nested browsing context after it had already formed. Keep the launch gate closed until prevention and cleanup are independently verified. [Host and SDK tests](docs/VERIFICATION.md) run separately. No web domain is available.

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

The unpublished Cargo package is `koodu`. Koodu owns its product and delivery. Applecider is a [pinned dependency](Cargo.toml).
