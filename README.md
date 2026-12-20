# applecider-uzel

First read-only scripted Rust host. Host binds caller/source scope; per-grant SDK
stores verify Alice profiles. Revoke cancels pending request and suppresses old
callbacks. [Replay commands and gaps](docs/host-replay.md).

[Grant acceptance](docs/grant-acceptance.md), [headless contract](docs/headless-contract.md)
and [independent acceptance](docs/headless-acceptance.md) retain unchanged synthetic
controls. Runtime slice does not establish all H1 cases or platform support.

[Qt desktop panels](docs/desktop-panels.md) provides a trusted scripted host shell.
See its independent runtime acceptance gates and platform limits.

Release policy, candidate workflow and publication setup: [Releases](docs/RELEASING.md).
