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
    body, heading, details = " ".join(text.split()).partition("Host history")
    if not heading or body.count("No grant") != 1:
        raise ValueError(f"missing host authority label for {stage}: {text!r}")
    if stage == "idle":
        expected = ["Open staged build", "Workspace", "No bound document"]
    elif stage == "inspect":
        expected = ["Ready to preview", "Verified fixture", "Publisher", "No bound document"]
    elif stage in ("demo-1", "demo-2"):
        frame = stage[-1]
        body = re.sub(r"\bFrame *(\d+) *bound\b", r"Frame \1 bound", body)
        expected = [
            f"Frame {frame} bound", "Host test prompt pending", "Publisher", "Verified fixture",
            "Conformant napplet fixture", "Host navigation blocked", "Only the local preview is allowed",
        ]
    else:
        expected = [
            "Preview deadline expired" if case.endswith("delay") else "Preview process exited",
            "Retry", "No bound document", "Ctrl+R", "pinned event", "signed HTML",
        ]
        if stage == "recovery-refused":
            expected += [BYTES, "Retry refused"]
        elif BYTES in body:
            raise ValueError(f"premature byte refusal for {stage}: {text!r}")
        if re.search(r"Conformant napplet fixture|Verified fixture|Publisher|Frame [12] bound|Host test prompt pending", body):
            raise ValueError(f"stale preview during {stage}: {text!r}")
    if any(label not in body for label in expected):
        raise ValueError(f"wrong recovery labels for {stage}: {text!r}")
    if stage in ("recovery-details", "recovery-refused"):
        if "Generation 1 closed" not in details:
            raise ValueError(f"missing expanded retirement history for {stage}: {text!r}")
    elif stage == "demo-2":
        if "Generation 2 open" not in details:
            raise ValueError(f"missing expanded binding history for {stage}: {text!r}")
    elif details.strip():
        raise ValueError(f"history should be collapsed for {stage}: {text!r}")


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


def check_input(log):
    files = ([], [3, 1, 2], [1, 2], [], [], [1, 2], [1, 2])
    names = ("idle", "inspect", "1", *STAGES[3:6], "2")
    expected = [f"KFILES {stage} {[(index, mask) for index in reads for mask in (1, 16)]}"
                for stage, reads in zip(names, files, strict=True)]
    if frames.records(log, "KFILES") != expected:
        raise ValueError("wrong file reads during recovery")
    if frames.records(log, "KBLANK") != ["KBLANK idle", "KBLANK inspect"]:
        raise ValueError("missing blank workspace observations")
    codes = (24, 28, 88, 19, 19, 16)
    keys = []
    for code in codes:
        edge = [(code, 1), (code, 0)]
        keys.extend(edge if code == 88 else [(29, 1), *edge, (29, 0)])
    raw = [tuple(map(int, match.groups())) for row in log
           if (match := re.search(r"wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)$", row))]
    if raw != keys or any("org_kde_kwin_fake_input" in row for row in log):
        raise ValueError("missing real recovery keyboard input")
    commands = ["open", "preview", "history", "retry", "retry", "retire"]
    if frames.records(log, "KSESSION key") != ["KSESSION key " + key for key in commands]:
        raise ValueError("wrong recovery shortcuts")
    identity = binding.PREPARED_BUILD
    if frames.records(log, "KBUILD") != [
        f"KBUILD {action} {identity}" for action in ("inspect", "preview", "bind-1", "reload", "bind-2")
    ]:
        raise ValueError("retry used a different build")
    pin = " ".join(identity.split()[:2])
    if (frames.records(log, "KPIN") != [f"KPIN exact {pin}"] * 3
            or frames.records(log, "KSELECT") != ["KSELECT 1 OnlyMatch", *(["KSELECT 1 Exact"] * 3)]):
        raise ValueError("exact signed selection not rechecked")


def check_native_frames(case, log):
    native = frames.records(log)
    starts = [i for i, row in enumerate(native) if row == "KFRAME init"]
    if len(starts) != 2 or starts[0] != 0:
        raise ValueError("missing distinct native preview observations")
    pages = []
    for index, rows in enumerate((native[:starts[1]], native[starts[1]:])):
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
    if len(set(pages)) != 2:
        raise ValueError("reused WebKit page")
    timing = [row for row in log if row != native[starts[1] + 1]]
    binding.timing(case, timing)


