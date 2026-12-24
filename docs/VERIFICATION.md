# Local verification and remaining acceptance

## What runs

- U2. [Admission](../src/admission.rs) checks a signed manifest up to 64 KiB and exact UTF-8 HTML up to 4 MiB. [Sessions](../src/sessions.rs) owns up to eight verified documents. Each approval covers one native kind-0 scope, one live read at a time and eight input attempts across that grant. Missing authority denies access. [Public tests](../tests/sessions.rs) exercise repeated retirement, stale prompts, held work and cancellation across deadlines. No document can call the trusted API.
- U3. The [child trials](CONTAINMENT.md#c5-decision) paired five guarded refusals with five observed child windows. An unguarded transient child disappeared before the parent sampled it. [Parser and staged trials](../dev/browser/README.md#offline-author-trial) observed the same module look up the unavailable `napplet.storage` property before DOMContentLoaded and after load respectively. Only the parser trials connect the verified build to Rust Sessions. The post-load check cannot prevent earlier execution.
- U4. The [inspector](../desktop/) and [scripted portal](../dev/picker.py) exercised Open, Reload, Escape and Quit at 1× and 2× on virtual KWin. Each scale passed 28 checks including identity, refusal, focus, failed reload and cancellation. With [single-CPU contention](../desktop/README.md#offline-picker-trial), Escape closed the matching request and a late reply left the new choice intact. See the [installed chooser observations](#installed-chooser) for file monitoring limits.
- U5. Original signed Freeze Frame Response, Stick Brawl and Poly Dogfight pairs passed offline inspection. One reached [canvas initialization](#compatibility-comparison). [Node readiness](TESTING.md#kehto-reference) uses a simulated window. The [isolated WebKit trial](../dev/browser/README.md#shell-readiness) checks the pinned Kehto exchange in real frames with a diagnostic child. Komori advertises no shell.
- U6. [Isolated relay checks](../dev/relay/) exercise scoped results, a dropped insert at EOSE, explicit cancellation after sibling delivery and driver shutdown. The basic trial shares a process. The [GTK trial](../dev/relay/README.md#gtk-grant-trial) uses separate loopback witnesses. It observed expiry during sibling verification, suspension, same-source reapproval and pending reads cancelled on close, scripted quit and SIGINT. The test window displayed a scoped request, denial and cancellation. A new owner required fresh approval after clean exit and after loss during a pending read. Orderly pool shutdown waits for observed CLOSE in this lab. A killed owner left TCP EOF without a WebSocket close handshake. Production grant controls and web relay access remain unavailable.
- U7. [Installed inspector measurements](#installed-inspector) cover read-only use. Product launch, resource and release qualification remain open.

### Isolated execution limits

On WebKitGTK 2.54.3 GTK verified the signed build before launch. The native
handoff triggered a fresh unanswered Rust decision in each generation.
The [integrated window](../dev/browser/README.md#integrated-author-window) used KWin keyboard input to inspect the staged pair before Preview. It reread both files and refused changed HTML before navigation and again on reload. After retry, Close waited for native child release before stopping the host.
The [retry case](../dev/browser/README.md#offline-author-trial) refused
a changed byte, cleared the preview and identity, then reopened the
original in the same window. Expiry and replacement rejected stale decisions.
During [renderer death and suspension](../dev/browser/README.md#offline-author-trial)
two WebKit views shared one Rust Sessions owner. After retiring the affected
document, the host observed a new navigation attempt from the surviving view,
blocked it and rejected that view's original prompt. After renderer death
the surviving view reopened the verified pair in a new frame. The original
decision remained stale after the new binding. Global shutdown revoked
a fresh pending prompt. Both renderer helpers exited and no session remained.
The [replacement trial](../dev/browser/README.md#binding-and-process-ownership)
separately checks a sibling port round trip. The interruption trials cover a
fixed parent and a pending decision. No service request or grant ran.

Some runs during concurrent builds missed the three-second preview paint
deadline after the host opened the session. [#36](https://github.com/jodobear/komori/issues/36)
documented a delay in the capture path under load. The [updated observer](../dev/browser/README.md#offline-author-trial)
records when each attempt starts and ends. This distinguishes late capture
from missing preview content without establishing reliable first paint.

[Storage trials](../dev/browser/README.md#storage-across-restart) recovered
HTTP-only cookies, localStorage and the original IndexedDB and Cache
Storage markers in the final persistent session. Both intervening
ephemeral sessions started empty. Each launch read back fresh markers
after reopening the database and the named cache. This covers the fixed
top-level page on one loopback origin.

With a two-second interval before shutdown, both persistent clients
reported the first cacheable response body twice. The final client made no
request for the resource. Each ephemeral client fetched two distinct
bodies. With `no-store`, all four fetched twice. In an earlier run
without the interval, the last persistent client fetched again. These
results leave immediate shutdown and other origins unqualified.

Navigation refusal, one blocked fetch destination
and [external cgroup limits](../dev/browser/README.md#whole-process-limits)
cover specific effects. They leave general external I/O, exhaustion, other
stores, indefinite suspension and product-owned cleanup open.

### Kakko consumer trials

In the [help-only trial](HANDOFF.md#working-toward-kakko), a fresh agent
classified all four shuffled signed pairs, kept declarations unknown
after refusal and gave safe retries. The agent used the CLI without reading
source or input contents or executing HTML. Keep unknown requests distinct
from empty requests and report availability separately from verification.
Domain semantics, publisher trust and author behavior remain outside this result.

An external Rust caller used public admission and Sessions outside the
checkout. Expiry rejected held work. A sibling progressed and a fresh
grant delivered. Close cancelled before disconnect, and stop cleared the
sessions. The caller's use of `?` exposed a missing `Refusal: Error`
implementation. Admission now implements `Error` and owns the redacted
`Display` messages the inspector uses. The same caller compiles.

### Compatibility comparison

The MIT-licensed napplet/web tree at `f9e9af50227a140ae3982ec78283805796fd089a`
supplied Freeze Frame Response. Preserve the original signed manifest with event ID
`3e45de6048a3ca8b6ebe068ef084cb7a33c05657370d7c50522d64a02ee62480`
and HTML SHA-256 `b5633add0b6e43317322ebcc40b452159d3d40b16f9879b4ea28701f9b541e5b`.
No rebuilding or re-signing.

In private WebKitGTK trials, compare Komori's no-domain handoff with Paja
0.42.2 runtime-pointer memory mode, Open file. The local reference used
locked esbuild inputs from the Kehto pin, storage and config disabled.
Komori verified the signed pair. Paja assigned an unsigned local identity.
Both transferred one port, exposed neither optional domain and reached
canvas tabindex 0 at DOMContentLoaded. Only Paja exposed shell.
The observer hashed the live module text as
`f58bd35ad88de43bf32af44ced51f1510aecf392cbb5e44681d4137db29f474c`.
Without a UTF-8 response header the lab decoded the wrapper as Windows-1252,
changing the module digest. [The parent](../dev/browser/bind.html) now
checks the encoding before assigning content. This single comparison
excludes interaction, later animation, general compatibility and upstream
distribution equivalence.

In two further isolated Paja runs, a test observer watched both ends of
the transferred port. One run kept the bootstrap's single `shell.ready`.
The other sent a duplicate on the same port. Each received one `shell.init`
before a FIFO marker. The ready promise returned a frozen environment with
shell and without storage or config. This observation covers Paja's memory
mode only. Komori exposed no shell or relay domain.

### Installed chooser

In a separate local trial, the installed KDE portal 6.3.5 and XDG desktop
portal 1.20.3 ran on a private bus under virtual KWin. At both 1× and 2×,
Escape cancelled each chooser step and focus returned to the inspector.
Selecting the signed pair and reloading it showed the expected identity.
These runs used temporary local files without a document portal mount.

The file watcher also saw opens before both choices were complete.
A portal-only control without Komori reproduced an extra manifest open
when the dialog reopened. Inotify can merge repeated events and supplies
no caller PID.

The [installed chooser trial](../desktop/README.md#installed-kde-chooser)
now traces the inspector and its threads separately. At both scales,
strace 6.13 recorded no inspector opens of the fixture paths during either
cancellation or while awaiting final submission. After Enter, a worker
read the manifest and HTML to EOF and closed each file. Ctrl+R repeated
both reads after a signed manifest replacement. The inspector showed the
new identity and optional shell declaration. These intervals start at
emulated input. Keep the scripted portal for exact reply order. Document
portal mounts, physical input and pixel readability remain unverified.

At each scale the scripted keyboard trial checked eight current reports.
AT-SPI placed the status, policy, identity or refusal and declarations
inside the 760×640 logical window without overlapping labels. A control
that moved the report below the window passed the text checks and failed
the [bounds check](../desktop/README.md#offline-picker-trial). Only ASCII
labels have character samples. GTK placed the first character after the
policy's newline on the preceding line in the accessibility response.

After Quit, window close and SIGINT during a pending HTML choice, the
[restarted inspector](../desktop/README.md#offline-picker-trial) had
empty history and disabled Reload. The scripted portal sent a late reply
on the retired path to the new client. No pair opened until the matching
reply arrived. A control using the current path instead opened the new
manifest and old HTML and failed the file check. This covers read-only
inspection. Grant recovery and restart during a blocked read remain open.

In the scripted `--cancel-read` case, a trace of the inspector's worker
placed cancellation inside a delayed manifest read. Open and Reload
stayed disabled at the sampled checks. The worker finished both files.
The inspector showed cancellation without the prior identity and reloaded
the replacement manifest. This trial uses a tracer delay at syscall entry.

With an eight-second tracer delay, the optimized inspector missed the
five-second exit deadline on Quit, window close and SIGINT. Those runs
lack final cleanup evidence. The delay also held a minimal process that
called `os._exit(0)` while the tracer delayed a worker.

In a separate debug build the worker began an eight-second sleep after
opening the manifest and before reading it. With passive tracing, all
three stops led to normal exit before the worker resumed. No HTML open
or surviving child was observed. Neither experiment establishes exit
during a kernel stall.

### Installed inspector

Debian 13 amd64, virtual KWin 6.3.6, software rendering, 1×. One warmup
per installed build followed by three pairs in alternating order. All eight
runs passed. Both builds used the inspector source and lockfiles at
`00cd50f`. The optimized build used Cargo's `--release` profile.
Medians include observer costs. Samples appear in run order per build.

| Observation | Unoptimized samples | Median | Optimized samples | Median |
|---|---|---:|---|---:|
| First Wayland presentation, ms | 574.2, 783.4, 846.9 | 783.4 | 651.2, 731.4, 738.4 | 731.4 |
| Verified identity, focus and Reload available, ms | 658.6, 889.6, 977.9 | 889.6 | 725.4, 831.4, 833.9 | 831.4 |
| Ctrl+R through verified replacement and presentation, ms | 82.0, 99.2, 110.6 | 99.2 | 78.4, 37.6, 36.7 | 37.6 |
| Peak sampled process tree RSS, KiB | 196112, 195496, 195716 | 195716 | 194788, 194432, 192464 | 194432 |
| Ctrl+Q through exit, ms | 15.72, 15.41, 15.47 | 15.47 | 15.69, 15.56, 31.57 | 15.69 |

Both builds recorded zero CPU ticks at 100 Hz over about 2.08 idle seconds.
Each run sampled the process tree 23 times. Sampling can miss short-lived
children. Startup excludes KWin. Reload used the same HTML with a different
signed manifest declaring optional shell. Presentation feedback cannot
identify pixels. These samples cannot establish a stable speedup or napplet
execution cost.

## Local gate

Use the [testing environment](TESTING.md#local-checks) and a clean Git checkout.
Set an absolute CARGO_TARGET_DIR per checkout. Keep TMPDIR outside source.
Use CARGO_PROFILE_DEV_DEBUG=0 and CARGO_PROFILE_TEST_DEBUG=0 to limit disk use.

```sh
dev/check-u1
python3 dev/admission/check.py required
python3 dev/run-histories.py --case equal
python3 dev/run-histories.py --case cutoff
python3 dev/run-histories.py --case new-prompt
```

[check-u1](../dev/check-u1) runs native and exact selection checks, the SDK
and dependency boundary, [13 frozen admission cases](../dev/admission/),
history comparison, corrupted evidence controls, E5, conflicting ranks, lifecycle
replay and synthetic controls. To reproduce one [CI job](../.github/workflows/grant-contract.yml),
run `dev/check-u1 controls` for synthetic browser, grant and headless checks or
`dev/check-u1 runtime` for the rest, including three exact retention tests.
The default runs both selections offline. Populate an empty cache first with
`env -u CARGO_NET_OFFLINE cargo +1.100.1 fetch --locked`.

[Local CI](TESTING.md#before-pushing) also runs desktop checks, release controls and 18 named mutations.
Run the following individually for deeper coverage. The unfiltered
mutation command includes eight additional faults.

```sh
env -u CARGO_NET_OFFLINE python3 -B dev/test-release.py
dev/check-sdk "$SDK" f128a7309c110a41964d2fb37a8d98ad0851e971
python3 dev/mutate-host.py
python3 dev/challenge-histories.py
proofs/lean/check --faults
python3 dev/run-histories.py --lean
python3 dev/browser/trial.py all
python3 -B dev/browser/trial.py author --replay
python3 dev/browser/trial.py valid --disable-observer
```

Set SDK to a local Applecider repository containing that commit. See
[Lean prerequisites](../proofs/lean/) and [isolated lab requirements](../dev/browser/).
The browser selection `all` covers the original trials. Run the
[guarded matrix](../dev/browser/README.md#guarded-fixtures) separately with
the pinned Kehto tree. Run [binding trials](../dev/browser/README.md#binding-and-process-ownership) separately too. The last command above must fail at the first-script witness. Keep the printed evidence
directories private. Recheck a history with the same flags and
`--verify DIRECTORY`. Recheck a single browser case with `--verify DIRECTORY`
in its original location. This checks recorded bytes against current inputs,
executables and expectations. It trusts local Git, toolchains and observers.
Digests neither attest execution nor detect a coordinated rewrite of all evidence.

## Unmet acceptance

Run individually against the retained scripted Coordinator. Each exits nonzero at the delayed decision.
A missing driver, unrelated panic or setup failure cannot reproduce this gap.

```sh
python3 dev/run-histories.py --case late-deny
python3 dev/run-histories.py --case late-suspend
python3 dev/run-histories.py --case late-expire
```

The smallest denial case is `Ap An Ay2000 stop`. A prompt captured before
denial must be stale. The reference accepts it. Swap the first two steps and
the new prompt should succeed. Closing or stopping already rejects late approval.
The trusted Coordinator accepts an endpoint and a decision without prompt identity.
It cannot distinguish these histories. The separate Sessions API consumes a single-use prompt bound to the original document, operation, scope and deadline. The scripted driver still exposes the original failure.

## Lifecycle contract

[Expected effects](../dev/histories.py) are independent of the
[Rust driver](../examples/history.rs) and [Lean model](../proofs/lean/Model.lean).
One line creates one host. Prefix local actions with A or B. They use different
scripted sources and the same signed author. Trusted test input only.

| Token | Meaning |
|---|---|
| aN, r | Approve until absolute millisecond N, reconnect |
| p, yN | Capture endpoint for a prompt, apply its delayed approval |
| h, d, l | Hold HIGH_42 and sender, release callback, send LOW_42 on saved sender |
| t, f, g | Queue eight invalid frames then LOW_42 and pump once, deliver OLD_41, deliver LOW_42 |
| n, s, c | Deny, suspend, close |
| tN, stop without prefix | Supply absolute time and pump, stop both endpoints |

A backward tick fails without pumping. At equality, retire expired grants before
read timeout or input. Timeout retains committed data only until approval ends.
Denial and suspension allow fresh approval. Close and stop are terminal.
Fresh work gets its own five seconds. In `cutoff`, A starts again at 2000,
survives the original 5000 cutoff and ends at 7000. B times out at 5000.
In `before` the ninth record actually enters the cache. In `equal` and
`after` no old sender or delivery reaches fresh A. Lower-ranked OLD_41
must succeed there. B advances from OLD_41 to LOW_42 with only B provenance.

The fixed corpus contains 19 scripted paths, all 1,884 words of length one
through three over the 12 listed authority and time actions, and 24 held
callback schedules. Enumeration is deterministic. Each history ends in stop.
The checker compares both phases, effect, grant count and exact visible
snapshots at every step. Lean projects phases and effects only. The three
open prompt cases stay separate. No enumeration of arbitrary input strings,
real scheduling, multi-author eviction, forgotten ranks or transport cleanup.

## Review findings

- Rebinding a callback to today's grant delivered HIGH_42 at `reuse`. Checking
  expiry one tick late left A live at `equal`. Each fault must reach its
  intended step and the restored copy must match throughout.
- Repeated reconnect could relabel held work in a changed model while nine
  declarations and 1,924 histories passed. Check capture and preservation
  through intervening operations. Retain `repeat`, the live sender control
  and `cutoff`. The last fault survived even the expanded proof. Keep Lean
  advisory pending a maintained refactor. Rust equivalence remains open.
- The browser observer once accepted 80 ms of silence, absent listeners and
  an already disconnected request. Require an independently timed interval,
  synthetic listener controls and ordered pending, first stop and disconnect
  observations. A subreaper can collect orphans after client exit. That proves
  lab disposal only. Prove application ownership separately.
- [Retired desktop](DELIVERY.md#retired-desktop-coverage) used nine pipe cases.
  Keep lifecycle, idle timeout, active quit and supervision loss. Malformed
  input, wrong slot, extra field, oversize and truncation become admission and
  cleanup tests at the replacement boundary. Retire pipe syntax and panel
  layout. The [read-only inspector](../desktop/README.md#offline-picker-trial)
  now closes a pending HTML choice on Quit, F12, window close and SIGINT.
  These trials observe one matching portal Close through bus disconnect.
  They leave repeated stop during shutdown, blocked reads and the seven GUI
  obligations of a grant-bearing application open.

## Reference evidence

The [Kehto comparison](KEHTO.md) maps the remaining work. The [offline
reference tests](TESTING.md#kehto-reference) exercise pinned admission and
namespace code with synthetic host, DOM and port objects. They cannot
demonstrate browser enforcement or Rust integration.

Separate exploratory trials used Kehto's prepareNappletSrcdoc on WebKitGTK
2.54.3 and CEF 158.0.7. Default guards refused five tested cases. The
unlocked transient WebKit child escaped every parent sample. Chromium traces
observed the unlocked controls. These trials used a diagnostic module and
lab receivers. Paja calls admitBrowserDocument. Neither full Paja nor an
exhaustive frame observer ran. CEF helper exits remain unresolved. Retain
the original unguarded browser counterexample.

## Lifecycle and author controls

- [Public session schedules](../tests/sessions.rs) exercise all 24 orderings of
  document replacement, old queued work, held delivery and sibling work.
  Each run reopens the same signed build and commits the same event under
  fresh authority. Check cancellation before disconnect, no stale work, fresh
  delivery and sibling progress. This finite test covers atomic operations,
  not arbitrary interleavings inside one operation or a browser.
- [Picker trial](../dev/picker.py) changes only the signed manifest between
  reloads. Required shell clears identity and refuses. Optional shell shows
  the new ID with no authority. Repeat refusal and restore the original.
  Require matching file-open observations, accessibility labels and shutdown.
- [Native frame controls](../dev/browser/README.md#native-frame-controls)
  preserve a case where sampling alone missed a child. A qualifying observer
  for every allocation, navigation and process transition remains open.

See the [roadmap](HANDOFF.md#product-roadmap) for remaining work.
