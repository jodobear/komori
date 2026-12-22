"""Restart fixed WebKit probes against one private HTTP origin and home."""
import argparse
import ctypes
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time


def require(condition, message):
    if not condition:
        raise ValueError(message)


def session():
    sys.path.insert(0, "/lab")
    from kwin import focus, owner, verify

    require(ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) == 0, "subreaper")
    records = []
    for index, mode in enumerate(("persistent", "ephemeral", "ephemeral", "persistent")):
        pending = threading.Event()
        closed = threading.Event()
        hits = []
        timeline = {}
        marker = secrets.token_hex(16)
        cache_marker = secrets.token_hex(16)
        served = []

        class Witness(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                cookies = self.headers.get_all("Cookie", [])
                path = self.path
                if path.startswith(("/before/", "/after/")) and os.environ.get("HIDE_IDB"):
                    path = "/unobserved"
                if path.startswith(("/cache-before/", "/cache-after/")) and os.environ.get("HIDE_CACHE"):
                    path = "/unobserved"
                hits.append([path, [] if os.environ["DISABLE"] == "1" else cookies])
                if self.path == "/resource":
                    body = secrets.token_hex(16)
                    served.append(body)
                    self.send_response(200)
                    policy = "no-store" if os.environ.get("NO_STORE") else "private, max-age=3600"
                    self.send_header("Cache-Control", policy)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body.encode())
                    return
                if self.path == "/pending":
                    timeline["pending"] = time.monotonic_ns()
                    pending.set()
                    if self.connection.recv(1) == b"":
                        timeline["disconnect"] = time.monotonic_ns()
                        closed.set()
                    return
                if self.path.startswith(("/before/", "/after/", "/cache-before/", "/cache-after/", "/http-")):
                    self.send_response(200)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    if self.path.startswith("/before/"):
                        self.wfile.write(marker.encode())
                    elif self.path.startswith("/cache-before/"):
                        self.wfile.write(cache_marker.encode())
                    return
                if self.path != "/start":
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Set-Cookie", f"lab={index}; Path=/; Max-Age=3600; HttpOnly")
                self.send_header("Content-Type", "text/html")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                page = Path("/lab/storage.html").read_bytes()
                self.wfile.write(page.replace(b"__INDEX__", str(index).encode()))

        with http.server.HTTPServer(("127.0.0.1", 38765), Witness) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            proc = subprocess.Popen(["/lab/owner"], stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, text=True,
                                    env=dict(os.environ, STORAGE=mode))

            def read(label):
                line = proc.stdout.readline().strip()
                require(line.startswith(label), (label, line))
                return json.loads(line[len(label):])

            client = read("client ")
            engine = read("")
            verify(client)
            print("go", file=proc.stdin, flush=True)
            require(pending.wait(10), ("missing pending request", hits))
            # Immediate shutdown can lose the persistent HTTP cache write.
            # The last launch must still prove reuse from the response body.
            time.sleep(2)
            verify(client)
            local = read("title ")
            renderer, = [p.parent for p in Path("/proc").glob("[0-9]*/cmdline")
                         if p.read_bytes().split(b"\0")[0].endswith(b"/WebKitWebProcess")]
            parent, = [int(line.split()[1]) for line in (renderer / "status").read_text().splitlines()
                       if line.startswith("PPid:")]
            helper = Path(f"/proc/{parent}/comm").read_text().strip()
            for action in ("stop", "again"):
                verify(client)
                if action == "stop":
                    timeline["stop"] = time.monotonic_ns()
                print(action, file=proc.stdin, flush=True)
                require(proc.stdout.readline().strip() == "stop quit", "quit missing")
            reaped = read("reaped ")
            require(proc.wait(5) == 0 and not proc.stdout.read(), "unclean owner exit")
            exited = time.monotonic_ns()
            try:
                os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                pass
            else:
                raise ValueError("live or adopted helper")
            require(not renderer.exists() and closed.wait(1), "renderer or request survived")
            server.shutdown()
            thread.join()
        records.append(dict(engine=engine, served=served, hits=hits, local=local, marker=marker, cache_marker=cache_marker,
                            client=client, kwin=int(owner),
                            renderer=int(renderer.name), timeline=timeline, adopted=[],
                            owner=dict(pid=proc.pid, parent=parent, helper=helper,
                                       exited=exited, reaped=reaped)))
    print("RESULT " + json.dumps(dict(run=os.environ["RUN"], records=records, focus=focus)))


