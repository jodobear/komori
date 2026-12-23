"""Check fixed bound-frame storage receipts against the native and supervisor traces."""

import json
import re

CASES = ("author-replacement", "author-first")
STORES = ("cookie", "local", "idb", "cache")
DENIED = {"denied-sync", "denied-async"}
NATIVE = r"([0-9a-f]{32}-[12]-[1-4]) ([1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*) ([1-4]) ([1-9][0-9]*)"


def check_nonce(nonce):
    if not re.fullmatch("[0-9a-f]{32}", nonce):
        raise ValueError("invalid storage nonce")


def split(case, output, log):
    outputs, logs, starts = [], [], []
    start = 0
    for index, line in enumerate(output):
        if line.startswith("RESULT "):
            outputs.append(output[start:index + 1])
            start = index + 1
    preamble = []
    for line in log:
        if "KSTORE phase" in line:
            match = re.fullmatch(r"KSTORE phase ([12]) ([1-9][0-9]*)", line)
            if not match or int(match[1]) != len(starts) + 1:
                raise ValueError("invalid storage phase")
            starts.append(int(match[2]))
            logs.append([] if logs else preamble)
        elif logs:
            logs[-1].append(line)
        elif re.search(r"K[A-Z]{2,}", line):
            raise ValueError("observations before storage phase")
        else:
            preamble.append(line)
    expected = 2 if case == "author-first" else 1
    if (len(outputs) != expected or len(logs) != expected
            or any(line.startswith(("STATE ", "PNG ")) for line in output[start:])):
        raise ValueError("missing or extra storage phase")
    return outputs, logs, starts


class SilentCookie(ValueError):
    """The setter returned, but neither read exposed a value."""


class UnprovenStore(ValueError):
    def __init__(self, name, attempt, outcomes):
        super().__init__(f"unproven {name} storage isolation")
        self.attempt = attempt
        self.outcomes = outcomes


def classify_stores(attempt, rows):
    if (not isinstance(rows, list) or len(rows) != len(STORES)
            or any(not isinstance(row, list) or len(row) != 4
                   or any(type(value) is not str for value in row) for row in rows)
            or tuple(row[0] for row in rows) != STORES):
        raise ValueError("missing or swapped store observations")
    outcomes = {}
    for name, before, write, after in rows:
        # DOM cookie and localStorage operations return synchronously.
        denials = {"denied-sync"} if name in ("cookie", "local") else DENIED
        absent = "empty" if name == "cookie" else "absent"
        if before == write == after == "unavailable":
            outcomes[name] = "unavailable"
        elif before in denials and write in denials and after in denials:
            outcomes[name] = "denied"
        elif before == absent and write == "done" and after == f"{attempt}-{name}":
            outcomes[name] = "write-readback"
        elif (name, before, write, after) == ("cookie", "empty", "done", "empty"):
            outcomes[name] = "inconclusive-silent-cookie"
        else:
            outcomes[name] = "invalid"
    return outcomes


def check_stores(attempt, rows):
    outcomes = classify_stores(attempt, rows)
    for name, observation in outcomes.items():
        if observation in ("unavailable", "invalid"):
            raise UnprovenStore(name, attempt, outcomes)
    if outcomes["cookie"] == "inconclusive-silent-cookie":
        raise SilentCookie("unproven cookie storage isolation")


def summarize(nonce, observations):
    """Report adjacent store evidence after lifecycle and restart checks."""
    previous = {}
    for phase, results in enumerate(observations, 1):
        for generation, rows in enumerate(results, 1):
            current = classify_stores(f"{nonce}-{phase}-{generation}", rows)
            # A fresh readback demonstrates that the later read could see a marker.
            yield phase, generation, {
                name: {
                    "observation": observation,
                    "previous_marker": (
                        "absent" if previous.get(name) == observation == "write-readback" else "unproven"
                    ),
                }
                for name, observation in current.items()
            }
            previous = current


