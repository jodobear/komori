"""Build and observe the isolated GTK demo. No desktop dependency changes."""
import binding
import base64
import json
import os
import re
from pathlib import Path
import subprocess
import tomllib
import replacement
import recovery
import request_review

IDENTITY_REFUSAL = "Manifest does not match the requested identity"
BYTES_REFUSAL = "HTML differs from the signed hash"


def build(root):
    # Copy the desktop graph outside the checkout, using only the lab entry point.
    target = Path(os.environ["CARGO_TARGET_DIR"])
    if not target.is_absolute() or target.resolve().is_relative_to(root):
        raise ValueError("expected external absolute target")
    project = target / "demo-build"
    project.mkdir(exist_ok=True)
    desktop = root / "desktop"
    template = (desktop / "Cargo.toml").read_text()
    source = str(Path(__file__).with_suffix(".rs"))
    manifest = template.replace('path = ".."', 'path = ' + json.dumps(str(root)))
    manifest = manifest.replace('name = "komori"', 'name = "demo"')
    manifest = manifest.replace('path = "src/main.rs"', 'path = ' + json.dumps(source))
    graph = tomllib.loads(manifest)
    if graph["bin"] != [{"name": "demo", "path": source}] or graph["dependencies"]["komori"] != {"path": str(root)}:
        raise ValueError("unexpected desktop target")
    (project / "Cargo.toml").write_text(manifest)
    (project / "Cargo.lock").write_bytes((desktop / "Cargo.lock").read_bytes())
    result = subprocess.check_output([
        "cargo", "+1.100.1", "build", "--offline", "--locked", "--manifest-path",
        project / "Cargo.toml", "--bin", "demo", "--message-format=json-render-diagnostics",
    ], cwd=root, text=True)
    binary, = [Path(row["executable"]) for row in map(json.loads, result.splitlines())
               if row["reason"] == "compiler-artifact" and row["target"]["name"] == "demo"
               and row["manifest_path"] == str(project / "Cargo.toml") and row.get("executable")]
    if not binary.resolve().is_relative_to(target.resolve()):
        raise ValueError("unexpected lab binary")
    return binary.read_bytes()


def capture_count(case):
    if case in request_review.CASES:
        return len(request_review.captures(case))
    if case in binding.RECOVERIES:
        return len(recovery.STAGES)
    if case in binding.REPLACEMENTS:
        return len(replacement.stages(case))
    if case in binding.WORKSPACE:
        return 3 if case in binding.FIRST else {"author-idle": 1, "author-inspect": 2}.get(case, 9)
    return 3 if case in binding.RETRIES else 2


def resources(record, process="client", field="gtk_samples"):
    samples = record.get(field)
    count = capture_count(record.get("case"))
    if record.get("case") in binding.RECOVERIES and field == "web_samples":
        count = 2
        pids = [record["recovery"]["renderer"], record["renderer"]]
    elif record.get("case") in request_review.CASES and field == "web_samples":
        count -= 2
        pids = [record[process]] * count
    elif record.get("case") in binding.WORKSPACE and field == "web_samples":
        if record["case"] in binding.REPLACEMENTS:
            count -= 2
        else:
            case = record["case"]
            count = 0 if case in binding.NO_PREVIEW else 1 if case in binding.FIRST else 3
        pids = [record[process]] * count
    else:
        pids = [record[process]] * count
    if not isinstance(samples, list) or len(samples) != count:
        raise ValueError("wrong number of process samples")
    for row, pid in zip(samples, pids, strict=True):
        if (not isinstance(row, list) or len(row) != 3 or row[0] != pid
                or any(type(n) is not int or n <= 0 for n in row)):
            raise ValueError("invalid process sample")


def check_paint(lines, expected):
    """Require one timely save per requested image, in capture order."""
    index = previous = 0
    for line in lines:
        if "KPAINT" not in line:
            continue
        match = re.fullmatch(
            r"KPAINT /tmp/([a-z0-9-]+)\.png (\w+) start_us=([0-9]+) end_us=([0-9]+)", line
        )
        if not match or index >= len(expected):
            raise ValueError("unexpected paint record")
        name, result, start, end = match.groups()
        path, heading = expected[index]
        if name != path or not previous <= int(start) <= int(end) < 3_000_000:
            raise ValueError("wrong capture or paint deadline")
        if result == "Saved":
            index += 1
            previous = 0
        elif result in ("EmptyTree", "MissingInk" if heading else "RetainedInk"):
            previous = int(end)
        else:
            raise ValueError("inconsistent preview pixels")
    if index != len(expected):
        raise ValueError("missing successful capture")


