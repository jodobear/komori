"""Disposable session supervisor. Only run via trial.py."""

import base64
import ctypes
from functools import partial
import hashlib
import http.server
import json
import os
import resource
import select
import signal
import socket
import socketserver
import struct
import subprocess as sp
import threading
import time
from pathlib import Path

import sys

case = os.environ["CASE"]
recovery = case in ("author-recover-death", "author-recover-delay")
restart = os.environ.get("KOMORI_RECOVERY_PHASE")
if recovery and restart is None:
    for phase, selected in ((1, case), (2, "author-idle")):
        print("KRECOVERY phase", phase, time.monotonic_ns(), file=sys.stderr, flush=True)
        sp.run([sys.executable, "-IB", __file__], check=True,
               env=dict(os.environ, CASE=selected, KOMORI_RECOVERY_PHASE=str(phase)))
    raise SystemExit(0)
pair_close = case == "author-sibling-close"
pending_shutdown = case.removesuffix("-once") in ("author-quit", "author-close", "author-interrupt")
storage = Path("/lab/storage-nonce").is_file()
if storage and "KOMORI_STORAGE_PHASE" not in os.environ:
    # Restart inside the same private home, namespace, origin and compositor.
    # Each ordinary supervisor must exit after reaping its own client and helpers.
    phases = (1, 2) if case == "author-first" else (1,)
    for phase in phases:
        print("KSTORE phase", phase, time.monotonic_ns() // 1000, file=sys.stderr, flush=True)
        sp.run([sys.executable, "-IB", __file__], check=True,
               env=dict(os.environ, KOMORI_STORAGE_PHASE=str(phase)))
    raise SystemExit(0)

sys.path.insert(0, "/lab")
from kwin import focus, owner, verify, windows
request = case in ("author-request", "author-request-red", "author-request-expiry")
if request:
    import request_review
window_ids = []
if recovery:
    verify = partial(verify, identities=window_ids)

# Only the supervisor knows which keys and file edits are coming.
sequences = {
    "author-idle": [("idle", "retire")],
    "author-inspect": [("idle", "open"), ("inspect", "retire")],
    "author-first": [("idle", "open"), ("inspect", "preview"), ("1", "retire")],
    "author-workspace": [("idle", "open"), ("miss", "open"), ("unqualified", "open"),
                         ("inspect", "preview"), ("swapped", "preview"), ("blocked", "preview"),
                         ("1", "reload"), ("refusal", "retry"), ("2", "retire")],
}
sequences["author-selection"] = sequences["author-workspace"]
if request:
    sequences[case] = request_review.captures(case)
if pair_close:
    sequences[case] = sequences["author-first"]
if pending_shutdown:
    sequences[case] = [("idle", "open"), ("inspect", "preview"), ("1", "shutdown")]
if recovery:
    sequences[case] = [
        ("idle", "open"), ("inspect", "preview"), ("1", "fault"),
        ("recovery", "history"), ("recovery-details", "retry"),
        ("recovery-refused", "retry"), ("2", "retire"),
    ]
replacement = case in ("author-replacement", "author-replacement-close")
if replacement:
    sequences[case] = [
        ("idle", "open"), ("inspect", "preview"), ("1", "open"),
        ("candidate", "replace"), ("refused-1", "retry"), ("refused-2", "retry"),
    ]
    sequences[case] += [("refused-3", "retire")] if case.endswith("-close") else [
        ("refused-3", "open"), ("repaired", "preview"), ("2", "reload"),
        ("3", "reload"), ("4", "retire"),
    ]
multiple = case == "author-selection" or replacement
full_workspace = case in ("author-workspace", "author-selection")
blank = ("idle", "miss", "unqualified", "inspect", "swapped", "blocked")
workspace = case in sequences
before_preview = case in ("author-idle", "author-inspect")
client_case = "author-workspace" if workspace and not replacement and not pending_shutdown and not recovery and not pair_close else case
if pending_shutdown:
    client_case = case.removesuffix("-once")
paired = case in ("author-death", "author-suspend") or pair_close
bound = Path("bind.html").is_file()
mode = case.removeprefix("author-").removeprefix("bind-").removesuffix("-once") if bound else case
if Path("plans.json").is_file():
    host = "bind.html" if bound else "guarded.html"
    page = Path("shell.html" if case == "guard-shell" else host).read_text().replace(
        "__CASE__", json.dumps(client_case)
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
        .replace("__CASE__", json.dumps(client_case))
        .replace("__PORTS__", json.dumps(case == "ports"))
    ).encode()
hits, port_times = [], []
timeline = {}
storage_shortcuts = []
barrier = threading.Event()
armed = threading.Event()
pending = threading.Event()
disconnected = threading.Event()
old_pending = threading.Event()
old_disconnected = threading.Event()
interrupted = {}
connections = []


class Connection(socketserver.BaseRequestHandler):
    def handle(self):
        connections.append(self.client_address[1])


class Sink(socketserver.TCPServer):
    # The control connection can still be in TIME_WAIT when the next
    # supervisor starts in the same private network namespace.
    allow_reuse_address = storage or pending_shutdown or restart is not None


request_accepts = []


class RequestServer(http.server.ThreadingHTTPServer):
    def get_request(self):
        peer, address = super().get_request()
        request_accepts.append(address[1])
        return peer, address


class Witness(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/armed", "/delayed", "/observed"):
            port_times.append(time.monotonic_ns())
        hits.append([self.path, self.headers.get("Cookie")])
        if self.path == "/recover":
            require(case == "author-death" and select.select([fd, peer_fd], [], [], 0)[0] == [fd],
                    "replacement requires original exit and live sibling")
            print("KFAULT original exited", file=sys.stderr, flush=True)
        if self.path == "/overdue":
            require(case == "bind-overdue", "unexpected deadline")
            armed.set()
            require(barrier.wait(5), "no host deadline")
        if self.path == "/barrier":
            if not barrier.wait(6):
                raise ValueError("unreleased load barrier")
        if self.path == "/resume":
            barrier.set()
        if self.path == "/pending-old":
            require(recovery and not old_pending.is_set(), "unexpected old preview peer")
            interrupted["pending"] = time.monotonic_ns()
            old_pending.set()
            if self.connection.recv(1) == b"":
                interrupted["disconnect"] = time.monotonic_ns()
                old_disconnected.set()
            return
        if self.path == "/pending":
            require(not pair_close or not pending.is_set(), "duplicate primary peer")
            timeline["pending"] = time.monotonic_ns()
            if pending_shutdown:
                shutdown_log("peer-pending", timeline["pending"])
            pending.set()
            if self.connection.recv(1) == b"":
                timeline["disconnect"] = time.monotonic_ns()
                if pending_shutdown:
                    shutdown_log("peer-disconnect", timeline["disconnect"])
                if pair_close:
                    print("KPAIROBS eof", timeline["disconnect"], file=sys.stderr, flush=True)
                disconnected.set()
            return
        self.send_response(200)
        if self.path in ("/start", "/sibling"):
            cookie = "control=1" if self.path == "/start" else "control=2"
            self.send_header("Set-Cookie", cookie + "; Path=/")
            self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        if self.path in ("/start", "/sibling"):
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


def shutdown_log(*fields):
    print("KSTOP", *fields, file=sys.stderr, flush=True)


def parent_of(process):
    for line in Path(f"/proc/{process}/status").read_text().splitlines():
        if line.startswith("PPid:"):
            return int(line.split()[1])
    raise ValueError("missing process ancestry")


def shutdown_target(client, owner_pid, client_fd):
    info = Path(f"/proc/self/fdinfo/{client_fd}").read_text().splitlines()
    target, = [int(line.split()[1]) for line in info if line.startswith("Pid:")]
    parent = parent_of(client)
    require(target == client and parent == owner_pid
            and Path(f"/proc/{client}/exe").readlink() == Path("/lab/demo")
            and Path(f"/proc/{owner_pid}/exe").readlink() == Path("/lab/owner")
            and os.path.samefile(f"/proc/{client}/ns/pid", "/proc/self/ns/pid")
            and not select.select([client_fd], [], [], 0)[0], "wrong shutdown target")
    return target, parent


def shutdown_pending(client, owner_pid, client_fd):
    write("inspect-stop")
    require(read() == "pending decision", "no live native decision")
    timeline["inspected"] = time.monotonic_ns()
    shutdown_log("inspection-seen", timeline["inspected"])
    write("arm-shutdown")
    armed = read()
    timeline["armed"] = time.monotonic_ns()
    require(armed == f"armed {owner_pid} 5000000000", "wrong owner deadline")
    shutdown_log("owner", armed, timeline["armed"])

    reports, stops, retirement = [], [], {}
    attempts = (1,) if case.endswith("-once") else (1, 2)
    for attempt in attempts:
        if attempt == 2:
            write("again")
            # Repeat and WebKit disposal reports can arrive in either order.
            while not (repeat := read()).startswith("repeat "):
                observe_retirement(repeat, retirement)
            timeline["repeat"] = time.monotonic_ns()
            shutdown_log("owner", repeat, timeline["repeat"])
        target, parent = shutdown_target(client, owner_pid, client_fd)
        if action != "close":
            verify(client)
        sent = time.monotonic_ns()
        timeline["stop" if attempt == 1 else "stop_again"] = sent
        shutdown_log("intent", action, attempt, target, parent, sent)
        if action == "quit":
            press("quit")
        elif action == "close":
            verify(client, close=True)
        else:
            signal.pidfd_send_signal(client_fd, signal.SIGINT)
        dispatched = time.monotonic_ns()
        timeline["dispatched" if attempt == 1 else "dispatched_again"] = dispatched
        shutdown_log("dispatched", action, attempt, dispatched)

        while not (report := read()).startswith("stop "):
            observe_retirement(report, retirement)
        require(report == f"stop {action}", "wrong native stop")
        seen = time.monotonic_ns()
        timeline["ack" if attempt == 1 else "ack_again"] = seen
        shutdown_log("seen", action, attempt, seen)
        reports.append([target, parent])
        stops.append(report)

    while len(retirement) < 2:
        observe_retirement(read(), retirement)
    timeline["retired"] = time.monotonic_ns()
    shutdown_log("retired", timeline["retired"])
    return stops, reports, retirement["title"]


def observe_retirement(report, retirement):
    if report == "released" and "release" not in retirement:
        retirement["release"] = True
    elif report.startswith("title ") and "title" not in retirement:
        retirement["title"] = json.loads(report[6:])
    else:
        raise ValueError(("unexpected retirement report", report))


def pair_report(prefix):
    line = read()
    require(line.startswith(prefix + " "), ("missing paired report", prefix, line))
    return json.loads(line[len(prefix) + 1:])


def pair_sample(stage, client, client_fd, primary, peer, peer_fd):
    target, parent = shutdown_target(client, p.pid, client_fd)
    require(not select.select([peer_fd], [], [], 0)[0], "original sibling exited")
    renderers = renderers_except()
    require(set(renderers) in ({primary, peer}, {peer}) and
            (stage != "ready" or len(renderers) == 2), "unexpected renderer population")
    helper = parent_of(peer)
    require(Path(f"/proc/{helper}/comm").read_text().strip() == "bwrap", "wrong sibling helper")
    sample = [target, parent, primary, primary_helper, peer, helper]
    print("KPAIROBS", stage, json.dumps(sample), file=sys.stderr, flush=True)
    return sample


def renderers_except(exclude=None):
    renderers = []
    for path in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            if int(path.parent.name) != exclude and path.read_bytes().split(b"\0")[0].endswith(b"/WebKitWebProcess"):
                renderers.append(int(path.parent.name))
        except FileNotFoundError:
            pass
    return renderers


def renderer(exclude=None):
    renderers = renderers_except(exclude)
    require(len(renderers) == 1, renderers)
    return renderers[0]


def sample(pid):
    status = Path(f"/proc/{pid}/status").read_text().splitlines()
    rss, = [line.split() for line in status if line.startswith("VmRSS:")]
    require(rss[2] == "kB", "unexpected RSS unit")
    return [pid, int(rss[1]), len(list(Path(f"/proc/{pid}/fd").iterdir()))]


def interrupt_preview(client, client_fd):
    require(old_pending.wait(3), "old preview peer never opened")
    shutdown_target(client, p.pid, client_fd)
    verify(client)
    pid = renderer()
    parent = parent_of(pid)
    require(Path(f"/proc/{parent}/comm").read_text().strip() == "bwrap",
            "unexpected old preview parent")
    status = Path(f"/proc/{pid}/status")
    delayed = case == "author-recover-delay"
    fd = os.pidfd_open(pid)
    try:
        interrupted.update(renderer=pid, parent=parent)
        if delayed:
            signal.pidfd_send_signal(fd, signal.SIGSTOP)
            limit = time.monotonic() + 2
            while "State:\tT" not in status.read_text():
                require(time.monotonic() < limit, "renderer still running")
                time.sleep(.01)
            interrupted["frozen"] = time.monotonic_ns()
        interrupted["armed"] = time.monotonic_ns()
        write("arm-recovery")
        require(read() == "recovery-armed", "old decision not live")
        if delayed:
            require(read() == "deadline-revoked", "native deadline missing")
            interrupted["revoked"] = time.monotonic_ns()
            require("State:\tT" in status.read_text(), "old renderer resumed during revocation")
            interrupted["resumed"] = time.monotonic_ns()
            signal.pidfd_send_signal(fd, signal.SIGCONT)
        else:
            interrupted["signal"] = time.monotonic_ns()
            signal.pidfd_send_signal(fd, signal.SIGTERM)
        require(read() == "detached", "old view still attached")
        interrupted["detached"] = time.monotonic_ns()
        require(select.select([fd], [], [], 2)[0] == [fd], "old renderer survived")
        interrupted["exited"] = time.monotonic_ns()
        require(old_disconnected.wait(2) and not renderers_except(), "old actor survived retirement")
        verify(client)
        interrupted["cleared"] = time.monotonic_ns()
        print("KRECOVER observer", json.dumps(interrupted), file=sys.stderr, flush=True)
        write("recovery-cleared")
        report = read()
        owner_row = report.split()
        require(len(owner_row) == 3 and owner_row[:2] == ["recovery-cleared", str(p.pid)]
                and 0 < int(owner_row[2]) < 5_000_000_000, "owner did not clear recovery")
        print("KRECOVER owner", report, file=sys.stderr, flush=True)
    finally:
        os.close(fd)


# Linux subreaper. After direct child exit ECHILD must hold, including helper orphans.
require(ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0, "subreaper")
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
resource.setrlimit(resource.RLIMIT_FSIZE, (16 << 20, 16 << 20))
server_type = RequestServer if request or pair_close else http.server.ThreadingHTTPServer
server = server_type(("127.0.0.1", 38765), Witness)
threading.Thread(target=server.serve_forever, daemon=True).start()
if case.startswith("author-"):
    # Count accepts even when a connection never produces an HTTP request.
    sink = Sink(("127.0.0.1", 38766), Connection)
    listener = threading.Thread(target=sink.serve_forever, args=(0.05,), daemon=True)
    listener.start()
if workspace:
    from picker import keyboard
    recording = Path("/tmp/recording")
    events = recording / "events"
    events.mkdir(parents=True, exist_ok=restart == "2" or (storage and os.environ["KOMORI_STORAGE_PHASE"] == "2"))
    manifest = events / "original"
    alternative = events / "substitute"
    held = recording / "held"
    address = Path("/tmp/address")
    named = b"naddr1qvzqqqyf8ypzq6x6nvq2d2hn6h8ejlemhqpqfrzp4jjmg33j323ryc3cxx8yecxaqq9kuctswpkx2apdwajkyw79w3w"
    other = b"naddr1qvzqqqyf8ypzp8wvc2fa2myd20ye9z2auy6ktvedwtwl6hts6cq2wkmge4h0ghtuqq9kuctswpkx2apdwajkyjqyz4c"
    address.write_bytes(other if full_workspace else named)
    signed = Path("independent.json").read_bytes()
    manifest.write_bytes(signed)
    original = Path("input.html").read_bytes()
    if full_workspace or replacement:
        substitute = Path("substitute.json").read_bytes()
    if full_workspace or recovery:
        changed = Path("changed.html").read_bytes()
        require(changed == original[:-1] + bytes([original[-1] ^ 1]), "wrong edit")
    signed_hash, = [value for key, value in json.loads(signed)["tags"] if key == "x"]
    require(hashlib.sha256(original).hexdigest() == signed_hash, "wrong recording bytes")
    html = recording / signed_hash
    html.write_bytes(original)
    libc = ctypes.CDLL(None)
    watch = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    require(watch >= 0, "workspace watch")
    # IN_CLOSE_NOWRITE separates successive opens even when Linux would
    # merge adjacent IN_ACCESS events. Supervisor replacements only write.
    access, closed = 1, 16
    def watch_file(path, number):
        require(libc.inotify_add_watch(watch, bytes(path), access | closed) == number,
                "workspace input watch")

    for i, path in enumerate((manifest, html, address), 1):
        watch_file(path, i)
    if replacement:
        alternative.write_bytes(substitute)
        watch_file(alternative, 4)

    def reads():
        if not select.select([watch], [], [], 0)[0]:
            return []
        return list(struct.iter_unpack("iIII", os.read(watch, 4096)))

registry, client_env = request_review.registry() if request else (None, os.environ)
request_edges = [time.monotonic_ns()] if request else []
p = sp.Popen(
    ["/lab/owner"] if bound else ["/usr/bin/python3", "-IB", "/lab/probe.py"],
    env=dict(client_env, CASE=client_case),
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
require(json.dumps(engine) == json.dumps([2, 54, 3, True, False, False]), engine)
verify(client)
write("go")
if Path("demo").is_file():
    samples = []
    web_samples = []
    final = "hold" if mode in ("death", "suspend") else "retire"
    # The owner keeps stdout open while it waits for our next command.
    # Notice a failed GTK capture even if that pipe has not reached EOF.
    client_fd = os.pidfd_open(client)
    actions = [("1", "reload"), ("2", final)]
    if case == "author-retry":
        actions.insert(1, ("refusal", "retry"))
    if workspace:
        press = keyboard(owner)
        actions = sequences[case]
    if request:
        request_driver = request_review.Driver(client, case, press, reads, renderer)
    preview_sent = None
    for number, action in actions:
        ready, _, _ = select.select([client_fd, p.stdout], [], [])
        require(client_fd not in ready, "demo exited before capture")
        line = read()
        require(line.startswith("title "), "missing demo frame")
        verify(client)
        samples.append(sample(client))
        before_start = number in (("idle", "inspect") if replacement else blank)
        recovery_blank = recovery and number.startswith("recovery")
        if case.startswith("author-") and not (before_start or recovery_blank):
            web_samples.append(sample(renderer()))
        print("STATE", line[6:])
        path = f"/tmp/demo-{number}.png" if number.isdigit() else f"/tmp/{number}.png"
        image = Path(path).read_bytes()
        require(0 < len(image) < 2 << 20, "invalid capture size")
        print("PNG", base64.b64encode(image).decode("ascii"))
        if action == "retry" and not replacement and not recovery:
            print("KSESSION refusal captured", file=sys.stderr, flush=True)
        if action == "retire" and case.startswith("author-") and not (request or pair_close):
            if recovery:
                require(pending.wait(3), "fresh preview peer never opened")
            timeline["close"] = time.monotonic_ns()
        if action == "retire" and (case == "author-first" or pair_close):
            captured = time.monotonic_ns() if pair_close else timeline["close"]
            require(preview_sent is not None, "missing first Preview input")
            print("KCAPTURE first", preview_sent, captured, file=sys.stderr, flush=True)
        if paired and action == "hold":
            pid = renderer()
            fd = os.pidfd_open(pid)
        if workspace:
            accessed = reads()
            files = {"idle": [], "miss": [3, 1], "unqualified": [3, 1],
                     "inspect": [3, 1, 2], "swapped": [1]}.get(number, [1, 2])
            if replacement:
                files = {
                    "idle": [], "inspect": [3, 1, 4, 2], "1": [1, 4, 2],
                    "candidate": [3, 1, 4], "repaired": [3, 1, 4, 2],
                    "refused-1": [1, 4], "refused-2": [1, 4], "refused-3": [1, 4],
                    "2": [1, 4, 2], "3": [1, 4, 2], "4": [1, 4, 2],
                }[number]
            elif recovery:
                files = {
                    "idle": [], "inspect": [3, 1, 2], "1": [1, 2],
                    "recovery": [], "recovery-details": [], "recovery-refused": [1, 2],
                    "2": [1, 2],
                }[number]
            elif multiple:
                if number == "inspect":
                    files = [3, 1, 4, 2]
                elif number in ("swapped", "refusal"):
                    files = [4]
                elif number in ("blocked", "1", "2"):
                    files = [1, 4, 2]
            expected = [(i, event, 0, 0) for i in files for event in (access, closed)]
            if 1 in files and 4 in files:
                # Directory iteration may return either event first. Both
                # files must close before the artifact is touched.
                start = files.index(1) * 2
                reversed_events = (expected[:start] + expected[start+2:start+4]
                                   + expected[start:start+2] + expected[start+4:])
                if accessed == reversed_events:
                    expected = reversed_events
            require(accessed == expected, ("wrong workspace reads", number, accessed))
            if before_start:
                require(not hits and not renderers_except(), "navigation or renderer before Preview")
                print("KBLANK", number, file=sys.stderr, flush=True)
            print("KFILES", number, [(i, mask) for i, mask, _, _ in accessed], file=sys.stderr, flush=True)
            if recovery:
                if recovery_blank:
                    require(not renderers_except(), "renderer during blank recovery")
                if action == "fault":
                    interrupt_preview(client, client_fd)
                    continue
                if number == "recovery-details":
                    html.write_bytes(changed)
                    print("KRECOVER edit", hashlib.sha256(changed).hexdigest(), file=sys.stderr, flush=True)
                if number == "recovery-refused":
                    html.write_bytes(original)
                    print("KRECOVER edit", signed_hash, file=sys.stderr, flush=True)
            elif replacement:
                if number in ("1", "repaired"):
                    address.write_bytes(other)
                elif number == "candidate":
                    address.write_bytes(named)
            elif number == "miss":
                # Same address now matches a valid event for the prepared HTML.
                manifest.write_bytes(substitute)
            elif number == "unqualified":
                address.write_bytes(named)
                manifest.write_bytes(signed)
                if multiple:
                    alternative.write_bytes(substitute)
                    watch_file(alternative, 4)
            elif number == "inspect" and full_workspace:
                if multiple:
                    manifest.rename(held)
                else:
                    manifest.write_bytes(substitute)
            elif number == "swapped":
                if multiple:
                    held.rename(manifest)
                else:
                    manifest.write_bytes(signed)
                html.write_bytes(changed)
            elif number == "1" and full_workspace:
                if multiple:
                    manifest.rename(held)
                else:
                    html.write_bytes(changed)
            elif number == "refusal" and multiple:
                held.rename(manifest)
            elif number in ("blocked", "refusal"):
                html.write_bytes(original)
            if request and number.isdigit():
                request_driver.drive(int(number))
                if action == "retire":
                    timeline["close"] = time.monotonic_ns()
            if pair_close and action == "retire":
                require(pending.wait(3) and not disconnected.is_set(), "primary peer was not held")
                pid = renderer()
                fd = os.pidfd_open(pid)
                primary_helper = parent_of(pid)
                require(Path(f"/proc/{primary_helper}/comm").read_text().strip() == "bwrap",
                        "wrong primary helper")
                write("hold")
                pair_ready = pair_report("sibling ready")
                pair_access = reads()
                require(pair_access == [(i, mask, 0, 0) for i in (1, 2) for mask in (access, closed)],
                        ("wrong sibling recording reads", pair_access))
                print("KPAIROBS files", [(i, mask) for i, mask, _, _ in pair_access], file=sys.stderr, flush=True)
                peer = renderer(exclude=pid)
                peer_fd = os.pidfd_open(peer)
                require(not select.select([fd, peer_fd], [], [], 0)[0] and not disconnected.is_set(),
                        "renderer or pending peer lost before Close")
                pair_before = pair_sample("ready", client, client_fd, pid, peer, peer_fd)
                timeline["close"] = time.monotonic_ns()
            if action == "shutdown":
                verify(client)
                continue
            verify(client)
            if storage and number.isdigit():
                print("KSTORE edge", number, time.monotonic_ns() // 1000, file=sys.stderr, flush=True)
            print("KSESSION key", action, file=sys.stderr, flush=True)
            if case == "author-request-expiry" and action == "preview":
                print("KREQSTART", time.monotonic_ns(), file=sys.stderr, flush=True)
            sent = press({"replace": "preview", "retry": "reload", "retire": "quit",
                          "history": "f12"}.get(action, action))
            if (case == "author-first" or pair_close) and action == "preview":
                preview_sent = sent
            if request and action in ("open", "preview", "reload"):
                request_edges.append(sent)
            if storage and number.isdigit():
                storage_shortcuts.append(sent)
            if action == "retire":
                timeline["shortcut"] = sent
        else:
            write(action)
    if not (pending_shutdown or request or pair_close):
        os.close(client_fd)
if case == "bind-overdue":
    require(armed.wait(10), "peers not armed")
    verify(client)
    pid = renderer()
    fd = os.pidfd_open(pid)
    stat = Path(f"/proc/{pid}/status")
    signal.pidfd_send_signal(fd, signal.SIGSTOP)
    limit = time.monotonic() + 2
    while "State:\tT" not in stat.read_text():
        require(time.monotonic() < limit, "renderer still running")
        time.sleep(.01)
    timeline["frozen"] = time.monotonic_ns()
    write("armed")
    require(read() == "overdue", "missing Rust deadline")
    timeline["expired"] = time.monotonic_ns()
    require("State:\tT" in stat.read_text(), "resumed before deadline")
    verify(client)
    timeline["resumed"] = time.monotonic_ns()
    signal.pidfd_send_signal(fd, signal.SIGCONT)
    barrier.set()

if before_preview:
    require(read() == "retired", "workspace did not retire")
    verify(client)
    require(not renderers_except() and not hits, "unexpected preview")
    observation = []
    pid = None
elif pair_close:
    retirement = {}
    for _ in range(2):
        observe_retirement(read(), retirement)
    require(set(retirement) == {"title", "release"} and read() == "primary detached",
            "missing primary retirement")
    observation = retirement["title"]
    timeline["detached"] = time.monotonic_ns()
    require(disconnected.wait(2), "primary peer survived detachment")
    pair_after = pair_sample("survived", client, client_fd, pid, peer, peer_fd)
    require(pair_before == pair_after, "sibling changed at primary Close")
    verify(client)
    timeline["progress"] = time.monotonic_ns()
    print("KPAIROBS progress", timeline["progress"], file=sys.stderr, flush=True)
    write("progress-sibling")
    pair_progress = pair_report("sibling progress")
    reports = [read(), read()]
    require(reports.count("sibling released") == 1, "missing sibling frame release")
    reports.remove("sibling released")
    require(reports[0].startswith("sibling retired "), "missing sibling retirement")
    pair_retired = json.loads(reports[0][len("sibling retired "):])
    stat = Path(f"/proc/{pid}/status")
else:
    require(pending.wait(18), ("pending request absent", hits))
    verify(client)
    if pending_shutdown:
        title = ""
    else:
        title = read()
    if replacement:
        require(read() == "retired", "workspace did not retire")
    elif workspace and not pending_shutdown:
        other = read()
        if title == "released":
            title, other = other, title
        require(other == "released", "no native release before shutdown")
        print("KSESSION release confirmed", file=sys.stderr, flush=True)
    if not pending_shutdown:
        require(title.startswith("title "), title)
        observation = json.loads(title[6:])
    if paired:
        peer = renderer(exclude=pid)
        peer_fd = os.pidfd_open(peer)
        require(not select.select([fd, peer_fd], [], [], 0)[0], "renderer exited before fault")
    elif case == "bind-overdue":
        require(renderer() == pid and not select.select([fd], [], [], 0)[0], "replaced renderer")
    else:
        pid = renderer()
        fd = os.pidfd_open(pid)
    stat = Path(f"/proc/{pid}/status")
    if storage:
        # The extension reports getpid() from WebKit's innermost namespace.
        namespaced, = [line.split()[1:] for line in stat.read_text().splitlines()
                       if line.startswith("NSpid:")]
        require(int(namespaced[0]) == pid, "wrong renderer namespace")
        storage_pid = int(namespaced[-1])
if bound:
    # WebKit runs the renderer below a sandbox helper. Record its direct
    # parent before signaling. A random abnormal helper exit is not proof.
    require(parent_of(client) == p.pid, "client owner mismatch")
    if not before_preview:
        parent = primary_helper if pair_close else parent_of(pid)
        ownership["parent"] = parent
        ownership["helper"] = "bwrap" if pair_close else Path(f"/proc/{parent}/comm").read_text().strip()
        if paired:
            helper = pair_after[-1] if pair_close else parent_of(peer)
            if not pair_close:
                require(Path(f"/proc/{helper}/comm").read_text().strip() == "bwrap", "unexpected sibling parent")
            ownership.update(sibling=peer, sibling_parent=helper)
if workspace and not pending_shutdown:
    # The GTK reply and, for a live preview, both removal reports preceded this sample.
    timeline["retired"] = time.monotonic_ns()
action = mode if mode in ("death", "close", "interrupt") else "quit"
if not pending_shutdown:
    verify(client)
stops = []
if pending_shutdown:
    stops, targets, observation = shutdown_pending(client, p.pid, client_fd)
elif mode == "death":
    if bound:
        write("loss")
    if paired:
        print("KFAULT terminate", file=sys.stderr, flush=True)
    timeline["stop"] = time.monotonic_ns()
    signal.pidfd_send_signal(fd, signal.SIGTERM)
    if paired:
        require(select.select([fd], [], [], 5)[0], "first renderer survived")
else:
    if mode == "suspend":
        signal.pidfd_send_signal(fd, signal.SIGSTOP)
        time.sleep(0.1)
        require("State:\tT" in stat.read_text(), "renderer still running")
        verify(client)
        if bound:
            ownership["frozen"] = time.monotonic_ns()
            if paired:
                print("KFAULT frozen", file=sys.stderr, flush=True)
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
                write("stop-empty" if before_preview else "stop")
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
            if paired:
                print("KFAULT resume", file=sys.stderr, flush=True)
        signal.pidfd_send_signal(fd, signal.SIGCONT)
exit_code = p.wait(6 if bound else 5)
remaining = p.stdout.read().splitlines()
if bound:
    ownership["exited"] = time.monotonic_ns()
    if pending_shutdown or request or pair_close:
        require(select.select([client_fd], [], [], 0)[0] and not Path(f"/proc/{client}").exists(),
                "GTK client survived owner")
        os.close(client_fd)
        if pending_shutdown:
            shutdown_log("owner-exit", p.pid, ownership["exited"], exit_code)
        if request:
            require(select.select([fd], [], [], 0)[0] and not Path(f"/proc/{pid}").exists(),
                    "renderer survived owner")
            limit = time.monotonic() + 1
            while request_driver.windows():
                require(time.monotonic() < limit, "author window survived owner")
                time.sleep(.02)
            request_exit = [client, pid, time.monotonic_ns()]
        if pair_close:
            require(not renderers_except(), "renderer survived owner")
    require(remaining and remaining[-1].startswith("reaped "), ("no owner report", remaining))
    ownership["reaped"] = json.loads(remaining.pop()[7:])
    if pending_shutdown:
        shutdown_log("owner-reaped", json.dumps(ownership["reaped"]))
require(
    exit_code == 0 and remaining == (["stop death"] if mode == "death" else []),
    (exit_code, remaining),
)
if registry is not None:
    request_review.stop_registry(registry)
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
if not before_preview:
    require(not stat.exists() and disconnected.wait(1), ("teardown", pid, hits))
if pair_close:
    require(select.select([fd], [], [], 0)[0], "primary renderer survived")
    os.close(fd)
if paired:
    require(select.select([peer_fd], [], [], 0)[0] and not Path(f"/proc/{peer}").exists(),
            "sibling survived")
if pair_close:
    os.close(peer_fd)
    limit = time.monotonic() + 1
    while windows():
        require(time.monotonic() < limit, "author window survived owner")
        time.sleep(.02)
    print("KPAIROBS gone", json.dumps([client, pid, peer]), file=sys.stderr, flush=True)
if workspace:
    require(not reads(), "workspace read on close")
    os.close(watch)
server.shutdown()
if case.startswith("author-"):
    # All browser processes have exited. Prove this listener can see contact.
    with socket.create_connection(sink.server_address, timeout=1) as control:
        source = control.getsockname()[1]
        require(control.recv(1) == b"", "listener control failed")
    sink.shutdown()
    listener.join()
    sink.server_close()
    require(connections == [source], "unexpected TCP contact")
print(
    "RESULT "
    + json.dumps(
        {
            "engine": engine,
            "client": client,
            **({"gtk_samples": samples} if Path("demo").is_file() else {}),
            **({"web_samples": web_samples} if case.startswith("author-") else {}),
            "renderer": pid,
            **({"storage_pid": storage_pid, "storage_shortcuts": storage_shortcuts} if storage else {}),
            "status": exit_code,
            "adopted": reaped,
            **({"owner": ownership} if bound else {}),
            "hits": hits,
            **({"accepted": connections, "control": source} if case.startswith("author-") else {}),
            "observed": observation,
            "focus": focus,
            "kwin": int(owner),
            "action": action,
            "stops": stops + remaining,
            "display": os.environ["WAYLAND_DISPLAY"],
            "network": socket.if_nameindex(),
            "pending_disconnected": disconnected.is_set(),
            "children": 0,
            "timeline": timeline,
            **({"shutdown_targets": targets} if pending_shutdown else {}),
            **({"recovery": interrupted, "window_ids": window_ids} if recovery else {}),
            **({"pair_close": {"ready": pair_ready, "progress": pair_progress,
                                "retired": pair_retired, "accepts": request_accepts}}
               if pair_close else {}),
            "case": case,
            "run": os.environ["RUN"],
            "input": hashlib.sha256(Path("input.html").read_bytes()).hexdigest(),
            "port_times": port_times,
            **({"request_accepts": request_accepts, "request_exit": request_exit,
                "request_edges": request_edges} if request else {}),
        }
    ),
    flush=True,
)