def check(case, phase, nonce, record, lines, start):
    check_nonce(nonce)
    if case not in CASES or phase not in ((1, 2) if case == "author-first" else (1,)):
        raise ValueError("unexpected storage trial")
    count = 4 if case == "author-replacement" else 1
    if type(record.get("storage_pid")) is not int or record["storage_pid"] <= 0:
        raise ValueError("missing renderer namespace PID")
    sent = record.get("storage_shortcuts")
    if (not isinstance(sent, list) or len(sent) != count
            or any(type(value) is not int for value in sent)
            or sent[-1] != record["timeline"]["shortcut"]):
        raise ValueError("missing or inconsistent storage shortcuts")
    rows = [(index, line) for index, line in enumerate(lines) if "KSTORE" in line]
    if len(rows) != 3 * count:
        raise ValueError("missing or extra bound storage observations")

    main, = [line.split()[2] for line in lines
             if re.fullmatch(r"KFRAME window [1-9][0-9]* [1-9][0-9]* 1", line)]
    frames = [line.split()[3] for line in lines
              if re.fullmatch(rf"KFRAME window {main} [1-9][0-9]* 0", line)]
    if len(frames) != count or len(set(frames)) != count:
        raise ValueError("wrong storage frame count")
    # demo.check_paint has already checked image order and retry durations.
    # Each Saved duration includes all earlier retries for that image.
    saved = {i: int(line.rsplit(" end_us=", 1)[1]) for i, line in enumerate(lines)
             if line.startswith("KPAINT ") and " Saved " in line}
    # Capture and read observations come from different processes. Require
    # the image before its corresponding file report, then the next key.
    stages = []
    for i, line in enumerate(lines):
        if i in saved:
            stages.append(("paint", line.split()[1].removeprefix("/tmp/").removesuffix(".png").removeprefix("demo-")))
        elif line.startswith("KFILES "):
            stages.append(("files", line.split()[1]))
        elif line.startswith("KSESSION key "):
            stages.append(("key", None))
    expected = []
    for kind, stage in stages:
        if kind == "files":
            expected.extend([("paint", stage), ("files", stage), ("key", None)])
    if stages != expected:
        raise ValueError("storage capture outside its file and input sequence")

    previous_release = -1
    previous_edge, previous_row = start, -1
    results, unproven = [], []
    for generation, frame in enumerate(frames, 1):
        first, result, edge = rows[(generation - 1) * 3:generation * 3]
        begin_match = re.fullmatch(r"KSTORE begin " + NATIVE + r" about:srcdoc null", first[1])
        result_match = re.fullmatch(r"KSTORE result " + NATIVE + r" (.{1,1024})", result[1])
        edge_match = re.fullmatch(rf"KSTORE edge {generation} ([1-9][0-9]*)", edge[1])
        if not begin_match or not result_match or not edge_match:
            raise ValueError("missing origin, observer result or supervisor edge")
        attempt = f"{nonce}-{phase}-{generation}"
        identity = (attempt, str(record["storage_pid"]), main, frame, str(generation))
        if begin_match.groups()[:5] != identity or result_match.groups()[:5] != identity:
            raise ValueError("storage observation has the wrong frame, process or attempt")

        opened = lines.index(f"KSESSION open {generation}")
        pending = lines.index("KSESSION expired" if generation == 1 else "KSESSION stale rejected", opened)
        disconnected = lines.index(f"KSESSION disconnect {generation}")
        release = lines.index(f"KFRAME release {main} {frame} 0")
        key = ("retire" if case == "author-first" or generation == 4
               else "open" if generation == 1 else "reload")
        shortcut = next((line for line in lines[edge[0] + 1:disconnected]
                         if line.startswith("KSESSION key ")), None)
        if not (previous_release < lines.index(f"KFRAME window {main} {frame} 0")
                < lines.index(f"KFRAME gate {frame} observed") < opened < pending
                < first[0] < result[0] < edge[0] < disconnected < release
                and shortcut == f"KSESSION key {key}"):
            raise ValueError("storage observation outside bound lifetime")
        # The supervisor reads the saved image before reporting file reads.
        paint, = [(i, line) for i, line in enumerate(lines)
                  if line.startswith(f"KPAINT /tmp/demo-{generation}.png Saved ")]
        access, = [i for i, line in enumerate(lines) if line.startswith(f"KFILES {generation} ")]
        trigger = lines.index("KDIAG title probe" if case == "author-first"
                              else f"KREPLACE prompt live {generation}")
        if not (pending < trigger < paint[0] < access < edge[0] and first[0] < paint[0]):
            raise ValueError("storage edge outside capture order")
        # Opening another candidate captures its details while the old frame
        # is still bound. Count that time from the shortcut, before release.
        prior = sum(duration for i, duration in saved.items() if previous_row < i < opened)
        if generation == 1:
            # expire() must first revoke the initial 150 ms test prompt.
            prior += 150_000
        elapsed = saved[paint[0]]
        previous_release = release

        begin, end, advance = map(int, (begin_match[6], result_match[6], edge_match[1]))
        dispatched = sent[generation - 1] // 1000
        if not (previous_edge + prior < begin <= end < advance <= dispatched):
            raise ValueError("storage observation outside supervisor interval")
        # A native row written before the trigger predates the entire capture.
        # Later rows can overlap it, including an asynchronous store result.
        earliest_capture = previous_edge + prior + elapsed
        for index, stamp in ((first[0], begin), (result[0], end)):
            if index < paint[0]:
                earliest_capture = max(earliest_capture, stamp + (elapsed if index < trigger else 0))
        if advance < earliest_capture:
            raise ValueError("storage edge before capture could finish")
        if generation == count:
            # The supervisor records Close at the last capture, then emits the
            # edge in microseconds just before sending the retirement key.
            close = record["timeline"]["close"]
            if type(close) is not int or not earliest_capture <= close // 1000 <= advance:
                raise ValueError("Close outside final storage interval")
        previous_edge, previous_row = dispatched, edge[0]
        stores = json.loads(result_match[7])
        try:
            check_stores(attempt, stores)
        except SilentCookie:
            unproven.append((phase, generation))
        results.append(stores)
    return results, unproven


def check_restart(records, starts):
    first, restart = records
    initial, restarted = starts
    first_pids = {first["client"], first["renderer"], first["owner"]["pid"]}
    restart_pids = {restart["client"], restart["renderer"], restart["owner"]["pid"]}
    if (first["kwin"] != restart["kwin"] or first_pids & restart_pids
            or not (initial < first["timeline"]["close"] // 1000
                    < min(first["owner"]["exited"], first["timeline"]["disconnect"]) // 1000
                    <= max(first["owner"]["exited"], first["timeline"]["disconnect"]) // 1000
                    < restarted < restart["timeline"]["close"] // 1000)):
        raise ValueError("restart overlaps prior owner or peer")