def check_retry_capture(log):
    # The standalone retry has no keyboard trace. The frame release
    # can race the save. binding.sessions checks it before acknowledgement.
    rejection = "KSESSION rejected bytes"
    receipt = "KSESSION refusal captured"
    events = [line.split()[1] if line.startswith("KPAINT ") else line for line in log
              if line in (rejection, receipt) or line.startswith("KPAINT /tmp/refusal.png Saved ")]
    if events != [rejection, "/tmp/refusal.png", receipt]:
        raise ValueError("misplaced refusal image")


def check_first_capture(log, close, *, pending=None):
    # check_paint has validated the attempt durations. The supervisor samples
    # Preview before dispatch and reads the saved image before Close or sibling launch.
    receipt, = [(i, line) for i, line in enumerate(log) if "KCAPTURE" in line]
    match = re.fullmatch(r"KCAPTURE first ([1-9][0-9]*) ([1-9][0-9]*)", receipt[1])
    if not match:
        raise ValueError("invalid first preview capture interval")
    preview_sent, captured = map(int, match.groups())
    attempts = [i for i, line in enumerate(log) if line.startswith("KPAINT /tmp/demo-1.png ")]
    elapsed_ns = int(log[attempts[-1]].rsplit(" end_us=", 1)[1]) * 1_000
    # The initial 150 ms prompt must expire before the title probe and paint.
    paired = pending is not None
    if paired and pending < preview_sent + 150_000_000:
        raise ValueError("primary peer opened before first prompt expiry")
    if ((captured >= close if paired else captured != close)
            or preview_sent + 150_000_000 + elapsed_ns > captured):
        raise ValueError("first preview paint cannot fit before Close")

    files, = [i for i, line in enumerate(log) if line.startswith("KFILES 1 ")]
    verified = log.index(f"KBUILD preview {binding.PREPARED_BUILD}")
    admitted = log.index("KSESSION admitted 1")
    bound = log.index(f"KBUILD bind-1 {binding.PREPARED_BUILD}")
    opened = log.index("KSESSION open 1")
    if paired and not files < log.index("KSIBLING launch") < log.index("KSESSION key retire"):
        raise ValueError("sibling launched outside the primary capture interval")
    if not (verified < admitted < log.index("KNAV start") < bound < opened < log.index("KSESSION expired")
            < log.index("KDIAG title probe") < attempts[0] <= attempts[-1] < receipt[0] < files
            < log.index("KSESSION key retire")):
        raise ValueError("first preview capture outside admitted lifetime")


def verify(keep, case, output, log):
    if case in binding.RECOVERIES:
        return recovery.verify_images(keep, case, output, log, check_paint)
    first, second = binding.snapshots(case)
    frames = [line for line in output if line.startswith(("STATE ", "PNG "))]
    expected_frames = [(1, first), (2, second)]
    if case in binding.RETRIES:
        expected_frames.insert(1, (None, first + ["invalidate-1", "close-1", "remove-1"]))
    if case in binding.REPLACEMENTS:
        expected_frames = [(stage, replacement.capture(stage)[2]) for stage in replacement.stages(case)]
    elif case in binding.WORKSPACE:
        before = [("idle", []), ("inspect", [])]
        if case in binding.NO_PREVIEW:
            expected_frames = before[:capture_count(case)]
        elif case in binding.FIRST:
            expected_frames = before + [(1, first)]
        else:
            expected_frames[:0] = [(name, []) for name in
                                   ("idle", "miss", "unqualified", "inspect", "swapped", "blocked")]
        check_keyboard("\n".join(log), case)
    paints = []
    for n, state in expected_frames:
        if case in binding.REPLACEMENTS:
            paints.append(replacement.capture(n)[:2])
        elif isinstance(n, int):
            paints.append((f"demo-{n}", state[-1] != "refused-2"))
        else:
            paints.append((n or "refusal", False))
    check_paint(log, paints)
    if case == "author-retry":
        check_retry_capture(log)
    if case in binding.WORKSPACE and case not in binding.REPLACEMENTS:
        check_title_probe(log, case not in binding.NO_PREVIEW)
    if len(frames) != 2 * len(expected_frames):
        raise ValueError("missing or repeated captured frame")
    for index, (generation, expected) in enumerate(expected_frames, start=1):
        state, png = frames[2 * index - 2:2 * index]
        if not state.startswith("STATE ") or json.loads(state[6:]) != expected or not png.startswith("PNG "):
            raise ValueError("incorrect demo sequence")
        data = base64.b64decode(png[4:], validate=True)
        keep(f"demo-{index}.png", data)
        text = subprocess.check_output(["/usr/bin/tesseract", "stdin", "stdout", "--psm", "6", "-l", "eng"],
                                       input=data, timeout=15).decode()
        if case in binding.REPLACEMENTS:
            replacement.check_labels(text, generation)
            continue
        if case in binding.WORKSPACE:
            check_workspace_labels(text, case, generation)
            continue
        check_labels(text, generation, second)
        if case in binding.PARSER:
            check_navigation_label(text)
            if generation and ("Publisher" not in text or "No grant" not in text):
                raise ValueError(f"missing publisher or authority in {text!r}")


