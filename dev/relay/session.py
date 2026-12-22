"""Independent GTK and loopback supervisor, inside the disposable display only."""

import ctypes
import json
import os
import signal
import subprocess as sp
import sys
import threading
import time

sys.path.insert(0, "/lab")
from kwin import focus, owner, verify

case = os.environ["CASE"]
disabled = os.environ["DISABLE"] == "1"
alice = "385c3a6ec0b9d57a4330dbd6284989be5bd00e41c535f9ca39b6ae7c521b81cd"
event = "d75ab1571cec5a82e1374d5778409569425827c7b4185a7e46535d8e98255c80"
a, b = "127.0.0.1:38765", "127.0.0.1:38766"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def start(role):
    p = sp.Popen(["/lab/grant-window", role], stdin=sp.PIPE, stdout=sp.PIPE, text=True)
    print(role, p.pid, flush=True)
    return p


def read(p, prefix):
    line = p.stdout.readline().rstrip()
    print(p.pid, line, flush=True)
    require(line.startswith(prefix), (line, prefix))
    return line[len(prefix):]


def send(p, command):
    if p == app:
        verify(app.pid)
    print(p.pid, "input", command, flush=True)
    sent = time.monotonic_ns() // 1000
    p.stdin.write(command + "\n")
    p.stdin.flush()
    return sent


def request(peer):
    accepted = int(read(peer, "accept "))
    at = int(read(peer, "wire "))
    frame = json.loads(read(peer, "peer observed "))
    require(frame == ["REQ", frame[1], {"authors": [alice], "kinds": [0]}], frame)
    require(isinstance(frame[1], str) and frame[1] and accepted <= at, frame)
    return accepted, at, frame[1]


def closed(peer, req, before_drain=None):
    at = int(read(peer, "wire "))
    frame = json.loads(read(peer, "peer observed "))
    require(frame == ["CLOSE", req[2]] and at >= req[1], frame)
    if before_drain:
        before_drain()
    send(app, "drain")
    require(read(peer, "peer observed TCP EOF") == "", "extra traffic")
    return at


def exited(p):
    code = p.wait(4)
    print("exit", p.pid, code, flush=True)
    require(code == 0 and p.stdout.read() == "", "unexpected output or failure")


def one(rows, key):
    matches = [int(t) for action, t in rows if action == key]
    require(len(matches) == 1, (key, matches))
    return matches[0]


def check(rows, first, last, replies, signals=()):
    grants = [r.split() for r in rows if r.startswith("approved ")]
    expected = {"expiry": [b, a], "suspend": [a, a]}.get(case, [a])
    require([g[1] for g in grants] == expected, grants)
    for grant, req in zip(grants, replies, strict=True):
        require(int(grant[2]) <= req[0] <= req[1] < int(grant[3]), (grant, req))
    deliveries = [r for r in rows if r.startswith("delivered ")]
    expected = {"expiry": [f"delivered {b} {event}"], "suspend": [f"delivered {a} {event}"]}
    require(deliveries == expected.get(case, []), deliveries)
    times = [r.split() for r in rows if not r.startswith(("approved ", "delivered ", "client "))]
    clock = [int(t) for _, t in times]
    require(clock == sorted(clock), "stale or reordered timestamps")
    actions = [action for action, _ in times]
    require(actions.count("joined") == len(replies) + int(case == "suspend"), "driver joins")
    require(actions[-1] == "empty" and actions.count("empty") == 1, "final state")
    cancels = [i for i, action in enumerate(actions) if action == "cancel"]
    require(len(cancels) == 1 + int(case == "suspend"), "cancel count")
    i = cancels[0]
    cancel = int(times[i][1])
    starts = [int(t) for action, t in times if action == "begin"]
    require(len(starts) == len(cancels), "missing or duplicate admission")
    windows = [first, last] if case == "suspend" else [first]
    active = grants[-len(starts):]
    for grant, start, index, (req, close) in zip(active, starts, cancels, windows, strict=True):
        hook = int(times[index][1])
        require(int(grant[2]) <= start <= req < hook <= close, "request or CLOSE out of order")
        require(hook < start + 5_000_000, "possible read timeout")
        require(close < req + 5_000_000, "late CLOSE")
    if case == "expiry":
        deadline = int(grants[1][3])
        verified = [int(t) for action, t in times if action == "verified"]
        require(first[0] < deadline <= cancel and any(first[0] < t < deadline for t in verified)
                and max(verified) > deadline, "burst")
        require(rows.index(deliveries[0]) > rows.index(f"cancel {cancel}"), "early delivery")
        require(actions.count("disconnect-b") == 1, "sibling disconnect")
        fallback = one(times, "fallback")
        timer = actions[i-1:i+2] == ["tick", "cancel", "return"] and cancel < fallback
        require(timer == (not disabled), "missing or unexpected timer cancellation")
        if disabled:
            require(actions[i-1] == "fallback" and "tick" not in actions, "control")
            print("rejected missing timer despite later cancellation")
        else:
            require(cancel < first[1] < max(verified), "no verification after CLOSE")
        print("expiry lag us", cancel - deadline)
    else:
        if case == "suspend":
            require(actions[i-1:i+2] == ["suspend", "cancel", "return"], "suspension")
            require(first[1] <= int(grants[1][2]), "reapproved before close")
        reason = "close" if case == "suspend" else case
        i = cancels[-1]
        require(actions[i-1:i+3] == [reason, "cancel", "disconnect-a", "stopped"], reason)
    if case == "interrupt":
        clients = [row for row in rows if row.startswith("client ")]
        require(clients == [f"client Cancel source=ws://{a}/ accepted/drop/invalid=(0, 0, 0) revision=0->0"],
                "wrong cancelled read")
        sent, again, acknowledged, exited_at = signals
        require(actions == ["begin", "interrupt", "cancel", "disconnect-a", "stopped",
                            "repeat", "stopped", "discarded", "draining", "joined", "empty"], "repeat stop order")
        require(first[0] <= sent <= one(times, "interrupt") <= cancel and
                first[1] <= again <= one(times, "repeat") <= one(times, "discarded")
                <= acknowledged <= one(times, "draining") <= one(times, "joined")
                <= one(times, "empty") <= exited_at,
                "repeat outside drain")
        require(exited_at < min(sent + 4_000_000, starts[0] + 5_000_000), "extended shutdown")
    require(one(times, "disconnect-a") >= int(times[cancels[-1]][1]), "early disconnect")


