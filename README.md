# Komori

Komori is a Linux napplet runtime under development. Its desktop app
currently inspects signed builds and local recordings without executing HTML.
The [isolated WebKitGTK lab](dev/browser/README.md#integrated-author-window)
previews prepared builds. See [verification results](docs/VERIFICATION.md)
and [containment gaps](docs/CONTAINMENT.md) for the limits of those trials.

[Kakko](docs/PRODUCT.md#product-direction), the planned Rust toolkit for
napplet hosts, has no separate release. Komori currently owns build
verification and session policy. Use the [napplet CLI](https://github.com/napplet/web)
to write and publish napplets.

## Quick start

Run `komori` to [inspect a local recording](desktop/README.md#debug-a-recording-in-gtk).
Paste a bare `naddr` or `nevent`, choose **Recording…** (Ctrl+Shift+O),
select the folder, then press Ctrl+Enter. Escape dismisses open panels before it can clear
the address. For offline CLI use, see [recording replay](desktop/README.md#replay-an-address)
and [address decoding](desktop/README.md#inspect-an-address-offline).

Run `komori` and choose **Open**, then the signed JSON manifest and its HTML
file. Cancelling either file choice clears the old inspection. Cancelling
the duplicate-event prompt restores it. See [local build inspection](desktop/README.md#inspect-a-local-build)
for reload and chooser behavior. Without a portal, run `komori MANIFEST HTML`.
Without a display, use `komori --inspect MANIFEST HTML`.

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