def check_title_probe(lines, bound):
    probes = [(i, line) for i, line in enumerate(lines) if "KDIAG" in line]
    if not bound and not probes:
        return
    denied = [i for i, line in enumerate(lines) if line == "KNAV refused"]
    paints = [i for i, line in enumerate(lines) if line.startswith("KPAINT /tmp/demo-1.png ")]
    if (not bound or len(probes) != 1 or probes[0][1] != "KDIAG title probe"
            or len(denied) != 1 or not paints or not denied[0] < probes[0][0] < paints[0]):
        raise ValueError("title probe missing or outside first bound capture")


def check_current_status(text, expected):
    # History can mention earlier states. The current panel cannot.
    states = {"Starting preview", "Reloading fixture", "Waiting for supervisor",
              "Open refused", "Preview refused", "Reload refused", "Open staged build",
              "Ready to preview", "No code ran", "No prepared preview for this event",
              "Manifest does not match", BYTES_REFUSAL, "Generation 1 closed",
              "Restore the signed HTML", "Restore the signed manifest", "Retry",
              "Frame 1 bound", "Frame 2 bound", "Host test prompt pending", "No bound document"}
    expected_states = states.intersection(expected)
    if {label for label in states if label in text} != expected_states:
        raise ValueError(f"wrong workspace status: {text!r}")

    action = "Retry" if "Retry" in expected_states else "Reload"
    toolbar = f"Open Preview {action} Close"
    if text.count(toolbar) != 1 or text.count("No grant") != 1:
        raise ValueError(f"wrong workspace actions or authority: {text!r}")
    rest = text.replace(toolbar, "", 1).replace("No grant", "", 1)
    if "Preview refused" in expected_states:
        rest = rest.replace("then retry Preview", "", 1)
    for label in expected_states - {"Retry"}:
        rest = rest.replace(label, "", 1)
    if re.search(r"\b(?:grants?|granted|permissions?|reload|retry|(?:frame|generation) \d+|prompt|"
                 r"event selected|build inspected|navigation denied|(?:preview|reload) admitted)\b",
                 rest, re.IGNORECASE):
        raise ValueError(f"unexpected current decision: {text!r}")


def check_workspace_labels(text, case, stage):
    # Expected text is fixed by the staged actions and native observations.
    # Join OCR line breaks, then compare the complete history, including order.
    selected, inspected = "Event selected", "Build inspected"
    open_refused, preview_refused = "Open refused", "Preview refused"
    reload_refused = "Reload refused"
    first_open, first_closed = "Generation 1 open", "Generation 1 closed"
    pending, expired = "Test prompt pending", "Test prompt expired"
    nav = "Navigation denied"
    prefix = [open_refused, selected, open_refused, selected, inspected]
    histories = {
        "idle": ["No host events"],
        "miss": prefix[:1],
        "unqualified": prefix[:3],
        "inspect": [selected, inspected] if case in ("author-inspect", *binding.FIRST) else prefix,
        "swapped": prefix + [preview_refused],
        "blocked": prefix + [preview_refused, selected, preview_refused],
        1: [inspected if case in binding.FIRST else preview_refused,
            selected, "Preview admitted", first_open, pending, expired, pending, nav],
    }
    if case == "author-selection":
        histories[None] = ["Preview admitted", first_open, pending, expired, pending, nav,
                           first_closed, reload_refused]
        tail = [nav, first_closed, reload_refused]
        reason = IDENTITY_REFUSAL
    else:
        histories[None] = [first_open, pending, expired, pending, nav, first_closed,
                           selected, reload_refused]
        tail = [first_closed, selected, reload_refused]
        reason = BYTES_REFUSAL
    histories[2] = tail + [selected, "Reload admitted", "Generation 2 open", pending,
                           "Stale prompt rejected"]

    body, heading, history = " ".join(text.split()).partition("Host history")
    # OCR can join the three tokens on a single line. Preserve the exact
    # number, including any unexpected or additional frame in the panel.
    body = re.sub(r"\bFrame *(\d+) *bound\b", r"Frame \1 bound", body)
    if (not heading or history.strip() != " ".join(histories[stage])
            or re.search(r"untrusted\s*title\s*marker|\b(?:bind|observed|remove)-[12]\b",
                         text, re.IGNORECASE)):
        raise ValueError(f"wrong native history for {stage}: {text!r}")

    if isinstance(stage, str):
        check_inspection(body, stage)
    elif stage is None:
        check_current_status(body, [reload_refused, first_closed, "No bound document", "Retry",
                                    "Manifest does not match" if case == "author-selection" else BYTES_REFUSAL])
        check_reload_refusal(body, reason, first_closed)
        check_navigation_label(body)
    else:
        labels = ["napplet-web", "Verified fixture", "SHA-256", "4163", "No domains",
                  "Publisher", "Close", "No grant", "Conformant napplet fixture",
                  "Host test prompt pending", f"Frame {stage} bound"]
        if stage == 1:
            labels.append("Reload")
        check_current_status(body, labels)
        if any(label not in body for label in labels):
            raise ValueError(f"wrong bound status for {stage}: {text!r}")
        check_navigation_label(body)


