"""GTK test client. No control commands from the document."""

import json
import os
import signal
import sys

if __file__ != "/lab/probe.py" or os.environ.get("WAYLAND_DISPLAY") != "koodu-test":
    sys.exit("Run trial.py")
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GLib, Gtk, WebKit

loop = GLib.MainLoop()
win = Gtk.Window(title="Komori")
session = WebKit.NetworkSession.new_ephemeral()
if os.path.isfile("/lab/frames.so"):
    WebKit.WebContext.get_default().set_web_process_extensions_directory("/lab")
view = WebKit.WebView(network_session=session)
live_view = view.weak_ref()
settings = view.get_settings()
settings.set_enable_webrtc(False)
settings.set_enable_media_stream(False)
view.connect("permission-request", lambda v, request: (request.deny(), True)[1])
win.set_child(view)
win.present()


def ready():
    if not win.is_active():
        return True
    print(
        json.dumps(
            [
                WebKit.get_major_version(),
                WebKit.get_minor_version(),
                WebKit.get_micro_version(),
                session.is_ephemeral(),
                settings.get_enable_webrtc(),
                settings.get_enable_media_stream(),
            ]
        ),
        flush=True,
    )
    if input() != "go":
        sys.exit(1)
    view.load_uri("http://127.0.0.1:38765/start")
    return False


stopping = False


def stop(reason):
    global stopping, view
    print("stop", reason, flush=True)
    if not stopping:
        stopping = True
        view.stop_loading()
        win.set_child(None)
        # Let WebKit tear down the page while GTK can still dispatch events.
        # Unparenting alone leaves the module's WebView alive until exit.
        view = None
        GLib.timeout_add(250, loop.quit)
    return True


def command(*args):
    action = input()
    if action == "close":
        win.close()
    elif action == "quit":
        stop(action)
    else:
        sys.exit(1)
    return True


def capture(widget, prop):
    if title := widget.get_title():
        print("title", title, flush=True)


view.connect("notify::title", capture)
view.connect("web-process-terminated", lambda v, reason: stop("death"))
win.connect("close-request", lambda *_: stop("close"))
GLib.io_add_watch(sys.stdin, GLib.PRIORITY_DEFAULT, GLib.IO_IN, command)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, stop, "interrupt")
GLib.timeout_add(100, ready)
loop.run()
if live_view() is not None:
    sys.exit("WebView still alive at GTK loop exit")
win.destroy()
