"""Build and observe the isolated GTK demo. No desktop dependency changes."""
import binding
import base64
import json
import os
import re
from pathlib import Path
import subprocess
import tomllib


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
    if case in binding.WORKSPACE:
        return {"author-idle": 1, "author-inspect": 2, "author-first": 3}.get(case, 9)
    return 3 if case in binding.RETRIES else 2


def resources(record, process="client", field="gtk_samples"):
    samples = record.get(field)
    count = capture_count(record.get("case"))
    if record.get("case") in binding.WORKSPACE and field == "web_samples":
        count = 0 if record["case"] in binding.NO_PREVIEW else 1 if record["case"] == "author-first" else 3
    if not isinstance(samples, list) or len(samples) != count:
        raise ValueError("wrong number of process samples")
    for row in samples:
        if (not isinstance(row, list) or len(row) != 3 or row[0] != record[process]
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


def verify(directory, keep, case):
    first, second = binding.snapshots(case)
    lines = (directory / "output").read_text().splitlines()
    frames = [line for line in lines if line.startswith(("STATE ", "PNG "))]
    expected_frames = [(1, first), (2, second)]
    if case in binding.RETRIES:
        expected_frames.insert(1, (None, first + ["invalidate-1", "close-1", "remove-1"]))
    log = (directory / "log").read_text()
    if case in binding.WORKSPACE:
        before = [("idle", []), ("inspect", [])]
        if case in binding.NO_PREVIEW:
            expected_frames = before[:capture_count(case)]
        elif case == "author-first":
            expected_frames = before + [(1, first)]
        else:
            expected_frames[:0] = [(name, []) for name in
                                   ("idle", "miss", "unqualified", "inspect", "swapped", "blocked")]
        check_keyboard(log, case)
    paints = []
    for n, state in expected_frames:
        if isinstance(n, int):
            paints.append((f"demo-{n}", state[-1] != "refused-2"))
        else:
            paints.append((n or "refusal", False))
    check_paint(log.splitlines(), paints)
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
        if generation in ("idle", "miss", "unqualified", "inspect", "swapped", "blocked"):
            check_inspection(text, generation)
            continue
        reason = ("Manifest does not match the requested identity" if case == "author-selection"
                  else "HTML differs from the signed hash")
        check_labels(text, generation, second, reason)
        if case in binding.PARSER:
            if "Host navigation blocked" not in text or "Only the local preview is allowed" not in text:
                raise ValueError(f"missing host navigation refusal in {text!r}")
            if generation and ("Publisher" not in text or "No grant" not in text):
                raise ValueError(f"missing publisher or authority in {text!r}")


def check_labels(text, index, second, reload_reason="HTML differs from the signed hash"):
    if index is None:
        if any(label in text for label in ("Verified fixture", "SHA-256", "napplet-web", "Publisher",
                                           "4163", "Conformant napplet fixture")):
            raise ValueError("stale build after failed reload")
        for label in ("Reload refused", reload_reason, "No bound document",
                      "No grant", "Frame 1 retired", "Retry", "Close"):
            if label not in text:
                raise ValueError(f"missing refusal label {label!r} in {text!r}")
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
    # Compare the host's admitted identity with the independently pinned input.
    identity = (
        "871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 "
        "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd "
        "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163 694"
    )
    multiple = case == "author-selection"
    count = 2 if multiple else 1
    reads = [1, 4, 2] if multiple else [1, 2]
    no_match = ["KSELECT 1 missing"]
    pinned = [f"KSELECT {count} Exact"]
    inspected = [f"KSELECT {count} OnlyMatch", "KBUILD inspect " + identity, "KSESSION inspected"]
    preview = pinned + ["KBUILD preview " + identity, "KSESSION admitted 1", "KBUILD bind-1 " + identity]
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
         pinned + ["KBUILD reload " + identity, "KSESSION admitted 2", "KBUILD bind-2 " + identity]),
        ("2", "retire", 16, reads, ["KSESSION disconnect 2"]),
    ]
    if case == "author-idle":
        steps = [("idle", "retire", 16, [], ["KSESSION empty"])]
    elif case == "author-inspect":
        steps = [opening, ("inspect", "retire", 16, [3, 1, 2], ["KSESSION empty"])]
    elif case == "author-first":
        steps = [opening, ("inspect", "preview", 28, [3, 1, 2], preview),
                 ("1", "retire", 16, [1, 2], ["KSESSION disconnect 1"])]
    expected, edges = [], []
    alternate_order = {}
    effects = {effect for _, _, _, _, effects in steps for effect in effects}
    for stage, action, key, files, events in steps:
        if stage in ("idle", "miss", "unqualified", "inspect", "swapped", "blocked"):
            expected.append(f"KBLANK {stage}")
        observed = [(i, event) for i in files for event in (1, 16)]
        row = f"KFILES {stage} {observed}"
        if 1 in files and 4 in files:
            # Directory enumeration can visit either publisher first. Keep
            # both access/close pairs together, before the artifact.
            other = [4 if i == 1 else 1 if i == 4 else i for i in files]
            reversed_reads = [(i, mask) for i in other for mask in (1, 16)]
            alternate_order[f"KFILES {stage} {reversed_reads}"] = row
        expected.extend([row, f"KSESSION key {action}", key, *events])
        edges.extend([(29, 1), (key, 1), (key, 0), (29, 0)])
    actual, events = [], []
    for line in log.splitlines():
        if any(marker in line for marker in ("KFILES", "KBLANK", "KSELECT", "KBUILD", "KSESSION key")) or line in effects:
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
    forbidden = ["Conformant napplet fixture", "Frame 1 bound", "Host navigation blocked"]
    identity = ["Verified fixture", "SHA-256", "Publisher", "napplet-web", "4163"]
    if stage == "unqualified":
        required.extend(["Open refused", "No prepared preview for this event", "No code ran"])
        forbidden.extend(identity + ["Manifest does not match"])
    elif stage in ("miss", "swapped"):
        required.extend(["Manifest does not match", "No code ran"])
        required.extend(["Open refused"] if stage == "miss" else
                        ["Preview refused", "Restore the signed manifest"])
        forbidden.extend(identity + ["HTML differs from the signed hash"])
    elif stage == "blocked":
        required.extend(["Preview refused", "HTML differs from the signed hash", "No code ran",
                         "Restore the signed HTML"])
        forbidden.extend(identity)
    elif stage == "idle":
        required.append("Open staged build")
        forbidden.extend(identity)
    else:
        required.extend(identity + ["Ready to preview", "Required: none", "Optional: none", "Available: none"])
    if any(s not in text for s in required) or any(s in text for s in forbidden):
        raise ValueError(f"wrong {stage} capture: {text!r}")