def check_navigation_label(text):
    if "Host navigation blocked" not in text or "Only the local preview is allowed" not in text:
        raise ValueError(f"missing host navigation refusal in {text!r}")


def check_reload_refusal(text, reason, closed):
    if [label for label in (IDENTITY_REFUSAL, BYTES_REFUSAL) if label in text] != [reason]:
        raise ValueError("missing or contradictory reload reason")
    if any(label in text for label in ("Verified fixture", "SHA-256", "napplet-web", "Publisher",
                                       "4163", "Conformant napplet fixture", "Host test prompt pending",
                                       "Frame 1 bound", "Frame 2 bound", "No prepared preview for this event")):
        raise ValueError("stale build after failed reload")
    for label in ("Reload refused", reason, "No bound document", "No grant", closed, "Retry", "Close"):
        if label not in text:
            raise ValueError(f"missing refusal label {label!r} in {text!r}")


def check_labels(text, index, second, reload_reason=BYTES_REFUSAL):
    if index is None:
        check_reload_refusal(text, reload_reason, "Frame 1 retired")
        return
    labels = ["napplet-web", "Verified fixture", "SHA-256", "4163", "No domains",
              "Close", "Fixture timeline"]
    if index == 2 and second[-1] == "refused-2":
        reason = second[second.index("invalidate-2") - 1]
        # GTK can wrap at a hyphen in the timeline. Keep that hyphen.
        text = text.replace("-\n", "-")
        labels += ["Frame 2 refused", reason]
        if "Conformant napplet fixture" in text:
            raise ValueError("retained fixture after refusal")
    else:
        labels += ["Conformant napplet fixture", f"Frame {index} bound", f"bind-{index}"]
    if index == 1:
        labels.append("Reload")
    for label in labels:
        if label not in text:
            raise ValueError(f"missing demo label {label!r} in {text!r}")


