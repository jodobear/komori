"""Private isolated author request driver and independent replay expectations."""

import base64
import json
import re
import subprocess
import time
import sys

import binding

REVIEW_CASE = "author-request"
RED = "author-request-red"
EXPIRY = "author-request-expiry"
CASES = (REVIEW_CASE, RED, EXPIRY)
REVIEW = "Review"
DISMISS = "Dismiss"
DENY = "Deny"
COLLAPSE = "Collapse preview"
EXPAND = "Expand preview"
PREVIEW_FRAME = "Preview frame"
PENDING = "Host test request pending"
DENIED = "Host test request denied"
EXPIRED = "Host test request expired"
BASE_PENDING = "Host test prompt pending"
OBS = "KREQOBS "
NATIVE = "KREQUEST "
NS = 1_000_000_000
FOCUSED = 1 << 12
SENSITIVE = 1 << 24

EVENT, PUBLISHER, HASH, _ = binding.PREPARED_BUILD.split()
DETAILS = (
    "Identifier napplet-web",
    f"Event ID {EVENT}",
    f"Publisher {PUBLISHER}",
    f"HTML SHA-256 {HASH}",
    "Operation kind-0 profile read",
    "Target author " + "ab" * 32,
    "Destination ws://127.0.0.1:38765/",
)
DEADLINE = re.compile(r"Expires at ([0-9]+)\.([0-9]{9}) s on lab clock")

PREFIX = (("idle", "open"), ("inspect", "preview"))


def captures(case):
    return PREFIX + ((("1", "reload"), ("2", "retire")) if case == REVIEW_CASE else (("1", "retire"),))


def check(value, message):
    if not value:
        raise ValueError(message)


def now():
    return time.monotonic_ns()


def focus_name(nodes):
    focused = [node[1] for node in nodes if node[3]]
    check(len(focused) <= 1, "ambiguous AT-SPI focus")
    return next(iter(focused), None)


def bus_pid(bus, name):
    import dbus

    interface = "org.freedesktop.DBus"
    obj = bus.get_object(interface, "/org/freedesktop/DBus")
    return int(dbus.Interface(obj, interface).GetConnectionUnixProcessID(name))


def registry():
    """Start the same private AT-SPI registry as the installed picker observer."""
    import os
    from kwin import bus

    address = os.environ["DBUS_SESSION_BUS_ADDRESS"]
    check(address.startswith("unix:path=/run/test/"), "unexpected accessibility bus")
    service = "org.a11y.atspi.Registry"
    check(service not in bus.list_names(), "unexpected accessibility registry")
    env = dict(os.environ, AT_SPI_BUS_ADDRESS=address, GTK_A11Y="atspi")
    env.pop("NO_AT_BRIDGE", None)
    child = subprocess.Popen(["/usr/libexec/at-spi2-registryd"], env=env)
    try:
        limit = time.monotonic() + 2
        while service not in bus.list_names():
            check(child.poll() is None and time.monotonic() < limit, "missing accessibility registry")
            time.sleep(.02)
        check(bus_pid(bus, service) == child.pid, "wrong accessibility registry PID")
        return child, env
    except BaseException:
        stop_registry(child)
        raise


def stop_registry(child):
    child.terminate()
    try:
        child.wait(2)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(2)
        raise ValueError("accessibility registry did not exit")


class RetiredChild(Exception):
    """A tracked GTK transition removed a child while we walked its frame."""


