"""Independent host and native expectations for fixed binding trials."""
import re


_OPEN = ["policy", "open-1"]
_BOUND = _OPEN + ["bind-1"]
_RETIRE = ["invalidate-1", "close-1", "remove-1"]
_FRESH = ["open-2", "bind-2"]
_FINISH = ["invalidate-2", "close-2", "remove-2"]
_PENDING = _BOUND + ["pending"]
_LOADED = _BOUND + ["load-1"]
_HELD = _LOADED + ["hold-envelope"]
_RECOVER = _FRESH + ["fresh-delivery"] + _FINISH

_TRIALS = {
    "bind-valid": _BOUND + _RETIRE,
    "bind-missing": _OPEN + ["timeout", "invalidate-1", "remove-1"],
    "bind-malformed": _OPEN + ["malformed", "invalidate-1", "reject-close", "reject-close", "remove-1"],
    "bind-duplicate": _BOUND + ["duplicate", "invalidate-1", "reject-close", "close-1", "remove-1"],
    "bind-foreign": _BOUND + ["foreign", "reject-close"] + _RETIRE,
    "bind-stale": _OPEN + ["hold", "invalidate-1", "reject-close", "remove-1"] + _FRESH
                  + ["stale"] + _FINISH,
    "bind-reload": _BOUND + _RETIRE + _FRESH + ["late-discard", "fresh-delivery"] + _FINISH,
    "bind-death": _PENDING,
    "bind-suspend": _PENDING,
    "bind-sibling": _BOUND + ["open-2", "hold"] + _RETIRE
                    + ["open-3", "bind-3", "bind-2", "invalidate-3", "close-3", "remove-3"] + _FINISH,
    "bind-held-duplicate": _OPEN + ["hold", "duplicate", "invalidate-1", "reject-close",
                                    "reject-close", "remove-1"],
    "bind-shape": _OPEN + ["malformed", "invalidate-1", "reject-close", "remove-1"],
    "bind-type": _OPEN + ["wrong-type", "invalidate-1", "reject-close", "remove-1"],
    "bind-child-hello": _OPEN + ["child-hello", "invalidate-1", "reject-close", "remove-1"]
                        + _RECOVER,
    "bind-child-load": _BOUND + ["child-load"] + _RETIRE + _RECOVER,
    "bind-child-port": _LOADED + ["child-port"] + _RETIRE + _RECOVER,
    "bind-child-release": _HELD + ["child-release"] + _RETIRE + ["late-discard"] + _FRESH
                          + ["late-discard", "fresh-delivery"] + _FINISH,
    "bind-clean-release": _HELD + ["fresh-delivery", "already-released"] + _RETIRE,
    "bind-repeat": ["policy"] + [
        f"{event}-{i}" for i in range(1, 9)
        for event in ("open", "bind", "invalidate", "close", "remove")
    ],
    "bind-demo": _BOUND + _RETIRE + _FRESH + _FINISH,
}
AUTHOR = tuple("author-" + mode for mode in ("ready", "inert", "missing", "frame", "hint", "partial"))
CASES = tuple(_TRIALS) + AUTHOR
_REPLACEMENT = ("bind-stale", "bind-reload", "bind-demo")


def _native(case, lines):
    # Assign frame roles by creation order only for these single-page inputs.
    nested = case.startswith("bind-child-")
    count = 9 if case == "bind-repeat" else 2
    if nested or case == "bind-sibling":
        count = 4
    elif case == "bind-foreign" or case in _REPLACEMENT:
        count = 3
    windows = []
    frames = set()
    page = None
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("malformed native event")
        window = re.fullmatch(r"KFRAME window ([1-9][0-9]*) ([1-9][0-9]*) ([01])", line)
        if window:
            source, frame, main = window.groups()
            page = page or source
            if page != source or frame in frames or (main == "1") != (not windows):
                raise ValueError("ambiguous native frame")
            windows.append(line)
            frames.add(frame)
    if len(windows) != count:
        raise ValueError("unexpected native window count")

    release = [line.replace("window", "release") for line in windows]
    one = ["KFRAME message 1"]
    if case == "bind-repeat":
        expected = ["KFRAME init", windows[0]]
        for window, end in zip(windows[1:], release[1:]):
            expected.extend([window, "KFRAME message 1", end])
        return expected + [release[0]]
    expected = ["KFRAME init", windows[0], windows[1]]
    if nested:
        child = [windows[2]]
        expected += child + one if case == "bind-child-hello" else one + child
        return (expected + [release[2], release[1], windows[3]] + one
                + [release[3], release[0]])
    expected += {"bind-missing": [], "bind-malformed": ["KFRAME message 2"],
                 "bind-duplicate": one + one, "bind-held-duplicate": one + one}.get(case, one)
    if case == "bind-foreign":
        expected += [windows[2]] + one + [release[2]]
    if case == "bind-death":
        return expected
    if case == "bind-sibling":
        return (expected + [windows[2]] + one + [release[1], windows[3]] + one
                + [release[3], release[2], release[0]])
    expected.append(release[1])
    if case in _REPLACEMENT:
        expected += [windows[2]] + one + [release[2]]
    return expected + [release[0]]


def check(case, observed, lines):
    if not isinstance(case, str) or case not in _TRIALS or observed != _TRIALS[case]:
        raise ValueError("binding observation mismatch")
    if not isinstance(lines, list) or not lines or lines[0] != "KFRAME init":
        raise ValueError("missing native observer")
    if lines != _native(case, lines):
        raise ValueError("native binding trace mismatch")
