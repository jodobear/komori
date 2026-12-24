# Komori

Komori is a native runtime for signed web napplets on Linux. It is built on
[Kakko](docs/PRODUCT.md#product-direction), our planned Rust toolkit for napplet hosts.

| Part | What it is | Runs napplets |
|---|---|---|
| Kakko SDK | Rust library that verifies builds and owns grants, sessions, expiry and cleanup rules | No |
| `kakko` CLI | Inspects and validates builds offline | No |
| Komori | The app. Adds a browser engine, containment and trusted approval UI to Kakko | Yes |

To write and publish napplets, use the [napplet CLI](https://github.com/napplet/web).
Kakko is the Rust counterpart of the [Kehto](https://github.com/kehto/web) runtime toolkit.

There is no separate `kakko` release yet. See the [rename plan](docs/RENAME.md).

Run `komori` and paste a bare `naddr` or `nevent` in the address field.
Choose **Recording…** (Ctrl+Shift+O), select a local recording folder,
then press Ctrl+Enter to resolve the address. Ctrl+L selects the address
for replacement. Escape clears it when the chooser is closed.
You can also start with `komori --recording DIRECTORY`.
Use `komori --inspect-address ADDRESS` without a display.
The report shows the requested identity and relay hint count. It contacts
no relays. A decoded address leaves the publisher and build unverified.

With a [local recording](desktop/README.md#replay-an-address), run
`komori --replay ADDRESS DIRECTORY`. It selects a signed event, prints an
exact pin and checks the bytes named by the signed hash. A replay cannot
tell you whether a newer version exists elsewhere.

To check a local build in the [GTK4 and Relm4 inspector](desktop/), choose **Open**, then the signed JSON manifest and its HTML file. The inspector checks the signature and exact bytes, shows identity and domain requirements, and supports reload. Cancelling file selection clears the old result. If another window already shows the same signed event, a separate prompt lets you show that window, keep another copy or cancel. Cancelling this prompt restores your previous inspection.

With no desktop portal, run `komori MANIFEST HTML`. Use `komori --inspect MANIFEST HTML` without a display. Neither mode runs the HTML or grants permissions.

**The inspector cannot execute napplets.** The [isolated author window](dev/browser/README.md#integrated-author-window) previews one prepared build from a signed recording. It checks the pinned event, publisher and exact HTML again before each launch. A different event with identical HTML still needs its own prepared build. After [renderer loss or a deadline](dev/browser/README.md#retry-an-interrupted-workspace-preview), the window shows the reason and lets the author retry the pin.

The parser trial connects the verified build to Rust sessions. It observes the module reading the empty namespace before DOMContentLoaded. [C8](docs/CONTAINMENT.md#c8-decision) delays that read until after load.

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
| How should the workspace look and behave? | [Design principles](docs/DESIGN.md) and [Aurora Black study](docs/VISUAL_DESIGN.md) |
| What still blocks execution? | [Kehto parity and outstanding guarantees](docs/CONTAINMENT.md#development-decision) |
| Which fixes could help other projects? | [Upstream opportunities](docs/UPSTREAM.md) |
| Which Kehto behaviors belong in Komori? | [Runtime comparison and gaps](docs/KEHTO.md) |
| Which drafts, capabilities and launch rules apply? | [Protocol](docs/PROTOCOL.md) |
| Who owns authority and cleanup? | [Architecture](docs/ARCHITECTURE.md) |
| What evidence would establish support? | [Acceptance and delivery](docs/DELIVERY.md) |
| What can I run today? | [Testing](docs/TESTING.md) and [scripted coverage](docs/host-replay.md#limits-and-remaining-work) |
| Where should an agent start? | [Product roadmap and handoff](docs/HANDOFF.md#product-roadmap) and [engineering playbook](CONTRIBUTING.md#developing-with-agents) |
| How do I change it? | [Contributing](CONTRIBUTING.md), [Rust style](STYLE.md) and [release limits](docs/RELEASING.md) |

The unpublished Cargo package is `komori`. Komori owns its product and delivery. Applecider is a [pinned dependency](Cargo.toml).

## License

Komori uses the [MIT License](LICENSE). The [signed test fixtures](dev/admission/README.md)
have separate terms, including local-use limits for the probe, its one-byte variant
and their manifests.