class Driver:
    def __init__(self, client, case, press, reads, renderer):
        from kwin import bus, windows
        self.client = client
        self.case = case
        self.press = press
        self.reads = reads
        self.renderer = renderer
        self.bus = bus
        self.windows = windows
        self.window = None
        self.frame = None

    def guard(self):
        from pathlib import Path

        rows = self.windows(identify=True)
        check(len(rows) == 1 and rows[0][:2] == [self.client, True] and rows[0][3],
              "wrong request UI window")
        identity = rows[0][3]
        check(self.window is None or identity == self.window, "request UI window replaced")
        check(Path(f"/proc/{self.client}/exe").readlink() == Path("/lab/demo"), "wrong request UI process")
        self.window = identity

    def tree(self, *, characters=False):
        import dbus
        from pathlib import Path

        self.guard()
        interface = "org.a11y.atspi.Accessible"
        root = "/org/a11y/atspi/accessible/root"
        application = []
        for name in self.bus.list_names():
            if not name.startswith(":") or bus_pid(self.bus, name) != self.client:
                continue
            api = dbus.Interface(self.bus.get_object(name, root, introspect=False), interface)
            try:
                role = api.GetRoleName(timeout=2)
            except dbus.DBusException as error:
                if error.get_dbus_name() not in (
                    "org.freedesktop.DBus.Error.UnknownMethod", "org.freedesktop.DBus.Error.UnknownObject",
                ):
                    raise
                continue
            check(role == "application", "wrong accessibility root")
            application.append((name, api))
        check(len(application) == 1, "missing or ambiguous accessibility application")
        owner, api = application[0]
        children = api.GetChildren(timeout=2)
        check(len(children) == 1 and children[0][0] == owner, "wrong accessible frame owner")
        frame = str(children[0][1])
        check(self.frame is None or self.frame == (str(owner), frame), "request accessible frame replaced")
        self.frame = (str(owner), frame)

        rows, objects = [], {}

        def visit(path):
            check(len(rows) < 180 and path not in objects, "invalid accessibility tree")
            obj = self.bus.get_object(owner, path, introspect=False)
            api = dbus.Interface(obj, interface)
            role = str(api.GetRoleName(timeout=2))
            name = str(dbus.Interface(obj, dbus.PROPERTIES_IFACE).Get(interface, "Name", timeout=2))
            state = int(api.GetState(timeout=2)[0])
            bounds = [0, 0, 0, 0]
            if role in ("window", "label", "button") or name == PREVIEW_FRAME:
                bounds = list(map(int, dbus.Interface(obj, "org.a11y.atspi.Component").GetExtents(
                    dbus.UInt32(1), timeout=2,
                )))
            glyphs = []
            if characters and role == "label" and character_offsets(name):
                text = dbus.Interface(obj, "org.a11y.atspi.Text")
                for index in character_offsets(name):
                    rect = text.GetCharacterExtents(index, dbus.UInt32(1), timeout=2)
                    glyphs.append([index, list(map(int, rect))])
            rows.append([role, name, str(path), bool(state & FOCUSED), bool(state & SENSITIVE), bounds, glyphs])
            objects[path] = obj
            for sender, child in api.GetChildren(timeout=2):
                if sender != owner:
                    # Embedded WebKit accessibility may have a separate owner.
                    # Review controls belong to the original GTK process.
                    pid = bus_pid(self.bus, sender)
                    executable = Path(f"/proc/{pid}/exe").readlink()
                    check(str(child).startswith("/org/a11y/webkit/accessible/")
                          and (pid == self.renderer() or executable == Path("/usr/bin/xdg-dbus-proxy")),
                          f"foreign subtree beneath {role!r} from {executable}")
                    continue
                visit(child)

        try:
            visit(frame)
        except dbus.DBusException as error:
            if error.get_dbus_name() not in (
                "org.freedesktop.DBus.Error.UnknownMethod", "org.freedesktop.DBus.Error.UnknownObject",
            ):
                raise
            raise RetiredChild from error
        check(rows[0][0] == "window", "missing accessible window")
        self.guard()
        return rows, objects

    def sample(self, stage, generation):
        limit = time.monotonic() + (22 if stage == "expired" else 2)
        while True:
            try:
                nodes, _ = self.tree(characters=stage not in ("baseline", "expired"))
                if stage == "expired" and any(row[1] == EXPIRED for row in nodes):
                    nodes, _ = self.tree(characters=True)
            except RetiredChild:
                if stage not in ("dismissed", "collapsed", "denied", "expired") or time.monotonic() >= limit:
                    raise
                continue
            try:
                check_ui(stage, generation, nodes)
            except ValueError:
                if time.monotonic() >= limit:
                    raise
                time.sleep(.25 if stage == "expired" else .02)
            else:
                break
        check(not self.reads(), "request review read staged input")
        print(OBS + json.dumps([stage, generation, now(), self.client, self.window, nodes]),
              file=sys.stderr, flush=True)

    def activate(self, name, generation):
        import dbus

        nodes, objects = self.tree()
        role, _, path, *_ = node(nodes, name, "button")
        check(role == "button", "wrong action object")
        api = dbus.Interface(objects[path], "org.a11y.atspi.Action")
        used = [i for i, row in enumerate(api.GetActions(timeout=2))
                if str(row[0]).casefold() in ("click", "activate")]
        check(len(used) == 1, "missing native click action")
        self.guard()
        print(OBS + json.dumps(["activate", generation, now(), self.client, self.window, [name, path]]),
              file=sys.stderr, flush=True)
        check(api.DoAction(used[0], timeout=2), "GTK action did not activate")

    def keyboard(self, key, generation):
        self.guard()
        print(OBS + json.dumps(["key", generation, now(), self.client, self.window, key]),
              file=sys.stderr, flush=True)
        self.press(key)

    def drive(self, generation):
        if self.case == RED:
            self.sample("baseline", generation)
            return
        self.sample("pending", generation)
        if self.case == EXPIRY:
            self.activate(REVIEW, 1)
            self.sample("shown", 1)
            self.sample("expired", 1)
        elif generation == 1:
            self.activate(COLLAPSE, 1)
            self.sample("collapsed", 1)
            self.activate(EXPAND, 1)
            self.sample("expanded", 1)
            self.activate(REVIEW, 1)
            self.sample("shown", 1)
            self.activate(DISMISS, 1)
            self.sample("dismissed", 1)
            self.activate(REVIEW, 1)
            self.sample("reopened", 1)
            self.keyboard("f12", 1)
            self.sample("stale", 1)
        else:
            self.activate(REVIEW, 2)
            self.sample("shown", 2)
            self.keyboard("f12", 2)
            self.sample("stale", 2)
            self.keyboard("enter", 2)
            self.sample("denied", 2)


