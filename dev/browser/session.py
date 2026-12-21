"""Disposable session supervisor. Only run via trial.py."""

import base64
import ctypes
import hashlib
import http.server
import json
import os
import resource
import signal
import socket
import subprocess as sp
import threading
import time
from pathlib import Path

import sys

sys.path.insert(0, "/lab")
from kwin import focus, owner, verify

case = os.environ["CASE"]
bound = Path("bind.html").is_file()
mode = case.removeprefix("bind-") if bound else case
if Path("plans.json").is_file():
    page = Path("bind.html" if bound else "guarded.html").read_text().replace(
        "__CASE__", json.dumps(case)
    ).replace(
        "__PLANS__", Path("plans.json").read_text().replace("<", "\\u003c")
    ).encode()
else:
    page = (
        Path("transport.html" if case in ("transport", "nested", "transient") else "lab.html")
        .read_text()
        .replace(
            "__INPUT__", json.dumps(Path("input.html").read_text()).replace("<", "\\u003c")
        )
        .replace("__LISTEN__", json.dumps(os.environ["DISABLE"] == "0"))
        .replace("__CASE__", json.dumps(case))
        .replace("__PORTS__", json.dumps(case == "ports"))
    ).encode()
hits, port_times = [], []
timeline = {}
barrier = threading.Event()
pending = threading.Event()
disconnected = threading.Event()


class Witness(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/armed", "/delayed", "/observed"):
            port_times.append(time.monotonic_ns())
        hits.append([self.path, self.headers.get("Cookie")])
        if self.path == "/barrier":
            if not barrier.wait(6):
                raise ValueError("unreleased load barrier")
        if self.path == "/resume":
            barrier.set()
        if self.path == "/pending":
            timeline["pending"] = time.monotonic_ns()
            pending.set()
            if self.connection.recv(1) == b"":
                timeline["disconnect"] = time.monotonic_ns()
                disconnected.set()
            return
        self.send_response(200)
        if self.path == "/start":
            self.send_header("Set-Cookie", "control=1; Path=/")
            self.send_header("Content-Type", "text/html")
        self.end_headers()
        if self.path == "/start":
            self.wfile.write(page)


def write(command):
    p.stdin.write(command + "\n")
    p.stdin.flush()


def read():
    line = p.stdout.readline().strip()
    if not line:
        raise ValueError("missing client observation")
    return line


def require(value, message):
    if not value:
        raise ValueError(message)


def renderer():
    renderers = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if path.read_bytes().split(b"\0")[0].endswith(b"/WebKitWebProcess"):
                renderers.append(int(path.parent.name))
        except FileNotFoundError:
            pass
    require(len(renderers) == 1, renderers)
    return renderers[0]


def sample(pid):
    status = Path(f"/proc/{pid}/status").read_text().splitlines()
    rss, = [line.split() for line in status if line.startswith("VmRSS:")]
    require(rss[2] == "kB", "unexpected RSS unit")
    return [pid, int(rss[1]), len(list(Path(f"/proc/{pid}/fd").iterdir()))]


# Linux subreaper. After direct child exit ECHILD must hold, including helper orphans.
require(ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0, "subreaper")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (16 << 20, 16 << 20))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 38765), Witness)
threading.Thread(target=server.serve_forever, daemon=True).start()
p = sp.Popen(
    ["/lab/owner"] if bound else ["/usr/bin/python3", "-IB", "/lab/probe.py"],
    stdout=sp.PIPE,
    stdin=sp.PIPE,
    text=True,
)
client = p.pid
ownership = {}
if bound:
    kind, number = read().split()
    require(kind == "client", "missing GTK pid")
    client = int(number)
    ownership["pid"] = p.pid
engine = json.loads(read())
require(engine[3:] == [True, False, False], engine)
verify(client)
write("go")
if Path("demo").is_file():
    samples = []
    web_samples = []
    for number, action in enumerate(("reload", "retire"), start=1):
        line = read()
        require(line.startswith("title "), "missing demo frame")
        verify(client)
        samples.append(sample(client))
        if case.startswith("author-"):
            web_samples.append(sample(renderer()))
        print("STATE", line[6:])
        image = Path(f"/tmp/demo-{number}.png").read_bytes()
        require(0 < len(image) < 2 << 20, "invalid capture size")
        print("PNG", base64.b64encode(image).decode("ascii"))
        if action == "retire" and case.startswith("author-"):
            timeline["close"] = time.monotonic_ns()
        write(action)
