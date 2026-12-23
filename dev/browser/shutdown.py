"""Correlate pending work, native shutdown, and isolated process exit."""
import json
import re

BUDGET = 5_000_000_000
TIMES = {"inspected", "armed", "dispatched", "ack", "repeat", "stop_again",
         "dispatched_again", "ack_again", "retired"}


def check(case, record, log):
    action = case.removeprefix("author-")
    owner = record["owner"]
    pid, client = owner["pid"], record["client"]
    if record["shutdown_targets"] != [[client, pid], [client, pid]]:
        raise ValueError("wrong shutdown target or parent")
    times = record["timeline"]
    chain = ("pending", "inspected", "armed", "stop", "dispatched", "ack", "repeat",
             "stop_again", "dispatched_again", "ack_again", "retired")
    ordered = [0, *(times[key] for key in chain), owner["exited"]]
    if (any(a >= b for a, b in zip(ordered, ordered[1:]))
            or not times["stop_again"] < times["disconnect"] < owner["exited"]
            or owner["exited"] > times["armed"] + BUDGET):
        raise ValueError("shutdown events outside the original deadline")

    rows = [line for line in log if line.startswith("KSTOP ")]
    repeat, = [line for line in rows if line.startswith("KSTOP owner repeat ")]
    match = re.fullmatch(r"KSTOP owner repeat (\d+) (\d+) (\d+) (\d+)", repeat)
    if not match:
        raise ValueError("missing owner deadline on repeat")
    observed_owner, elapsed, remaining, at = map(int, match.groups())
    if (observed_owner != pid or at != times["repeat"]
            or elapsed < times["ack"] - times["armed"]
            or not 0 < remaining < BUDGET or elapsed + remaining != BUDGET):
        raise ValueError("owner renewed the deadline")

    # These witnesses may run before or after GTK's acknowledgement. Each
    # must occur once in its own request window.
    asynchronous = [f"KSTOP dispatched {action} 1 {times['dispatched']}",
                    f"KSTOP dispatched {action} 2 {times['dispatched_again']}",
                    f"KSTOP peer-disconnect {times['disconnect']}"]
    for line in asynchronous:
        rows.remove(line)
    first = f"KSTOP intent {action} 1 {client} {pid} {times['stop']}"
    second = f"KSTOP intent {action} 2 {client} {pid} {times['stop_again']}"
    ack = [f"KSTOP ack {action} {attempt}" for attempt in (1, 2)]
    seen = [f"KSTOP seen {action} {attempt} {times[key]}"
            for attempt, key in ((1, "ack"), (2, "ack_again"))]
    exited = f"KSTOP owner-exit {pid} {owner['exited']} 0"
    if rows != [
        f"KSTOP peer-pending {times['pending']}",
        "KSTOP inspected",
        f"KSTOP inspection-seen {times['inspected']}",
        f"KSTOP owner armed {pid} {BUDGET} {times['armed']}",
        first,
        f"KSTOP live {action}",
        f"KSTOP stale {action}",
        ack[0],
        seen[0],
        repeat,
        second,
        ack[1],
        seen[1],
        f"KSTOP retired {times['retired']}",
        exited,
        f"KSTOP owner-reaped {json.dumps(owner['reaped'])}",
    ]:
        raise ValueError("missing or unordered shutdown observations")

    for start, dispatch, finish in ((first, asynchronous[0], seen[0]),
                                    (second, asynchronous[1], seen[1]),
                                    (ack[1], asynchronous[2], exited)):
        if not log.index(start) < log.index(dispatch) < log.index(finish):
            raise ValueError("dispatch or disconnect outside shutdown")
    disconnect, = [i for i, line in enumerate(log) if line.startswith("KSESSION disconnect ")]
    if not log.index(f"KSTOP live {action}") < disconnect < log.index(f"KSTOP stale {action}"):
        raise ValueError("host disconnected outside cancellation")

    if action == "close":
        event = r"xdg_toplevel#\d+\.close\(\)$"
    elif action == "quit":
        event = r"wl_keyboard#\d+\.key\(\d+, \d+, 16, 1\)$"
    else:
        event = None
    if event is not None:
        deliveries = [i for i, line in enumerate(log) if re.search(event, line)]
        if len(deliveries) != 2 or any(
            not log.index(intent) < received < log.index(native)
            for intent, received, native in zip((first, second), deliveries, ack)
        ):
            raise ValueError("missing Wayland delivery before GTK acknowledgement")