def challenge(rows, first, last, replies):
    # A late accept would fool a checker measuring from REQ. Move admission
    # earlier, preserving the observed REQ, callback, CLOSE and cleanup.
    begin = next(i for i, r in enumerate(rows) if r.startswith("begin "))
    hook = next(int(r.split()[1]) for r in rows if r.startswith("cancel "))
    approval = next(i for i, r in enumerate(rows) if r.startswith("approved "))
    for replacement, expected in [
        ([], "missing or duplicate admission"),
        ([rows[begin]] * 2, "missing or duplicate admission"),
        ([f"begin {hook - 5_000_000}"], "possible read timeout"),
    ]:
        changed = rows[:begin] + replacement + rows[begin+1:]
        if expected == "possible read timeout":
            changed[approval] = f"approved {a} {hook - 5_000_100} {hook + 14_999_900}"
        try:
            check(changed, first, last, replies)
        except ValueError as error:
            require(str(error) == expected, error)
        else:
            raise ValueError(("accepted bad admission", replacement))
    print("rejected missing, duplicate and expired admission")


require(ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0, "subreaper")
peer = start("peer-a")
peers = [peer]
if case == "expiry":
    sibling = start("peer-b")
    peers.append(sibling)
for p in peers:
    read(p, "listening ")


def present(process):
    read(process, "present ")
    deadline = time.monotonic() + 4
    while not verify(process.pid, waiting=True):
        require(time.monotonic() < deadline, "window")
        time.sleep(0.02)


def finish_peers():
    for p in peers:
        send(p, "finished")
        exited(p)
    try:
        raise ValueError(("unexpected child", os.waitpid(-1, os.WNOHANG)))
    except ChildProcessError:
        pass
    print("KWin", owner, focus, "no children", flush=True)


def observed_profile(fresh, until):
    end = closed(peer, fresh)
    summary = read(app, f"client Allow source=ws://{a}/ ")
    require(summary == "accepted/drop/invalid=(1, 0, 0) revision=1->2", "wrong SDK result")
    joined = int(read(app, "joined "))
    require(end <= joined < until, "driver completion outside fresh scope")
    require(read(app, "delivered ") == f"{a} {event}", "wrong fresh delivery")
    return joined


def restart():
    global app
    previous = app.pid
    exited_at = time.monotonic_ns() // 1000
    app = start("reopen")
    require(app.pid != previous, "reused owner")
    empty = int(read(app, "initial-empty "))
    present(app)
    send(app, "go")
    refused = int(read(app, "rejected "))
    send(peer, "verify-idle")
    idle = int(read(peer, "idle "))
    before = send(app, "approve")
    approved, until = map(int, read(app, f"approved {a} ").split())
    cleared = int(read(app, "profile-empty "))
    fresh = request(peer)
    require(exited_at <= empty <= refused <= idle <= before <= approved <= cleared <= fresh[0]
            <= fresh[1] < until, "read before fresh approval or outside scope")
    joined = observed_profile(fresh, until)
    detached = int(read(app, "disconnect-a "))
    require(joined <= detached <= int(read(app, "empty ")), "restart cleanup")
    exited(app)
    print("verified empty restart, idle listener and fresh profile")