def check_storage(records):
    markers = [record["marker"] for record in records]
    cache = [record["cache_marker"] for record in records]
    responses = [record["served"] for record in records]
    require([len(values) for values in responses] == [1, 2, 2, 0], "unexpected HTTP resource requests")
    issued = markers + cache + [value for values in responses for value in values]
    require(all(re.fullmatch("[0-9a-f]{32}", key) for key in issued)
            and len(set(issued)) == 13, "missing or repeated marker")
    for index, record in enumerate(records):
        before = markers[0] if index == 3 else "absent"
        paths = [path for path, _ in record["hits"]]
        require(paths[:3] == ["/start", "/before/" + before, "/after/" + markers[index]],
                "missing or wrong IndexedDB observations")
        old_cache = cache[0] if index == 3 else "absent"
        require(paths[3:5] == ["/cache-before/" + old_cache, "/cache-after/" + cache[index]],
                "missing or wrong Cache Storage observations")
        first, last = responses[index] if index in (1, 2) else [responses[0][0]] * 2
        expected = [] if index == 3 else ["/resource"]
        expected.append("/http-first/" + first)
        if index in (1, 2):
            expected.append("/resource")
        expected.extend(["/http-repeat/" + last, "/pending"])
        require(paths[5:] == expected, "missing or wrong HTTP cache observations")
        cookies = [["lab=0"] if index == 3 else []] + [[f"lab={index}"]] * (len(paths) - 1)
        require([values for _, values in record["hits"]] == cookies, "missing or wrong cookie observations")
        require(record["local"] == ["0" if index == 3 else None, str(index)], "wrong local storage")


def check(report, name):
    import ownership

    require(report["run"] == name, "wrong run")
    expected_focus = []
    seen = set()
    for record, ephemeral in zip(report["records"], (False, True, True, False), strict=True):
        require(json.dumps(record["engine"]) == json.dumps([2, 54, 3, ephemeral, False, False]),
                "wrong WebKit version or settings")
        ids = [record["client"], record["renderer"], record["owner"]["pid"]]
        require(all(type(pid) is int and pid > 1 for pid in ids)
                and len(set(ids)) == 3 and not seen.intersection(ids), "missing fresh processes")
        seen.update(ids)
        expected_focus.extend([[[record["client"], True]]] * 4)
        ownership.check("storage", record)
        clock = record["timeline"]
        require(0 < clock["pending"] <= clock["stop"] - 2_000_000_000, "short pending interval")
    require(json.dumps(report["focus"]) == json.dumps(expected_focus), "missing focus checks")
    check_storage(report["records"])


def launch():
    import isolated
    import ownership

    parser = argparse.ArgumentParser()
    controls = parser.add_mutually_exclusive_group()
    controls.add_argument("--disable-observer", action="store_true")
    controls.add_argument("--disable-indexeddb-observer", action="store_true")
    controls.add_argument("--disable-cache-observer", action="store_true")
    controls.add_argument("--no-store", action="store_true")
    options = parser.parse_args()
    here = Path(__file__).resolve().parent
    directory = Path(tempfile.mkdtemp(prefix="komori-storage-"))
    print(directory, flush=True)

    def keep(name, content):
        (directory / name).write_bytes(content)

    keep("session.py", Path(__file__).read_bytes())
    keep("owner", ownership.build())
    (directory / "owner").chmod(0o700)
    probe = (here / "probe.py").read_text()
    original = "session = WebKit.NetworkSession.new_ephemeral()"
    require(probe.count(original) == 1, "probe session changed")
    # Only the deliberate persistence control configures a disk-backed cookie store.
    control = """if os.environ["STORAGE"] == "persistent":
    session = WebKit.NetworkSession.new("/home/lab/data", "/home/lab/cache")
    session.get_cookie_manager().set_persistent_storage(
        "/home/lab/cookies.db", WebKit.CookiePersistentStorage.SQLITE)
else:
    """
    keep("probe.py", probe.replace(original, control + original).encode())
    files = [directory / n for n in ("session.py", "probe.py", "owner")]
    files.extend([here / "kwin.py", here / "dbus.conf", here / "storage.html"])
    gir = Path(os.environ.get("GI_TYPELIB_PATH", "/usr/lib/x86_64-linux-gnu/girepository-1.0"))
    files.extend(gir / f"{n}.typelib" for n in ("WebKit-6.0", "JavaScriptCore-6.0", "Soup-3.0"))
    args = isolated.command(directory, keep, files, "storage", options.disable_observer)
    for enabled, variable in [
        (options.no_store, "NO_STORE"),
        (options.disable_indexeddb_observer, "HIDE_IDB"),
        (options.disable_cache_observer, "HIDE_CACHE"),
    ]:
        if enabled:
            index = args.index("/usr/bin/dbus-run-session")
            args[index:index] = ["--setenv", variable, "1"]
    observed = files + [here / n for n in ("isolated.py", "probe.py", "owner.rs", "ownership.py")]
    observed.extend([Path("/usr/lib/x86_64-linux-gnu/libwebkitgtk-6.0.so.4"),
                     Path("/usr/bin/kwin_wayland"), Path("/usr/bin/python3")])
    require(not subprocess.check_output(["git", "status", "--porcelain"], cwd=here),
            "clean checkout required")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=here, text=True).strip()
    hashes = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in observed}
    keep("inputs.json", json.dumps(dict(command=args, revision=revision, hashes=hashes)).encode())
    result = subprocess.run(args, capture_output=True, timeout=65, env={"PATH": "/usr/bin:/bin"})
    keep("output", result.stdout)
    keep("log", result.stderr)
    result.check_returncode()
    report, = [json.loads(line[7:]) for line in result.stdout.splitlines() if line.startswith(b"RESULT ")]
    check(report, directory.name)
    print("Four storage launches passed")


if __name__ == "__main__":
    if __file__ == "/lab/session.py":
        session()
    else:
        launch()
