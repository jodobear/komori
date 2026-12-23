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
        return {"author-idle": 1, "author-inspect": 2, "author-first": 3, "author-workspace": 9}[case]
    return 3 if case in binding.RETRIES else 2


def resources(record, process="client", field="gtk_samples"):
    samples = record.get(field)
    count = capture_count(record.get("case"))
    if record.get("case") in binding.WORKSPACE and field == "web_samples":
        count = {"author-workspace": 3, "author-first": 1}.get(record["case"], 0)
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
        check_labels(text, generation, second)
        if case in binding.PARSER:
            if "Host navigation blocked" not in text or "Only the local preview is allowed" not in text:
                raise ValueError(f"missing host navigation refusal in {text!r}")
            if generation and ("Publisher" not in text or "No grant" not in text):
                raise ValueError(f"missing publisher or authority in {text!r}")


def check_labels(text, index, second):
    if index is None:
        if any(label in text for label in ("Verified fixture", "SHA-256", "napplet-web", "Publisher",
                                           "4163", "Conformant napplet fixture")):
            raise ValueError("stale build after failed reload")
        for label in ("Reload refused", "HTML differs from the signed hash", "No bound document",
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
    # Pair each observed read and delivered shortcut with the next host effect.
    opening = ("idle", "open", 24, "inspected")
    steps = [
        ("idle", "open", 24, "address refused"),
        ("miss", "open", 24, "unqualified"),
        ("unqualified", "open", 24, "inspected"),
        ("inspect", "preview", 28, "identity refused"),
        ("swapped", "preview", 28, "preview refused"),
        ("blocked", "preview", 28, "admitted 1"),
        ("1", "reload", 19, "disconnect 1"),
        ("refusal", "retry", 19, "admitted 2"),
        ("2", "retire", 16, "disconnect 2"),
    ]
    if case == "author-idle":
        steps = [("idle", "retire", 16, "empty")]
    elif case == "author-inspect":
        steps = [opening, ("inspect", "retire", 16, "empty")]
    elif case == "author-first":
        steps = [opening, ("inspect", "preview", 28, "admitted 1"), ("1", "retire", 16, "disconnect 1")]
    expected, edges = [], []
    effects = {"KSESSION " + effect for _, _, _, effect in steps}
    for stage, action, key, effect in steps:
        pointer = [(3, 1), (3, 16)]
        event = [(1, 1), (1, 16)]
        pair = event + [(2, 1), (2, 16)]
        files = {"idle": [], "miss": pointer + event, "unqualified": pointer + event,
                 "inspect": pointer + pair, "swapped": event}.get(stage, pair)
        expected.extend([f"KFILES {stage} {files}", f"KSESSION key {action}", key, "KSESSION " + effect])
        edges.extend([(29, 1), (key, 1), (key, 0), (29, 0)])
    actual, events = [], []
    for line in log.splitlines():
        if "KFILES" in line or "KSESSION key" in line or line in effects:
            actual.append(line)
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
