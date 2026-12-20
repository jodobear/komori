# Isolated WebKit trial

Run on Debian 13 amd64 with unprivileged namespaces, bubblewrap, dbus-daemon,
kwin-wayland, python3-dbus, python3-gi, gir1.2-gtk-4.0 and gir1.2-webkit-6.0.
For separately unpacked matching WebKit, JavaScriptCore and Soup typelibs,
set GI_TYPELIB_PATH to their single directory. Start at repository root with
[locked dependencies](../../docs/TESTING.md#local-checks) cached.

```sh
export TMPDIR="$(mktemp -d)"
export CARGO_TARGET_DIR="$TMPDIR/target"
cargo +1.100.1 build --locked --offline --example verify_fixture
python3 -B dev/browser/trial.py all
python3 -B dev/browser/trial.py valid --disable-observer
```

Last command must fail with `first script or execution witness missing or unexpected`.
A setup error gives no credit. Substitute any case below for `all`.
Replay saved records with `python3 -B dev/browser/trial.py ports --verify DIRECTORY` using the original directory and case. The port trial challenges twelve altered observations. Keep printed directories private. Each preserves arguments, hashes, start time,
raw observations, logs and wrapper status on completion. Never launch inner
scripts separately. Missing isolation or missing evidence blocks the trial.

| Case | Required observation |
|---|---|
| valid, optional | Exactly one KOODU_FIRST between two control messages |
| changed, required | Admission refuses bytes or shell. Only control scripts run |
| ports | Three peers answer once. Closed and silent peers give no further reply or event over three seconds. Live control answers again |
| death | Terminate sole renderer via pidfd with pending work. Require GTK termination signal and clean client exit |
| suspend | Observe stopped renderer via procfs. Issue both quit requests before resuming it |
| quit, close, interrupt | Twice request main loop shutdown, GTK window close or SIGINT with loopback request outstanding |

Each run uses fresh mount, network and PID namespaces, a private home, a bus
without service directories and a virtual KWin socket. Check socket peer,
compositor-reported window owner and focus before load, reading observations
and dispatching shutdown. Unknown windows fail. Software rendering only.
The HTTP observer requires an initially empty cookie, its return on allowed
requests, no forbidden GET and disconnection during teardown. The sandboxed
control reports a localStorage exception and a CSP violation. The supervisor
waits for client exit, reaps adopted helpers and requires ECHILD and renderer
disappearance. Helper status 143 is allowed only during deliberate renderer death.

## Limits

Only the [frozen fixtures](../admission/) run. The test wrapper admits bytes
before loading a sandboxed srcdoc. It uses frame messages and title telemetry
to count a known script, with no native command handler. These signals would
be forgeable by arbitrary content. No NAP bootstrap, production authority,
storage persistence trial, global I/O monitor or proof of child reaping by the
application itself. The supervisor can adopt helpers after GTK exits. Repeated
stop exercises the Python client. Rust deadline preservation, cancellation
count, stale delivery and disposal during indefinite suspension remain open.
These checks require the reviewed WebKitGTK 2.54.3. The port case records a counterexample. A change requires
review. Silence cannot establish the instant of closure.
