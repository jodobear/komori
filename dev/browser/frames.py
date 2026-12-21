"""Independent positive witness for the fixed single-page WebKit controls."""
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


def build():
    """Compile only the checked-in observer, never a source from saved evidence."""
    flags = subprocess.check_output(
        ["pkg-config", "--cflags", "--libs", "webkitgtk-web-process-extension-6.0"],
        text=True,
    )
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "frames.so"
        subprocess.run(
            ["cc", "-shared", "-fPIC", "-Wall", "-Werror", "-o", binary,
             Path(__file__).with_suffix(".c"), *shlex.split(flags)],
            check=True,
        )
        return binary.read_bytes()


def records(lines, marker="KFRAME"):
    # KWin and the extension share stderr. Keep mixed lines intact so a
    # prefix cannot hide an extra read or navigation from the checker.
    return [line for line in lines if marker in line]


def check(case, lines):
    # With this fixed input there is one process, one page and one navigation.
    # The extension observes window creation and wrapper release, not parent IDs.
    count = {"transport": 2, "nested": 3, "transient": 3}[case]
    if len(lines) != 1 + 2 * count or lines[0] != "KFRAME init":
        raise ValueError("missing or unexpected native frame events")
    page = None
    ids = set()
    releases = []
    for index, line in enumerate(lines[1:1 + count]):
        row = re.fullmatch(r"KFRAME window ([1-9][0-9]*) ([1-9][0-9]*) ([01])", line)
        if not row or row[3] != str(int(index == 0)):
            raise ValueError("unexpected native window")
        page = page or row[1]
        if row[1] != page or row[2] in ids:
            raise ValueError("ambiguous native frame")
        ids.add(row[2])
        releases.append(line.replace("window", "release"))
    if lines[1 + count:] != releases[::-1]:
        raise ValueError("unmatched native frame release")
