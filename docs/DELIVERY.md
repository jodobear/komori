# Acceptance and delivery

[The handoff](HANDOFF.md) owns sequencing. [Testing](TESTING.md) identifies runnable checks. This page defines the observations needed for product claims.

## Retired desktop coverage

The [last fixture revision](https://github.com/jodobear/applecider-uzel/tree/147203e007ae167d00b6d02138285254be32a603) preserves the Qt panels, fixed A/B pipe owner and their tests. Its executable and commands have no supported replacement. The old H and I labels refer to headless isolation and native lifecycle respectively. Koodu now owns both obligations. Track the desktop work in [issue #9](https://github.com/jodobear/applecider-uzel/issues/9). Ghostty testing belongs to Timeline.

Retain the [scripted grant regressions](host-replay.md#native-endpoint-lifecycle). Before claiming desktop support, exercise these cases again at the real application interface.

- Cross an expiry during admission. A held result, queued input and a late decision must all fail after replacement. Sweep expired siblings before presenting either decision.
- Advance the clock during rejected actions. Verify a read deadline against its actual admission time. A read timeout cannot extend authority. Expiry removes retained state, including after a previous timeout.
- Show denial and cancellation in trusted controls. Exercise explicit host suspension, fresh approval, reconnect and terminal close while a sibling continues. Check process loss, application exit, restart with empty permissions and no surviving child. Test OS sleep separately.

## Product cases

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
| Reload | Reload the local artifact and observe explicit host port closure. Crash or port loss removes the document and its work. A fresh launch still succeeds |
| Grant lifecycle | In the trusted host harness, hold a result and a pending decision across retirement. Both become stale. Freshly authorized work succeeds. Repeat across reload when a grant-bearing domain exists |
| Read | Use a pinned signed kind-0 fixture on an explicitly approved test relay. Refuse a different destination before I/O. Separately verify SDK refusal followed by EOSE reports a drop, unchanged revision and empty local view. Admit the same event with space. Host loss must stop delivery |
| Progress | Run two callers with different sources. Expire A during a burst. B still receives its own result. Check deadlines, loss, stale ranks, bounded queues and idle cleanup |
| Desktop | Exercise keyboard, focus, scaling, readable approval identity, cancellation, reload, close and shutdown on Debian/KDE Wayland. Record Hyprland separately |

Capture commits, artifact digest, SDK pin, engine build and settings, OS,
compositor, limits, commands, nonzero counts, timestamps, raw observations
and cleanup. Keep private traces outside source. Record unsupported and
unobserved cases separately. A missing observer blocks the claim. Compare
Paja on matching inputs and report differences against the [selected draft](PROTOCOL.md).
Review expectation changes independently. Keep regression inputs after fixes.

## Selected desktop stack

Use WebKitGTK 6 on GTK4. Start with Relm4 for trusted native controls. Keep a single execution adapter. The isolated comparison informed engine selection only. No release qualification, production containment, real grants or unchanged third-party app followed from the lab.

Recheck the actual engine build, effective settings, package update path and resource limits on Debian/KDE Wayland. Keep software rendering and optimized runs distinct. Measure first usable interaction, reload, idle CPU, process-tree memory and shutdown on matched inputs. Count every descendant. Do not substitute a title update for visible paint or real keyboard input.

Block execution if isolation cannot be established. Reopen engine selection only with a concrete failure and a separate decision. Follow [review rules](../CONTRIBUTING.md#review) and [release limits](RELEASING.md).
