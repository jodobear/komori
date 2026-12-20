# Oozel

Oozel is the working name for a native Linux developer runtime for web napplets.
The repository and Cargo package keep the name `applecider-uzel`.

**Today:** two trusted callers read signed profile fixtures through a Rust host.
Qt panels exercise that host. No web napplet runs here yet. See
[host replay and gaps](docs/host-replay.md), [desktop owner](docs/desktop-owner.md)
and [Qt acceptance](docs/desktop-panels.md).

## Build toward one working napplet

| Decision | Owner |
|---|---|
| Users, constraints, first workflow and exclusions | [Product](docs/PRODUCT.md) |
| Draft revisions, wire behavior and exposed capabilities | [Protocol](docs/PROTOCOL.md) |
| Isolation, authority, lifecycle and Applecider boundary | [Architecture](docs/ARCHITECTURE.md) |
| Executable acceptance, browser and UI trials, delivery order | [Delivery](docs/DELIVERY.md) |

Start with [the next check](docs/DELIVERY.md#next-check). Product targets do
not change [grant expectations](docs/grant-acceptance.md), the
[headless contract](docs/headless-contract.md), [independent controls](docs/headless-acceptance.md)
or [release policy](docs/RELEASING.md).
