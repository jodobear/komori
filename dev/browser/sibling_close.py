"""Verify ordinary Close with two copies of the prepared fixture."""
import json
import re

import binding
import frames


CASE = "author-sibling-close"
TIMES = ("close", "shortcut", "detached", "progress", "retired")
_PROFILE = "author-first"
_B_READY = ["policy", "open-1", "bind-1", "hold-B-1"]
_B_PROGRESS = [*_B_READY, "complete-B-1"]
_B_RETIRED = [*_B_PROGRESS, "invalidate-1", "close-1", "remove-1"]
_WINDOW = r"KFRAME window ([1-9][0-9]*) ([1-9][0-9]*) ([01])"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_record(record):
    pair = record.get("pair_close")
    require(type(pair) is dict and set(pair) == {"ready", "progress", "retired", "accepts"},
            "missing or extra sibling reports")
    require(pair["ready"] == _B_READY and pair["progress"] == _B_PROGRESS
            and pair["retired"] == _B_RETIRED, "wrong original sibling completion or retirement")
    accepts = pair["accepts"]
    require(type(accepts) is list and len(accepts) == len(record["hits"])
            and all(type(port) is int and 0 < port < 65536 for port in accepts)
            and len(set(accepts)) == len(accepts), "extra or missing witness TCP connection")

    time = record["timeline"]
    require(0 < time["pending"] < time["close"] < time["shortcut"] < time["detached"]
            and time["shortcut"] < time["disconnect"]
            and max(time["disconnect"], time["detached"]) < time["progress"]
            < time["retired"] < time["stop"] < record["owner"]["exited"] <= time["close"] + 5_000_000_000,
            "primary Close did not precede same-binding sibling progress")


def verify(record, log):
    """Require both native pages and compare the ordered host decisions."""
    watch = ("KFRAME", "KPHASE", "KNAV", "KSESSION", "KPAIR", "KSIBLING", "KFAULT", "KSELECT", "KBUILD")
    foreign = ("KREQUEST", "KREQOBS", "KREQSTART", "KSTOP", "KRECOVER", "KREPLACE", "KSTORE")
    require(not any(marker in line for line in log for marker in foreign), "unexpected trial marker")
    trace = [line for line in log if any(marker in line for marker in watch)]
    windows = [line for line in trace if line.startswith("KFRAME window ")]
    require(len(windows) == 4, "expected one parent and child per preview")
    matches = [re.fullmatch(_WINDOW, row) for row in windows]
    require(all(matches), "malformed page or frame identity")
    primary, child, sibling, peer = [match.groups() for match in matches]
    require(primary[0] == child[0] and sibling[0] == peer[0] and primary[0] != sibling[0]
            and [row[2] for row in (primary, child, sibling, peer)] == ["1", "0", "1", "0"]
            and len({row[1] for row in (primary, child, sibling, peer)}) == 4,
            "ambiguous primary and sibling identity")
    release = [window.replace("window", "release") for window in windows]
    gone = "KPAIROBS gone " + json.dumps(
        [record["client"], record["renderer"], record["owner"]["sibling"]]
    )
    # The renderer and network process can report disposal in either order.
    for child_release, parent_release in ((release[1], release[0]), (release[3], release[2])):
        require(trace.count(parent_release) == 1
                and trace.index(child_release) < trace.index(parent_release) < trace.index(gone),
                "missing or misplaced parent wrapper release")
        trace.remove(parent_release)
    eof = f"KPAIROBS eof {record['timeline']['disconnect']}"
    owner = record["owner"]
    sample = json.dumps([record["client"], owner["pid"], record["renderer"], owner["parent"],
                         owner["sibling"], owner["sibling_parent"]])
    survived = "KPAIROBS survived " + sample
    require(trace.count(eof) == 1 and trace.index(release[1]) < trace.index(eof) < trace.index(survived),
            "primary TCP peer EOF outside retirement")
    trace.remove(eof)

    def document(window, frame, start):
        namespace = f"KFRAME namespace {frame}"
        gate = f"KFRAME gate {frame} observed"
        hello = trace.index("KFRAME message 1", trace.index(window))
        require(trace.index(namespace) < hello < trace.index(gate), "misplaced frame hello")
        trace.pop(hello)
        return [start, window, f"KFRAME watch {frame}", namespace,
                f"KPHASE {frame} read interactive ready",
                f"KFRAME read {frame} module code@about:srcdoc:2375:19 {binding._MODULE}",
                f"KPHASE {frame} DOMContentLoaded", f"KPHASE {frame} load", gate]

    expected = [
        "KSESSION key open", "KSELECT 1 OnlyMatch", "KBUILD inspect " + binding.PREPARED_BUILD,
        "KSESSION inspected", "KSESSION key preview", "KSELECT 1 Exact",
        "KBUILD preview " + binding.PREPARED_BUILD, "KSESSION admitted 1",
        "KFRAME init", "KNAV start", windows[0], *document(windows[1], child[1], "KNAV srcdoc"),
        "KBUILD bind-1 " + binding.PREPARED_BUILD, "KSESSION open 1", "KSESSION expired", "KNAV refused",
        "KSIBLING launch", "KSELECT 1 Exact", "KBUILD sibling " + binding.PREPARED_BUILD,
        "KFRAME init", "KNAV sibling", windows[2], *document(windows[3], peer[1], "KNAV srcdoc"),
        "KSIBLING bound", "KPAIR pending A B",
        "KPAIROBS files [(1, 1), (1, 16), (2, 1), (2, 16)]", "KPAIROBS ready " + sample,
        "KSESSION key retire", "KPAIR close A", "KSESSION disconnect 1", "KPAIR stale A prompt port",
        "KPAIR pending B", release[1], "KPAIR detached A", survived,
        f"KPAIROBS progress {record['timeline']['progress']}", "KPAIR progress B", "KPAIR reject B",
        "KSIBLING disconnect", "KPAIR closed B", "KSESSION empty", release[3],
        "KPAIR detached B", "KSESSION stopped", gone,
    ]
    require(trace == expected, "wrong primary or sibling host decision order")

    # The primary keyboard checker verifies the full chord and disconnect.
    # Close itself must also follow the observed Q press.
    key_down, = [i for i, row in enumerate(log)
                 if re.search(r"wl_keyboard#\d+\.key\(\d+, \d+, 16, 1\)$", row)]
    require(log.index("KSESSION key retire") < key_down < log.index("KPAIR close A"),
            "primary Close outside keyboard action")
    launch = log.index("KSIBLING launch")
    a_frames = frames.records(log[:launch]) + release[:2][::-1]
    binding.check(_PROFILE, record["observed"], a_frames)
    # The ordinary first-preview image and keyboard checker owns A's captures.
    # B's one exact-pin selection and build were checked above.
    sibling_selection = log.index("KSELECT 1 Exact", launch)
    sibling_build = log.index("KBUILD sibling " + binding.PREPARED_BUILD, sibling_selection)
    return [line for index, line in enumerate(log) if index not in (sibling_selection, sibling_build)]
