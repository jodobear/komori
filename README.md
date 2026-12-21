# Koodu

Koodu is a native runtime for signed web napplets. Linux comes first, Android later.
Koodu is the working name. The planned name is Pyxis.

Koodu is built on [nappr, our planned Rust SDK and CLI](docs/PRODUCT.md#product-direction).
nappr holds the shared core and a CLI for inspecting builds. It has no browser engine and runs no napplets.
Each Koodu version adds the engine, containment and trusted UI for its OS.
The current inspector builds as `koodu`. There is no separate `nappr` release yet.

Start the [GTK4 and Relm4 inspector](desktop/) with `koodu`. Choose **Open**, then the signed JSON manifest and its HTML file. The inspector checks the signature and exact bytes, shows identity and domain requirements, and supports reload. Opening a replacement clears the old result, even if you cancel.

With no desktop portal, run `koodu MANIFEST HTML`. Use `koodu --inspect MANIFEST HTML` without a display. Neither mode runs the HTML or grants permissions.

**The inspector cannot execute napplets.** The isolated [Relm4 author trial](dev/browser/README.md#offline-author-trial) runs one frozen signed build, reloads it and closes. The parser trial connects the verified build to Rust sessions. It observes the module reading the empty namespace before DOMContentLoaded. [C8](docs/CONTAINMENT.md#c8-decision) delays that read until after load.

The [isolated WebKitGTK lab](dev/browser/README.md#guarded-fixtures) pairs Kehto preparation with native observation. Guards refused five named child cases. Each unlocked control produced an extra window. [Coverage and cleanup gaps](docs/CONTAINMENT.md) still block arbitrary builds. [Applecider SDK tests](docs/VERIFICATION.md) use a separate loopback network. No web domain is available.

## Start here

With the [prerequisites](docs/TESTING.md#local-checks) installed, run one real deadline test and then the native suite.

```sh
dev/check test coordinator approval_expiry_boundary_cancels_old_work_and_preserves_sibling
dev/check
```

| Question | Owner |
|---|---|
| What can an author do first? | [Product](docs/PRODUCT.md) |
| What still blocks execution? | [Kehto parity and outstanding guarantees](docs/CONTAINMENT.md#development-decision) |
| Which fixes could help other projects? | [Upstream opportunities](docs/UPSTREAM.md) |
| Which Kehto behaviors belong in Koodu? | [Runtime comparison and gaps](docs/KEHTO.md) |
| Which drafts, capabilities and launch rules apply? | [Protocol](docs/PROTOCOL.md) |
| Who owns authority and cleanup? | [Architecture](docs/ARCHITECTURE.md) |
| What evidence would establish support? | [Acceptance and delivery](docs/DELIVERY.md) |
| What can I run today? | [Testing](docs/TESTING.md) and [scripted coverage](docs/host-replay.md#limits-and-remaining-work) |
| Where should an agent start? | [Product roadmap and handoff](docs/HANDOFF.md#product-roadmap) and [engineering playbook](CONTRIBUTING.md#developing-with-agents) |
| How do I change it? | [Contributing](CONTRIBUTING.md), [Rust style](STYLE.md) and [release limits](docs/RELEASING.md) |

The unpublished Cargo package is `koodu`. Koodu owns its product and delivery. Applecider is a [pinned dependency](Cargo.toml).
