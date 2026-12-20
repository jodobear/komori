# Signed lab inputs

Local test probe, one-byte variant and manifests created here for these trials. Local use only under project terms, no publication license granted. Signed once with nostr-tools 2.23.3 and a disposable test key. The title change preserves executable script. The parent message is a lab witness. It would violate the single window handoff rule in a protocol test. No domain or bridge required.

The independent pair comes from the engine trial. [napplet/web conformant fixture](https://github.com/napplet/web/tree/f9e9af50227a140ae3982ec78283805796fd089a/tests/fixtures/napplets/conformant), [MIT](LICENSE), module inlined before local signature. No upstream author signature or U5 credit. [Digests](SHA256SUMS) cover exact bytes including manifest IDs. Never regenerate expected inputs during replay.

Build the SDK probe with `cargo +1.100.1 build --locked --example verify_fixture` with an explicit CARGO_TARGET_DIR. Run `python3 dev/admission/check.py` or append one case name. Zero exit means expected disposition observed, including refusal. The probe checks signed events, the Python oracle checks the local draft subset. Neither accepts arbitrary paths or launches an application.
