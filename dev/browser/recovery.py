"""Receipt checks for same-window recovery of the signed local preview."""
import base64
import json
import re
import subprocess

import binding
import frames

BUDGET = 5_000_000_000
DEADLINE = 500_000_000
STAGES = ("idle", "inspect", "demo-1", "recovery", "recovery-details", "recovery-refused", "demo-2")
FIRST = ["policy", "open-1", "bind-1", "observed-1", "hold-1"]
FRESH = ["policy", "open-1", "bind-1", "observed-1", "fresh-delivery", "already-released"]
RETIRED = ["invalidate-1", "close-1", "remove-1"]
DRAINED = RETIRED + ["late-discard"]
BYTES = "HTML differs from the signed hash"
REFUSAL = f"KRECOVER refused {BYTES}. Select the exact build."
EDITED_HASH = "edd2bdb8fb80bbf186e47e50489c8c710d8df2f14fa638c1bc8c71ea4ede0835"

# GTK retains eight events. A refused retry evicts the first selection
# and admission. The next successful retry keeps the refusal in history.
CLOSED = (
    "Generation 1 open", "Test prompt pending", "Test prompt expired",
    "Test prompt pending", "Navigation denied", "Generation 1 closed",
)
REFUSED = ("Event selected", "Reload refused")
HISTORIES = {
    "recovery-details": ("Event selected", "Preview admitted", *CLOSED),
    "recovery-refused": (*CLOSED, *REFUSED),
    "demo-2": (*REFUSED, "Event selected", "Reload admitted", "Generation 2 open",
               "Test prompt pending", "Stale prompt rejected", "Navigation denied"),
}


def split(output, log):
    ends = [index + 1 for index, row in enumerate(output) if row.startswith("RESULT ")]
    phases = [index for index, row in enumerate(log) if "KRECOVERY phase" in row]
    if len(ends) != 2 or len(phases) != 2 or ends[-1] != len(output):
        raise ValueError("missing or extra recovery phase")
    starts = []
    for phase, index in enumerate(phases, 1):
        match = re.fullmatch(rf"KRECOVERY phase {phase} ([1-9][0-9]*)", log[index])
        if not match:
            raise ValueError("bad recovery phase marker")
        starts.append(int(match[1]))
    if any(re.match(r"K[A-Z]{2,} ", row) for row in log[:phases[0]]):
        raise ValueError("recovery observation before phase start")
    return [output[:ends[0]], output[ends[0]:]], [log[:phases[1]], log[phases[1] + 1:]], starts


def labels(case, stage, text):
    panel = " ".join(text.split())
    body, heading, details = panel.partition("Host history")
    paused = stage.startswith("recovery")
    refused = stage == "recovery-refused"
    if paused:
        title = "Retry refused" if refused else "Preview paused"
    else:
        title = "Workspace" if stage == "idle" else "napplet-web"
    action = "Retry" if paused else "Reload"
    toolbar = f"{title} Open Preview {action} Close "
    if not heading or body.count("No grant") != 1 or not body.startswith(toolbar):
        raise ValueError(f"wrong recovery title, actions or authority for {stage}: {text!r}")
    reason = "Preview deadline expired" if case.endswith("delay") else "Preview process exited"
    expected_states = [title, reason] if paused else []
    if refused:
        expected_states.append(BYTES)
    # History may say Reload refused after a successful retry. Current
    # recovery titles, reasons and byte refusals belong only in the panel.
    markers = rf"Preview (?:paused|deadline expired|process exited)|Retry refused|{BYTES}"
    if re.findall(markers, body) != expected_states or "Reload refused" in body:
        raise ValueError(f"missing or conflicting recovery state for {stage}: {text!r}")
    frames = re.findall(r"\bFrame *(\d+) *bound\b", body)
    if frames != ([stage[-1]] if stage.startswith("demo-") else []):
        raise ValueError(f"wrong recovery frame for {stage}: {text!r}")
    if stage == "idle":
        expected = ["Open staged build", "Workspace", "No bound document"]
    elif stage == "inspect":
        expected = ["Ready to preview", "Verified fixture", "Publisher", "No bound document"]
    elif stage in ("demo-1", "demo-2"):
        expected = [
            "Host test prompt pending", "Publisher", "Verified fixture",
            "Conformant napplet fixture", "Host navigation blocked", "Only the local preview is allowed",
        ]
    else:
        expected = ["No bound document", "Ctrl+R verifies the pinned event and signed HTML again."]
        if re.search(r"Conformant napplet fixture|Verified fixture|Publisher|Host test prompt pending", body):
            raise ValueError(f"stale preview during {stage}: {text!r}")
    if any(label not in body for label in expected):
        raise ValueError(f"wrong recovery labels for {stage}: {text!r}")
    if details.strip() != " ".join(HISTORIES.get(stage, ())):
        raise ValueError(f"wrong host history for {stage}: {text!r}")