def character_offsets(text):
    watched = (PENDING, DENIED, EXPIRED, "Frame 1 bound", "Frame 2 bound", "Generation 1", "Generation 2")
    if text not in (*watched, *DETAILS) and DEADLINE.fullmatch(text) is None:
        return []
    chars = [index for index, char in enumerate(text) if not char.isspace()]
    return sorted({chars[0], chars[len(chars) // 2], chars[-1]})


def within(rect, outer):
    x, y, width, height = rect
    left, top, outer_width, outer_height = outer
    return (width > 0 and height > 0 and left <= x and top <= y
            and x + width <= left + outer_width and y + height <= top + outer_height)


def node(nodes, name, role=None, *, enabled=True, characters=False):
    matches = [row for row in nodes if row[1] == name and (role is None or row[0] == role)]
    check(len(matches) == 1, f"missing or ambiguous {name!r}")
    row, = matches
    bounds, glyphs = row[5:]
    _, _, width, height = nodes[0][5]
    check(within(bounds, [0, 0, width, height]), f"{name!r} outside accessible window")
    check(not enabled or row[4], f"{name!r} disabled")
    if characters:
        check([offset for offset, _ in glyphs] == character_offsets(name)
              and all(within(rect, bounds) for _, rect in glyphs), f"{name!r} glyph outside label")
        for (_, left), (_, right) in zip(glyphs, glyphs[1:]):
            check((left[1] == right[1] and left[0] < right[0]) or left[1] + left[3] <= right[1],
                  f"{name!r} glyph order")
    return row


def check_ui(stage, generation, nodes):
    check(type(nodes) is list and 0 < len(nodes) <= 180, "missing UI tree")
    paths = set()
    for row in nodes:
        check(type(row) is list and len(row) == 7, "malformed UI node")
        role, name, path, focused, enabled, rect, glyphs = row
        check(all(type(v) is str for v in (role, name, path)) and path.startswith("/") and path not in paths
              and type(focused) is bool and type(enabled) is bool
              and type(rect) is list and len(rect) == 4 and all(type(n) is int for n in rect)
              and type(glyphs) is list, "malformed UI observation")
        for glyph in glyphs:
            check(type(glyph) is list and len(glyph) == 2 and type(glyph[0]) is int
                  and type(glyph[1]) is list and len(glyph[1]) == 4 and all(type(n) is int for n in glyph[1]),
                  "malformed glyph bounds")
        paths.add(path)
    check(nodes[0][0] == "window", "missing UI window")
    names = [name for _, name, *_ in nodes]
    focused = focus_name(nodes)
    check("Allow" not in names, "unexpected Allow")
    if stage == "baseline":
        check(generation == 1 and all(n not in names for n in (REVIEW, DISMISS, DENY, PENDING, DENIED)),
              "baseline review exists")
        check(any(BASE_PENDING in name for name in names), "baseline prompt absent")
        return None

    terminal = {"denied": DENIED, "expired": EXPIRED}.get(stage)
    node(nodes, f"Frame {generation} bound", "label", enabled=False, characters=True)
    marker = terminal or PENDING
    node(nodes, marker, "label", enabled=False, characters=True)
    check(all(label not in names for label in (PENDING, DENIED, EXPIRED) if label != marker),
          "contradictory request markers")
    if terminal:
        check(REVIEW not in names and not any(BASE_PENDING in name for name in names),
              "resolved prompt still pending")
        check(any("No grant" in name for name in names), "missing terminal authority status")
        if stage == "denied":
            check(focused == "Close", "Deny did not restore Close focus")
    if stage == "collapsed":
        check(PREVIEW_FRAME not in names, "collapsed preview still in accessible tree")
    else:
        node(nodes, PREVIEW_FRAME, enabled=False)
    expiry = None
    if stage in ("shown", "reopened", "stale"):
        node(nodes, DENY, "button")
        node(nodes, DISMISS, "button")
        check(focused == DENY, "Deny did not receive default focus")
        bottom = 0
        for name in (f"Generation {generation}", *DETAILS):
            field = node(nodes, name, "label", enabled=False, characters=True)
            _, top, _, height = field[5]
            check(bottom <= top, "overlapping request detail labels")
            bottom = top + height
        expiry_text, = [name for name in names if name.startswith("Expires at ")]
        match = DEADLINE.fullmatch(expiry_text)
        check(match, "malformed expiry label")
        expiry_field = node(nodes, expiry_text, "label", enabled=False, characters=True)
        check(bottom <= expiry_field[5][1], "expiry label overlaps request details")
        seconds, nanos = map(int, match.groups())
        expiry = seconds * NS + nanos
    else:
        check(not any(name in (DENY, DISMISS, *DETAILS) or DEADLINE.fullmatch(name)
                      or re.fullmatch(r"Generation [12]", name) for name in names),
              "request details visible outside review")
        if stage == "dismissed":
            check(focused == REVIEW, "Dismiss did not restore Review focus")
        elif stage == "pending":
            check(focused not in (REVIEW, DENY, DISMISS), "prompt moved focus into review")
        if terminal is None:
            node(nodes, REVIEW, "button")
    if stage in ("collapsed", "expanded"):
        node(nodes, EXPAND if stage == "collapsed" else COLLAPSE, "button")
        check((COLLAPSE if stage == "collapsed" else EXPAND) not in names, "preview did not toggle")
    return expiry


def check_images(case, keep, output, log):
    import demo

    if case == RED:
        demo.verify(keep, "author-first", output, log)
        return
    stages = tuple(f"demo-{name}" if name.isdigit() else name for name, _ in captures(case))
    observed = [[], [], *binding.snapshots("author-parser")][:len(stages)]
    records = [line for line in output if line.startswith(("STATE ", "PNG "))]
    demo.check_paint(log, [(name, name.startswith("demo-")) for name in stages])
    demo.check_title_probe(log, True)
    check(len(records) == 2 * len(stages), "wrong request capture count")
    for index, (stage, expected) in enumerate(zip(stages, observed, strict=True)):
        state, png = records[index * 2:index * 2 + 2]
        check(state.startswith("STATE ") and json.loads(state[6:]) == expected and png.startswith("PNG "),
              "wrong request capture sequence")
        data = base64.b64decode(png[4:], validate=True)
        keep(f"demo-{index + 1}.png", data)
        captured = subprocess.check_output(
            ["/usr/bin/tesseract", "stdin", "stdout", "--psm", "6", "-l", "eng"],
            input=data, timeout=15,
        ).decode()
        if stage in ("idle", "inspect"):
            demo.check_workspace_labels(captured, "author-first", stage)
        else:
            body, heading, _ = " ".join(captured.split()).partition("Host history")
            generation = stage[-1]
            check(heading and all(label in body for label in (
                f"Frame {generation} bound", PENDING, "napplet-web", "Verified fixture",
                "Conformant napplet fixture", "No domains", "Publisher", "No grant",
            )), f"missing bound request labels for {stage}")
            demo.check_navigation_label(body)
            check(not re.search(r"untrusted\s*title\s*marker|\b(?:bind|observed|remove)-[12]\b",
                                captured, re.IGNORECASE), "untrusted title in request capture")


def focus_record(generation, nodes, log):
    prefix = f"KREQUEST focus {generation} unchanged "
    rows = [line for line in log if line.startswith(prefix)]
    check(len(rows) == 1, "missing synchronous GTK focus equality")
    row, = rows
    raw = row[len(prefix):]
    before, end = json.JSONDecoder().raw_decode(raw)
    check(raw[end:end + 1] == " ", "missing GTK focus values")
    after = json.loads(raw[end + 1:])
    check(before == after, "GTK focus changed as marker appeared")
    label = focus_name(nodes)
    if type(after) is dict:
        check(set(after) == {"gtk_role", "gtk_type", "unlabelled"}
              and all(type(after[key]) is str and after[key] for key in ("gtk_role", "gtk_type"))
              and after["unlabelled"] is True and label == "", "wrong unlabelled GTK focus evidence")
    else:
        check(after == label, "post-marker focus disagrees with AT-SPI")
    return row


def keyboard_edges(case, log):
    gestures = [(0, "open", (29, 24)), (0, "preview", (29, 28))]
    if case == REVIEW_CASE:
        gestures += [(1, "f12", (88,)), (1, "reload", (29, 19)),
                     (2, "f12", (88,)), (2, "enter", (28,))]
    gestures.append((2 if case == REVIEW_CASE else 1, "retire", (29, 16)))
    expected = [(key, state) for _, _, codes in gestures for state in (1, 0)
                for key in (codes if state else reversed(codes))]
    events = []
    for index, line in enumerate(log):
        match = re.search(r"wl_keyboard#(\d+)\.key\(\d+, \d+, (\d+), (\d+)\)$", line)
        if match:
            device, code, state = map(int, match.groups())
            events.append((index, device, code, state))
    check([(code, state) for _, _, code, state in events] == expected
          and len({device for _, device, _, _ in events}) == 1
          and not any("org_kde_kwin_fake_input" in line for line in log), "wrong request keyboard delivery")
    pressed = {}
    offset = 0
    for generation, name, codes in gestures:
        pressed[(generation, name)] = events[offset + len(codes) - 1][0]
        offset += 2 * len(codes)
    return pressed


def check_review(case, client, log, edges, close_ns):
    check(type(edges) is list and len(edges) == (4 if case == REVIEW_CASE else 3)
          and all(type(t) is int for t in edges) and 0 < edges[0] < edges[1] < edges[2],
          "missing client start, Open or Preview dispatch")
    started, opened, preview = edges[:3]
    if case == RED:
        expected = [("baseline", 1)]
        actions = iter(())
        keys = iter(())
    elif case == EXPIRY:
        expected = [("pending", 1), ("activate", 1), ("shown", 1), ("expired", 1)]
        actions = iter((REVIEW,))
        keys = iter(())
    else:
        expected = [
            ("pending", 1), ("activate", 1), ("collapsed", 1), ("activate", 1), ("expanded", 1),
            ("activate", 1), ("shown", 1), ("activate", 1), ("dismissed", 1), ("activate", 1),
            ("reopened", 1), ("key", 1), ("stale", 1), ("pending", 2), ("activate", 2), ("shown", 2),
            ("key", 2), ("stale", 2), ("key", 2), ("denied", 2),
        ]
        actions = iter((COLLAPSE, EXPAND, REVIEW, DISMISS, REVIEW, REVIEW))
        keys = iter(("f12", "f12", "enter"))
    indexed = [(index, json.loads(line[len(OBS):])) for index, line in enumerate(log)
               if line.startswith(OBS)]
    check(len(indexed) == len(expected), "missing or extra request UI evidence")
    positions, deadlines, samples, times = {}, {}, {}, {}
    last_time = preview
    window = None
    for (index, row), (stage, generation) in zip(indexed, expected, strict=True):
        check(type(row) is list and len(row) == 6, "invalid request observation")
        action, gen, timestamp, pid, identity, data = row
        check(action == stage and type(gen) is int and gen == generation
              and type(timestamp) is int and last_time < timestamp < close_ns
              and pid == client and type(pid) is int and type(identity) is str and identity
              and (window is None or window == identity), "wrong request observation order or owner")
        window, last_time = identity, timestamp
        evidence = stage
        if stage == "activate":
            name = next(actions)
            check(data == [name, node(nodes, name, "button")[2]], "request activated wrong button")
            evidence = str(data[0]) + ":" + previous
        elif stage == "key":
            key = next(keys)
            check(data == key, "wrong request key")
            evidence = key
        else:
            nodes, previous = data, stage
            samples[(generation, stage)] = nodes
            deadline = check_ui(stage, generation, data)
            if deadline is not None:
                deadlines[(generation, stage)] = deadline
        positions[(generation, evidence)] = index
        times[(generation, evidence)] = timestamp

    native = [(i, line) for i, line in enumerate(log) if NATIVE in line]
    pressed = keyboard_edges(case, log)
    close = log.index("KSESSION key retire")
    if case == RED:
        check(not native, "baseline emitted request review activity")
        check(log.index("KSESSION expired") < positions[(1, "baseline")] < close
              < pressed[(1, "retire")] < log.index("KSESSION disconnect 1"),
              "baseline did not close a live prompt")
        return

    first = deadlines[(1, "shown")]
    check(20 * NS <= first <= 20 * NS + times[1, "pending"] - started,
          "first deadline outside the host lifetime")
    # GTK compares the same widget at the synchronous marker update. The
    # owner-checked AT-SPI sample corroborates focus after it becomes visible.
    first_focus = focus_record(1, samples[(1, "pending")], log)
    if case == EXPIRY:
        # The host creates the 20-second prompt between Preview and our first
        # pending sample. Check that window on the supervisor's own clock too.
        starts = [(i, line) for i, line in enumerate(log) if "KREQSTART" in line]
        check(len(starts) == 1 and starts[0][0] < pressed[(0, "preview")],
              "expected one supervisor timestamp before Preview")
        stamp = re.fullmatch(r"KREQSTART ([1-9][0-9]*)", starts[0][1])
        check(stamp and opened < int(stamp[1]) <= preview
              and preview + 20 * NS <= times[1, "expired"] < times[1, "pending"] + 22 * NS,
              "supervisor did not observe the request deadline")
        expected_native = [
            f"KREQUEST pending 1 {first}", first_focus, f"KREQUEST review 1 1 {first}",
            "KREQUEST expired 1", None, "KREQUEST terminal 1 expired",
        ]
        check(len(native) == len(expected_native), "wrong native expiry lifecycle")
        expiry = re.fullmatch(r"KREQUEST deadline 1 ([0-9]+) ([0-9]+)", native[4][1])
        check(expiry, "missing request deadline observation")
        scheduled, observed = map(int, expiry.groups())
        check(first == scheduled and scheduled <= observed < scheduled + 2 * NS,
              "request expired outside its bound deadline")
        expected_native[4] = expiry[0]
        check([line for _, line in native] == expected_native, "wrong native expiry lifecycle")
        p1, f1, shown, expired, deadline, terminal = [i for i, _ in native]
        check(log.index("KSESSION expired") < p1 < f1 < positions[(1, "pending")]
              < positions[(1, "Review:pending")] < shown < positions[(1, "shown")]
              < expired < deadline < positions[(1, "expired")] < close < pressed[(1, "retire")]
              < log.index("KSESSION disconnect 1") < terminal < log.index("KSESSION empty"),
              "expiry effects outside observed action edges")
        return

    second = deadlines[(2, "shown")]
    check(times[1, "stale"] < edges[3] < times[2, "pending"]
          and second <= 20 * NS + times[2, "pending"] - started,
          "second deadline outside the reload interval")
    check(first == deadlines[(1, "reopened")] == deadlines[(1, "stale")]
          and second == deadlines[(2, "stale")] and 0 < second - first < 20 * NS,
          "invalid generation-bound request deadline")
    second_focus = focus_record(2, samples[(2, "pending")], log)
    expected_native = [
        f"KREQUEST pending 1 {first}", first_focus, f"KREQUEST review 1 1 {first}",
        "KREQUEST dismiss 1 1", f"KREQUEST review 1 2 {first}", "KREQUEST stale 1 1",
        f"KREQUEST pending 2 {second}", second_focus, f"KREQUEST review 2 3 {second}",
        "KREQUEST stale 1 2", "KREQUEST denied 2 3", "KREQUEST terminal 2 denied",
    ]
    check([line for _, line in native] == expected_native, "wrong native request lifecycle")
    p1, f1, shown, dismissed, reopened, stale1, p2, f2, fresh, stale2, denied, terminal = [i for i, _ in native]
    pos = positions
    check(log.index("KSESSION expired") < p1 < f1 < pos[(1, "pending")]
          and pos[(1, "Review:expanded")] < shown < pos[(1, "shown")]
          and pos[(1, "Dismiss:shown")] < dismissed < pos[(1, "dismissed")]
          and pos[(1, "Review:dismissed")] < reopened < pos[(1, "reopened")] < pos[(1, "f12")]
          < pressed[(1, "f12")] < stale1 < pos[(1, "stale")] < log.index("KSESSION key reload")
          < pressed[(1, "reload")] < log.index("KSESSION disconnect 1")
          < log.index("KSESSION open 2") < p2 < f2 < pos[(2, "pending")]
          and pos[(2, "Review:pending")] < fresh < pos[(2, "shown")] < pos[(2, "f12")]
          < pressed[(2, "f12")] < stale2 < pos[(2, "stale")] < pos[(2, "enter")]
          < pressed[(2, "enter")] < denied < pos[(2, "denied")] < close < pressed[(2, "retire")]
          < log.index("KSESSION disconnect 2") < terminal < log.index("KSESSION empty"),
          "request effects outside observed action edges")
    for generation, stage in ((1, "reopened"), (2, "shown")):
        before = samples[(generation, stage)]
        after = samples[(generation, "stale")]
        for name in (DENY, DISMISS):
            check(node(before, name, "button") == node(after, name, "button"),
                  "stale action changed the fresh review")


def verify(case, record, log):
    import frames

    profile = "author-parser" if case == REVIEW_CASE else "author-first"
    # Each HTTP/1.0 witness request has its own accepted TCP connection.
    accepts = record["request_accepts"]
    check(type(accepts) is list and len(accepts) == len(record["hits"])
          and all(type(port) is int and 0 < port < 65536 for port in accepts)
          and len(set(accepts)) == len(accepts), "extra or missing witness TCP connection")
    gone = record["request_exit"]
    exited = record["owner"]["exited"]
    check(type(gone) is list and len(gone) == 3 and all(type(n) is int for n in gone)
          and gone[:2] == [record["client"], record["renderer"]]
          and exited <= gone[2] <= exited + 2 * NS, "missing GTK, renderer or window exit")
    binding.sessions(profile, log, request=case == REVIEW_CASE)
    binding.timing(profile, log)
    binding.check(profile, record["observed"], frames.records(log))
    nav = ["KNAV start", "KNAV srcdoc", "KNAV refused"]
    if case == REVIEW_CASE:
        nav.append("KNAV srcdoc")
    check(frames.records(log, "KNAV") == nav, "request navigation policy changed")
    check_review(case, record["client"], log, record["request_edges"], record["timeline"]["close"])

    expected = [
        "KBLANK idle", "KFILES idle []",
        "KBUILD inspect " + binding.PREPARED_BUILD,
        "KBLANK inspect", "KFILES inspect [(3, 1), (3, 16), (1, 1), (1, 16), (2, 1), (2, 16)]",
        "KBUILD preview " + binding.PREPARED_BUILD,
        "KFILES 1 [(1, 1), (1, 16), (2, 1), (2, 16)]",
    ]
    if case == REVIEW_CASE:
        expected += ["KBUILD reload " + binding.PREPARED_BUILD,
                     "KFILES 2 [(1, 1), (1, 16), (2, 1), (2, 16)]"]
    staged = [line for line in log if "KFILES" in line or "KBLANK" in line
              or ("KBUILD" in line and not line.startswith("KBUILD bind-"))]
    check(staged == expected, "unexpected staged A access")