def check_keyboard(log, case="author-workspace"):
    identity = binding.PREPARED_BUILD
    multiple = case == "author-selection"
    count = 2 if multiple else 1
    reads = [1, 4, 2] if multiple else [1, 2]
    no_match = ["KSELECT 1 missing"]
    pinned = [f"KSELECT {count} Exact"]
    inspected = [f"KSELECT {count} OnlyMatch", "KBUILD inspect " + identity, "KSESSION inspected"]
    preview = pinned + ["KBUILD preview " + identity, "KSESSION admitted 1", "KBUILD bind-1 " + identity,
                        "KSESSION open 1", "KSESSION expired"]
    opening = ("idle", "open", 24, [], inspected)
    steps = [
        ("idle", "open", 24, [], no_match + ["KSESSION address refused"]),
        ("miss", "open", 24, [3, 1], ["KSELECT 1 OnlyMatch", "KSESSION unqualified"]),
        ("unqualified", "open", 24, [3, 1], inspected),
        ("inspect", "preview", 28, [3, *reads], no_match + ["KSESSION identity refused"]),
        ("swapped", "preview", 28, [4 if multiple else 1], pinned + ["KSESSION preview refused"]),
        ("blocked", "preview", 28, reads, preview),
        ("1", "reload", 19, reads, ["KSESSION disconnect 1"] + (
            no_match + ["KSESSION identity refused"] if multiple
            else pinned + ["KSESSION rejected bytes"]
        )),
        ("refusal", "retry", 19, [4] if multiple else reads,
         pinned + ["KBUILD reload " + identity, "KSESSION admitted 2", "KBUILD bind-2 " + identity,
                   "KSESSION open 2", "KSESSION stale rejected"]),
        ("2", "retire", 16, reads, ["KSESSION disconnect 2"]),
    ]
    if case == "author-idle":
        steps = [("idle", "retire", 16, [], ["KSESSION empty"])]
    elif case == "author-inspect":
        steps = [opening, ("inspect", "retire", 16, [3, 1, 2], ["KSESSION empty"])]
    elif case in binding.FIRST:
        steps = [opening, ("inspect", "preview", 28, [3, 1, 2], preview),
                 ("1", "retire", 16, [1, 2], ["KSESSION disconnect 1"])]
        if case in binding.SHUTDOWNS:
            steps[-1] = ("1", None, None, [1, 2], [])
    expected, edges = [], []
    alternate_order = {}
    effects = {effect for _, _, _, _, effects in steps for effect in effects}
    for stage, action, key, files, events in steps:
        image = f"demo-{stage}" if stage.isdigit() else stage
        expected.append(f"/tmp/{image}.png")
        if stage in ("idle", "miss", "unqualified", "inspect", "swapped", "blocked"):
            expected.append(f"KBLANK {stage}")
        elif stage == "refusal":
            expected.append("KSESSION refusal captured")
        observed = [(i, event) for i in files for event in (1, 16)]
        row = f"KFILES {stage} {observed}"
        if 1 in files and 4 in files:
            # Directory enumeration can visit either publisher first. Keep
            # both access/close pairs together, before the artifact.
            other = [4 if i == 1 else 1 if i == 4 else i for i in files]
            reversed_reads = [(i, mask) for i in other for mask in (1, 16)]
            alternate_order[f"KFILES {stage} {reversed_reads}"] = row
        expected.append(row)
        if action is not None:
            expected.extend([f"KSESSION key {action}", key, *events])
            edges.extend([(29, 1), (key, 1), (key, 0), (29, 0)])
    if case in ("author-quit", "author-quit-once"):
        count = 1 if case in binding.SINGLE else 2
        expected.extend([16] * count)
        edges.extend([(29, 1), (16, 1), (16, 0), (29, 0)] * count)
    actual, events = [], []
    for line in log.splitlines():
        if line.startswith("KPAINT ") and " Saved " in line:
            actual.append(line.split()[1])
        if line in effects or any(marker in line for marker in (
            "KFILES", "KBLANK", "KSELECT", "KBUILD", "KSESSION key", "KSESSION refusal captured",
        )):
            actual.append(alternate_order.get(line, line))
        match = re.search(r"wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)$", line)
        if match:
            code, state = map(int, match.groups())
            events.append((code, state))
            if state and code != 29:
                actual.append(code)
    if events != edges or actual != expected or "org_kde_kwin_fake_input" in log:
        raise ValueError("wrong workspace reads, keyboard sequence or client access")


def check_inspection(text, stage):
    required = ["Open", "Preview", "No bound document", "No grant"]
    forbidden = ["Conformant napplet fixture", "Frame 1 bound", "Frame 2 bound",
                 "Host test prompt pending", "Host navigation blocked"]
    identity = ["Verified fixture", "SHA-256", "Publisher", "napplet-web", "4163"]
    if stage == "unqualified":
        required.extend(["Open refused", "No prepared preview for this event", "No code ran"])
        forbidden.extend(identity)
    elif stage in ("miss", "swapped"):
        required.extend(["Manifest does not match", "No code ran"])
        required.extend(["Open refused"] if stage == "miss" else
                        ["Preview refused", "Restore the signed manifest"])
        forbidden.extend(identity)
    elif stage == "blocked":
        required.extend(["Preview refused", "HTML differs from the signed hash", "No code ran",
                         "Restore the signed HTML"])
        forbidden.extend(identity)
    elif stage == "idle":
        required.append("Open staged build")
        forbidden.extend(identity)
    else:
        required.extend(identity + ["Ready to preview", "Required: none", "Optional: none", "Available: none"])
    check_current_status(text, required)
    if any(s not in text for s in required) or any(s in text for s in forbidden):
        raise ValueError(f"wrong {stage} capture: {text!r}")
