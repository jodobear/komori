"""Authenticate the isolated compositor and check the sole active window."""
import json
import os
import socket
import struct
import time
from pathlib import Path

import dbus
import dbus.mainloop.glib
import dbus.service
from gi.repository import GLib

if (
    __file__ != "/lab/kwin.py"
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
interface = "org.komori.Observer"


class Observer(dbus.service.Object):
    @dbus.service.method(interface, in_signature="s", sender_keyword="sender")
    def Sample(self, windows, sender=None):
        if sender == bus.get_name_owner(service):
            self.current = json.loads(windows)
            self.loop.quit()


observer = Observer(dbus.service.BusName(interface, bus), "/observer")


focus = []


def windows(*, close_pid=None, identify=False):
    # Cross-check the Wayland listener against the compositor's private bus owner.
    with socket.socket(socket.AF_UNIX) as display:
        display.connect("/run/test/koodu-test")
        cred = display.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        if struct.unpack("3i", cred)[0] != owner:
            raise ValueError("different compositor")

    script = Path(f"/tmp/watch{time.monotonic_ns()}.js")
    command = """
        callDBus("org.komori.Observer", "/observer", "org.komori.Observer", "Sample",
                 JSON.stringify(workspace.windowList().map(w => [w.pid, w === workspace.activeWindow, w.caption])));
    """
    if identify:
        command = command.replace("w.caption]", "w.caption, String(w.internalId)]")
    if close_pid is not None:
        command += f"""
        const list = workspace.windowList();
        if (list.length === 1 && list[0].pid === {int(close_pid)} && list[0] === workspace.activeWindow)
            list[0].closeWindow();
        """
    script.write_text(command)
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
    if observer.current is None:
        raise ValueError("missing KWin sample")
    GLib.source_remove(timeout)
    return observer.current


def verify(pid, *, close=False, waiting=False, identities=None):
    rows = windows(close_pid=pid if close else None, identify=identities is not None)
    current = [row[:2] for row in rows]
    if waiting and current == []:
        return False
    if current != [[pid, True]]:
        raise ValueError((pid, current))
    if identities is not None:
        identity = rows[0][3]
        if not identity or (identities and identity != identities[0]):
            raise ValueError("GTK window changed")
        identities.append(identity)

    focus.append(current)
    return True
