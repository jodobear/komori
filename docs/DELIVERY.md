# Delivery and verification

## Next check

Reconcile [existing coverage](host-replay.md#limits-and-remaining-work) against [H and I](https://github.com/jodobear/rustic-applesauce/blob/master/docs/ROADMAP.md).
Start with two restricted reads, expiry during delivery and sibling progress.
Record missing runtime cases before selecting new work. Existing controls
remain mandatory. The first new web case is a local signed build with no
required domains and a tampered copy that must never execute.

## 9. Independent acceptance

From this checkout, run the checker controls and a native lifecycle regression
with the pinned toolchain and cached dependencies. Use a fresh target per tree.

```sh
export CARGO_TARGET_DIR="$(mktemp -d)"
python3 -B dev/check-grants.py --self-test
python3 -B dev/check-headless.py --self-test
cargo +1.100.1 test --offline --locked --test coordinator approval_expiry
```

Require nonzero selections. Controls test the checker. Use [runtime replay](host-replay.md),
[desktop trials](desktop-owner.md#durable-acceptance) and [GUI checks](desktop-panels.md)
for their respective claims. For SDK changes follow [paired downstream replay](host-replay.md#exact-sdk-downstream-replay).

### New cases to specify before feature work

These cases need executable drivers. No row below establishes current support.
Freeze inputs and expected outcomes outside the implementation. Record fixture
source, license, manifest ID, content hash and expected domains. Include an
independently authored build alongside the minimal fixture. Keep signed test
inputs local and use a controlled relay, never a production account. Require each
checker to reject a trace missing the decisive observation.

| Case | Success and nearest failure |
|---|---|
| Build | Launch a compatible unmodified artifact. Reject corrupt signature, changed byte, duplicate hash and missing required domain before execution. Missing optional domain still launches |
| Binding | First script observes only allowed domains. Valid handoff succeeds. Malformed or repeated handoff, navigation or replaced document cannot inherit access |
| Containment | Observe an allowed host operation and prove the observer works. Record zero unauthorized network, filesystem, device or native calls. Check storage separation after relaunch |
| Reload | Reload the local artifact and observe the old port close. Crash or port loss removes the document and its work. A fresh launch still succeeds |
| Grant lifecycle | In the trusted host harness, hold a result and a pending decision across retirement. Both become stale. Freshly authorized work succeeds. Repeat across reload when a grant-bearing domain exists |
| Read | Use a pinned signed kind-0 fixture on an explicitly approved test relay. Refuse a different destination before I/O. Refused insertion followed by EOSE reports the drop, unchanged revision and empty local view. Control admits the same event with space |
| Progress | Run two callers with different sources. Expire A during a burst. B still receives its own result. Check deadlines, loss, stale ranks, bounded queues and idle cleanup |
| Desktop | Exercise keyboard, focus, scaling, readable approval identity, cancellation, reload, close and shutdown on Debian/KDE Wayland. Record Hyprland separately |

Capture commits, artifact digest, SDK pin, engine build and settings, OS,
compositor, limits, commands, nonzero counts, timestamps, raw observations
and cleanup. Keep private traces outside source. Record unsupported and
unobserved cases separately. A missing observer blocks the claim. Compare
Paja on matching inputs and report differences against the [selected draft](PROTOCOL.md).
Review expectation changes independently. Keep regression inputs after fixes.

## 10. Browser engine decision

Compare one small GTK4 host with two candidate engines. First require verified
launch, binding, containment, retirement and browser-state isolation. Pass the
same cases with existing web artifacts. Run the browser cases in a disposable
profile with no personal state, a controlled network and independent observers.
Keep the SDK relay trial separate. A rendering demo cannot qualify an engine.

| Candidate | Reason to try | Evidence needed |
|---|---|---|
| [WebKitGTK 6](https://docs.rs/webkit6/latest/webkit6/struct.WebView.html) | GTK widget, explicit [ephemeral sessions](https://docs.rs/webkit6/latest/webkit6/struct.NetworkSession.html), [Debian 13 security coverage](https://www.debian.org/releases/trixie/release-notes/issues.en.html#limitations-in-security-support) | Verify enforcement in the shipped configuration. A private session alone cannot prevent network traffic |
| [Servo GTK](https://github.com/nacho/servo-gtk/tree/c78c94079337803173fd40e69f5f7cd62347cac7) | Same GTK host, Rust embedding | Verify actual process sandbox, script timing, port transfer and storage controls. The [widget pin](https://github.com/nacho/servo-gtk/blob/c78c94079337803173fd40e69f5f7cd62347cac7/Cargo.toml) omits Servo's default features. Assign patch ownership under [best-effort LTS](https://book.servo.org/embedding/lts-release.html) |

Among qualifying engines, compare repeated paired cold launches, first usable
frame, idle CPU, aggregate process memory, reload latency, package size and
maintenance burden on the same machine. Record samples and variability.
Choose one for the first release. If neither qualifies, keep the scripted
host and document the blocker. Avoid maintaining two production backends.

## 11. Native UI decision

Start the trial with [Relm4](https://relm4.org/book/) over GTK4-rs. Both
engines can use GTK4. Compare a plain GTK4-rs component only if Relm4 impedes
lifecycle or binding control. [Wayle](https://github.com/wayle-rs/wayle/blob/e4a1e0d62cc16984439e4cb5b4634589a4619222/Cargo.toml)
illustrates separation of shell, widgets, settings and styling. Ordinary
windows must work without compositor-specific modules or layer-shell.
Retain Qt as the scripted baseline. Require the same lifecycle evidence
before replacing it. Debian 13 excludes Qt WebEngine from its browser
security coverage. No production framework change is approved here.

## 12. Order and stopping points

| Step | Deliverable | Exit |
|---|---|---|
| H | Existing two-grant Rust core | Preserve [independent cases](headless-acceptance.md), report gaps and satisfy all H closure evidence |
| I | Existing native desktop lifecycle | Target build and observed suspend, reconnect, expiry, close and cleanup. Keep the separate timeline requirement in Applecider |
| Web trial | After lifecycle evidence, freeze cases and evaluate engines and native controls | Record one choice and rejected candidates with reasons. Stop if isolation is unproven |
| Developer runtime | One verified local build, trusted inspector, optional shell, reload and close | Repeat the [author workflow](PRODUCT.md#3-first-useful-workflow) with an existing compatible napplet and documented limits |
| Scoped network exercise | Host read through public SDK and controlled relay | Observe denial, verified result, cancellation and cleanup before proposing a domain |
| Expansion | One requested domain or second real napplet at a time | Pin behavior, test isolation under concurrent use and preserve earlier cases |
| Service exploration | Only after a local workflow and a concrete detached-client need | Resolve authority and execution placement before exposing a transport |

H and I refer to existing parent gates. Later rows describe proposed work
outside the selector. They neither reopen completed work nor grant execution
or release approval. Use [contribution checks](https://github.com/jodobear/rustic-applesauce/blob/master/CONTRIBUTING.md#checks)
for each change. Publish only demonstrated capabilities under [release policy](RELEASING.md).
