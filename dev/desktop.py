"""Observe installed inspector windows on a private KWin display. No page execution."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import struct
import subprocess
import sys
import tempfile
import time


def session():
    sys.path.insert(0, "/lab")
    from kwin import focus, owner, verify

    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "subreaper")
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "inotify")
    # Bind mounts share inodes across displays. Watch only this session's tmpfs.
    sources = [Path("valid.json"), Path("index.html")]
    inputs = [Path("/tmp") / source.name for source in sources]
    for index, (source, private) in enumerate(zip(sources, inputs, strict=True), 1):
        private.write_bytes(source.read_bytes())
        if libc.inotify_add_watch(fd, bytes(private), 32) != index:  # IN_OPEN
            raise OSError(ctypes.get_errno(), "watch")
    # A second run can open the same repository files through another mount.
    for source in sources:
        source.read_bytes()
    if select.select([fd], [], [], 0)[0]:
        raise RuntimeError("unrelated fixture access reached the inspector observer")
    records = []
    for action in ("close", "interrupt"):
        started = time.monotonic_ns()
        app = subprocess.Popen(
            ["./komori", *inputs], stdout=subprocess.DEVNULL
        )
        deadline = time.monotonic() + 10
        while not verify(app.pid, waiting=True):
            if app.poll() is not None or time.monotonic() >= deadline:
                raise RuntimeError("missing application window")
            time.sleep(0.08)
        mapped = time.monotonic_ns()
        verify(app.pid)
        time.sleep(0.5)
        proc = Path(f"/proc/{app.pid}")
        if not os.path.samefile(proc / "exe", "komori"):
            raise RuntimeError("wrong client binary")
        events = list(struct.iter_unpack("iIII", os.read(fd, 4096)))
        if events != [(1, 32, 0, 0), (2, 32, 0, 0)]:
            raise RuntimeError(("unexpected file opens", events))
        opened = [event[0] for event in events]
        rss = int((proc / "status").read_text().split("VmRSS:")[1].split()[0])
        def ticks():
            row = (proc / "stat").read_text().rsplit(")", 1)[1].split()
            return int(row[11]) + int(row[12])
        initial = ticks()
        idle_start = time.monotonic_ns()
        time.sleep(1)
        idle = ticks() - initial
        elapsed = time.monotonic_ns() - idle_start
        verify(app.pid)
        stop = time.monotonic_ns()
        if action == "close":
            verify(app.pid, close=True)
        else:
            app.send_signal(signal.SIGINT)
        status = app.wait(5)
        if status != 0:
            raise RuntimeError("abnormal exit")
        exit_time = time.monotonic_ns()
        if select.select([fd], [], [], 0)[0]:
            raise RuntimeError("unexpected late fixture access")
        try:
            os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            children = 0
        else:
            raise RuntimeError("unreaped or live child")
        records.append(dict(status=status, children=children, pid=app.pid, action=action, opened=opened, rss_kib=rss,
                            launch_ns=mapped-started, exit_ns=exit_time-stop,
                            idle_ns=elapsed, idle_ticks=idle, hz=os.sysconf("SC_CLK_TCK")))
    print("RESULT " + json.dumps(dict(kwin=int(owner), focus=focus, runs=records,
                                 run=os.environ["RUN"], display=os.environ["WAYLAND_DISPLAY"])), flush=True)


def launch():
    if len(sys.argv) != 2:
        raise SystemExit("usage: python3 dev/desktop.py PATH_TO_KOMORI")
    dev = Path(__file__).resolve().parent
    sys.path.insert(0, str(dev / "browser"))
    from isolated import command

    binary = Path(sys.argv[1]).resolve(strict=True)
    if binary.name != "komori":
        raise ValueError("expected installed komori executable")
    dest = Path(tempfile.mkdtemp(prefix="komori-inspector-"))
    print(dest, flush=True)
    def keep(name, content):
        (dest/name).write_bytes(content)
    keep("session.py", Path(__file__).read_bytes())
    files = [binary, dest/"session.py", dev/"browser/dbus.conf", dev/"browser/kwin.py",
             dev/"admission/valid.json", dev/"admission/index.html"]
    args = command(dest, keep, files, "inspector")
    observed = files + [
        dev/"browser/isolated.py", Path("/usr/bin/kwin_wayland"),
        dev.parent/"Cargo.lock", dev.parent/"desktop/Cargo.lock",
    ]
    hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in observed}
    revision = subprocess.check_output(["git","rev-parse","HEAD"],cwd=dev,text=True).strip()
    keep("inputs.json", json.dumps(dict(revision=revision, command=args, sha256=hashes)).encode())
    result = subprocess.run(args, capture_output=True, timeout=45, env={"PATH":"/usr/bin:/bin"})
    keep("stdout",result.stdout)
    keep("stderr",result.stderr)
    result.check_returncode()
    lines = [json.loads(line[7:]) for line in result.stdout.splitlines() if line.startswith(b"RESULT ")]
    if len(lines) != 1:
        raise ValueError("expected one session record")
    record = lines[0]
    validate(record, dest.name)
    for change in (1, False):
        damaged = json.loads(json.dumps(record))
        damaged["focus"][0][0][1] = change
        try:
            validate(damaged, dest.name)
        except ValueError:
            continue
        raise ValueError("accepted broken focus observer")
    for field in record["runs"][0]:
        damaged = json.loads(json.dumps(record))
        del damaged["runs"][0][field]
        try:
            validate(damaged, dest.name)
        except (ValueError, KeyError):
            continue
        raise ValueError(f"accepted missing {field}")
    print(record)


def validate(record, run):
    if record["run"] != run or record["display"] != "koodu-test":
        raise ValueError("wrong session")
    a, b = record["runs"]
    pids = (record["kwin"], a["pid"], b["pid"])
    if any(type(pid) is not int or pid <= 1 for pid in pids) or len(set(pids)) != 3:
        raise ValueError("ambiguous window owner")
    expected = [[[a["pid"], True]]] * 4 + [[[b["pid"], True]]] * 3
    if json.dumps(record["focus"]) != json.dumps(expected):
        raise ValueError("unexpected window or focus")
    for row, action in zip((a, b), ("close", "interrupt"), strict=True):
        if row["action"] != action or json.dumps(row["opened"]) != "[1, 2]":
            raise ValueError("wrong action or missing input")
        for key in ("status", "children"):
            if type(row[key]) is not int or row[key] != 0:
                raise ValueError("failed cleanup")
        for key in ("launch_ns", "exit_ns", "idle_ns", "idle_ticks", "hz", "rss_kib"):
            if type(row[key]) is not int or row[key] < (0 if key == "idle_ticks" else 1):
                raise ValueError("invalid metric")
        if row["idle_ns"] < 1_000_000_000 or row["exit_ns"] > 5_000_000_000:
            raise ValueError("incomplete idle or shutdown observation")



if __name__ == "__main__":
    if __file__ == "/lab/session.py":
        session()
    else:
        launch()
