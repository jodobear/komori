"""Observe and activate native buttons through the test owner's private AT-SPI tree."""
import json
import os
import subprocess
import time

import dbus
from kwin import bus, verify

interface = "org.freedesktop.DBus"
pid_for = dbus.Interface(bus.get_object(interface, "/org/freedesktop/DBus"), interface).GetConnectionUnixProcessID
accessible = "org.a11y.atspi.Accessible"


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def start_registry():
    address = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    require(address.startswith("unix:path=/run/test/"), "wrong session bus")
    os.environ.update(AT_SPI_BUS_ADDRESS=address, GTK_A11Y="atspi")
    os.environ.pop("NO_AT_BRIDGE", None)
    registry = subprocess.Popen(["/usr/libexec/at-spi2-registryd"])
    end = time.monotonic() + 3
    while "org.a11y.atspi.Registry" not in bus.list_names():
        require(time.monotonic() < end, "registry")
        time.sleep(.02)
    require(pid_for("org.a11y.atspi.Registry") == registry.pid, "wrong registry")
    return registry


def tree(app):
    verify(app.pid)
    nodes = []

    def visit(path):
        require(len(nodes) < 64, "unbounded control tree")
        obj = bus.get_object(address, path, introspect=False)
        api = dbus.Interface(obj, accessible)
        role = str(api.GetRoleName(timeout=2))
        name = str(dbus.Interface(obj, dbus.PROPERTIES_IFACE).Get(accessible, "Name", timeout=2))
        nodes.append((role, name, obj))
        for sender, child in api.GetChildren(timeout=2):
            require(sender == address, "wrong control owner")
            visit(child)

    for address in bus.list_names():
        if address.startswith(":") and pid_for(address) == app.pid:
            try:
                visit("/org/a11y/atspi/accessible/root")
            except dbus.DBusException:
                if nodes:
                    raise
                continue
            return nodes
    return []


def geometry(nodes):
    def bounds(obj):
        api = dbus.Interface(obj, "org.a11y.atspi.Component")
        return list(map(int, api.GetExtents(dbus.UInt32(1), timeout=2)))

    def fits(rect, outer):
        x, y, w, h = rect
        a, b, width, height = outer
        return w > 0 and h > 0 and a <= x and b <= y and x + w <= a + width and y + h <= b + height

    window, = [bounds(obj) for role, _, obj in nodes if role == "window"]
    require(window == [0, 0, 800, 360], window)
    boxes = []
    for role, name, obj in nodes:
        if role not in ("label", "button"):
            continue
        box = bounds(obj)
        require(fits(box, window), ("clipped", role, box))
        if role == "label":
            api = dbus.Interface(obj, "org.a11y.atspi.Text")
            left, right = [list(map(int, api.GetCharacterExtents(i, dbus.UInt32(1), timeout=2)))
                           for i in (0, len(name) - 1)]
            require(fits(left, box) and fits(right, box) and left[0] < right[0] and left[1] == right[1],
                    ("clipped text", box, left, right))
            if boxes and boxes[-1][0] == "button":
                require(fits(box, boxes[-1][1]), "label outside button")
                continue
        x, y, w, h = box
        for _, (a, b, width, height) in boxes:
            require(x + w <= a or a + width <= x or y + h <= b or b + height <= y, "overlap")
        boxes.append((role, box))
    print("BOUNDS", window, boxes, flush=True)



def run(app, peer, read, send, request, closed, author, addr):
    with open("/lab/valid.json") as f:
        event = json.load(f)
    tags = dict(event["tags"])
    identity = [
        f"Build {tags['d']}", f"Publisher {event['pubkey']}", f"Manifest {event['id']}",
        f"SHA-256 {tags['x']}", f"Profile {author}", f"Source ws://{addr}/",
    ]
    ask = "No grant. Allow a kind-0 read for up to 20 seconds?"

    def decision(name):
        before, after, until = map(int, read(app, "scope ").split())
        require(before <= until - 20_000_000 <= after, "wrong grant lifetime")
        sent = press(ask, ["Deny", "Allow read"], name)
        require(after <= sent < until, "decision outside grant window")
        return sent, until

    def press(status, buttons, name):
        ready = int(read(app, "ready "))
        end = time.monotonic() + 3
        while True:
            nodes = tree(app)
            if time.monotonic() >= end:
                raise ValueError((status, [(r, n) for r, n, _ in nodes]))
            if any(r == "label" and n == status for r, n, _ in nodes):
                break
            time.sleep(.03)
        print("TREE", [(r, n) for r, n, _ in nodes], flush=True)
        expected = [("label", title) for title in [*identity, status]]
        for button in buttons:
            expected.extend([("button", button), ("label", button)])
        require([(r, n) for r, n, _ in nodes if r in ("label", "button")] == expected, "wrong grant display")
        geometry(nodes)
        obj, = [obj for r, n, obj in nodes if r == "button" and n == name]
        verify(app.pid)
        sent = time.monotonic_ns() // 1000
        require(ready <= sent, "late control")
        require(dbus.Interface(obj, "org.a11y.atspi.Action").DoAction(0, timeout=2), name)
        return sent

    deny, first_until = decision("Deny")
    rejected = int(read(app, "rejected "))
    retry = press("Read denied. No grant.", ["Ask again"], "Ask again")
    require(deny <= rejected < first_until and rejected <= retry, "late rejection")
    send(peer, "verify-idle")
    idle = int(read(peer, "idle "))
    allow, until = decision("Allow read")
    approval = int(read(app, "approved "))
    begin = int(read(app, "begin "))
    req = request(peer)
    require(retry <= idle <= allow <= approval <= begin <= req[0], "contact before approval")
    stop = press("Grant active. Reading profile.", ["Cancel read"], "Cancel read")
    suspend = int(read(app, "suspend "))
    cancel = int(read(app, "cancel "))
    close = closed(peer, req)
    require(req[1] <= stop <= suspend <= cancel <= close < min(begin + 5_000_000, until), "late cancel")
    require(read(app, f"client Cancel source=ws://{addr}/ ") == "accepted/drop/invalid=(0, 0, 0) revision=0->0",
            "late result")
    joined = int(read(app, "joined "))
    done = press("Read cancelled. No grant.", ["Close"], "Close")
    require(close <= joined <= done <= int(read(app, "disconnect-a ")) <= int(read(app, "empty ")), "cleanup")