def check(case, record, log):
    check_times(case, record)
    scale = check_window(record, log)
    check_input(log)
    check_native_frames(case, log)
    delayed = case.endswith("delay")
    reason = "deadline" if delayed else "death"
    capture = lambda stage, expanded=False: f"KRECOVER capture {stage} {scale} {str(expanded).lower()}"
    report = lambda generation, state: f"KRECOVER report {generation} " + json.dumps(state, separators=(",", ":"))
    native = [row for row in frames.records(log, "KRECOVER ") if not row.startswith("KRECOVER owner ")]
    deadline_rows = frames.records(log, "KRECOVER deadline ")
    if delayed:
        if len(deadline_rows) != 1 or not (m := re.fullmatch(r"KRECOVER deadline 1 ([0-9]+)", deadline_rows[0])):
            raise ValueError("missing generation timer")
        if not DEADLINE <= int(m[1]) < BUDGET:
            raise ValueError("wrong generation timer duration")
        retired = [report(1, DRAINED), "KRECOVER wrapper 1 1"]
        retired.sort(key=native.index)
        fault = [deadline_rows[0], "KRECOVER revoked 1 deadline", *retired,
                 "KRECOVER terminate retired 1", "KRECOVER termination 1 2"]
    else:
        fault = ["KRECOVER termination 1 0", "KRECOVER revoked 1 death"]
    owner_rows = frames.records(log, "KRECOVER owner ")
    if len(owner_rows) != 1 or not (m := re.fullmatch(r"KRECOVER owner recovery-cleared (\d+) (\d+)", owner_rows[0])):
        raise ValueError("missing recovery owner deadline")
    if int(m[1]) != record["owner"]["pid"] or not 0 < int(m[2]) < BUDGET:
        raise ValueError("late or wrong recovery owner")
    closing = [report(2, RETIRED), "KRECOVER wrapper 2 1"]
    closing.sort(key=native.index)
    expected = [
        "KRECOVER bound view 1 local 1", report(1, FIRST), capture("demo-1"), "KRECOVER armed 1",
        *fault, "KRECOVER detached 1", "KRECOVER observer " + json.dumps(record["recovery"]),
        "KRECOVER old peer gone", capture("recovery"), capture("recovery-details", True),
        f"KRECOVER edit {EDITED_HASH}", REFUSAL, capture("recovery-refused", True),
        f"KRECOVER edit {binding.PREPARED_BUILD.split()[2]}",
        "KRECOVER bound view 2 local 1", report(2, FRESH), "KRECOVER stale completion 1",
        "KRECOVER delivered 2", "KRECOVER duplicate completion 2", capture("demo-2", True),
        *closing,
    ]
    if native != expected or record["observed"] != RETIRED:
        raise ValueError(f"wrong {reason} retirement or recovery transition")
    if not (log.index("KRECOVER detached 1") < log.index(owner_rows[0])
            < log.index("KSESSION key history")):
        raise ValueError("wrong recovery owner acknowledgement order")
    session = [row for row in frames.records(log, "KSESSION ") if "KSESSION key " not in row]
    if session != [
        "KSESSION inspected", "KSESSION admitted 1", "KSESSION open 1", "KSESSION expired",
        "KSESSION disconnect 1", "KSESSION admitted 2", "KSESSION open 2",
        "KSESSION stale rejected", "KSESSION disconnect 2", "KSESSION empty",
        "KSESSION release confirmed", "KSESSION stopped",
    ]:
        raise ValueError("unexpected session admission, revocation or stop")
    if frames.records(log, "KNAV") != ["KNAV start", "KNAV srcdoc", "KNAV refused"] * 2:
        raise ValueError("unexpected navigation during recovery")
    for key, effect in (("history", capture("recovery-details", True)),
                        ("retry", REFUSAL),
                        ("retire", "KSESSION disconnect 2")):
        if log.index("KSESSION key " + key) >= log.index(effect):
            raise ValueError("action missing before its effect")
    retry = [i for i, line in enumerate(log) if line == "KSESSION key retry"]
    order = [log.index(capture("recovery-details", True)), retry[0],
             log.index(REFUSAL), retry[1], log.index("KSESSION admitted 2")]
    if sorted(set(order)) != order:
        raise ValueError("changed bytes refusal or corrected retry outside keyboard order")


def check_restart(live, empty, starts):
    used = {live["client"], live["renderer"], live["owner"]["pid"], live["recovery"]["renderer"]}
    if (live["kwin"] != empty["kwin"]
            or used & {empty["client"], empty["owner"]["pid"]}
            or not (starts[0] < live["recovery"]["pending"] < live["owner"]["exited"]
                    < starts[1] < empty["timeline"]["close"])
            or live["timeline"]["disconnect"] >= starts[1]):
        raise ValueError("restart overlapped old workspace or its peer")