require(pending.wait(18), ("pending request absent", hits))
verify(client)
title = read()
require(title.startswith("title "), title)
observation = json.loads(title[6:])
pid = renderer()
fd = os.pidfd_open(pid)
stat = Path(f"/proc/{pid}/status")
if bound:
    # WebKit runs the renderer below a sandbox helper. Record its direct
    # parent before signaling. A random abnormal helper exit is not proof.
    def parent_of(process):
        for line in Path(f"/proc/{process}/status").read_text().splitlines():
            if line.startswith("PPid:"):
                return int(line.split()[1])
        raise ValueError("missing process ancestry")

    require(parent_of(client) == p.pid, "client owner mismatch")
    parent = parent_of(pid)
    ownership["parent"] = parent
    ownership["helper"] = Path(f"/proc/{parent}/comm").read_text().strip()
action = mode if mode in ("death", "close", "interrupt") else "quit"
verify(client)
stops = []
if mode == "death":
    if bound:
        write("loss")
    timeline["stop"] = time.monotonic_ns()
    signal.pidfd_send_signal(fd, signal.SIGTERM)
else:
    if mode == "suspend":
        signal.pidfd_send_signal(fd, signal.SIGSTOP)
        time.sleep(0.1)
        require("State:\tT" in stat.read_text(), "renderer still running")
        verify(client)
        if bound:
            ownership["frozen"] = time.monotonic_ns()
            write("deadline")
            require(read() == "expired", "missing Rust timer")
            require("State:\tT" in stat.read_text(), "resumed before expiry")
    for attempt in range(2):
        if attempt == 0:
            timeline["stop"] = time.monotonic_ns()
        if bound:
            if attempt:
                write("again")
            elif mode != "suspend":
                write("stop")
        elif action == "interrupt":
            p.send_signal(signal.SIGINT)
        else:
            write(action)
        stops.append(read())
        require(stops[-1] == f"stop {action}", "unexpected shutdown")
        if attempt == 0:
            verify(client)
    if mode == "suspend":
        if bound:
            require("State:\tT" in stat.read_text(), "resumed before second stop")
            ownership["resumed"] = time.monotonic_ns()
        signal.pidfd_send_signal(fd, signal.SIGCONT)
exit_code = p.wait(6 if bound else 5)
remaining = p.stdout.read().splitlines()
if bound:
    ownership["exited"] = time.monotonic_ns()
    require(remaining and remaining[-1].startswith("reaped "), ("no owner report", remaining))
    ownership["reaped"] = json.loads(remaining.pop()[7:])
require(
    exit_code == 0 and remaining == (["stop death"] if mode == "death" else []),
    (exit_code, remaining),
)
deadline = time.monotonic() + 3
reaped = []
while True:
    try:
        child, status = os.waitpid(-1, os.WNOHANG)
    except ChildProcessError:
        break
    require(time.monotonic() < deadline, "unreaped child")
    if child:
        reaped.append([child, os.waitstatus_to_exitcode(status)])
    else:
        time.sleep(0.03)
require(not stat.exists() and disconnected.wait(1), ("teardown", pid, hits))
server.shutdown()
print(
    "RESULT "
    + json.dumps(
        {
            "engine": engine,
            "client": client,
            **({"gtk_samples": samples} if Path("demo").is_file() else {}),
            **({"web_samples": web_samples} if case.startswith("author-") else {}),
            "renderer": pid,
            "status": exit_code,
            "adopted": reaped,
            **({"owner": ownership} if bound else {}),
            "hits": hits,
            "observed": observation,
            "focus": focus,
            "kwin": int(owner),
            "action": action,
            "stops": stops + remaining,
            "display": os.environ["WAYLAND_DISPLAY"],
            "network": socket.if_nameindex(),
            "pending_disconnected": True,
            "children": 0,
            "timeline": timeline,
            "case": case,
            "run": os.environ["RUN"],
            "input": hashlib.sha256(Path("input.html").read_bytes()).hexdigest(),
            "port_times": port_times,
        }
    ),
    flush=True,
)
