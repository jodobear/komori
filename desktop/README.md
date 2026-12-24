# Komori offline inspector

Build from a trusted Komori checkout on Linux with Python 3.12+, Git, Rust
1.100.1 and GTK 4.12+ development files. Keep a separate absolute
`CARGO_TARGET_DIR` for this package. Both Cargo locks must have their
dependencies cached for offline builds. From this directory run

```sh
cargo +1.100.1 build --locked --offline
"$CARGO_TARGET_DIR/debug/komori" --inspect ../dev/admission/valid.json ../dev/admission/index.html
```

The fixture passes offline verification. For tests and lint, see
[Verification](#verification).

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

From the repository root, put the built inspector on PATH and use a stable
local directory with `/proc` mounted. This example writes only to a new
temporary recording. Keep the shell variables for the script example below.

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
The initial run selects `valid.json` by event ID at a timestamp tie.
To reproduce a pin miss, move that file out of `events`. The exact pin
must report no match and exit 1. Replay the named address to select
`optional.json`, which requests `shell` with the same HTML hash. Move the
file back before trying the script below.

To reproduce an artifact refusal, copy `dev/admission/changed.html` over
`"$recording/$hash"`. Replay keeps the selected identity and refuses the
artifact. Copy `dev/admission/index.html` back, then retry the same pin.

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

Close any GTK inspection of this recording before removing the temporary folder.

Parse stdout on exit 0 or 1. Usage errors exit 2 with help on stderr.
Use `stage` and `reason` for decisions. The wording of `action` can change.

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

From the repository root, use the [local check prerequisites](../docs/TESTING.md#local-checks),
plus pkg-config and GTK development files. Cache both locked graphs before
going offline. Use a separate absolute target for the desktop package. Run
[`dev/check-desktop`](../dev/check-desktop) for format, lint and headless tests.

| Task | Check |
|---|---|
| Review window navigation, screen reader labels or duplicate selection | [Sessions](#sessions), [bar modes](#session-bar-modes) and [duplicate choice](#duplicate-choice) |
| Check input opens, compositor close and SIGINT | Run `python3 -B dev/desktop.py /absolute/path/to/komori` with the [private desktop prerequisites](#private-desktop-prerequisites). |
| Check keyboard window ownership and last close | [Three-window trial](#three-window-trial) |
| Check chooser failure, cancellation, replay recovery or accessible bounds | [Offline picker trial](#offline-picker-trial) |
| Check Debian's installed portal UI | [Installed KDE chooser](#installed-kde-chooser) |

The headless check prints its test log directory. The GTK runners below
retain private input hashes and saved stdout/stderr. Read their `RESULT`
and `BOUNDS` records in saved stdout. Inspect stderr on failure. After
exporting required evidence, remove only the directories from your runs.
Never run saved inner scripts or use a live display.

`dev/desktop.py` starts the built inspector twice on virtual KWin. Its
`RESULT` records RSS, startup through focus, idle CPU ticks
and teardown. Startup through focus excludes paint and keyboard interaction.

### Private desktop prerequisites

Use Debian 13 with unprivileged namespaces, bubblewrap, dbus-run-session,
virtual KWin Wayland, python3-dbus, python3-gi and gir1.2-gtk-4.0. Use the
built inspector, named `komori`. For picker trials, add `at-spi2-core`.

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

Run `python3 -B dev/windows.py /absolute/path/to/komori` with the
[private desktop prerequisites](#private-desktop-prerequisites) and `strace`. Start with a blank inspector.
Press Ctrl+N twice. Ctrl+W should close window 3, then 2, then 1.
The trial checks each key against the active window, the surviving
windows' identities, and the order of Wayland surface creation and
destruction. Each closed window must lose every command even if GTK still
lists an empty action group. The last close must leave no children or
D-Bus owner. The trial rejects IP socket attempts.
Run `python3 -B dev/test_windows.py` to check the observer without a display.

### Offline picker trial

From the repository root, set `binary` to the absolute path of the built
`komori` inspector. Use the [private desktop prerequisites](#private-desktop-prerequisites).
The outer runner creates the private display, bus and namespaces.
Install strace 6.13 for compact, guide, sessions, address, recording,
folder, `--cancel-read` and KDE chooser cases.
Use the GNOME desktop settings schemas for the compact and popup cases.

Run the default case with the scripted portal and an empty inspector.
It checks two-file selection, verification, refused replies, a stale reply
after cancellation and reload after restoring the HTML.

```sh
python3 -B dev/picker.py "$binary"
```

Use one mode per run. Append each flag in a row in a separate invocation
when reviewing that behavior.

| Mode | What to check |
|---|---|
| `--empty-cancel` | Cancel with omitted response fields. The default case returns an empty URI list. Keep both controls. |
| `--pair`, `--no-portal`, `--lost-portal` | Read an initial pair. Check recovery with an absent portal or a portal that loses its name during selection. |
| `--pending-quit`, `--pending-close`, `--pending-interrupt`, `--pending-f12` | Hold the HTML reply. Require one matching portal Close, neither input opened, owner exit within five seconds and no children. |
| `--restart-quit`, `--restart-close`, `--restart-interrupt` | Restart on the same private home and bus. Require empty history and disabled Reload. The retired HTML reply keeps the new chooser pending. |
| `--keyboard`, `--keyboard-2x` | Repeat the picker sequence with Wayland input at 1× and 2×. Add `--cpu-load` to either run for contended cancellation. |
| `--address`, `--address-2x` | Check paste, checksum refusal, pin replacement, Escape and retry. Require zero traced IP socket or connect calls. |
| `--compact` | Check focus and refusal bounds on a 480-pixel output with doubled text and reduced motion. |
| `--sessions`, `--guide`, `--guide-toggle`, `--guide-details`, `--guide-shortcut`, `--guide-report` | Check popup ownership and keyboard focus. Verify restoration to address or details, plus the guide's report focus action. |
| `--recording-folder`, `--recording-folder-2x`, `--recording-folder-no-portal`, `--recording-folder-held` | Check cancellation, portal loss and late replies. Folder changes clear the pin and history. No recording access before Resolve or fallback to the old folder. Pending reads block folder changes. |
| `--recording`, `--recording-2x` | Pin, miss, Refresh to a different event with identical HTML, then refuse and repair the artifact. Check event and artifact comparisons, required-domain refusal and zero artifact opens on pin miss. |
| `--recording-cancel`, `--recording-close-event`, `--recording-close-html` | Delay a read four seconds. Check cancellation drains before retry. Close cases require an interrupted read, exit and no children. |
| `--recording-timeout` | Delay the first artifact read seven seconds. Resolve stays disabled past the five-second deadline. Require read return and close before timeout, then successful retry with EOF and close. |
| `--cancel-read` | Delay the first manifest read three seconds. Check cancelling state, disabled Open and Reload, discarded identity, then successful reload of changed signed input. |

The runner prints `PASS` and the case after checking its output and
teardown. Read `RESULT` for shutdown status and `BOUNDS` for sampled
accessible geometry. GTK reported wrong character positions after middle dots.
The checker tests character layout for ASCII and checks text and label
bounds for other labels. Review paint, contrast and scroll clipping
separately. Inotify detects opens of copied fixtures and cannot identify
the reader. Traced read delays model pending work and can delay process exit.
They cannot measure normal exit latency or shutdown during a kernel stall.

On `--cpu-load`, a worker competes with the inspector and observer on one
CPU. The checker requires at least 10 ms of worker CPU time while the
chooser waits for HTML and again during cancellation. A sleeping worker
must fail. `LOAD` gives the CPU and first interval's worker time in ns.
`CANCEL` gives elapsed ns from Escape injection to portal Close and the
second interval's worker time in ns. The second CPU sample includes label
polling. Neither interval measures physical input or time to paint.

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
