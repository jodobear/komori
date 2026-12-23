"""Independent host and native expectations for fixed binding trials."""
import json
import re


# Compare the host's admitted identity with the independently pinned input.
PREPARED_BUILD = (
    "871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 "
    "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd "
    "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163 694"
)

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
    "bind-progress": _BOUND + _FRESH + _RETIRE
                     + ["open-3", "bind-3", "late-discard", "hold-envelope", "invalidate-3",
                        "close-3", "remove-3", "fresh-delivery", "already-released"] + _FINISH,
    "bind-overdue": _BOUND + _FRESH
                    + ["open-3", "bind-3", "open-4", "bind-4", "closing", "silent",
                       "scheduled", "responsive", "overdue"]
                    + _RETIRE + _FINISH + ["invalidate-3", "close-3", "remove-3"]
                    + ["late-discard-1", "late-discard-2", "late-discard-3"]
                    + ["hold-envelope", "fresh-delivery", "already-released",
                       "invalidate-4", "close-4", "remove-4"],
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

BINDING = tuple(_TRIALS)
_REFUSALS = {
    "author-missing": "timeout",
    "author-frame": "no-frame-lock",
    "author-hint": "no-hint-lock",
    "author-partial": "incomplete-frame-lock",
}
INTERRUPTED = ("author-death", "author-suspend")
FULL_WORKSPACE = ("author-workspace", "author-selection")
REPLACEMENTS = ("author-replacement", "author-replacement-close")
RECOVERIES = ("author-recover-death", "author-recover-delay")
REPEATED = ("author-quit", "author-close", "author-interrupt")
SINGLE = tuple(case + "-once" for case in REPEATED)
SHUTDOWNS = (*REPEATED, *SINGLE)
RETRIES = ("author-retry", *FULL_WORKSPACE)
NO_PREVIEW = ("author-idle", "author-inspect")
FIRST = ("author-first", *SHUTDOWNS)
WORKSPACE = (*NO_PREVIEW, *FIRST, *FULL_WORKSPACE, *REPLACEMENTS, *RECOVERIES)
PARSER = ("author-parser", *RETRIES, *INTERRUPTED, *NO_PREVIEW, *FIRST, *REPLACEMENTS, *RECOVERIES)
AUTHOR = (*PARSER, "author-ready", "author-inert", *_REFUSALS)
CASES = BINDING + AUTHOR
_MODULE = "932470bfc0376a4529bff12ec46bd21abfc2897dd70b21df28854f4938945034"


def snapshots(case):
    if case == "bind-demo":
        return _BOUND, _BOUND + _RETIRE + _FRESH
    action = "observed" if case in PARSER else "released"
    first = _BOUND + [action + "-1"]
    second = first + _RETIRE + ["open-2"]
    if case == "author-missing":
        second += ["timeout", "invalidate-2", "remove-2"]
    elif case in _REFUSALS:
        second += ["bind-2", _REFUSALS[case]] + _FINISH
    else:
        return first, second + ["bind-2", "late-discard", "fresh-delivery", "already-released", action + "-2"]
    return first, second + ["late-discard", "refused-2"]


for case in AUTHOR:
    end = ["closed"] if case in _REFUSALS else _FINISH
    if case in NO_PREVIEW:
        _TRIALS[case] = []
    elif case in FIRST:
        _TRIALS[case] = _BOUND + ["observed-1"] + _RETIRE + ["late-discard"]
    elif case in REPLACEMENTS:
        _TRIALS[case] = (["invalidate-4", "close-4", "remove-4"]
                         if case == "author-replacement" else ["closed-blank"])
    else:
        _TRIALS[case] = snapshots(case)[1] + (["pending"] if case in INTERRUPTED else end)