def verify_images(keep, case, output, log, check_paint):
    states = [row for row in output if row.startswith(("STATE ", "PNG "))]
    if len(states) != 2 * len(STAGES):
        raise ValueError("missing or duplicate recovery images")
    check_paint(log, [(stage, stage.startswith("demo-")) for stage in STAGES])
    for index, stage in enumerate(STAGES):
        state, image = states[2 * index:2 * index + 2]
        report = {"demo-1": FIRST, "demo-2": FRESH}.get(stage, [])
        if (not state.startswith("STATE ") or json.loads(state[6:]) != report
                or not image.startswith("PNG ")):
            raise ValueError("wrong recovery capture report")
        content = base64.b64decode(image[4:], validate=True)
        keep(f"demo-{index + 1}.png", content)
        text = subprocess.check_output(
            ["/usr/bin/tesseract", "stdin", "stdout", "--psm", "6", "-l", "eng"],
            input=content, timeout=15,
        ).decode()
        labels(case, stage, text)


def check_times(case, record):
    old = record["recovery"]
    delayed = case.endswith("delay")
    expected = {"renderer", "parent", "armed", "pending", "disconnect", "detached", "exited", "cleared"}
    expected.update(("frozen", "revoked", "resumed") if delayed else ("signal",))
    if set(old) != expected or any(type(n) is not int or n <= 0 for n in old.values()):
        raise ValueError("incomplete old renderer observations")
    if not (old["pending"] < old["armed"] < old["detached"] <= old["exited"] < old["cleared"]
            < record["timeline"]["pending"]
            and old["armed"] < old["disconnect"] < old["cleared"] < old["armed"] + BUDGET):
        raise ValueError("old renderer or peer survived into retry")
    if delayed:
        if not (old["pending"] < old["frozen"] <= old["armed"] <= old["revoked"] - DEADLINE
                and old["revoked"] < old["resumed"] < old["detached"]
                and old["resumed"] < old["disconnect"]):
            raise ValueError("deadline or revocation outside stopped renderer interval")
    elif not (old["armed"] < old["signal"] < min(old["detached"], old["disconnect"])):
        raise ValueError("renderer loss without original signal")


