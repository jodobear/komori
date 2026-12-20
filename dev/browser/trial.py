"""Launch only frozen offline controls, each on a new virtual display."""

import argparse
import hashlib
import json
import os
import subprocess as sp
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ADMIT = ROOT / "dev/admission"
CASES = (
    "valid",
    "optional",
    "changed",
    "required",
    "ports",
    "death",
    "suspend",
    "quit",
    "close",
    "interrupt",
)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def launch(case, disable):
    directory = Path(tempfile.mkdtemp(prefix="koodu-browser-"))
    print(directory, flush=True)
    # Prior to opening even the disposable display, validate frozen inputs.
    name = case if case in CASES[:4] else "valid"
    verdict = sp.check_output(
        ["python3", "-B", ADMIT / "check.py", name], cwd=ROOT, text=True
    ).strip()
    allow = verdict == "allow"
    if verdict != {"required": "deny shell", "changed": "deny bytes"}.get(
        name, "allow"
    ):
        raise ValueError(verdict)
    artifact = ADMIT / ("changed.html" if name == "changed" else "index.html")
    manifest = ADMIT / ("valid.json" if name == "changed" else name + ".json")
    body = artifact.read_bytes() if allow else b""
    if (
        allow
        and ["x", hashlib.sha256(body).hexdigest()]
        not in json.loads(manifest.read_bytes())["tags"]
    ):
        raise ValueError("artifact changed")
    (directory / "input.html").write_bytes(body)
    args = [
        "/usr/bin/bwrap",
        "--die-with-parent",
        "--unshare-all",
        "--new-session",
        "--clearenv",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/run",
        "--perms",
        "0700",
        "--dir",
        "/run/test",
        "--dir",
        "/home/lab",
        "--chdir",
        "/lab",
    ]
    for n in [
        "block",
        "bus",
        "class",
        "dev",
        "devices",
        "firmware",
        "fs",
        "kernel",
        "module",
        "power",
    ]:
        args += ["--dir", "/sys/" + n]
    for n in ("fonts", "ld.so.cache", "os-release", "ssl/certs/ca-certificates.crt"):
        args += ["--ro-bind", "/etc/" + n, "/etc/" + n]
    for n, line in [
        ("passwd", f"lab:x:{os.getuid()}:{os.getgid()}:lab:/home/lab:/bin/false"),
        ("group", f"lab:x:{os.getgid()}:"),
    ]:
        (directory / n).write_text(line + "\n")
        args += ["--ro-bind", str(directory / n), "/etc/" + n]
    files = [HERE / n for n in ("dbus.conf", "session.py", "probe.py", "lab.html")]
    files.append(directory / "input.html")
    for path in files:
        args += ["--ro-bind", str(path), "/lab/" + path.name]
    # Debian runtime libraries can be present without their matching GIR packages.
    gir = Path(
        os.environ.get("GI_TYPELIB_PATH", "/usr/lib/x86_64-linux-gnu/girepository-1.0")
    )
    for lib in ("WebKit-6.0", "JavaScriptCore-6.0", "Soup-3.0"):
        path = gir / f"{lib}.typelib"
        files.append(path)
        args += ["--ro-bind", str(path), "/lab/" + path.name]
    env = {
        "HOME": "/home/lab",
        "XDG_RUNTIME_DIR": "/run/test",
        "GI_TYPELIB_PATH": "/lab",
        "LANG": "C.UTF-8",
        "TMPDIR": "/tmp",
        "PATH": "/usr/bin:/bin",
        "GDK_BACKEND": "wayland",
        "GSETTINGS_BACKEND": "memory",
        "GSK_RENDERER": "ngl",
        "LIBGL_ALWAYS_SOFTWARE": "1",
        "GALLIUM_DRIVER": "llvmpipe",
        "LP_NUM_THREADS": "2",
        "GTK_A11Y": "none",
        "NO_AT_BRIDGE": "1",
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_BACKEND": "software",
        "KWIN_COMPOSE": "Q",
        "KWIN_NO_DBUS_SERVICE": "1",
        "CASE": case,
        "DISABLE": str(int(disable)),
    }
    for key, value in env.items():
        args += ["--setenv", key, value]
    args += [
        "/usr/bin/dbus-run-session",
        "--config-file=/lab/dbus.conf",
        "--",
        "/usr/bin/kwin_wayland",
        "--virtual",
        "--width",
        "1024",
        "--height",
        "768",
        "--socket",
        "koodu-test",
        "--no-global-shortcuts",
        "--no-lockscreen",
        "--no-kactivities",
        "--exit-with-session",
        "/usr/bin/python3 -IB /lab/session.py",
    ]
    files += [
        Path(__file__),
        artifact,
        manifest,
        ADMIT / "check.py",
        ROOT / "Cargo.lock",
        Path(os.environ["CARGO_TARGET_DIR"]) / "debug/examples/verify_fixture",
        Path("/usr/lib/x86_64-linux-gnu/libgtk-4.so.1"),
        Path("/usr/bin/kwin_wayland"),
        Path("/usr/bin/python3"),
        Path("/usr/lib/x86_64-linux-gnu/libwebkitgtk-6.0.so.4"),
    ]
    meta = {
        "command": args,
        "time": time.time(),
        "verdict": verdict,
        "source": sp.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "hashes": {str(p): digest(p) for p in files},
    }
    (directory / "meta.json").write_text(json.dumps(meta, indent=2))
    with (
        (directory / "output").open("wb") as out,
        (directory / "log").open("wb") as log,
    ):
        result = sp.run(
            args,
            stdout=out,
            stderr=log,
            timeout=65,
            check=False,
            env={"PATH": "/usr/bin:/bin"},
        )
    records = [
        json.loads(line[7:])
        for line in (directory / "output").read_text().splitlines()
        if line.startswith("RESULT ")
    ]
    (directory / "status").write_text(str(result.returncode))
    if result.returncode or len(records) != 1:
        raise RuntimeError((directory / "log").read_text()[-1500:])
    print(records, flush=True)
    check(case, records[0])