if case == "loss":
    app = start("owner")
    present(app)
    send(app, "go")
    approved, until = map(int, read(app, f"approved {a} ").split())
    first = request(peer)
    require(approved <= first[0], "early read")
    joined = observed_profile(first, until)
    retained = int(read(app, "retained "))
    begin = int(read(app, "begin "))
    pending = request(peer)
    fd = os.pidfd_open(app.pid)
    try:
        verify(app.pid)
        sent = time.monotonic_ns() // 1000
        signal.pidfd_send_signal(fd, signal.SIGKILL)
    finally:
        os.close(fd)
    require(app.wait(4) == -signal.SIGKILL and not app.stdout.read(), "expected abrupt loss")
    eof = int(read(peer, "abrupt-eof "))
    require(joined <= retained <= begin <= pending[0] <= pending[1] <= sent <= eof
            < min(until, begin + 5_000_000), "loss outside pending read")
    print("owner lost", app.pid, -signal.SIGKILL, sent, "peer EOF", eof, flush=True)
    restart()
    finish_peers()
    print("passed", case, int(disabled))
    sys.exit(0)

if case == "controls":
    import controls

    registry = controls.start_registry()
    app = start("owner")
    present(app)
    send(app, "go")
    controls.run(app, peer, read, send, request, closed, alice, a)
    exited(app)
    registry.terminate()
    require(registry.wait(3) in (0, -signal.SIGTERM), "registry exit")
    finish_peers()
    print("passed", case, int(disabled))
    sys.exit(0)

app = start("owner")
present(app)
rows = []
suspended = threading.Event()
discarded = threading.Event()
interrupts = []


def interrupt():
    verify(app.pid)
    interrupts.append(time.monotonic_ns() // 1000)
    app.send_signal(signal.SIGINT)


def repeat_stop():
    interrupt()
    require(discarded.wait(2), "missing repeat stop")
    interrupts.append(time.monotonic_ns() // 1000)


def collect():
    for line in app.stdout:
        print(app.pid, line.rstrip(), flush=True)
        rows.append(line.rstrip())
        if line.startswith("suspended "):
            suspended.set()
        if line.startswith("discarded "):
            discarded.set()


reader = threading.Thread(target=collect)
reader.start()
send(app, "go")
req = request(peer)
replies = [req]
if case == "expiry":
    other = request(sibling)
    replies.insert(0, other)
    closed(sibling, other)
if case == "suspend":
    send(app, "suspend")
    first = req[1], closed(peer, req)
    require(suspended.wait(2), "missed suspension")
    send(app, "approve")
    fresh = request(peer)
    replies.append(fresh)
    closed(peer, fresh)
    req = request(peer)
    verify(app.pid, close=True)
elif case == "quit":
    send(app, "quit")
elif case == "interrupt":
    interrupt()
last = req[1], closed(peer, req, repeat_stop if case == "interrupt" else None)
reader.join(4)
require(not reader.is_alive(), "owner did not exit")
exited(app)
if case == "interrupt":
    interrupts.append(time.monotonic_ns() // 1000)
if case == "suspend":
    restart()
finish_peers()
check(rows, first if case == "suspend" else last, last, replies, interrupts)
if case == "interrupt":
    sent, again, acknowledged, exited_at = interrupts
    print("interrupt observations", *interrupts)
    for changed, signals, expected in [
        ([r for r in rows if not r.startswith("repeat ")], interrupts, "repeat stop order"),
        ([r.replace("revision=0->0", "revision=0->1") for r in rows], interrupts, "wrong cancelled read"),
        ([r for r in rows if not r.startswith("draining ")], interrupts, "repeat stop order"),
        (rows, [sent, last[1] - 1, acknowledged, exited_at], "repeat outside drain"),
        (rows, [sent, again, acknowledged, sent + 4_000_000], "extended shutdown"),
    ]:
        try:
            check(changed, last, last, replies, signals)
        except ValueError as error:
            require(str(error) == expected, error)
        else:
            raise ValueError(("accepted bad stop", expected))
    print("rejected missing, early and extended repeat stop")
if case == "suspend":
    challenge(rows, first, last, replies)
print("passed", case, int(disabled))
