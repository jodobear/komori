"""Independent expectations for the fixed single-page containment trials."""
import re


def _record(verdict, generation=1, hello=1, first=1, contexts=0):
    return dict(generation=generation, hello=hello, first=first, verdict=verdict,
                closed=hello, removed=True, contexts=contexts)


_READY = _record("ready")
_REFUSED = _record("refused")
_CREATED = _record("created", contexts=1)
_PARTIAL = _record("install-refused", first=0)
_TRIALS = {
    "guard-transport": [_READY],
    "guard-static": [_record("static-refused", hello=0, first=0)],
    "guard-blank": [_REFUSED],
    "guard-inline": [_REFUSED],
    "guard-transient": [_REFUSED],
    "guard-markup": [_REFUSED],
    "control-transport": [_READY],
    "control-static": [_CREATED],
    "control-blank": [_CREATED],
    "control-inline": [_CREATED],
    "control-transient": [_record("created")],
    "control-markup": [_CREATED],
    "guard-install-failure": [_record("install-refused", hello=0, first=0)],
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
    created = expected[0]["verdict"] == "created"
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
            live.remove(frame)
            continue

        index = len(windows)
        if index >= count or frame in windows or (main == "1") != (index == 0):
            raise ValueError("unexpected native window")
        if index and windows[0] not in live:
            raise ValueError("window after host release")
        if pending and case != "control-static":
            raise ValueError("window before expected markers")
        if index == 2 and created:
            if direct not in live:
                raise ValueError("child after direct release")
        elif index:
            direct = frame
            if expected[index - 1]["first"]:
                prefix = "control" if case.startswith("control-") else "armed"
                pending = [f"{prefix}-{index}", f"first-{index}"]
            else:
                pending = [f"failed-{index}"]
        windows.append(frame)
        live.add(frame)

    if pending or live or len(windows) != count:
        raise ValueError("incomplete containment trace")
