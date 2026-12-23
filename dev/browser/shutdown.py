"""Correlate pending work, native shutdown, and isolated process exit."""
import json
import re

BUDGET = 5_000_000_000
TIMES = {"inspected", "armed", "dispatched", "ack", "retired"}
REPEAT_TIMES = {"repeat", "stop_again", "dispatched_again", "ack_again"}


def repeat_budget(rows, times, owner, pid):
    repeat, = [line for line in rows if line.startswith("KSTOP owner repeat ")]
    match = re.fullmatch(r"KSTOP owner repeat (\d+) (\d+) (\d+) (\d+)", repeat)
    if not match:
        raise ValueError("missing owner deadline on repeat")
    observed_owner, elapsed, remaining, at = map(int, match.groups())
    # The owner started its timer after inspection, before the armed reply.
    # It sampled the remaining budget between the first ack and repeat reply.
    if (observed_owner != pid or at != times["repeat"]
            or not times["ack"] - times["armed"] <= elapsed <= at - times["inspected"]
            or not 0 < remaining < BUDGET or elapsed + remaining != BUDGET
            or owner["exited"] > at + remaining):
        raise ValueError("inconsistent owner deadline")

    return repeat


def check(case, record, log):
    action = case.removeprefix("author-").removesuffix("-once")
    attempts = 1 if case.endswith("-once") else 2
    owner = record["owner"]
    pid, client = owner["pid"], record["client"]
    if record["shutdown_targets"] != [[client, pid]] * attempts:
        raise ValueError("wrong shutdown target or parent")
    times = record["timeline"]
    chain = ["pending", "inspected", "armed", "stop", "dispatched", "ack"]
    if attempts == 2:
        chain.extend(("repeat", "stop_again", "dispatched_again", "ack_again"))
    ordered = [0, *(times[key] for key in chain), times["retired"], owner["exited"]]
    last_stop = times["stop_again" if attempts == 2 else "stop"]
    if (any(a >= b for a, b in zip(ordered, ordered[1:]))
            or not last_stop < times["disconnect"] < owner["exited"]
            or owner["exited"] > times["armed"] + BUDGET):
        raise ValueError("shutdown events outside the original deadline")

    rows = [line for line in log if line.startswith("KSTOP ")]
    expected = [
        f"KSTOP peer-pending {times['pending']}",
        "KSTOP inspected",
        f"KSTOP inspection-seen {times['inspected']}",
        f"KSTOP owner armed {pid} {BUDGET} {times['armed']}",
    ]
    intents, acknowledgements = [], []
    for attempt in range(1, attempts + 1):
        suffix = "" if attempt == 1 else "_again"
        intent = f"KSTOP intent {action} {attempt} {client} {pid} {times['stop' + suffix]}"
        dispatch = f"KSTOP dispatched {action} {attempt} {times['dispatched' + suffix]}"
        ack = f"KSTOP ack {action} {attempt}"
        seen = f"KSTOP seen {action} {attempt} {times['ack' + suffix]}"
        # The supervisor can finish dispatch before or after the native ack.
        if not log.index(intent) < log.index(dispatch) < log.index(seen):
            raise ValueError("dispatch outside shutdown")
        rows.remove(dispatch)
        if attempt == 1:
            expected.extend((intent, f"KSTOP live {action}", f"KSTOP stale {action}"))
        else:
            expected.extend((repeat_budget(rows, times, owner, pid), intent))
        expected.extend((ack, seen))
        intents.append(intent)
        acknowledgements.append(ack)

    exited = f"KSTOP owner-exit {pid} {owner['exited']} 0"
    peer = f"KSTOP peer-disconnect {times['disconnect']}"
    if not log.index(acknowledgements[-1]) < log.index(peer) < log.index(exited):
        raise ValueError("peer disconnect outside shutdown")
    rows.remove(peer)
    expected.extend((f"KSTOP retired {times['retired']}", exited,
                     f"KSTOP owner-reaped {json.dumps(owner['reaped'])}"))
    if rows != expected:
        raise ValueError("missing or unordered shutdown observations")
    # The renderer starts the request after the first prompt expires. The
    # supervisor waits for both the request and the completed preview.
    def position(prefix):
        index, = [i for i, line in enumerate(log) if line.startswith(prefix)]
        return index

    expired = position("KSESSION expired")
    inspected = log.index("KSTOP inspected")
    if not (position("KSESSION admitted 1") < position("KSESSION open 1") < expired
            < position("KPAINT /tmp/demo-1.png Saved ") < position("KFILES 1 ") < inspected
            and expired < log.index(expected[0]) < inspected):
        raise ValueError("shutdown inspection outside live preview")
    disconnect, = [i for i, line in enumerate(log) if line.startswith("KSESSION disconnect ")]
    if not log.index(f"KSTOP live {action}") < disconnect < log.index(f"KSTOP stale {action}"):
        raise ValueError("host disconnected outside cancellation")
    # Frame identity is checked separately by binding.check. The child
    # release notifies GTK, which can then dispose of the main view.
    child, main = [i for i, line in enumerate(log) if line.startswith("KFRAME release ")]
    stopped, = [i for i, line in enumerate(log) if line == "KSESSION stopped"]
    if not (disconnect < child < log.index(f"KSTOP retired {times['retired']}")
            and max(child, log.index(acknowledgements[-1])) < stopped < main < log.index(exited)):
        raise ValueError("wrapper release outside shutdown")

    if action == "close":
        event = r"xdg_toplevel#\d+\.close\(\)$"
    elif action == "quit":
        event = r"wl_keyboard#\d+\.key\(\d+, \d+, 16, 1\)$"
    else:
        event = None
    if event is not None:
        deliveries = [i for i, line in enumerate(log) if re.search(event, line)]
        responses = [f"KSTOP live {action}", *acknowledgements[1:]]
        if len(deliveries) != attempts or any(
            not log.index(intent) < received < log.index(native)
            for intent, received, native in zip(intents, deliveries, responses, strict=True)
        ):
            raise ValueError("missing Wayland delivery before GTK response")
