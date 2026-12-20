# Koodu

A native Linux developer runtime for signed web napplets. First goal is to open a local build, inspect its identity and capabilities, run it unchanged, reload and close safely.

Start the [GTK4 and Relm4 inspector](desktop/) with `koodu`. Choose **Open**, then the signed JSON manifest and its HTML file. The inspector checks the signature and exact bytes, shows identity and domain requirements, and supports reload. Opening a replacement clears the old result, even if you cancel.

With no desktop portal, run `koodu MANIFEST HTML`. Use `koodu --inspect MANIFEST HTML` without a display. Neither mode runs the HTML or grants permissions.

**Execution is blocked.** The [unguarded WebKitGTK 6 controls](dev/browser/README.md) detect even a short-lived child. [Kehto’s guards](docs/KEHTO.md#before-implementation) refused five tested cases in a separate lab trial. Koodu has no guarded execution adapter yet. Keep the launch gate closed until prevention and cleanup are independently verified. [Host and SDK tests](docs/VERIFICATION.md) run separately. No web domain is available.

## Start here

With the [prerequisites](docs/TESTING.md#local-checks) installed, run one real deadline test and then the native suite.

```sh
dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/check
```

| Question | Owner |
|---|---|
| What can an author do first? | [Product](docs/PRODUCT.md) |
| Which Kehto behaviors belong in Koodu? | [Runtime comparison and gaps](docs/KEHTO.md) |
| Which drafts, capabilities and launch rules apply? | [Protocol](docs/PROTOCOL.md) |
| Who owns authority and cleanup? | [Architecture](docs/ARCHITECTURE.md) |
| What evidence would establish support? | [Acceptance and delivery](docs/DELIVERY.md) |
| What can I run today? | [Testing](docs/TESTING.md) and [scripted coverage](docs/host-replay.md#limits-and-remaining-work) |
| How do I change it? | [Contributing](CONTRIBUTING.md), [Rust style](STYLE.md) and [release limits](docs/RELEASING.md) |

The unpublished Cargo package is `koodu`. Koodu owns its product and delivery. Applecider is a [pinned dependency](Cargo.toml).