def sibling(case, lines):
    """Verify the overlap before passing the primary trace to the original checks."""
    markers = ("KFRAME", "KPHASE", "KNAV", "KSESSION", "KSIBLING", "KFAULT")
    trace = [line for line in lines if any(marker in line for marker in markers)]
    start = trace.index("KSIBLING launch")
    primary = trace[:start]
    if not primary or primary[-1] != "KSESSION stale rejected":
        raise ValueError("sibling outside second binding")
    windows = [line for line in trace if line.startswith("KFRAME window ")]
    death = case == "author-death"
    if len(windows) != (6 if death else 5):
        raise ValueError("unexpected document count")
    matches = [re.fullmatch(r"KFRAME window ([1-9][0-9]*) ([1-9][0-9]*) ([01])", row)
               for row in windows]
    if not all(matches):
        raise ValueError("malformed window identity")
    page, parent, role = matches[3].groups()
    if (role != "1" or page == matches[0][1]
            or any(row[1] != page or row[3] != "0" for row in matches[4:])
            or len({row[2] for row in matches}) != len(matches)):
        raise ValueError("ambiguous sibling identity")

    events = ["policy", "open-1", "bind-1", "invalidate-1", "close-1", "remove-1"]
    if death:
        events += ["open-2", "bind-2", "late-discard", "fresh-delivery", "invalidate-2", "close-2", "remove-2"]
    closed = "KSIBLING closed " + json.dumps(events, separators=(",", ":"))
    end = trace.index(closed) + 1
    overlap = trace[start:end]

    def document(frame):
        # Each hello may arrive on either side of module entry, but before its own gate.
        hello = overlap.index("KFRAME message 1")
        if not overlap.index(f"KFRAME namespace {frame}") < hello < overlap.index(f"KFRAME gate {frame} observed"):
            raise ValueError("misplaced sibling hello")
        overlap.pop(hello)
        return [
            "KNAV srcdoc", f"KFRAME window {page} {frame} 0",
            f"KFRAME watch {frame}", f"KFRAME namespace {frame}",
            f"KPHASE {frame} read interactive ready",
            f"KFRAME read {frame} module code@about:srcdoc:2375:19 {_MODULE}",
            f"KPHASE {frame} DOMContentLoaded", f"KPHASE {frame} load",
            f"KFRAME gate {frame} observed",
        ]

    frame = matches[4][2]
    expected = [
        "KSIBLING launch", "KFRAME init", "KNAV sibling", windows[3], *document(frame),
        "KSIBLING bound", "KFAULT terminate" if death else "KFAULT frozen",
        "KSESSION pending at stop", "KSESSION disconnect 2",
        "KSIBLING original stale rejected",
        "KSIBLING release death" if death else "KSIBLING release quit",
        "KSIBLING refused", "KSIBLING resolved",
    ]
    if death:
        expected += [
            "KSIBLING disconnect", "KSIBLING verified replacement",
            f"KFRAME release {page} {frame} 0", "KFAULT original exited",
        ]
        frame = matches[5][2]
        expected += document(frame) + ["KSIBLING stale rejected"]
    expected += [
        "KSIBLING pending at stop",
        "KSIBLING replacement disconnect" if death else "KSIBLING disconnect",
        "KSIBLING final stale rejected",
        "KSESSION empty", f"KFRAME release {page} {frame} 0", closed,
    ]
    if overlap != expected:
        raise ValueError("missing or unordered sibling progress")
    # The two renderers can dispose their parent wrappers in either order.
    tail = trace[end:]
    tail.remove(f"KFRAME release {page} {parent} 1")
    if tail[:1] != ["KSESSION stopped"]:
        raise ValueError("missing final stop")
    if not death:
        if tail[:2] != ["KSESSION stopped", "KFAULT resume"]:
            raise ValueError("sibling did not finish during suspension")
        tail.pop(1)
    primary += [line for line in overlap if line.startswith("KSESSION ")] + tail
    if any("KSIBLING" in line or "KFAULT" in line for line in primary):
        raise ValueError("unexpected sibling event")
    return primary


