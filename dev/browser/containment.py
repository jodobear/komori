"""Independent expectations for the fixed single-page containment trials."""
import re


def _record(verdict, generation=1, hello=1, first=1, contexts=0):
    return dict(generation=generation, hello=hello, first=first, verdict=verdict,
                closed=hello, removed=None if verdict == "static-refused" else True, contexts=contexts)


_READY = _record("ready")
_PARTIAL = _record("locks-missing", first=0)
_TRIALS = {
    "stage-ready": [_record("completed")],
    "stage-missing": [_record("no-bootstrap", hello=0, first=0)],
    "stage-frame": [_record("no-frame-lock", first=0)],
    "stage-partial": [_record("incomplete-frame-lock", first=0)],
    "stage-hint": [_record("no-hint-lock", first=0)],
    "guard-shell": [
        dict(generation=i, hello=1, first=1, wire=2, ready=2, auto=n, sent=n, init=n,
             waiting=True, callbacks=2 * n,
             drained=True, closed=1, revoked=1, contexts=0, removed=True)
        for i, n in enumerate((1, 0, 1), 1)
    ],
    "guard-transport": [_READY],
    "guard-static": [_record("static-refused", hello=0, first=0)],
    "guard-blank": [_record("blank-createElement-refused")],
    "guard-inline": [_record("inline-createElement-refused")],
    "guard-transient": [_record("transient-createElement-refused")],
    "guard-markup": [_record("markup-innerHTML-refused")],
    "control-transport": [_READY],
    "control-static": [_record("static-created", contexts=1)],
    "control-blank": [_record("blank-created", contexts=1)],
    "control-inline": [_record("inline-created", contexts=1)],
    "control-transient": [_record("transient-created")],
    "control-markup": [_record("markup-created", contexts=1)],
    "guard-install-failure": [_record("namespace-missing", hello=0, first=0)],
    "guard-reload": [_READY, _record("ready", generation=2)],
    "guard-partial": [_PARTIAL],
    "guard-recover": [_PARTIAL, _record("ready", generation=2)],
}
CASES = tuple(_TRIALS)


def check(case, observed, lines):
    expected = _TRIALS.get(case) if isinstance(case, str) else None
    # Python considers 1, 1.0 and True equal. Require exact JSON field types.
    if (expected is None or observed != expected
            or any(type(row[key]) is not type(value)
                   for row, wanted in zip(observed, expected)
                   for key, value in wanted.items())):
        raise ValueError("containment observation mismatch")

    if not isinstance(lines, (list, tuple)) or not lines or lines[0] != "KFRAME init":
        raise ValueError("missing native observer")
    # Window notifications have no parent ID. Infer roles only for these inputs.
    created = expected[0].get("verdict", "").endswith("-created")
    count = 1 if case == "guard-static" else 1 + len(expected) + created
    page = direct = None
    windows = []
    live = set()
    pending = []
    for line in lines[1:]:
        if not isinstance(line, str):
            raise ValueError("malformed native frame event")
        if line.startswith("KFRAME marker "):
            if direct not in live or not pending or line != f"KFRAME marker {direct} {pending[0]}":
                raise ValueError("unexpected containment marker")
            pending.pop(0)
            continue
        event = re.fullmatch(r"KFRAME (window|release) ([1-9][0-9]*) ([1-9][0-9]*) ([01])", line)
        if not event:
            raise ValueError("malformed native frame event")
        action, source, frame, main = event.groups()
        page = page or source
        if source != page:
            raise ValueError("unexpected native page")
        if action == "release":
            if frame not in live or (main == "1") != (frame == windows[0]):
                raise ValueError("unmatched native frame release")
            if main == "1" and len(live) != 1:
                raise ValueError("host released before child")
            live.remove(frame)
            continue

        index = len(windows)
        if index >= count or frame in windows or (main == "1") != (index == 0):
            raise ValueError("unexpected native window")
        if index and windows[0] not in live:
            raise ValueError("window after host release")
        if pending:
            raise ValueError("window before expected markers")
        if index == 2 and created:
            if direct not in live:
                raise ValueError("child after direct release")
        elif index:
            if direct in live:
                raise ValueError("previous generation still live")
            direct = frame
            if expected[index - 1]["first"]:
                prefix = "control" if case.startswith("control-") else "armed"
                pending = [f"{prefix}-{index}", f"first-{index}"]
                if case == "stage-ready":
                    # Exact module with entry and completion probes.
                    pending[1] += " dcaebb08f25d8670430d0936954657363925ae87004d66045dfdebb865b9f601"
            else:
                pending = [f"failed-{index}"]
        windows.append(frame)
        live.add(frame)

    if pending or live or len(windows) != count:
        raise ValueError("incomplete containment trace")
