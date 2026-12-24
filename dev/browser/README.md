# Isolated WebKit trial

Run on Debian 13 amd64 with unprivileged namespaces, bubblewrap, dbus-daemon,
kwin-wayland, python3-dbus, python3-gi, gir1.2-gtk-4.0 and gir1.2-webkit-6.0.
For separately unpacked matching WebKit, JavaScriptCore and Soup typelibs,
set GI_TYPELIB_PATH to their single directory. Web transport trials also
need a C compiler, pkg-config and matching WebKitGTK 6 development files
(`webkitgtk-web-process-extension-6.0`). Start at repository root with
[locked dependencies](../../docs/TESTING.md#local-checks) cached.

```sh
export TMPDIR="$(mktemp -d)"
export CARGO_TARGET_DIR="$TMPDIR/target"
cargo +1.100.1 build --locked --offline --example verify_fixture
python3 -B dev/browser/trial.py all
python3 -B dev/browser/trial.py valid --disable-observer
```

Add `--replay` to a fresh case or group to check each receipt immediately
after launch. See the [runner selections](trial.py#L711) for group names
and [binding case lists](binding.py#L81) for the author and workspace
members. Run each relevant group separately.

The disabled-observer control above must fail with
`first script or execution witness missing or unexpected`.
A setup error gives no credit. To check existing records, run
`python3 -B dev/browser/trial.py ports --verify DIRECTORY` with the
original individual case, directory and case-specific options.
Use `--replay` and `--verify` separately. Both require observers.
The port trial challenges fourteen altered observations. Keep printed
directories private. Each preserves arguments, hashes, start time,
raw observations, logs and wrapper status on completion. Never launch inner
scripts separately. Missing isolation or missing evidence blocks the trial.

| Case | Required observation |
|---|---|
| valid, optional | Exactly one KOODU_FIRST between two control messages |
| changed, required | Admission refuses bytes or shell. Only control scripts run |
| transport | One source-checked handoff, one reply on the transferred port, explicit close, frame removed |
| nested | Same exchange with a real child context. Detect one child, reject, close and remove. **Counterexample to prevention** |
| transient | One native extra window, removed before the parent observes the reply. **Counterexample to sampling** |
| ports | Four peers answer once. Closed and silent peers give no further reply or event over three seconds. Live and delayed controls answer again. Require a server observation of the delayed reply at least 500 ms after arming |
| death | Terminate sole renderer via pidfd with pending work. Require GTK termination signal and clean client exit |
| suspend | Observe stopped renderer via procfs. Issue both quit requests before resuming it |
| quit, close, interrupt | Twice request main loop shutdown, GTK window close or SIGINT with loopback request outstanding |

Each run uses fresh mount, network and PID namespaces, a private home, a bus
without service directories and a virtual KWin socket. Check socket peer,
compositor-reported window owner and focus before load, reading observations
and dispatching shutdown. Unknown windows fail. Software rendering only.
The HTTP observer requires an initially empty cookie, its return on allowed
requests, no forbidden GET and disconnection during teardown. The sandboxed
control reports a localStorage exception and a CSP violation. The Python probe drops its WebView while the GTK loop is still running.
A native weak reference must clear before interpreter shutdown. The supervisor
waits for client exit, reaps adopted helpers and requires ECHILD and renderer
disappearance. Helper status 143 is allowed only during deliberate renderer death.

## Transport and containment

Use `python3 -B dev/browser/trial.py transport` and repeat with `nested`.
Run `transport --disable-observer` through the same launcher. Expect
`transport or containment observation mismatch` with no observed handoff.

These cases use the single known head in the locally signed independent
fixture. The [test page](transport.html) checks the [pinned launch
profile](../../docs/PROTOCOL.md#first-launch-profile). An attempted frame
request must produce a parent CSP violation before srcdoc insertion. Inside
the opaque sandbox, the first script installs an empty namespace, transfers
one port and retains its peer in a closure. The probe checks WebRTC peer
connection constructors, host and child storage, the loaded heading and a
blocked fetch. The private port carries lab observations only. The parent
records the actual endpoint close call, frame removal and child count.
The external server observes the allowed control and would record either
forbidden GET. Each replay must reject ten altered observations.

WebKitGTK 2.54.3 permits the sandboxed srcdoc under `frame-src 'none'`.
With the same policy, adding a blank iframe creates a child context.
The parent observes it at the next reply, after creation. A passing
`nested` trial preserves this failure. Keep arbitrary builds disabled.
Event-time checks cannot exclude transient children.

## Native frame controls

Run `python3 -B dev/browser/trial.py` separately with `transport`, `nested`
and `transient`. Each builds [a test extension](frames.c) from source and
mounts it read-only in the isolated session. Replay with the same compiler
and libraries. The receipt binds the module, sources and log.
[Offline challenges](test_frames.py) run in local CI. They check the parser
only. Run the real display controls after observer or engine changes.

The default script world's window-object-cleared signal identifies native
windows in one page. Require two distinct frame IDs for transport and a
third in both child controls. Require matching wrapper releases. Infer topology
from the fixed fixture, since these events supply no parent ID. The transient
child is created and removed before the reply. Parent counts zero. A native
positive refutes prevention even then. Script-world observation may affect
timing. A missing notification cannot exclude allocation. Wrapper release
alone establishes neither core frame destruction nor application-owned cleanup.

## Guarded fixtures

Use the [Kehto source pin and Node version](../../docs/TESTING.md#kehto-reference)
with the setup above. The loader checks the ten admission files plus
`napplet-srcdoc.ts` before import. Set KEHTO_WEB to the local tree root.
Use separate targets and temporary directories for concurrent runs.

```sh
python3 -B dev/browser/test_containment.py
python3 -B dev/browser/trial.py containment
python3 -B dev/browser/trial.py guard-transport --verify DIRECTORY
python3 -B dev/browser/trial.py guard-transport --disable-observer
```

Last command must fail with `missing native observer` after successful
transport. Replay each trial with its printed directory and original case
on the same clean revision. Replay regenerates the plan and observer before
checking the receipt and observations. Receipts detect accidental changes.
Anyone able to rewrite all evidence could replace the receipt too.

`all` retains the original no-Node trials. `containment` requires the 16
[guard and control cases](containment.py), [shell readiness](#shell-readiness) and five [staging cases](#staged-module). Local CI runs the synthetic
checker challenges only. Use the real matrix on engine, preparation, observer
or adapter changes. [Acceptance and limits](../../docs/CONTAINMENT.md)
distinguish fixture events from engine facts.

- Pair `guard-` and `control-` with transport, static, blank, inline,
  transient and markup. Static refusal creates no frame. Its null removal flag
  means no removal was necessary. Inline refusal occurs at element creation.
- `guard-install-failure` omits the prelude. `guard-partial` receives a
  valid hello with the locks disabled. Require zero first-script markers.
- `guard-reload` requires two launches. `guard-recover` requires a partial
  install refusal followed by a successful fresh launch in the same view.

## Shell readiness

Use the guarded setup above. Run the original optional fixture separately
from the diagnostic peer.

```sh
python3 -B dev/browser/trial.py optional --replay
python3 -B dev/browser/trial.py guard-shell --replay
python3 -B dev/browser/trial.py guard-shell --disable-observer
```

The final command must fail with `missing native observer`. Both positive
cases verify the same signed optional input. The [diagnostic generator](shell.mjs)
replaces the fixture script with an entry marker and observes the private
channel inside the fixed child. It leaves Kehto's prelude intact. The
[host](shell.html) loads the same nine pinned modules as the
[Node trial](../kehto/ready.mjs), with relative imports resolved in memory.

Across three successive frames offer shell, omit it, then offer it again.
Require one opaque-origin hello with one port per frame. Count automatic
ready messages before any shell method call. Expect one, zero and one.
Check CSP, Trusted Types, locked factories and globals before marking the
frame armed. Only the bootstrap starts its port. Require initialization on
the first ready when offered. Hold delivery until the early callback is
registered and check the count before any duplicate. Send extra
ready messages over the actual port until each frame has sent two.
A marker on that same port bounds the reply observation. Require one, zero
and one initialization at both ends, one matching callback per registration,
frozen environment and zero service calls. Reuse the window ID and replay
the retired callback. Require no stale dispatch, explicit port closure,
empty registries, frame removal, native wrapper release and helper cleanup.

The entry and drain markers are local test traffic. This checks a Kehto
exchange in WebKitGTK. It confers no Komori shell authority and cannot
establish remote port closure from silence.

## Binding and process ownership

Use the guarded fixture prerequisites, the same pinned Rust toolchain and
the same clean revision for launch and replay. Include the [demo prerequisites](#isolated-relm4-demo). Run these separately from
`all` and `containment`.

```sh
python3 -B dev/browser/test_binding.py
python3 -B dev/browser/test_ownership.py
python3 -B dev/browser/trial.py binding
python3 -B dev/browser/trial.py bind-valid --verify DIRECTORY
python3 -B dev/browser/trial.py bind-valid --disable-observer
```

Expect the last command to fail with `missing native observer` after
a working handoff. The two offline tests challenge the checkers only.
[The host](bind.html) receives messages from actual sandboxed frames.
[The extension](frames.c) independently counts transferred ports on each
parent message. Only the host checks message shape and source, intercepts
close calls by endpoint identity and checks frame removal. Lab output
uses the parent's title. No extra diagnostic message from the bound child.

| Cases with the `bind-` prefix | Required observations |
|---|---|
| valid, foreign | [Pinned preparation](bind.mjs) keeps the independent fixture's author script intact. Bind once. Reject a transfer from an unregistered opaque sibling without replacing the first binding |
| missing, malformed, shape, type | Synthetic peers replace the entire document. Require timeout after load, two transferred ports, an extra field or a wrong message type respectively. Close every rejected transfer exactly once |
| duplicate, held-duplicate | Synthetic peers send a second hello after acceptance or while the first port is held. Invalidate and close both ports |
| stale, reload, sibling | Close pending or bound ports before replacement. Discard a delayed bind and an old local completion. Accept the fresh completion. A sibling can finish binding after replacement |
| progress | Keep a synthetic sibling bound during replacement. Reject the old local completion. Require a round trip over the sibling port after replacement, then one local delivery across two attempts after the replacement closes |
| overdue | Hold local work for three synthetic peers across a Rust deadline. Require explicit host retirement, three distinct discarded callbacks and one fresh sibling delivery |
| death, suspend | Keep a bound frame and the parent's HTTP request live. Require real renderer termination or two stop acknowledgements while the renderer remains stopped |
| child-hello, child-load, child-port, child-release | Disposable peer with a persistent child. Observe an extra native window and immediate revocation at the named check. Require fresh local delivery. Retry the held callback after replacement |
| clean-release | Release twice with no child while still bound. Require one delivery and one refusal |
| repeat | Require eight consecutive bindings, closes, removals and native wrapper releases |
| demo | Show the frozen fixture, reload and retire the second binding through native controls |

The hello and load peers use one credential-free image request to
`/barrier`. The parent releases it via `/resume` after observing the desired
order. The server must see no cookie on the image request. These synthetic
peers have no Kehto bootstrap. They test revocation after detection, without
granting services. Keep the transient control as a counterexample to sampling.

The [Rust lab owner](owner.rs) starts GTK as a child and reaps adopted helpers.
The outer supervisor verifies GTK ownership, records the renderer's sandbox
parent before shutdown and requires no adopted children of its own. Only that
sandbox parent may return 143 in the termination case. Other helpers must exit
normally. The suspension case arms a 500 ms Rust timer after the confirmed
stop. Wait for expiry before crediting shutdown. The five-second shutdown
budget spans both stop requests, client exit and helper collection. These
are test parameters. The experiment resumes the renderer after both requests.

For `bind-overdue`, the peers announce their test roles over transferred
ports. One closes its end, one goes silent and one schedules a late reply.
A fourth stays responsive. The supervisor stops the renderer, observes the
stopped process, then arms a 500 ms Rust timer. Only after expiry and a
second stopped-process check does it resume the renderer and release the
local response. The parent retires the first three ports and frames, drops
each held completion and checks another round trip on the fourth port.

The deadline runs outside the renderer. JavaScript cleanup runs after
resume. Role announcements do not prove remote closure or its timing.
The trial checks local callback rejection. It does not time the scheduled
reply. These local test messages grant no authority. No heartbeat is involved.

## Staged module

Use the guarded prerequisites. The containment group includes five
`stage-` cases. The [preparer](stage.mjs) checks the known independent
fixture hash and removes its only module before parsing. The [extension](frames.c)
installs a [single-use listener](stage.js) at window initialization.
It compares the original and installed functions and property flags in that
document. Only after successful checks does it append the module with entry
and completion diagnostics. The extension hashes the actual script text at
the entry marker. A changed probe requires independent review of that digest.

| Case | Required outcome |
|---|---|
| stage-ready | One hello, armed then entry with the expected module hash, completion and cleanup |
| stage-missing | No bootstrap, no hello and no entry |
| stage-frame, stage-hint | Omit one lock group. A hello arrives but the gate refuses entry |
| stage-partial | One original method stays read-only. Even with both lock groups requested and a valid hello, refuse entry |

These are installation checks for the fixed document. Changed functions and
flags cannot prove each method's semantics. Diagnostic messages belong only
to this trial. The test uses a different release schedule than normal HTML.

## Isolated Relm4 demo

The binding group includes `bind-demo`. Install the [desktop build
prerequisites](../../desktop/README.md), WebKitGTK 6 development files,
Tesseract and English data. With the same isolated setup, pinned Kehto
tree and built fixture verifier, run from the root.

```sh
python3 -B dev/browser/trial.py bind-demo --replay
```

The printed evidence directory contains `demo-1.png` and `demo-2.png`.
The [lab client](demo.rs) uses the locked desktop dependencies in a separate
build under CARGO_TARGET_DIR. It accepts only the fixed cases under the Rust
owner. Never start this binary directly. The test window appears on the
private virtual compositor. The supervisor activates GTK Reload and Close
signals through the fixed control pipe. Close retires the live binding before
the two shutdown requests. The signed input goes through normal pinned
preparation, separate from the staged diagnostic trials.

A fixed delay once captured the toolbar above an empty preview. The client
now rejects a deliberately empty GTK snapshot before each capture. An
empty paint tree during startup also needs another frame. The same
three-second deadline covers waiting for dark pixels inside the WebKit widget, or
their absence after refusal. This only selects a capture for the fixed
black-on-white fixture. GTK's Cairo renderer rasterizes the widget snapshot
offscreen. The live window still uses the original renderer. With six
synchronized displays on one CPU the first offscreen render through the
window renderer could block GTK for about two seconds. See [#36](https://github.com/jodobear/komori/issues/36).

Each `KPAINT` line in the private log records start
and finish in microseconds since capture was requested. `EmptyTree` means
GTK supplied no paint node. `MissingInk` and `RetainedInk` describe the
wrong preview for a heading and a refusal respectively. Even `Saved` fails
at or beyond three seconds. Replay requires ordered attempts, a single
timely save per image and the right pixel test for each preview. Review
each GTK snapshot. [The checker](demo.py) uses OCR for fixture, status and
control labels and checks the exact title sequences. The
supervisor checks focus and records two samples of GTK PID, resident KiB and
open descriptors. Those samples exclude helpers. Neither GTK snapshots nor
signal activation establish compositor paint, physical input or resource
stability. On stop the model releases the unparented WebView while GTK can still
dispatch events. Require the main frame's release on normal shutdown even
if the process observer reports no surviving child. The test leaves the
installed inspector unchanged.

## Integrated author window

Run the [demo prerequisites](#isolated-relm4-demo) first. From the repository
root with the fixture verifier built and `KEHTO_WEB` set, run

```sh
python3 -B dev/browser/trial.py workspace --replay
```

The [workspace selection](binding.py#L81) runs independent sessions.
Use an individual case name in place of `workspace` to replay it alone. The supervisor sends Ctrl+Q immediately
in `author-idle`, after Ctrl+O in `author-inspect` and after Ctrl+O and
Ctrl+Enter in `author-first`. The first two must exit without navigation
or a pending request. The third must bind the unchanged pair once and
discard held work on Close. Check one, two and three captures respectively.

For `author-workspace`, review `demo-1.png` through `demo-9.png` in its printed evidence directory.
A private KWin compositor sends keyboard shortcuts to one focused GTK window.
Open checks a staged `naddr` against a local recording. The supervisor
stages signed files in `recording/events` and the HTML under its signed
SHA-256 in `recording`. Preview and Reload check the exact event ID and
publisher again. The lab checks prepared identity before opening the staged
HTML and compares the verified bytes with the original preparation input. The supervisor checks the engine and settings before Go.
The window offers no file chooser, relay connection, signing or grant.

Host history keeps the last eight native events in memory for this window.
It records signed selection, inspection, admission and refusal, native
session open and close, test prompt creation and expiry, stale prompt
rejection, and WebKit navigation denial. A pending test prompt comes from
the lab host. There is no app permission request or grant. The history
shows no event content, identity, address or path.

GTK uses native session state for the bound and closed labels. The fixed
lab parent's title still supplies the raw replay report. Before the first
bound capture the lab sets a title with a marker and a second-generation
suffix, while GTK captures generation one with its native history. Replay
requires the title probe, checks the raw reports separately, then uses OCR
to check the full visible history and reject the marker. The existing
file, frame, paint, keyboard and process checks still apply.

The [substitute](substitute.json) uses the same HTML, identifier and timestamp
with a different publisher. It was signed once with a disposable key using
nostr-tools 2.26.1. The trial verifies its signature and HTML hash separately.
It never prepares a document from that event.

| Capture | Action and result |
|---|---|
| 1 | Empty workspace. No staged input reads or document. |
| 2 | Ctrl+O reads a different publisher's address and the original event. Refuse the mismatch without reading staged HTML. |
| 3 | Stage the substitute. Ctrl+O matches the address but finds no prepared preview. Skip staged HTML again. |
| 4 | Restore the original event and its address. Ctrl+O inspects the build. Show publisher, hash and domain requirements. Preview stays blank. |
| 5 | Swap just the signed event. Ctrl+Enter rejects the identity before reading staged HTML. |
| 6 | Restore the event and change one HTML byte. Ctrl+Enter refuses Preview before navigation. Clear the identity. |
| 7 | Restore the original bytes. Ctrl+Enter opens a verified preview with no grant. |
| 8 | Change the same file again. Ctrl+R disconnects the session and refuses the changed build. The first frame disappears. |
| 9 | Restore the original. Ctrl+R retries, opens a second frame and rejects the old decision. |

Run `author-selection --replay` through `trial.py` for the two-event
recording. At capture 4 both publishers' events are present. Captures 5 and
8 move the pinned event out of `events`, leaving the valid same-hash
substitute. Preview and Reload refuse before touching the staged HTML.
Capture 6 still checks tampered bytes before Preview. Capture 9 restores
the pin and binds the prepared original again. The shared selector's Rust
test covers a separate named winner change while the older pin still exists.
That older/newer pair has no prepared preview.

Ctrl+Q retires the second session. The supervisor waits for native frame
release and the parent's removal report before asking the owner to stop twice.
The five-second cleanup budget starts at Close. In an earlier run the owner
stopped after DOM removal but before WebKit released the child wrapper.

The observer checks GTK key events, window focus, file access, captures and
native session order. File watches pair access with a read-only close on
each private path. Both events must close before an artifact read in the
two-event case. The checker matches the identity at inspection, admission
and binding against the frozen event, publisher, hash and length. File
watches cannot identify the reader or count individual reads on one
descriptor. The supervisor writes replacements without reading those
paths. Replay checks that the supervisor sent Ctrl+Q and confirmed retirement
before its first stop request. The inspector and lab share the
[bounded recording reader](../../desktop/src/replay/recording.rs). The
installed inspector still runs no HTML.

### Review a host test request

Run each case separately with the [Relm4 demo prerequisites](#isolated-relm4-demo)
and the [guarded fixture setup](#guarded-fixtures) for pinned Kehto and Node.
Use the AT-SPI registry from the [offline picker trial](../../desktop/README.md#offline-picker-trial).

```sh
python3 -B dev/browser/trial.py author-request-red --replay
python3 -B dev/browser/trial.py author-request --replay
python3 -B dev/browser/trial.py author-request-expiry --replay
python3 -B dev/browser/test_request_review.py
```

The first case keeps the original unanswered prompt and checks that Review
is absent. The other two expose that same host test request in the isolated
workspace. The installed inspector has no request controls. No case offers
Allow, sends a profile read or grants access.

In `author-request`, collapse the preview. The pending marker stays visible.
Expand it and choose **Review**. The host shows the verified event,
publisher, HTML hash, generation, requested read, destination and deadline.
**Deny** gets focus. **Dismiss** returns to Review and leaves the request
pending. Reopen it, then reload while the review is open. Each time, the
driver uses F12 to replay the previous Deny action. Neither stale action
may change the current review. Return denies only the current request.
Ctrl+Q closes the window.

`author-request-expiry` leaves the review open until the 20-second host
deadline. The marker must change to expired and the actions must disappear.
The supervisor checks elapsed time between Preview, the pending sample and
the expired sample independently of the host clock.

Replay checks GTK control ownership, focus, sampled character bounds,
keyboard delivery, frame release, peer disconnect and process exit. The
host compares focus before and after adding the marker. The accessibility
observer checks focus afterward. The socket witnesses cover the lab's
listeners. Checking for an in-process SDK call also requires source review.

### Replace while a test prompt is pending

```sh
python3 -B dev/browser/trial.py author-replacement --replay
python3 -B dev/browser/trial.py author-replacement-close --replay
python3 -B dev/browser/test_replacement.py
```

Both recordings start with the original A and the substitute B. Open A and
Preview. The host creates a local test prompt and the renderer holds a local
completion. Open B while A is bound. The active publisher and preview stay
visible beside B's event and unprepared status. Ctrl+Enter now selects Replace.
The supervisor stages A's address before this keystroke. Verification still
uses B's exact event ID and publisher.

Replace revokes A's prompt and disconnects its Rust session once. The parent
reports the actual port close and frame removal. The WebKit extension reports
release of the matching wrapper. The workspace waits for both before reading
B's metadata. Replay checks the file reads, native releases, keyboard actions
and paint independently. The parent title supplies no session or release
state. B's refusal reads no HTML and leaves a blank preview. Two Retry actions
recheck B without opening a frame.

The repair trial opens A again, previews it as generation 2, and reloads
twice with B's address staged. Each new binding rechecks A's exact identity
and prepared bytes. The held completion for generation 1 is discarded while
generation 2 is live. Each fresh completion runs once and drops its duplicate.
The native prompt remains pending until retirement. Close retires generation 4.
The second trial closes from the blank refusal state. Both require helper
cleanup within the existing Close budget.

Only A has a prepared preview. Successful replacement with a different
prepared event remains unobserved. The separate `bind-progress` and
`author-death` trials cover renderer and native sibling progress. The
replacement trial has one live session at a time.

## Offline author trial

Use the [demo prerequisites](#isolated-relm4-demo) and the same pinned
toolchains and private setup. Start with a rejected reload and recovery in
one window. The second command runs and replays the cases in
[the author suite](binding.py). Run the sibling Close and bound storage
trials separately.

```sh
python3 -B dev/browser/trial.py author-retry --replay
python3 -B dev/browser/trial.py author --replay
python3 -B dev/browser/trial.py author-ready --verify DIRECTORY
python3 -B dev/browser/trial.py author-ready --disable-observer
```

Use the original printed directory for replay. The last command must fail
with `module timing or installation mismatch` after a working launch. Disabling the
read observer leaves the installation gate and frame counts intact.

| Case | Expected result |
|---|---|
| author-parser | Keep the original module in place through Kehto preparation. Require one read while interactive before DOMContentLoaded in each generation. Check the loaded document again after handoff. |
| author-idle, author-inspect, author-first | Close before Open, after inspection or after the first preview. Check ordered file accesses, binding state and cleanup for each case. |
| author-workspace | [Inspect before Preview](#integrated-author-window), reject changes before launch and on reload, then retry and close through GTK keyboard shortcuts. |
| author-selection | Inspect a two-event recording, move the exact pin out before Preview and Reload, then restore it. Require file, navigation, binding and cleanup observations. |
| author-replacement | Inspect B during A's pending prompt, refuse Replace and two Retry actions, reopen A, then reload twice and close generation 4. |
| author-replacement-close | Refuse the same replacement and retries, then close the blank preview. |
| author-retry | Bind the signed original. Reload a copy with one changed byte. Require a blank preview, no bound document or grant, no stale identity and a hash mismatch. Retry the original. Reject the stale decision and close the fresh binding. |
| author-quit, author-close, author-interrupt | Open a signed recording, Preview, then send Ctrl+Q, KWin close-request or SIGINT twice with work pending. Append `-once` for one request. Check prompt revocation, port and wrapper release, peer EOF and helper exit. |
| author-death, author-suspend | Repeat parser launch and reload, then bind a sibling. Terminate the first renderer or stop it through the owner deadline and both quit acknowledgments. Require sibling progress before shutdown. |
| author-recover-death, author-recover-delay | Keep the GTK window and exact pin after process loss or a preview deadline. Require old renderer exit and peer EOF, refuse changed bytes, and bind the restored build on Ctrl+R. |
| author-ready | One module read in each of two fresh windows. Reject a held completion after reload. Deliver a fresh local completion once across two attempts. Close the second port and remove the frame. |
| author-inert | Keep the same script text, heading, binding and reload. Set the script type to plain text. Require zero module reads. |
| author-missing | Run the first module. Omit the bootstrap on reload. Require a timeout, removal and no second read. |
| author-frame, author-hint, author-partial | Run the first module. Omit one lock group or leave one original method locked on reload. Even with a valid hello, show the specific refusal, retire the transfer and leave no live document. |

The [parent](bind.html) uses the original authenticated handoff. After load
and binding it asks the [extension](frames.c) to check the live document in that view.
The [gate](author.js) waits for a blocked loopback fetch, checks [installation](installation.js),
storage and the frame factory. In staged cases it inserts the module after load.
In parser mode this check runs after module entry and cannot prevent it.
The extension checks selected installed methods again at the intercepted read.
Require trusted DOMContentLoaded and load events around the correct read phase.
A read witness can establish neither the first instruction nor all future behavior. No
diagnostic statement or extra window message enters the signed module.

In parser cases [GTK](demo.rs) verifies the build before navigation and
holds it until the extension checks the hello, window, opaque origin and
transferred port. The native handoff consumes the verified build once to open
a Rust session. A blocked navigation by the test parent appears in GTK.
The endpoint stays in the parent. Expire one prompt, hold
another across replacement and reject it without disturbing the fresh one.
Invalidate Rust state before asking the parent to close on reload or Close.
Check session and frame events in one log. Each successful gate must precede
its Rust session. Disconnect the old session before its frame release and
the next gate. On renderer loss require native retirement. No claim of a JavaScript close
after process death. No approval or SDK request in these trials.

For `author-retry`, inspect `demo-1.png`, `demo-2.png` and `demo-3.png`
in the printed directory. The supervisor captures the refusal before it
activates Retry. Both successful launches use the fixed prepared original.
Only the native verifier receives the changed copy. This tests the admission
decision and recovery with two prepared documents. It cannot show containment
of an arbitrary replacement. The [session checker](binding.py) requires release
of the first frame before the supervisor confirms the refusal image. GTK can
save that image before or after release. The [image checker](demo.py) requires
the save after rejection and before confirmation. The next frame navigation
requires fresh verification.

Run `python3 -B dev/browser/trial.py author-sibling-close --replay` to
close a responsive preview while a second view stays bound. As in
`author-first`, replay checks that the first GTK capture follows exact
verification, admission, binding and expiry of the initial test prompt.
The measured interval from Preview to capture must fit both the 150 ms
expiry and the successful paint attempt. The capture must precede Close.
This measures a GTK snapshot, not presentation on a physical display.

The second view opens offscreen after the snapshot. Both views use the
same prepared event, verified separately. With one prompt pending per
view, Close retires the first prompt and port. The supervisor waits for
the first child wrapper to release and the local peer to observe EOF.
It rechecks the surviving renderer and its helper before allowing a local
completion on the second view's original binding. The first renderer may
already have exited. The host rejects the second prompt and closes the
view. [Replay](sibling_close.py) requires both views to retire, both
helpers to be reaped and the owner to exit within five seconds of Close.
This tests progress in the surviving parent. It neither delivers an SDK
result to the child nor tests a second signed build.

For both interruptions, the supervisor pins the original renderer before
opening a second, offscreen WebKit view. Each has a separate ephemeral
session, renderer and sandbox helper. The same Rust owner keeps two distinct
prompts. Withhold confirmation of the sibling's handoff until the original
renderer dies or the owner deadline passes during suspension. Retire the
first document alone and check its decision is stale. Then require the sibling's
native navigation refusal and rejection of its original prompt. Leave a fresh
prompt live through `Sessions::stop`. Require disconnect, revocation, port
closure and frame removal. The [checker](binding.py) requires this sequence
before GTK shutdown and, during suspension, before the supervisor resumes the renderer.
The supervisor checks both helper exits. This exercises a live sibling
without exposing a second GTK window or granting a domain.

After renderer death, retire the sibling document and verify the original
signed pair again. The supervisor answers the surviving view's local
`/recover` request only after observing the original renderer exit and
checking the sibling renderer is still alive. Require a new frame in that
view, parser-time module entry and a new binding. Reject the dead renderer's
decision after opening a fresh prompt for the same scope. Inspect the new
prompt again. The parent discards the retired sibling callback and records
a fresh local delivery. This checks document recovery in the surviving
renderer. It does not start a replacement renderer or deliver an SDK result.

Author cases that launch a document direct a blocked fetch to a separate loopback listener.
Require the CSP event when checking installation. The listener counts TCP
accepts independently of HTTP. Only the supervisor's positive control after
client cleanup may connect. This covers one destination inside the namespace.

The [read observer](witness.js) watches for early access and intercepts the
bootstrap's construction of its namespace Proxy. It restores the constructor
and forwards reads unchanged. A private symbol tests the trap independently
of the module. The [checker](binding.py) requires the JavaScriptCore stack
location of the actual storage lookup, the live script hash and the native
frame ID. A different engine, bootstrap, stack format or fixture needs review.
No domain service runs. The GTK title sequence and images alone cannot
distinguish the inert control.

Review all GTK images. The supervisor samples GTK and renderer RSS and
descriptor counts at capture. It times Close through disconnection and
owner exit against a five-second lab budget. The [C8 decision](../../docs/CONTAINMENT.md#c8-decision)
lists unobserved effects and remaining product requirements.

## Bound-frame storage

Use the [isolated demo prerequisites](#isolated-relm4-demo). Run each case
with the fixture verifier built and the pinned `KEHTO_WEB` set.

```sh
python3 -B dev/browser/test_bound_storage.py
python3 -B dev/browser/trial.py author-replacement --bound-storage --replay
python3 -B dev/browser/trial.py author-first --bound-storage --replay
```

The replacement trial probes A while its host test prompt is pending. It
requires A's port close and frame release before refusing B. Blank refusal
and retries have no store observations. The restored A and both reloads
need fresh observations. The immediate Close trial runs `author-first`
twice in one private home, network namespace and compositor. It sends
Close on the existing capture schedule. It starts the second owner only
after the first owner and helpers exit and the pending HTTP peer sees EOF.

After the signed fixture binds, the native extension runs the
[fixed probe](bound_storage.js) in a private script world of the actual
child. It checks the native frame URI and the window's effective origin
before probing. Prepared bytes stay intact. The probe adds no document
interface and makes no requests. Each store gets a fresh marker scoped to
the trial, process launch, binding generation and store name.

Each store reports a read before the write attempt, the write outcome and
a separate readback. IndexedDB waits for transaction completion and reopens
the database. Cache Storage awaits the put and reopens the cache to match
the response body. The verifier requires explicit denial of all three
operations or prior absence plus readback of the fresh marker. Sync denial
and promise rejection have distinct records. Empty cookie reads with a
silent setter, unavailable APIs, and unknown results fail the isolation
check. A denial establishes the observed API behavior. Cleanup of blocked
stores stays unknown.

Read the outcome for each store separately. `denied` means all three
operations refused access. `write-readback` means the initial read found
no value and the final read returned this attempt's marker.
`previous_marker` is `absent` only when the same store returned its own
fresh marker in both adjacent observations and the later initial read
found no value. This applies across a reload or restart. The first
observation and any gap in positive readback leave that field
`unproven`. The report makes no claim about deletion from disk.

A silent cookie setter yields `inconclusive-silent-cookie`. If an API is
`unavailable` or a store returns an `invalid` combination, the trial
prints the rejected attempt and fails. Incomplete or unordered rows
fail before classification.

On WebKitGTK 2.54.3 the cookie setter returned and both reads were empty.
The check exits 3 for this inconclusive result after checking the other
stores, later generations, teardown and requested replay. The parent HTTP
control retained its own cookie. Neither observation proves that the child
cookie was stored or erased. A missing or invalid observation still fails
immediately.

Replay checks renderer PID, page, frame, generation, marker and monotonic
order against native lifecycle and supervisor shortcut evidence. It also
requires the existing signed build, navigation, retirement and teardown
checks. Offline controls reject missing, replayed, wrong-frame,
out-of-order and contradictory samples. Run the [top-level positive and
delayed HTTP-cache controls](#storage-across-restart) separately. A second
qualified build and comparable Paja bound-frame observations are absent.

## Storage across restart

Run `python3 -B dev/browser/storage.py` with the private KWin prerequisites
and pinned Rust toolchain. Repeat with `--disable-observer` and require
`missing or wrong cookie observations` after four launches. Separately
pass `--disable-indexeddb-observer` and require
`missing or wrong IndexedDB observations`. Repeat with
`--disable-cache-observer` and require
`missing or wrong Cache Storage observations`. Each run shares one disposable
home and origin across four independent clients. The server checks HTTP-only
cookies before and after writes. The [fixed top-level page](storage.html)
reports localStorage and reads the same IndexedDB key before each write.

Only after receiving the previous value or explicit absence does the server
return a fresh marker. The page waits for the write transaction to complete,
closes and reopens the database and reports the stored value. An aborted
transaction must fail.

For Cache Storage the page matches a fixed key before writing. It sends
the previous response body or explicit absence to the server, stores a
separate fresh response with `Cache.put`, then reopens the named cache
and reports the matched response body. Require all eight IndexedDB and
Cache Storage markers to differ. Both ephemeral clients must start empty.
The fourth client must recover the first client's disk-backed values.

For ordinary HTTP caching the fixture fetches `/resource` twice per
launch. Each network request gets a distinct random body. The page
reports each body on a separate uncached path. Require one network
request in the first persistent client, two in each ephemeral client
and none in the final persistent client. Both persistent clients must
report the original body twice. An ephemeral client must report the
two bodies served to it in order. The server checks every request,
including cookies and the final pending request.

Repeat with `--no-store` to send `Cache-Control: no-store` on the
resource. Require two network requests per launch and a failure with
`unexpected HTTP resource requests`. Inspect the saved output to
confirm each report matches the corresponding fresh body.

The observer waits two seconds after the pending request arrives
before stopping each client. An immediate shutdown trial fetched
the resource again on the last launch. The interval sets the test
conditions. It does not establish a cache flush deadline. Service
workers remain untested. The server observes this fixed fixture and
cannot attest database or cache calls by arbitrary scripts.

Each client acknowledges two quit requests. The first
starts while an HTTP request is pending. Require disconnect, helper reaping and
no surviving children. This tests the lab network session configuration.
It excludes other stores, real user profiles and arbitrary napplet documents.

## Retry an interrupted workspace preview

```sh
python3 -B dev/browser/test_recovery.py
python3 -B dev/browser/trial.py author-recovery --replay
```

`author-recover-death` terminates the original renderer with SIGTERM.
`author-recover-delay` stops the renderer while a local operation is pending.
GTK's generation timer revokes the old session after 500 ms. The supervisor
observes the renderer still stopped before it resumes. The resumed page closes
the port and removes the frame. The native extension observes wrapper release
before GTK terminates the retired renderer.

The owner allows five seconds to detach the old view and observe renderer exit
and peer EOF. GTK keeps the original window, exact pin and native reason.
F12 expands the host history. Ctrl+R reads the signed selection and HTML again.
The supervisor changes one byte for the first retry and restores it before the
second. The fresh view opens its local frame 1 as host generation 2. GTK
replays a held copy of the first view's report through the same dispatcher.
The old generation must be ignored before the fresh report. The receipt
requires stale decision rejection, one fresh local completion across two
release attempts, and no grant. The death case uses process exit and EOF as its
cleanup evidence. The delay case also observes the resumed page's release.

The saved directory contains both the recovery run and an empty restart in
the same sandbox and compositor. It includes seven workspace images and
`restart-demo-1.png`. Check either case without launching a browser by passing
its saved directory to `--verify`. The observations cover rendered pixels and
Wayland keyboard input. An accessibility tree requires a separate check.

## Stop a live workspace preview

```sh
python3 -B dev/browser/trial.py author-shutdown --replay
python3 -B dev/browser/trial.py author-quit --verify DIRECTORY
python3 -B dev/browser/test_shutdown.py
```

Use the original receipt directory for its specific case. The supervisor
checks the signed fixture's live native prompt after capturing the preview
and receiving the held loopback request. The group runs each stop action
once in a fresh process and twice in another. Repeated stops wait for
the first GTK acknowledgement before sending the second request.
Quit uses the GTK app shortcut. Close uses the sole active window
in the private compositor. Interrupt uses a pidfd tied to the verified demo
process and its owner.

On the first action, GTK stops admission and rejects the held decision as
revoked. The parent closes its port, removes the frame and discards the
held local completion. Replay matches both wrapper releases to their
frame IDs. The Rust owner keeps its first five-second deadline through
both actions and helper reaping. The loopback peer must see EOF before
the owner exits. The offline controls reject altered receipts without
opening a display.

These six trials cover responsive renderer shutdown. The death and suspend
trials exercise interruption and sibling progress separately. No SDK
operation is approved or dispatched.

## Whole-process limits

With the same build and private display prerequisites, run in a fresh
systemd user scope on Linux with cgroup v2 and peak counters.

```sh
systemd-run --user --scope --quiet -p MemoryMax=2G -p TasksMax=256 -p CPUQuota=200% -- python3 -B dev/browser/budget.py
```

The [observer](budget.py) checks the effective limits before launching
`author-suspend --replay`. It samples membership, requires both WebKit
processes, KWin, bubblewrap, demo and owner, and checks peak usage, limit
events and final membership. Compilers, capture and replay share the scope.
The scope imposes these limits. This does not test recovery at exhaustion.

## Limits

Only [frozen fixtures](../admission/) and fixed lab controls run. The test wrapper admits bytes
before loading a sandboxed srcdoc. The original script controls use messages and
title telemetry that arbitrary content could forge. The author trial uses
a private read observer and a fixed release function in the parent. No production bootstrap, domain operations,
comprehensive storage audit, global I/O monitor or proof of child reaping by the
application itself. The original trials allow the supervisor to adopt helpers
after GTK exits. Binding trials require the separate test owner to do so.
Product deadlines, cancellation, stale domain delivery and disposal during
indefinite suspension remain open.
These checks require the reviewed WebKitGTK 2.54.3. The port case records a counterexample. A change requires
review. Silence cannot establish the instant of closure.