def sessions(case, lines, *, request=False):
    # The native checker verifies frame identity. Preserve the relative order
    # of its gates and child releases with Rust events in the same log.
    workspace = case in WORKSPACE or request
    trace = []
    for line in lines:
        if not isinstance(line, str):
            raise ValueError("invalid session event")
        if "KSESSION" in line:
            trace.append(line)
        elif workspace and line.startswith("KBUILD bind-"):
            trace.append(line)
        elif line in ("KNAV start", "KNAV srcdoc", "KNAV refused"):
            trace.append(line)
        elif workspace and line == "KFRAME init":
            trace.append("init")
        elif workspace and line.startswith("KFRAME window ") and line.endswith(" 1"):
            trace.append("main")
        elif line.startswith("KFRAME window ") and line.endswith(" 0"):
            trace.append("window")
        elif re.fullmatch(r"KFRAME read [1-9][0-9]* \S+(?: \S+)*", line):
            trace.append("read")
        elif re.fullmatch(r"KFRAME gate [1-9][0-9]* observed", line):
            trace.append("gate")
        elif line.startswith("KFRAME release ") and line.endswith(" 0"):
            trace.append("release")
    launch = ["KNAV srcdoc", "window", "read", "gate"]
    expected = ["KSESSION admitted 1", "KNAV start"] + launch
    expected += ["KSESSION open 1", "KSESSION expired", "KNAV refused", "KSESSION disconnect 1"]
    if case in RETRIES:
        refusal = "identity refused" if case == "author-selection" else "rejected bytes"
        expected += ["KSESSION " + refusal, "release", "KSESSION refusal captured",
                     "KSESSION admitted 2"]
    else:
        expected += ["KSESSION admitted 2", "release"]
    expected += launch + ["KSESSION open 2", "KSESSION stale rejected"]
    if case in INTERRUPTED:
        expected.append("KSESSION pending at stop")
    expected += ["KSESSION disconnect 2", "KSESSION empty"]
    if case not in INTERRUPTED:
        expected.append("release")
    expected.append("KSESSION stopped")
    if case == "author-suspend":
        expected.append("release")
    inspect = ["KSESSION key open", "KSESSION inspected"]
    if case in NO_PREVIEW:
        expected = inspect.copy() if case == "author-inspect" else []
        expected += ["KSESSION key retire", "KSESSION empty", "KSESSION stopped"]
    elif case in FIRST:
        expected = inspect + ["KSESSION key preview", "KSESSION admitted 1", "KNAV start"] + launch
        expected += ["KSESSION open 1", "KSESSION expired", "KNAV refused"]
        if case == "author-first":
            expected.append("KSESSION key retire")
        expected += ["KSESSION disconnect 1", "KSESSION empty", "release"]
        if case == "author-first":
            expected.append("KSESSION release confirmed")
        expected.append("KSESSION stopped")
    elif request:
        expected = inspect + ["KSESSION key preview"] + expected
        expected.insert(expected.index("KSESSION disconnect 1"), "KSESSION key reload")
        expected.insert(expected.index("KSESSION disconnect 2"), "KSESSION key retire")
        expected.insert(expected.index("KSESSION stopped"), "KSESSION release confirmed")
    elif case in FULL_WORKSPACE:
        expected = ["KSESSION key open", "KSESSION address refused",
                    "KSESSION key open", "KSESSION unqualified"] + inspect + [
            "KSESSION key preview", "KSESSION identity refused",
            "KSESSION key preview", "KSESSION preview refused", "KSESSION key preview",
        ] + expected
        expected.insert(expected.index("KSESSION disconnect 1"), "KSESSION key reload")
        expected.insert(expected.index("KSESSION admitted 2"), "KSESSION key retry")
        expected.insert(expected.index("KSESSION disconnect 2"), "KSESSION key retire")
        expected.insert(expected.index("KSESSION stopped"), "KSESSION release confirmed")
    if workspace and case not in NO_PREVIEW:
        # A blank capture alone cannot rule out a transient renderer.
        start = expected.index("KNAV start")
        expected[start:start + 1] = ["init", "KNAV start", "main"]
        # Match each admitted build after the native gate, before host.open.
        for generation in (1,) if case in FIRST else (1, 2):
            opened = expected.index(f"KSESSION open {generation}")
            expected.insert(opened, f"KBUILD bind-{generation} {PREPARED_BUILD}")
    if trace != expected:
        raise ValueError("Rust session lifecycle mismatch")


