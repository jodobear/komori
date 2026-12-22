# Acceptance and delivery

[The handoff](HANDOFF.md) owns sequencing. [Testing](TESTING.md) identifies runnable checks. This page defines the observations needed for product claims.

## Retired desktop coverage

The [last fixture revision](https://github.com/jodobear/koodu/tree/147203e007ae167d00b6d02138285254be32a603) preserves the Qt panels, fixed A/B pipe owner and their tests. The inspector replaces file inspection only. Keep headless isolation and native lifecycle obligations below. The private pipe protocol stays retired. Track the desktop work in [issue #9](https://github.com/jodobear/komori/issues/9). Ghostty testing belongs to Timeline.

Retain the [scripted grant regressions](host-replay.md#native-endpoint-lifecycle). Before claiming desktop support, exercise these cases again at the real application interface.

- Cross an expiry during admission. A held result, queued input and a late decision must all fail after replacement. Sweep expired siblings before presenting either decision.
- Advance the clock during rejected actions. Verify a read deadline against its actual admission time. A read timeout cannot extend authority. Expiry removes retained state, including after a previous timeout.
- Show denial and cancellation in trusted controls. Exercise explicit host suspension, fresh approval, reconnect and terminal close while a sibling continues. Check process loss, application exit, restart with empty permissions and no surviving child. Test OS sleep separately.

### Desktop isolation and shutdown

Run GUI trials on a disposable KWin virtual display. Give each run its own HOME, XDG directories and private D-Bus with service activation disabled. Never inherit the user’s display, bus or settings. Keep all processes inside the disposable session. Before each input or capture, verify the display connection, window owner and focus. Capture only through that connection. Abort on unknown windows or lost ownership.

Test application quit, window close and SIGINT separately with work pending. Repeat stop during shutdown. Cancel outstanding work once, discard queued actions and preserve the first shutdown deadline and any earlier work deadline. Require observed authority removal, no late delivery, normal exit and independent confirmation that every child was reaped. An EOF alone proves nothing. Fail on timeout, watchdog intervention, forced cleanup or any unreaped process. Record the tested binaries, display, exit status and cleanup on every run.

## Isolated development

Use [measured Kehto parity](CONTAINMENT.md#development-decision) as the
minimum for each comparable behavior. Continue unrelated work when a stronger
claim lacks evidence. Record limitations beside results. Product qualification
below remains separate from permission to run controlled experiments.

## Product cases

See [local drivers and gaps](VERIFICATION.md). No row below establishes product support.
Freeze inputs and expected outcomes outside the implementation. Record fixture
source, license, manifest ID, content hash and expected domains. Include an
independently authored build alongside the minimal fixture. Keep signed test
inputs local and use a controlled relay, never a production account. Require each
checker to reject a trace missing the decisive observation.

| Case | Success and nearest failure |
|---|---|
| Build | Launch a compatible unmodified artifact. Reject corrupt signature, changed byte, duplicate hash and missing required domain before execution. Missing optional domain still launches |
| Binding | First script observes only allowed domains. Valid handoff succeeds. Malformed or repeated handoff, navigation or replaced document cannot inherit access |
| Containment | Require [prevention](CONTAINMENT.md#c6-plan) before child creation or unauthorized navigation, including transient contexts. Observe an allowed host operation and prove the observer works. Record zero unauthorized network, filesystem, device or native calls. Check storage separation after relaunch |
| Reload | Reload the local artifact and observe explicit host port closure. Retire on crash, observed port loss or overdue work. [Silence](PROTOCOL.md#port-retirement) cannot date a closure. A fresh launch still succeeds |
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

Use WebKitGTK 6 on GTK4. Start with Relm4 for trusted native controls. Keep a single execution adapter. The isolated comparison informed engine selection only. One unchanged third-party build reached [canvas initialization](VERIFICATION.md#compatibility-comparison) in isolation. Production containment, grants in the browser and release qualification remain open.

Recheck the actual engine build, effective settings, package update path and resource limits on Debian/KDE Wayland. Keep software rendering and optimized runs distinct. Measure first usable interaction, reload, idle CPU, process-tree memory and shutdown on matched inputs. Count every descendant. Do not substitute a title update for visible paint or real keyboard input.

Block execution if isolation cannot be established. Reopen engine selection only with a concrete failure and a separate decision. Follow [review rules](../CONTRIBUTING.md#review) and [release limits](RELEASING.md).
