# nappr and Koodu

## Product direction

Our goal is to make nappr the first choice for building napplet tools and
runtimes in Rust. Agents do the development here. They are also the primary
users we design the SDK and CLI for, including agents working in other repos.
An agent should be able to discover a supported operation, use it correctly
and recover from failure using the shipped examples, help and diagnostics.

| Name | Intended use |
|---|---|
| nappr SDK | Build Rust tools and hosts that verify artifacts and manage napplet sessions. Koodu is the first consumer of this work. |
| `nappr` CLI | Inspect and validate existing builds offline. Add testing, runtime launch and authoring workflows as real projects need them. |
| Koodu | Run signed web napplets unchanged. Linux and Android are ports of one runtime, each responsible for its own UI, containment and cleanup. |

The SDK and CLI share a name. Use "nappr SDK" for the library and "Applecider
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

## 2. Product and users

A napplet author should be able to open an existing web build on Linux, see
what it needs, run it unchanged and explain a failure without a production
account. A runtime developer should be able to replay the same case without
a display for decisions owned by Rust. Browser behavior needs a real engine.

Ship a local developer application first. The Rust core must work without
a window system. A separately running service with local or remote clients
is a later deployment choice. Keep UI and service lifetimes distinct in the
design even while one application starts and stops both.

## 3. First useful workflow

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
browser duties, headless runtime policy and SDK services.
Earlier experiments with Napp and the scripted host supply test ideas. Recheck each against
[the pinned contracts](PROTOCOL.md). Keep those runtimes independent.
The Linux milestone requires neither a separate nappr release nor a new
public Applecider API.