def timing(case, lines):
    if not all(isinstance(line, str) for line in lines):
        raise ValueError("invalid timing event")
    ids = [line.split()[3] for line in lines if line.startswith("KFRAME window ")][1:]
    count = 0 if case in NO_PREVIEW else 1 if case in (*FIRST, "author-replacement-close") else (
        4 if case == "author-replacement" else 2
    )
    if len(ids) != count:
        raise ValueError("missing timing windows")
    trace = []
    for line in lines:
        if "KPHASE" in line:
            trace.append(line)
        elif line.startswith(("KFRAME read ", "KFRAME gate ")):
            trace.append(" ".join(line.split()[:3]))
    expected = []
    for index, frame in enumerate(ids):
        load = [f"KPHASE {frame} DOMContentLoaded", f"KPHASE {frame} load"]
        gate = [f"KFRAME gate {frame}"]
        if case in PARSER:
            expected += [f"KPHASE {frame} read interactive ready", f"KFRAME read {frame}"] + load + gate
        else:
            expected += load
            if not index or case != "author-missing":
                expected += gate
            if case != "author-inert" and (index == 0 or case not in _REFUSALS):
                expected += [f"KPHASE {frame} read complete ready", f"KFRAME read {frame}"]
    if trace != expected:
        raise ValueError("module timing or installation mismatch")


def _author(case, windows, release, lines):
    trace = ["KFRAME init", windows[0]]
    for index in range(1, len(windows)):
        frame = windows[index].split()[3]
        trace.extend([windows[index], f"KFRAME watch {frame}"])
        if case in PARSER:
            trace.append(f"KFRAME namespace {frame}")
            read = f"KFRAME read {frame} module code@about:srcdoc:2375:19 {_MODULE}"
            # Parent message delivery may occur on either side of module entry.
            pair = [read, "KFRAME message 1"]
            if lines[len(trace):len(trace)+1] == pair[1:]:
                pair.reverse()
            trace.extend(pair + [f"KFRAME gate {frame} observed"])
        elif index == 1 or case != "author-missing":
            verdict = "released" if index == 1 else _REFUSALS.get(case, "released")
            trace.extend([f"KFRAME namespace {frame}", "KFRAME message 1", f"KFRAME gate {frame} {verdict}"])
            if verdict == "released" and case != "author-inert":
                trace.append(f"KFRAME read {frame} module code@about:srcdoc:5:19 {_MODULE}")
        if case == "author-death" and index == 2:
            return trace
        trace.append(release[index])
    return trace + [release[0]]


_REPLACEMENT = ("bind-stale", "bind-reload", "bind-demo")


def _native(case, lines):
    # Assign frame roles by creation order only for these single-page inputs.
    nested = case.startswith("bind-child-")
    count = 9 if case == "bind-repeat" else 2
    if case == "bind-overdue":
        count = 5
    elif nested or case in ("bind-sibling", "bind-progress"):
        count = 4
    elif case in (*FIRST, "author-replacement-close"):
        count = 2
    elif case == "author-replacement":
        count = 5
    elif case == "bind-foreign" or case in _REPLACEMENT or case in AUTHOR:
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
    if case in AUTHOR:
        return _author(case, windows, release, lines)
    one = ["KFRAME message 1"]
    if case == "bind-overdue":
        expected = ["KFRAME init", windows[0]]
        for window in windows[1:]:
            expected.extend([window, "KFRAME message 1"])
        return expected + release[1:] + [release[0]]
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
    if case in ("bind-sibling", "bind-progress"):
        return (expected + [windows[2]] + one + [release[1], windows[3]] + one
                + [release[3], release[2], release[0]])
    expected.append(release[1])
    if case in _REPLACEMENT:
        expected += [windows[2]] + one + [release[2]]
    return expected + [release[0]]


def check(case, observed, lines):
    if not isinstance(case, str) or case not in _TRIALS or observed != _TRIALS[case]:
        raise ValueError("binding observation mismatch")
    if case in NO_PREVIEW:
        if lines != []:
            raise ValueError("unexpected native activity before preview")
        return
    if not isinstance(lines, list) or not lines or lines[0] != "KFRAME init":
        raise ValueError("missing native observer")
    if lines != _native(case, lines):
        raise ValueError("native binding trace mismatch")
