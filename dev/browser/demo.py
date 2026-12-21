"""Build and observe the isolated GTK demo. No desktop dependency changes."""
import binding
import base64
import json
import os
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
    manifest = manifest.replace('name = "koodu"', 'name = "demo"')
    manifest = manifest.replace('path = "src/main.rs"', 'path = ' + json.dumps(source))
    graph = tomllib.loads(manifest)
    if graph["bin"] != [{"name": "demo", "path": source}] or graph["dependencies"]["koodu"] != {"path": str(root)}:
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


def resources(record, process="client", field="gtk_samples"):
    samples = record.get(field)
    if not isinstance(samples, list) or len(samples) != 2:
        raise ValueError("expected two process samples")
    for row in samples:
        if (not isinstance(row, list) or len(row) != 3 or row[0] != record[process]
                or any(type(n) is not int or n <= 0 for n in row)):
            raise ValueError("invalid process sample")


def verify(directory, keep, case):
    first, second = binding.snapshots(case)
    lines = (directory / "output").read_text().splitlines()
    frames = [line for line in lines if line.startswith(("STATE ", "PNG "))]
    if len(frames) != 4:
        raise ValueError("missing or repeated captured frame")
    for index, expected in enumerate((first, second), start=1):
        state, png = frames[2 * index - 2:2 * index]
        if not state.startswith("STATE ") or json.loads(state[6:]) != expected or not png.startswith("PNG "):
            raise ValueError("incorrect demo sequence")
        data = base64.b64decode(png[4:], validate=True)
        keep(f"demo-{index}.png", data)
        text = subprocess.check_output(["/usr/bin/tesseract", "stdin", "stdout", "--psm", "6", "-l", "eng"],
                                       input=data, timeout=15).decode()
        check_labels(text, index, second)


def check_labels(text, index, second):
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
