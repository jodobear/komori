# Kakko and Komori

Komori currently verifies signed builds and replays local recordings on
Linux. It executes no HTML. Prepared builds run only in the separate
[WebKitGTK lab](../dev/browser/README.md). See [current evidence](VERIFICATION.md).

## Product direction

Our goal is to make Kakko the first choice for building napplet tools and
runtimes in Rust. Agents do the development here. They are also the primary
users we design the SDK and CLI for, including agents working in other repos.
An agent should be able to discover a supported operation, use it correctly
and recover from failure using the shipped examples, help and diagnostics.

| Planned component | Intended use |
|---|---|
| Kakko SDK | The Rust core. Verifies builds and owns grants, sessions, expiry and cleanup order. Has no browser engine and no UI. Komori and other hosts build on it. |
| `kakko` CLI | A developer tool built on the SDK. Inspects and validates builds offline. Add testing workflows when real projects need them. It does not run napplets. |
| Komori | The runtime app. Runs signed web napplets unchanged on Linux. Adds a browser engine, containment, trusted approval UI and cleanup to the SDK. |

Kakko is a developer toolkit, not an end-user product. Komori is the product.

Kakko is the Rust counterpart of [Kehto](https://github.com/kehto/web):
its `runtime`, `acl`, `firewall` and `nip` packages. Komori plays the part
Paja plays for Kehto, with native containment, and grows into the product.
Authoring, signing and publishing stay with the [napplet CLI](https://github.com/napplet/web).
Kakko does not publish.

The SDK and CLI share a name. Use "Kakko SDK" for the library and "Applecider
SDK" for the Nostr dependency. Existing SDK pins and replay checks refer to
Applecider. See the [README](../README.md) for what works today.

Develop each workflow end to end in this repository. Start with the caller's
input and finish with an observable result, refusal and cleanup. Keep changes
to the tools and their callers together while we learn. Use [agent trials](../CONTRIBUTING.md#developing-with-agents)
to decide which internal tools deserve public support.

## 1. Principles

Restrictions define what a napplet can rely on. The runtime verifies the exact
build, limits its authority and makes refusal observable. Keep the same limits
during development, reload and recovery. A feature earns a place when a real
napplet needs it and a test demonstrates both permitted and denied behavior.

The [workspace design](DESIGN.md) gives each napplet instance its own native
window. Users can tile windows together and control them from a compact bar.
This describes the intended experience beyond the single-build author workflow.

## 2. Product and users

A napplet author should be able to open an existing web build on Linux, see
what it needs, run it unchanged and explain a failure without a production
account. A runtime developer should be able to replay the same case without
a display for decisions owned by Rust. Browser behavior needs a real engine.

Ship a local developer application first. The Rust core belongs to the Kakko
SDK and must work without a window system, so tests can replay Rust-owned
decisions without a display. The core is not a runtime. A napplet is HTML and JavaScript, so running one
needs a browser engine, and only the runtime has one.

We do not plan a headless runtime or a server mode. A napplet with no UI is
a Nostr bot, and a native bot is simpler and safer. A server runtime viewed
from a phone adds a host that holds keys or grants, while the phone can read
relays directly. If authors need automated tests in a real engine, add them
as a Kakko workflow, not a separate product.

## 3. First useful workflow

The inspector covers local verification in step 1 and read-only reload
and close. The remaining execution workflow describes the milestone.
See the [handoff](HANDOFF.md#product-roadmap) for its gates.

1. Open a local signed manifest and its self-contained HTML artifact. Show
   author, build hash and required versus optional domains in native controls.
   Explain invalid input or missing requirements before running any code.
2. Run one compatible build in a sandbox. Show available domains, bound
   document, current grant and last decision. A napplet cannot draw trusted
   approval controls. Keep the identity visible beside any decision.
3. Inspect a bounded timeline of launch, request, refusal, timeout and cleanup
   events. Show which layer failed. Omit payloads, keys and unrelated relay
   metadata. Offer an explicit retry only after the previous operation ends.
4. Reload after a rebuild. Retire the old document, verify the replacement
   and show its new identity. A failed reload leaves no live previous grant.
5. Close and observe cleanup. Reopening starts without approvals or demand.

The first demonstration needs no optional domains. Next, exercise shell
readiness with a compatible build. A separate developer exercise runs a scoped
read against a controlled relay. [Capability gates](PROTOCOL.md#6-capability-policy)
determine when a napplet may request it.

**Outside this milestone:** arbitrary development URLs, hot reload servers,
catalogs, signing, publication, wallets, file access for napplets, persistent
workspace, multi-user service, remote control and embedded devices. Local file
selection belongs to trusted host code. Keep the existing build bytes intact.
Do not translate HTML into native widgets.

Paja supplies comparison workflows. The [Kehto map](KEHTO.md) separates
browser duties, Rust policy and SDK services.
Earlier experiments with Napp and the scripted host supply test ideas. Recheck each against
[the pinned contracts](PROTOCOL.md). Keep those runtimes independent.
The Linux milestone requires neither a separate Kakko release nor a new
public Applecider API.