def check(case, record):
    if record["display"] != "koodu-test" or record["network"] != [[1, "lo"]]:
        raise ValueError("wrong display or network")
    if record["engine"][3:] != [True, False, False]:
        raise ValueError("wrong engine settings")
    if len({record["kwin"], record["client"], record["renderer"]}) != 3:
        raise ValueError("ambiguous process")
    expected = ["before", "SecurityError"]
    if case not in ("changed", "required"):
        expected.append("KOODU_FIRST")
    expected.append("after")
    messages = list(record["observed"]["messages"])
    if (
        messages.count("connect-src") != 1
        or [x for x in messages if x != "connect-src"] != expected
    ):
        raise ValueError("first script or execution witness missing or unexpected")
    ports = {"replies": [[1], [1], [1, 2]], "events": []} if case == "ports" else None
    if record["observed"]["result"] != ports:
        raise ValueError("port behavior changed")
    if record["hits"] != [
        ["/start", None],
        ["/control", "control=1"],
        ["/pending", "control=1"],
    ]:
        raise ValueError("unexpected network or cookie observations")
    samples = {"death": 3, "suspend": 5}.get(case, 4)
    if record["focus"] != [[[record["client"], True]]] * samples:
        raise ValueError("window ownership")
    if record["case"] != case or record["action"] != (
        case if case in ("close", "interrupt", "death") else "quit"
    ):
        raise ValueError("wrong trial")
    if record["stops"] != ["stop " + record["action"]] * (1 if case == "death" else 2):
        raise ValueError("wrong stops")
    for pid, status in record["adopted"]:
        if pid <= 1 or (status and (case != "death" or status != 143)):
            raise ValueError("helper exit")
    if (
        record["status"]
        or record["children"]
        or record["pending_disconnected"] is not True
    ):
        raise ValueError("teardown")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=CASES + ("all",))
    parser.add_argument("--disable-observer", action="store_true")
    options = parser.parse_args()
    for name in CASES if options.case == "all" else [options.case]:
        launch(name, options.disable_observer)
