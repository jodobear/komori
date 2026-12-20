"""Disposable session supervisor. Only run via trial.py."""

import ctypes
import hashlib
import http.server
import json
import os
import resource
import signal
import socket
import struct
import subprocess as sp
import threading
import time
from pathlib import Path

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

if (
    __file__ != "/lab/session.py"
    or os.environ.get("WAYLAND_DISPLAY") != "koodu-test"
    or not Path("/run/test/koodu-test").is_socket()
    or socket.if_nameindex() != [(1, "lo")]
):
    raise SystemExit("expected isolated KWin and loopback")
dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
bus = dbus.SessionBus()
service = "org.kde.KWin"
owner = dbus.Interface(
    bus.get_object("org.freedesktop.DBus", "/org/freedesktop/DBus"),
    "org.freedesktop.DBus",
).GetConnectionUnixProcessID(service)
interface = "org.koodu.Observer"


class Observer(dbus.service.Object):
    @dbus.service.method(interface, in_signature="s", sender_keyword="sender")
    def Sample(self, windows, sender=None):
        if sender == bus.get_name_owner(service):
            self.current = json.loads(windows)
            self.loop.quit()


observer = Observer(dbus.service.BusName(interface, bus), "/observer")


def verify(pid):
    # Cross-check the Wayland listener against the compositor's private bus owner.
    with socket.socket(socket.AF_UNIX) as display:
        display.connect("/run/test/koodu-test")
        cred = display.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        if struct.unpack("3i", cred)[0] != owner:
            raise ValueError("different compositor")

    script = Path(f"/tmp/watch{time.monotonic_ns()}.js")
    script.write_text("""
        callDBus("org.koodu.Observer", "/observer", "org.koodu.Observer", "Sample",
                 JSON.stringify(workspace.windowList().map(w => [w.pid, w === workspace.activeWindow])));
    """)
    obj = bus.get_object(service, "/Scripting")
    manager = dbus.Interface(obj, "org.kde.kwin.Scripting")
    observer.current = None
    observer.loop = GLib.MainLoop()
    idx = manager.loadScript(str(script))
    active = bus.get_object(service, f"/Scripting/Script{idx}")
    dbus.Interface(active, "org.kde.kwin.Script").run()
    timeout = GLib.timeout_add(1500, lambda: observer.loop.quit())
    observer.loop.run()
    manager.unloadScript(str(script))
    if observer.current != [[pid, True]]:
        raise ValueError((pid, observer.current))
    GLib.source_remove(timeout)

    focus.append(observer.current)


case = os.environ["CASE"]
page = (
    Path("transport.html" if case in ("transport", "nested") else "lab.html")
    .read_text()
    .replace(
        "__INPUT__", json.dumps(Path("input.html").read_text()).replace("<", "\\u003c")
    )
    .replace("__LISTEN__", json.dumps(os.environ["DISABLE"] == "0"))
    .replace("__CASE__", json.dumps(case))
    .replace("__PORTS__", json.dumps(case == "ports"))
).encode()
hits, focus, port_times = [], [], []
timeline = {}
pending = threading.Event()
disconnected = threading.Event()


class Witness(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/armed", "/observed"):
            port_times.append(time.monotonic_ns())
        hits.append([self.path, self.headers.get("Cookie")])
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


# Linux subreaper. After direct child exit ECHILD must hold, including helper orphans.
require(ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0, "subreaper")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (16 << 20, 16 << 20))
server = http.server.ThreadingHTTPServer(("127.0.0.1", 38765), Witness)
threading.Thread(target=server.serve_forever, daemon=True).start()
p = sp.Popen(
    ["/usr/bin/python3", "-IB", "/lab/probe.py"],
    stdout=sp.PIPE,
    stdin=sp.PIPE,
    text=True,
)
engine = json.loads(read())
require(engine[3:] == [True, False, False], engine)
verify(p.pid)
write("go")
require(pending.wait(18), ("pending request absent", hits))
verify(p.pid)
title = read()
require(title.startswith("title "), title)
observation = json.loads(title[6:])
renderers = []
for path in Path("/proc").glob("[0-9]*/cmdline"):
    try:
        if path.read_bytes().split(b"\0")[0].endswith(b"/WebKitWebProcess"):
            renderers.append(int(path.parent.name))
    except FileNotFoundError:
        pass
require(len(renderers) == 1, renderers)
pid = renderers[0]
fd = os.pidfd_open(pid)
stat = Path(f"/proc/{pid}/status")
action = case if case in ("death", "close", "interrupt") else "quit"
verify(p.pid)
stops = []
if case == "death":
    timeline["stop"] = time.monotonic_ns()
    signal.pidfd_send_signal(fd, signal.SIGTERM)
else:
    if case == "suspend":
        signal.pidfd_send_signal(fd, signal.SIGSTOP)
        time.sleep(0.1)
        require("State:\tT" in stat.read_text(), "renderer still running")
        verify(p.pid)
    for attempt in range(2):
        if attempt == 0:
            timeline["stop"] = time.monotonic_ns()
        if action == "interrupt":
            p.send_signal(signal.SIGINT)
        else:
            write(action)
        stops.append(read())
        require(stops[-1] == f"stop {action}", "unexpected shutdown")
        if attempt == 0:
            verify(p.pid)
    if case == "suspend":
        signal.pidfd_send_signal(fd, signal.SIGCONT)
exit_code = p.wait(5)
remaining = p.stdout.read().splitlines()
require(
    exit_code == 0 and remaining == (["stop death"] if case == "death" else []),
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
            "client": p.pid,
            "renderer": pid,
            "status": exit_code,
            "adopted": reaped,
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
