"""Launch GTK grant probes in fresh loopback namespaces and private KWin sessions."""

from pathlib import Path
import subprocess as sp
import sys

browser = Path("../browser").resolve()
sys.path.insert(0, str(browser))
from isolated import command

root = Path(sys.argv[1]).resolve()
binary = root / "grant-window"
files = [binary, Path("session.py").resolve(), browser / "kwin.py", browser / "dbus.conf"]
for case, disabled in [
    ("expiry", True),
    ("expiry", False),
    ("suspend", False),
    ("quit", False),
    ("interrupt", False),
    ("controls", False),
    ("loss", False),
]:
    directory = root / (case + ("-control" if disabled else ""))
    directory.mkdir()
    inputs = files.copy()
    if case == "controls":
        inputs.extend([Path("controls.py").resolve(), Path("../admission/valid.json").resolve()])
    args = command(directory, lambda n, data: (directory / n).write_bytes(data), inputs, case, disabled)
    output = directory / "output"
    with output.open("wb") as out, (directory / "log").open("wb") as log:
        result = sp.run(args, stdout=out, stderr=log, timeout=20, env={"PATH": "/usr/bin:/bin"})
    (directory / "status").write_text(str(result.returncode))
    expected = f"passed {case} {int(disabled)}"
    lines = output.read_text().splitlines()
    if result.returncode or [line for line in lines if line.startswith("passed ")] != [expected]:
        raise ValueError(directory)
    if case in ("suspend", "loss") and lines.count("verified empty restart, idle listener and fresh profile") != 1:
        raise ValueError("missing restart proof")
    if case == "loss" and sum(line.startswith("owner lost ") for line in lines) != 1:
        raise ValueError("missing abrupt loss proof")
    print(expected, flush=True)
