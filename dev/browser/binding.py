"""Independent host and native expectations for fixed binding trials."""
import re


_OPEN = ["policy", "open-1"]
_BOUND = _OPEN + ["bind-1"]
_RETIRE = ["invalidate-1", "close-1", "remove-1"]
_FRESH = ["open-2", "bind-2"]
_FINISH = ["invalidate-2", "close-2", "remove-2"]
_PENDING = _BOUND + ["pending"]

_TRIALS = {
    "bind-valid": _BOUND + _RETIRE,
    "bind-missing": _OPEN + ["timeout", "invalidate-1", "remove-1"],
    "bind-malformed": _OPEN + ["malformed", "invalidate-1", "reject-close", "reject-close", "remove-1"],
    "bind-duplicate": _BOUND + ["duplicate", "invalidate-1", "reject-close", "close-1", "remove-1"],
    "bind-foreign": _BOUND + ["foreign", "reject-close"] + _RETIRE,
    "bind-stale": _OPEN + ["hold", "invalidate-1", "remove-1"] + _FRESH
                  + ["stale", "reject-close"] + _FINISH,
    "bind-reload": _BOUND + _RETIRE + _FRESH + ["late-discard", "fresh-delivery"] + _FINISH,
    "bind-death": _PENDING,
    "bind-suspend": _PENDING,
    "bind-sibling": _BOUND + ["open-2", "hold"] + _RETIRE
                    + ["open-3", "bind-3", "bind-2", "invalidate-3", "close-3", "remove-3"] + _FINISH,
    "bind-held-duplicate": _OPEN + ["hold", "duplicate", "invalidate-1", "reject-close",
                                    "reject-close", "remove-1"],
    "bind-shape": _OPEN + ["malformed", "invalidate-1", "reject-close", "remove-1"],
    "bind-type": _OPEN + ["wrong-type", "invalidate-1", "reject-close", "remove-1"],
}
CASES = tuple(_TRIALS)


def _native(case, lines):
    # Assign frame roles by creation order only for these single-page inputs.
    count = {"bind-foreign": 3, "bind-stale": 3, "bind-reload": 3, "bind-sibling": 4}.get(case, 2)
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
    expected = ["KFRAME init", windows[0], windows[1]]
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
    if case in ("bind-stale", "bind-reload"):
        expected += [windows[2]] + one + [release[2]]
    return expected + [release[0]]


def check(case, observed, lines):
    if not isinstance(case, str) or case not in _TRIALS or observed != _TRIALS[case]:
        raise ValueError("binding observation mismatch")
    if not isinstance(lines, list) or not lines or lines[0] != "KFRAME init":
        raise ValueError("missing native observer")
    if lines != _native(case, lines):
        raise ValueError("native binding trace mismatch")
