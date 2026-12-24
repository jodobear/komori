# Komori offline inspector

Build from a trusted Komori checkout on Linux with Python 3.12+, Git, Rust
1.100.1 and GTK 4.12+ development files. Keep a separate absolute
`CARGO_TARGET_DIR` for this package. Both Cargo locks must have their
dependencies cached for offline builds. From this directory run

```sh
cargo +1.100.1 build --locked --offline
cargo +1.100.1 test --locked --offline
cargo +1.100.1 clippy --all-targets --locked --offline -- -D warnings
"$CARGO_TARGET_DIR/debug/komori" --inspect ../dev/admission/valid.json ../dev/admission/index.html
```

## Compare inspections in separate windows

Press Ctrl+N or choose **New window** in the session bar. The new window
starts with a blank address. Each window keeps its own folder, pin, report
and recent decisions. The number in the title distinguishes windows even
when they show the same signed event. File and folder prompts carry the
same window number. Numbers last for one session.

Choose **Sessions** or press Ctrl+Shift+S to list the windows in this
session. **Active** marks the focused inspector. Tab from **New window**
to **Show** or **Close** in each numbered row. **Show** asks the desktop
to focus that inspector. **Close** closes only the chosen window. Press
Escape to dismiss the list and return to the control you were using.

Open **Sessions** and expand **Session bar** to change the bar in every
inspector in this session, including new windows. **Static** shows one
strip. **Floating** separates the controls and insets them from the edges.
Both show the focused window's name when space permits. **Collapsed** keeps
a centered **Sessions** button. Open it for **New window** and the list
of inspectors. Ctrl+N and Ctrl+Shift+S work in every mode. A new session
starts in Static mode.

When the same signed event is already open in another window, Komori asks
before replacing your inspection. **Show Komori #N** asks the desktop to
focus that window. **Cancel** or Escape keeps your current inspection.
**Keep separate in this window** replaces your inspection and leaves the
other copy alone. The dialog starts on Cancel.

Komori compares the full verified event ID. Matching names, addresses or
HTML alone never trigger this choice. A recording can identify a signed
event even when its artifact fails verification. Keeping that copy also
keeps the refusal. A failed file pair has no verified selection.
Reload, Resolve, Pin and Refresh skip the prompt when the event stays
the same in that window. Open starts a new selection, even for the same
files.

Ctrl+W and the window close button close only that window. Closing the
active window asks the desktop to focus the next numbered window or,
if there is none, the previous one. The last close ends the session.
**Quit**, Ctrl+Q, F12 and SIGINT close every window in the session.
Launching `komori` again starts a separate process.

## Inspect an address offline

Run `komori` and paste an address into the focused entry. Each edit
replaces the report. Ctrl+L selects the address for replacement. Escape
dismisses an open panel first. With panels and choosers closed, Escape or
**Clear address** clears the entry. Invalid input clears the requested identity
and shows the reason.
Resolve needs a valid address and a local recording. Choose **Recording…**
(Ctrl+Shift+O) to select the folder without leaving the window.
The entry contains the original address, including hints. The report shows only the hint count.

Press F6 or use the keyboard button beside the address to open the shortcut
guide. Tab between **Focus address**, **Focus report**, the shortcut list
and **Close guide**. Escape or F6 returns to the control that opened the
guide. Ctrl+L closes the guide and selects the address for replacement.
The guide uses inspector shortcuts only. Typing in the entry edits the address.

The inspector uses Aurora Black. Mint marks keyboard focus and the active
window. A pink border draws attention to a refusal. The text names the
problem and gives the next step. A folder error leaves the current report
intact. High Contrast and explicit GTK theme overrides use GTK’s own colors.

Choosing **Open** clears the address. During file selection and verification
the entry is disabled. Editing it after a local inspection clears the old
build and disables Reload.

Run `komori --inspect-address ADDRESS` without a display. Supply a bare
Bech32 pointer of at most 1023 bytes. Omit `nostr:` and surrounding spaces.
Command arguments may be visible in shell history and process listings.