def check_window(record, log):
    identities = record["window_ids"]
    if (not isinstance(identities, list) or len(identities) != len(record["focus"]) or not identities
            or not isinstance(identities[0], str)
            or not re.search(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", identities[0], re.I)
            or any(identity != identities[0] for identity in identities)):
        raise ValueError("GTK window identity changed")
    shells = [row for row in log if ".get_toplevel(" in row]
    if len(shells) != 1 or not re.search(r"xdg_surface#\d+\.get_toplevel\(new id xdg_toplevel#\d+\)$", shells[0]):
        raise ValueError("wrong Wayland toplevel count")
    start = log.index(shells[0])
    if any(start >= i for i, row in enumerate(log) if row.startswith("KPAINT ")):
        raise ValueError("capture before Wayland toplevel")
    captures = frames.records(log, "KRECOVER capture")
    observed_scale = [int(m[1]) for row in captures
                      if (m := re.fullmatch(r"KRECOVER capture [a-z0-9-]+ ([12]) (?:true|false)", row))]
    if len(observed_scale) != 5 or len(set(observed_scale)) != 1:
        raise ValueError("preview display scale changed")
    scale = observed_scale[0]
    display = re.findall(r"\.preferred_buffer_scale\((\d+)\)$", "\n".join(log), re.M)
    if not display or set(display) != {str(scale)}:
        raise ValueError("client scale differs from Wayland")
    return scale


def actions(log):
    # Preserve the order across the driver, GTK and the Wayland client.
    # check_paint checks each attempt's name, duration and result separately.
    edges = []
    rows = []
    for line in log:
        match = re.search(r"wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)$", line)
        if match:
            code, down = map(int, match.groups())
            edges.append((code, down))
            if down and code != 29:
                rows.append(code)
        elif line.startswith("KPAINT ") and " Saved " in line:
            rows.append(line.split()[1])
        elif any(tag in line for tag in ("KFILES", "KBLANK", "KSESSION", "KBUILD", "KSELECT",
                                         "KPIN", "KRECOVER ", "KNAV")):
            rows.append(line)
    expected = []
    for code in (24, 28, 88, 19, 19, 16):
        pair = [(code, 1), (code, 0)]
        expected.extend(pair if code == 88 else [(29, 1), *pair, (29, 0)])
    if edges != expected or any("org_kde_kwin_fake_input" in row for row in log):
        raise ValueError("missing real recovery keyboard input")
    return rows


def files(stage, *paths):
    reads = [(path, mask) for path in paths for mask in (1, 16)]
    return f"KFILES {stage} {reads}"


def check_frame_order(section, view, windows, child_release):
    index = section.index
    child = windows[1].split()[3]
    if not (index(f"KSESSION admitted {view}") < index("KFRAME init")
            < index("KNAV start") < index(windows[0]) < index("KNAV srcdoc") < index(windows[1])
            < index(f"KFRAME gate {child} observed") < index(f"KRECOVER bound view {view} local 1")):
        raise ValueError("preview binding outside native frame lifetime")
    if child_release in section:
        retired = "KRECOVER revoked 1 deadline" if view == 1 else "KSESSION empty"
        if not (index(retired) < index(child_release) < index(f"KRECOVER wrapper {view} 1")):
            raise ValueError("wrapper release outside retirement")


def check_native_frames(case, log):
    starts = [i for i, row in enumerate(log) if row == "KFRAME init"]
    if len(starts) != 2 or frames.records(log[:starts[0]]):
        raise ValueError("missing distinct native preview observations")
    pages = []
    timing = []
    retry = log.index("KSESSION admitted 2")
    for index, section in enumerate((log[:retry], log[retry:])):
        rows = frames.records(section)
        windows = [row for row in rows if row.startswith("KFRAME window ")]
        parsed = [re.fullmatch(r"KFRAME window ([1-9]\d*) ([1-9]\d*) ([01])", row) for row in windows]
        if (len(parsed) != 2 or any(not m for m in parsed)
                or [m[3] for m in parsed] != ["1", "0"] or parsed[0][1] != parsed[1][1]
                or parsed[0][2] == parsed[1][2]):
            raise ValueError("unexpected preview frame or parent")
        pages.append(parsed[0][1])
        release = [row.replace("window", "release") for row in windows]
        expected = binding._author(case, windows, release, rows)
        if index == 0:
            # Loss cannot prove wrapper disposal. After resume only the
            # removed child is required to release before process retirement.
            expected = expected[:-1] if case.endswith("delay") else expected[:-2]
        if rows != expected:
            raise ValueError("wrong frame handoff or wrapper release")
        check_frame_order(section, index + 1, windows, release[1])
        if index and section.index(release[0]) < section.index("KSESSION stopped"):
            raise ValueError("main frame released before stop")
        # The timing checker expects one parent followed by both child frames.
        timing.extend(row for row in section if not index or row != windows[0])
    if len(set(pages)) != 2:
        raise ValueError("reused WebKit page")
    binding.timing(case, timing)


def check_durations(record, owner_ns, timer_ns):
    old = record["recovery"]
    if timer_ns is None:
        minimum = old["cleared"] - old["signal"]
    else:
        if not DEADLINE <= timer_ns <= old["revoked"] - old["armed"]:
            raise ValueError("timer outside observed freeze")
        minimum = timer_ns + old["cleared"] - old["revoked"]
    if not minimum <= owner_ns <= record["timeline"]["pending"] - old["armed"] or owner_ns >= BUDGET:
        raise ValueError("owner duration contradicts observed recovery")


def check(case, record, log):
    check_times(case, record)
    scale = check_window(record, log)
    actual = actions(log)
    check_native_frames(case, log)
    delayed = case.endswith("delay")
    reason = "deadline" if delayed else "death"
    capture = lambda stage, expanded=False: f"KRECOVER capture {stage} {scale} {str(expanded).lower()}"
    report = lambda generation, state: f"KRECOVER report {generation} " + json.dumps(state, separators=(",", ":"))
    identity = binding.PREPARED_BUILD
    pin = " ".join(identity.split()[:2])
    exact = [f"KPIN exact {pin}", "KSELECT 1 Exact"]
    retry = ["KSESSION key retry", 19, *exact]

    # WebKit delivers policy and renderer reports on independent channels.
    def ready(generation, state):
        row = report(generation, state)
        index = actual.index(row)
        if actual[index - 1] == "KNAV refused":
            return ["KNAV refused", row]
        return [row, "KNAV refused"]

    deadline_rows = frames.records(log, "KRECOVER deadline ")
    timer_ns = None
    if delayed:
        if len(deadline_rows) != 1 or not (m := re.fullmatch(r"KRECOVER deadline 1 ([0-9]+)", deadline_rows[0])):
            raise ValueError("missing generation timer")
        timer_ns = int(m[1])
        retired = [report(1, DRAINED), "KRECOVER wrapper 1 1"]
        retired.sort(key=actual.index)
        fault = [deadline_rows[0], "KSESSION disconnect 1", "KRECOVER revoked 1 deadline", *retired,
                 "KRECOVER terminate retired 1", "KRECOVER termination 1 2"]
    else:
        fault = ["KRECOVER termination 1 0", "KSESSION disconnect 1", "KRECOVER revoked 1 death"]
    owner_rows = frames.records(log, "KRECOVER owner ")
    if len(owner_rows) != 1 or not (m := re.fullmatch(r"KRECOVER owner recovery-cleared (\d+) (\d+)", owner_rows[0])):
        raise ValueError("missing recovery owner deadline")
    if int(m[1]) != record["owner"]["pid"]:
        raise ValueError("wrong recovery owner")
    check_durations(record, int(m[2]), timer_ns)
    closing = [report(2, RETIRED), "KRECOVER wrapper 2 1"]
    closing.sort(key=actual.index)
    # GTK and the supervisor both receive the owner's acknowledgement.
    # Either can log it first. Both must precede the next shortcut.
    owner_index = actual.index(owner_rows[0])
    observer = "KRECOVER observer " + json.dumps(record["recovery"])
    if not actual.index(observer) < owner_index < actual.index("KSESSION key history"):
        raise ValueError("wrong recovery owner acknowledgement order")
    actual.pop(owner_index)
    expected = [
        "/tmp/idle.png", "KBLANK idle", files("idle"), "KSESSION key open", 24,
        "KSELECT 1 OnlyMatch", f"KBUILD inspect {identity}", "KSESSION inspected",
        "/tmp/inspect.png", "KBLANK inspect", files("inspect", 3, 1, 2),
        "KSESSION key preview", 28, *exact, f"KBUILD preview {identity}", "KSESSION admitted 1",
        "KNAV start", "KNAV srcdoc", "KRECOVER bound view 1 local 1", f"KBUILD bind-1 {identity}",
        "KSESSION open 1", "KSESSION expired", *ready(1, FIRST), capture("demo-1"),
        "/tmp/demo-1.png", files("1", 1, 2), "KRECOVER armed 1", *fault,
        "KRECOVER detached 1", observer,
        "KRECOVER old peer gone", capture("recovery"), "/tmp/recovery.png", files("recovery"),
        "KSESSION key history", 88, capture("recovery-details", True),
        "/tmp/recovery-details.png", files("recovery-details"),
        f"KRECOVER edit {EDITED_HASH}", *retry, REFUSAL, capture("recovery-refused", True),
        "/tmp/recovery-refused.png", files("recovery-refused", 1, 2),
        f"KRECOVER edit {identity.split()[2]}", *retry, f"KBUILD reload {identity}", "KSESSION admitted 2",
        "KNAV start", "KNAV srcdoc", "KRECOVER bound view 2 local 1", f"KBUILD bind-2 {identity}",
        "KSESSION open 2", "KSESSION stale rejected", "KRECOVER stale view 1",
        *ready(2, FRESH), capture("demo-2", True),
        "/tmp/demo-2.png", files("2", 1, 2), "KSESSION key retire", 16,
        "KSESSION disconnect 2", "KSESSION empty", *closing, "KSESSION release confirmed", "KSESSION stopped",
    ]
    if actual != expected or record["observed"] != RETIRED:
        raise ValueError(f"wrong {reason} retirement or recovery transition")


def check_restart(live, empty, starts):
    used = {live["client"], live["renderer"], live["owner"]["pid"], live["recovery"]["renderer"]}
    if (live["kwin"] != empty["kwin"]
            or used & {empty["client"], empty["owner"]["pid"]}
            or not (starts[0] < live["recovery"]["pending"] < live["owner"]["exited"]
                    < starts[1] < empty["timeline"]["close"])
            or live["timeline"]["disconnect"] >= starts[1]):
        raise ValueError("restart overlapped old workspace or its peer")
