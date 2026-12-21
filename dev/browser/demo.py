"""Build and observe the isolated GTK demo. No desktop dependency changes."""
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


def resources(record):
    samples = record.get("gtk_samples")
    if not isinstance(samples, list) or len(samples) != 2:
        raise ValueError("expected two GTK samples")
    for row in samples:
        if (not isinstance(row, list) or len(row) != 3 or row[0] != record["client"]
                or any(type(n) is not int or n <= 0 for n in row)):
            raise ValueError("invalid GTK sample")


def verify(directory, keep, case):
    first = ["policy", "open-1", "bind-1"]
    second = first + ["invalidate-1", "close-1", "remove-1", "open-2", "bind-2"]
    refused = case.startswith("author-") and case not in ("author-ready", "author-inert")
    if case.startswith("author-"):
        first += ["released-1"]
        second = first + ["invalidate-1", "close-1", "remove-1", "open-2"]
        if case != "author-missing":
            second += ["bind-2"]
        if refused:
            reason = {"author-frame": "no-frame-lock", "author-hint": "no-hint-lock",
                      "author-partial": "incomplete-frame-lock", "author-missing": "timeout"}[case]
            second += [reason, "invalidate-2"]
            if case != "author-missing":
                second += ["close-2"]
            second += ["remove-2", "late-discard", "refused-2"]
        else:
            second += ["late-discard", "fresh-delivery", "already-released", "released-2"]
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
        labels = ["Conformant napplet fixture", "napplet-web", "No domains", f"Frame {index} bound",
                  "Verified fixture", "SHA-256", "4163", "Close", "Fixture timeline", f"bind-{index}"]
        if refused and index == 2:
            labels = ["Frame 2 refused", "napplet-web", "No domains", "Close", "Fixture timeline"]
            if "Conformant napplet fixture" in text:
                raise ValueError("retained fixture after refusal")
        if index == 1:
            labels.append("Reload")
        for label in labels:
            if label not in text:
                raise ValueError(f"missing demo label {label!r} in {text!r}")