- An `naddr` requests kind 35129 from a publisher under a literal, nonblank
  identifier. The report escapes and shortens long identifiers for display.
- An `nevent` pins the full event ID. The report marks missing publisher
  and kind fields as absent. A supplied kind must be 35129.

The command counts relay hints without printing or contacting them. It
fetches nothing and verifies no signature. Exit 0 means decoded, 1 means
refused and 2 means incorrect usage. Local build inspection checks the
signature and HTML separately from the address. Two identifiers can have
the same shortened preview. For an `naddr`, compare the full identifier
and publisher. For an `nevent`, compare the full event ID and any supplied
publisher. The Rust API checks these constraints and kind 35129 with
`VerifiedManifest::verify`.

## Debug a recording in GTK

Run `komori`, paste an address and choose **Recording…** (Ctrl+Shift+O).
Select the [recording folder](#replay-an-address) that contains `events`.
Press Ctrl+Enter to check it. If the desktop chooser is unavailable,
start with `komori --recording DIRECTORY`.

Cancelling the folder chooser keeps the current inspection. Selecting a
folder keeps the address and clears the previous build, pin, comparisons
and history, even if you select the same folder again. The inspector
waits for Resolve or Refresh before reading the folder. If a read is
still in progress, wait for it to finish before changing folders.

| Action | Shortcut | Result |
|---|---|---|
| Resolve | Ctrl+Enter | Read the recording using the current address or active pin. |
| Pin | Ctrl+P | Reread the selected event by its exact ID. Keep the original address in the entry. |
| Refresh | Ctrl+R or F5 | Drop the pin and reread the original address. A pasted `nevent` still requests its exact event. |
| Clear address | Escape | Cancel pending work and clear the address, report and pin. |

The collapsed summary shows how far the latest read got, the short event ID
when a manifest passed verification, and how to recover from a refusal.
Resolve follows a named address, retries an exact address, or retries the
remembered pin. Refresh checks the address in the entry again.
Tab to **Show recording details** and press Space to see the full identity,
exact pin, selection reason and signed domain declarations. Press Space again
to collapse the details.
An unavailable required domain can block eligibility after a successful
artifact check. The inspector never requests permissions, binds a document
or attempts execution.

Recent decisions show the latest six completed actions, newest first.
Recording entries name Resolve, Pin or Refresh and the outcome. History
compares each signed event with the previous selection for this address.
The summary compares the current selection with the last event whose artifact
passed verification. If selection fails or the artifact is refused, the
summary keeps the earlier artifact's short event ID and eligibility visible.
History stays in window memory and contains no paths, hints, identifiers
or event IDs. The selected event ID remains in the current report.

A missing pin stays pinned. Use Refresh to check the original address.
A verified manifest remains available to pin after an artifact refusal.
Restore its original bytes. Use Pin to retry that event or Resolve if
the event is already pinned. Every read verifies the
recording anew. If a local artifact read returns after the five-second
deadline, the inspector discards its bytes and reports the timeout. A read
still blocked in the filesystem keeps Resolve disabled.

Editing the address clears the previous selection, pin and artifact comparison.
Opening a local build clears them from view. Choosing Show or Cancel in
the duplicate prompt restores them.
A cancelled read must finish before another replay starts. Its result cannot
replace the new selection or add a decision. Closing the window forgets the
recording, pin and history.
No action fetches remote content or runs HTML.

## Replay an address

Run `komori --replay ADDRESS DIRECTORY` to debug a signed recording offline.
Use a bare `naddr` to select the newest matching signed event in that
recording. The lowest event ID breaks a timestamp tie. Use the printed
`nevent` as the address to repeat the exact selection. A missing pin never
selects a replacement. Both commands reread and verify the recording.

Try the two signed fixtures from the repository root with the desktop
binary on your path.

```sh
recording=$(mktemp -d)
mkdir "$recording/events"
cp dev/admission/valid.json dev/admission/optional.json "$recording/events/"
hash=a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8
cp dev/admission/index.html "$recording/$hash"
address=naddr1qq9xkmm0v36j6ar9wd6qygxlcy27a4t0clnweksqywgmeh37hdrurtw8ejygk6sqwr9ftzp3hypsgqqq3yus9agxma
komori --replay "$address" "$recording"
```

Copy the `nevent` printed beside **Pin**. Run
`komori --replay "$pin" "$recording"` after assigning it to `pin`.
For the window, run `komori` and paste the value of `address`. Choose
**Recording…** and select the folder printed by `echo "$recording"`.
Choose Resolve, then Pin.
Move `valid.json` out of `events`. Replaying the pin should report no match. Replaying the named address should now show a
different event ID and optional `shell` request with the same HTML hash.
Changing the HTML should retain the selected identity and refuse the
artifact. Restore the original bytes before retrying.

A recording contains a directory called `events` with up to 16 regular
files, one original JSON event per file, each at most 64 KiB. File names
do not affect selection. An unreadable or oversized entry stops replay.
Malformed or unsigned events cannot win. A signed winner with invalid
declarations stops replay. No older event takes its place.

The artifact is a regular file in the recording root. Its name is exactly
the signed lowercase SHA-256, without an extension. The reader checks
the 4 MiB limit, length, encoding and hash. It refuses links and devices.
Use a stable local directory on Linux with `/proc` mounted. The reader
starts a five-second deadline when it fetches the selected artifact.
Directory enumeration and manifest selection happen before that deadline.
The reader checks the deadline between operations. A blocking filesystem
call can return later. No HTTP requests, relay connections or launches
occur. Exit 0 means verified, 1 means refused or missing, and 2 means
incorrect usage.

### Replay from a script

Append `--json` to get one compact JSON object on stdout, including on
refusal. For example, repeat the exact selection from the recording above
with Python 3 and the installed inspector.

```sh
python3 - "$address" "$recording" <<'PYTHON'
import json, subprocess, sys
address, folder = sys.argv[1:]
def replay(pointer):
    command = ["komori", "--replay", pointer, folder, "--json"]
    result = subprocess.run(command, capture_output=True)
    if result.returncode not in (0, 1):
        raise SystemExit(result.stderr.decode())
    report = json.loads(result.stdout)
    if report["version"] != 1:
        raise SystemExit("Unsupported report version")
    if result.returncode:
        raise SystemExit(report["reason"] + "  " + report["action"])
    return report["manifest"]
first = replay(address)
again = replay(first["pin"])
print(first["event_id"], again["event_id"])
PYTHON
```

Use `stage` and `reason` for decisions. The wording of `action` can change.
Usage errors exit 2 with help on stderr. Check the exit status before
parsing a report.

| Stage | Meaning |
|---|---|
| `address` | Invalid address. No recording read. |
| `recording` | Inputs unavailable or incomplete. No selection. |
| `manifest` | No match or a refused signed winner. No fallback. |
| `artifact` | Signed manifest verified. HTML missing or refused. |
| `policy` | HTML verified. Required domains unavailable. |
| `verified` | Offline checks passed. No execution or grants. |

`recorded_events` counts files in a complete recording. `selection` explains
the winning rank. Both stay null until known. `manifest` stays null until
verification succeeds, then carries the event ID, publisher, timestamp,
SHA-256, exact pin and declared domain lists. An empty list means no
requests of that type. `artifact_verified` reports whether exact HTML
verification succeeded and `artifact_bytes` gives its length on success.

For version comparisons, save both reports. Compare `manifest.event_id`,
`sha256`, `required` and `optional` separately. Equal HTML hashes can carry
different domain requests. The report omits file paths, relay hints, event
content and HTML. Signed identifiers and declared domain names can still
identify a build. Local freshness remains unknown.

## Inspect a local build

Run `komori` to open the GTK window. Select **Open** or press Ctrl+O, choose
the signed JSON manifest, then its HTML file. The old identity disappears
and Reload becomes unavailable. Neither input goes to the reader until
both choices succeed. Cancelling either file choice discards the previous
inspection and leaves Reload disabled.

During replacement, the window holds a private copy of the previous
inspection, including its paths. Only Show or Cancel at the **Already open**
prompt restores that copy. Restoration does not read the files again.
Use Reload to check whether the bytes have changed.

File selection needs a session bus and the XDG FileChooser portal with
request handle tokens. The host requests a modal dialog without a platform
window handle. The desktop controls its placement. If the portal is missing,
use `komori MANIFEST HTML` to start with two local paths. Prefix a manifest
filename that starts with a dash with `./`.

Use `komori --help` or `komori -h` for inputs, limits, refusal recovery and
exit codes without a display. Use `komori --inspect MANIFEST HTML` without a display. Exit codes are 0 for
verified, 1 for refused, 2 for incorrect usage. For GUI trials follow [desktop isolation](../docs/DELIVERY.md#desktop-isolation-and-shutdown).

Choose local regular files. The inspector rejects final symlinks, reads at
most one byte past each size limit, verifies the signed pair and drops the
HTML. Treat displayed identifiers and domains as untrusted publisher text.
Long labels and domain lists use bounded previews. No document runs, no
domain is available and no approval is requested or stored.

Ctrl+R or F5 clears the previous report before reading the same paths again.
Escape requests cancellation. The current read may finish, but its result
is discarded before another inspection can start. The six most recent
decisions contain no paths, identifiers or payloads.
Quit does not wait for a blocked filesystem operation.
No renderer, child driver or network task is started.

## Verification

From the repository root, fetch both locked graphs before going offline.
Use a fresh absolute target for the desktop package. Run `dev/check-desktop`
for format, lint, admission, file types, portal reply decoding, cancellation
and reload checks.

After installing the binary in a private test directory, run
`python3 -B dev/desktop.py /absolute/path/to/komori`. This requires the
[private KWin prerequisites](../dev/browser/README.md) except WebKit and its
typelibs. The test starts the inspector twice on a fresh virtual display.
It observes input opens, ownership and focus, then compositor close and
SIGINT, process exit and no remaining children. It records startup through
focus, RSS and one second of idle CPU ticks. Those measurements omit actual
paint, keyboard interaction and renderer cost. Never substitute a live session.

### Sessions

1. Open a signed pair. Press Ctrl+L, then Ctrl+Shift+S. Check that the
   list opens over the report and **New window** has focus. Press Escape.
   The address should regain focus without changing the report.
2. Open the list again. Use **New window** twice, reopening the list in
   the second window. Check that window 3 lists all three inspectors and
   marks itself active.
3. In window 3, choose **Show** for window 1. Reopen the list. Tab through
   the controls. Check that a screen reader names both the action and its
   target, for example **Close Komori #2**.
4. Close window 2 from the list. Windows 1 and 3 should remain, with the
   original report intact in window 1. Close window 1 from its own list.
   Check that window 3 remains usable and Ctrl+W ends the session.
5. Start again with two windows. Open **Sessions** and press Ctrl+W.
   Only that inspector should close. Open the list in the remaining
   window and press F12. The session should exit.

### Session bar modes

1. Open a signed pair, press Ctrl+Shift+S and expand **Session bar**.
   Select **Floating**. Dismiss the list. The report should keep its
   size and contents. Open a new window and check that it starts with
   the same bar mode.
2. Select **Collapsed** in the new window. Check that both windows show
   a centered **Sessions** button. Use it to open the list. Check that
   **New window**, **Show** and **Close** remain available.
3. Press Escape. Reopen the list with Ctrl+Shift+S, restore **Static**
   and check that both windows show the focused inspector's number.
   Repeat with larger text. Both buttons must stay visible even if the
   number no longer fits.

### Duplicate choice

In window 1, open the signed pair from `dev/admission/valid.json` and
`dev/admission/index.html`. Press Ctrl+N. In window 2, open
`dev/admission/independent.json` and `dev/admission/independent.html`.
Now open the first pair in window 2.

1. Check that Cancel has focus. Press Escape. Window 2 should retain its
   original event and history.
2. Repeat and choose **Show Komori #1**. Check that window 1 gains focus
   and that window 2 still shows its own event.
3. Repeat in window 2 and choose **Keep separate in this window**. Both
   windows should show the same signed event. Press F5 in window 2.
   The unchanged event should reload without another prompt.
4. Close window 2. The first window should still show the first event.

For a cross-source check, pin a recording of the first event in window 1.
Expand the details. Keep a separate copy of the signed pair in window 2.
In window 1, use F6, Tab and Space to focus the report. Page down to the
last line. Open the same pair and press Escape at **Already open**. Check
that the original pin, history, expanded details, report focus and scroll
position all return.

### Three-window trial

Run `python3 -B dev/windows.py /absolute/path/to/komori` with the same
private display prerequisites and `strace`. Start with a blank inspector.
Press Ctrl+N twice. Ctrl+W should close window 3, then 2, then 1.
The trial checks each key against the active window, the surviving
windows' identities, and the order of Wayland surface creation and
destruction. Each closed window must lose every command even if GTK still
lists an empty action group. The last close must leave no children or
D-Bus owner. The trial rejects IP socket attempts.
Run `python3 -B dev/test_windows.py` to check the observer without a display.

### Offline picker trial

From the repository root set `binary` to the absolute path of the installed
Komori inspector. Use the [private desktop prerequisites](../dev/browser/README.md)
plus `at-spi2-core`. WebKit and its type libraries are unnecessary. The trial
requires bubblewrap, private namespaces, KWin Wayland, dbus-run-session,
python3-dbus and python3-gi. Use only this outer runner. Never run a saved
session script directly or on a live display.

```sh
python3 -B dev/picker.py "$binary"
python3 -B dev/picker.py "$binary" --empty-cancel
python3 -B dev/picker.py "$binary" --pair
python3 -B dev/picker.py "$binary" --no-portal
python3 -B dev/picker.py "$binary" --lost-portal
python3 -B dev/picker.py "$binary" --pending-quit
python3 -B dev/picker.py "$binary" --pending-close
python3 -B dev/picker.py "$binary" --pending-interrupt
python3 -B dev/picker.py "$binary" --pending-f12
python3 -B dev/picker.py "$binary" --restart-quit
python3 -B dev/picker.py "$binary" --restart-close
python3 -B dev/picker.py "$binary" --restart-interrupt
python3 -B dev/picker.py "$binary" --keyboard
python3 -B dev/picker.py "$binary" --keyboard-2x
python3 -B dev/picker.py "$binary" --keyboard --cpu-load
python3 -B dev/picker.py "$binary" --keyboard-2x --cpu-load
```

The first two runs launch without paths. Each uses real GTK actions with
a test-only file chooser portal on a private bus. The portal returns an
empty URI list on cancellation in the first run and no fields in the second.
Require both. Check missing and replaced identity, rejected multi-file and
nonlocal answers, a late HTML reply after cancellation, changed and restored
HTML on reload, and quit while choosing. Require the correct portal Close on
cancel and quit. The pair and portal failure runs start with both paths, then check initial
inspection, an absent portal and loss of the portal name while choosing.

The four pending cases return the manifest and hold the HTML choice.
Send the GTK Quit action, close the focused window through KWin, send
SIGINT or press F12. Require one Close for that HTML request before
the client leaves the bus. Check both inputs stay unopened and the process
exits normally within five seconds with no surviving children. These cases
cover a pending chooser. They do not exercise a blocked filesystem read.

The three restart cases first verify a signed pair. Stop the inspector
while the next HTML request waits. After the process exits, start a new
inspector with the same home, compositor, bus and scripted portal.
Require an empty history and disabled Reload. Start a different signed
pair, then send the first pair's HTML reply to the new client on the
retired request path. The chooser must stay pending with no file opens.
Only the current reply should open the second pair and show its identity.

With strace 6.13 on PATH, run the isolated address trials.

```sh
python3 -B dev/picker.py "$binary" --address
python3 -B dev/picker.py "$binary" --address-2x
```

Each trial types a fixture address, copies and pastes it inside the private
session, then replaces it with an event pin. Check requested fields, focus,
control bounds, checksum refusal, Escape and retry. Open a local build, then
replace it with the pin. Check both chooser prompts clear the entry. Close
the window with the pin active. Require disabled Reload and no IPv4 or IPv6
socket or connect calls in the inspector trace.

Run `python3 -B dev/picker.py "$binary" --compact` with the GNOME desktop
settings schemas installed. The private session uses a 480-pixel output,
doubled text and reduced motion. Resolve a signed recording and Tab to
details. Press Ctrl+L and replace the address with invalid input. Check the
client fits the output, focused controls are visible and the new refusal
and recovery text appear inside the report. This checks accessible bounds.
Inspect the painted focus indicator separately.

Repeat with a popup option in place of `--compact`. Each trial checks
the popup parent, keyboard delivery, focus and unchanged selected event.

| Option | Expected result |
| --- | --- |
| `--sessions` | Ctrl+Shift+S focuses **New window**. Tab reaches **Show Komori #1**, **Close Komori #1** and **Session bar**. Escape restores the address. The report keeps its size. |
| `--guide` | F6 opens the guide. Tab and Shift+Tab move between buttons. Escape returns to the address. |
| `--guide-toggle` | A second F6 closes the guide and restores address focus. |
| `--guide-details` | Escape returns to the recording details button. |
| `--guide-shortcut` | Ctrl+L from the guide over recording details selects the address. |
| `--guide-report` | Space on **Focus report** moves focus into the report. |

Run the folder chooser trials from a plain launch.

```sh
python3 -B dev/picker.py "$binary" --recording-folder
python3 -B dev/picker.py "$binary" --recording-folder-2x
python3 -B dev/picker.py "$binary" --recording-folder-no-portal
python3 -B dev/picker.py "$binary" --recording-folder-held
```

The scripted portal returns two folders with different signed events and
identical HTML. Check the pin, report and focus through cancellation, invalid
replies and portal loss. A late reply must leave the next chooser pending.
Changing folders must clear the pin and history. The inspector trace must
show no recording access before Resolve and no fallback to the old folder.
Check that a missing portal leaves the address editable and that a held
read blocks folder selection until cancellation finishes.

Run `python3 -B dev/picker.py "$binary" --recording` and repeat with
`--recording-2x`. Check Resolve before and after pasting, select the signed
event, pin it, remove it and retry. Refresh should select the other event
with the same HTML hash and a different optional request. The trial uses Tab
and Space to expand and collapse details, checks focus and report bounds,
and retries with details collapsed. File watches
require no recording files to open on paste and no artifact to open on a
pin miss. They cannot identify the reader. Damage the HTML, Pin, restore
and retry. Repeat the damage and repair on the same pin. F5 checks the
original address again. Each repair must restore the same event and hash.
Check the collapsed stage and last checked artifact on a named miss and an
invalid selected manifest. A verified artifact with unavailable required
domains must show the declaration change and refuse launch. Restore the
eligible event and resolve again. Replace the address with invalid text, then
an exact pointer, and check that the prior pin and comparison disappear.

For pending recording reads run the same command with each of
`--recording-cancel`, `--recording-close-event` and `--recording-close-html`.
These cases trace one file instead of sockets. They delay the first read
for four seconds. Check the worker belongs to the inspector. Escape must
clear the old address. Entering another pin must keep Resolve disabled
until the cancelled read finishes. Verify the new event on retry. For each
Close case, require an interrupted read, successful exit and no children.
Trace delays model pending work. They cannot measure normal exit latency.

Run `python3 -B dev/picker.py "$binary" --recording-timeout` to delay the
first real artifact read by seven seconds. Require Resolve to stay disabled
past the five-second deadline while the read is pending. The trace must put
the worker's read return and close before the observed timeout refusal.
Resolve the same address again without editing the recording. Require
a full artifact read, EOF and close before successful verification. The
trial checks keyboard input, collapsed and expanded reports, and clean exit.

For delayed file reads, run `python3 -B dev/picker.py "$binary" --cancel-read`.
The scripted portal returns both paths. The tracer delays the worker
at entry to the first manifest read for three seconds. Require the GTK
Cancel action, the cancelling label and disabled Open and Reload actions
within that interval. Both files must still reach EOF and close. Check
that the inspector reports cancellation without an identity, then reload
a different signed manifest at the same path and verify its identity.
This models a slow worker. It leaves shutdown during a kernel stall open.
Use the delay for cancellation checks only. A tracer can hold a process
after it requests exit.

Each run prints a private evidence directory with input hashes, stdout
and stderr. KWin checks focus and owner. AT-SPI exposes reported text.
At every recorded state, compare the decision history with the six most
recent scripted decisions, newest first. Require exact local inspection
titles and exact recording actions, outcomes and event comparisons.
A late reply must leave the list unchanged. Restart must clear it.
This checks accessible text at each sample, not intervening frames.
For each settled build or refusal, `BOUNDS` records the current status,
policy, identity or reason, and any declarations before the history section.
Require nonoverlapping label rectangles inside the report viewport and
the 760×640 logical window.
For ASCII labels, check both ends of each line and the start of each
field value. Samples must fit the label in reading order without overlap.
Each new line must start below the previous line's end.
For other labels, check exact text and label
bounds only. GTK reported wrong character positions after middle dots.
These checks cannot establish paint, contrast or visibility through a scroll clip.

Inotify watches private copies. The keyboard runs repeat the full picker
sequence at 1× and 2× on virtual KWin. Only the isolated observer receives
KWin's emulated input interface. Check the inspector's Wayland trace for
Ctrl+O, Ctrl+R, Escape and Ctrl+Q, logical geometry, scaled buffers and
presentation feedback. This excludes physical hardware, pixel readability,
the installed portal UI, subscription memory reclamation and document execution.
Keep the separate desktop shutdown trials.

`--cpu-load` pins the observer and inspector to one allowed CPU. While the
second chooser waits for HTML, a worker competes on that CPU for at most
15 seconds. Require at least 10 ms of worker CPU time in each interval
from readiness through the held request and from Escape injection through
the accessibility check for "Open cancelled". The observer reaps the worker
before sending the stale reply. A sleeping worker must fail.

`LOAD` reports the CPU number and first interval's worker time in ns.
`CANCEL` reports elapsed ns from Escape injection to observing the matching
portal Close, then the second interval's worker time in ns. The latter
includes polling the GTK labels. Neither interval measures physical input
or time to paint.

### Installed KDE chooser

Use the same private setup with Debian 13's `xdg-desktop-portal`,
`xdg-desktop-portal-kde` and `strace` 6.13 on PATH. The tracer must be able
to follow its own child in the disposable namespace. Keep host tracing
permissions unchanged. A missing trace blocks this check.

```sh
python3 -B dev/picker.py "$binary" --keyboard --kde-chooser
python3 -B dev/picker.py "$binary" --keyboard-2x --kde-chooser
python3 -B dev/test_chooser.py
```

The first two runs start the installed portals on a private bus. Escape
cancels each step in turn. Check focus returns to Komori and Reload stays
disabled. Submit both files, verify the identity, replace the manifest with
the signed optional fixture and press Ctrl+R. Require the new identity and
optional declaration. Quit and reap the inspector, portals and helpers.

The [trace checker](../dev/chooser.py) follows only the inspector and its
workers. It matches temporary fixture paths, thread IDs, read-only opens,
byte counts, EOF, closes and exits. Compare `TRACE` records with the
`INTERVAL` lines in saved stdout. Inotify also sees portal activity.
Keep the scripted trial for precise control over reply timing. The last
command challenges the parser with synthetic traces and needs no desktop.
