"""Independent expectations for the pending-work replacement trials."""

import ast
import json
import re

import binding

REPAIR = "author-replacement"
READY = "Candidate prepared"
UNPREPARED = "No prepared preview for this event."
A = "871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20 68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd"
B = "146fbedb03603bff82cdebb5167c412ab42181ead591d264ff7df6ca0393cbf0 9dccc293d56c8d53c992895de13565b32d72ddfd5d70d600a75b68cd6ef45d7c"

FILES = {
    "idle": [],
    "inspect": [3, 1, 4, 2],
    "1": [1, 4, 2],
    "candidate": [3, 1, 4],
    "refused-1": [1, 4],
    "refused-2": [1, 4],
    "refused-3": [1, 4],
    "repaired": [3, 1, 4, 2],
    "2": [1, 4, 2],
    "3": [1, 4, 2],
    "4": [1, 4, 2],
}


def stages(case):
    names = list(FILES)
    return names if case == REPAIR else names[:7]


def opened(n):
    if n == 1:
        return ["policy", "open-1", "bind-1", "hold-1", "observed-1"]
    seen = [f"open-{n}", f"bind-{n}"]
    if n == 2:
        seen.append("late-discard-1")
    return seen + [f"fresh-delivery-{n}", f"already-released-{n}", f"observed-{n}"]


def removed(n):
    return [f"invalidate-{n}", f"close-{n}", f"remove-{n}"]


def report(events):
    return "KREPLACE renderer " + json.dumps(events, separators=(",", ":"))


def capture(stage):
    if stage.isdigit():
        return f"demo-{stage}", True, opened(int(stage))
    return stage, stage == "candidate", []


def effects(case):
    inspect = ["KSELECT 2 OnlyMatch", f"KBUILD inspect {binding.PREPARED_BUILD}", f"KPIN candidate {A}"]
    refused = [f"KPIN exact {B}", "KSELECT 2 Exact", f"KREPLACE refused {UNPREPARED}"]

    def opening(n, action):
        prefix = [f"KPIN exact {A}", "KSELECT 2 Exact", f"KBUILD {action} {binding.PREPARED_BUILD}",
                  f"KSESSION admitted {n}"]
        if n == 1:
            prefix += ["KFRAME init", "KNAV start", "main"]
        prefix += ["KNAV srcdoc", "window", "gate", f"KBUILD bind-{n} {binding.PREPARED_BUILD}",
                   f"KSESSION open {n}"]
        prefix += ["KSESSION expired"] if n == 1 else ["KSESSION stale rejected"]
        ready = [f"KREPLACE prompt live {n}", report(opened(n))]
        # Policy and the renderer report use different WebKit messages.
        if n == 1:
            prefix += [(["KNAV refused", *ready], [*ready, "KNAV refused"])]
        else:
            prefix += ready
        return prefix

    def retirement(n, final=False):
        wrapper, receipt, renderer = "release", f"KREPLACE released {n}", report(removed(n))
        return [
            f"KSESSION disconnect {n}", "KSESSION empty" if final else f"KREPLACE revoked {n}",
            # Only the order between the two independently delivered observations may vary.
            ([wrapper, receipt, renderer], [wrapper, renderer, receipt], [renderer, wrapper, receipt]),
            f"KREPLACE retired {n}",
        ]

    steps = {
        "idle": ("open", inspect),
        "inspect": ("preview", opening(1, "preview")),
        "1": ("open", ["KSELECT 2 OnlyMatch", f"KPIN candidate {B}"]),
        "candidate": ("replace", retirement(1) + refused),
        "refused-1": ("retry", refused),
        "refused-2": ("retry", refused),
        "refused-3": ("open", inspect) if case == REPAIR else (
            "retire", ["KSESSION empty", "KREPLACE closed blank", "KSESSION stopped"]
        ),
        "repaired": ("preview", opening(2, "preview")),
        "2": ("reload", retirement(2) + opening(3, "reload")),
        "3": ("reload", retirement(3) + opening(4, "reload")),
        "4": ("retire", retirement(4, final=True) + ["KSESSION stopped"]),
    }
    return [(stage, *steps[stage]) for stage in stages(case)]


def check(case, lines):
    """Require each shortcut, input read, identity and lifetime transition."""
    actual, keys = [], []
    for line in lines:
        match = re.search(r"wl_keyboard#\d+\.key\(\d+, \d+, (\d+), (\d+)\)$", line)
        if match:
            code, state = map(int, match.groups())
            keys.append((code, state))
            if state and code != 29:
                actual.append(code)
        elif line.startswith("KFRAME window "):
            actual.append("main" if line.endswith(" 1") else "window")
        elif line.startswith("KFRAME release ") and line.endswith(" 0"):
            actual.append("release")
        elif line.startswith("KFRAME gate "):
            actual.append("gate")
        elif line == "KFRAME init" or any(marker in line for marker in (
            "KBLANK", "KFILES", "KSELECT", "KBUILD", "KPIN", "KNAV", "KSESSION", "KREPLACE",
        )):
            actual.append(line)
        if "org_kde_kwin_fake_input" in line:
            raise ValueError("GTK connected to test keyboard")

    expected_keys = []
    for stage, key, events in effects(case):
        if stage in ("idle", "inspect"):
            take(actual, f"KBLANK {stage}")
        verify_reads(stage, actual.pop(0) if actual else "")
        take(actual, f"KSESSION key {key}")
        code = {"open": 24, "preview": 28, "replace": 28, "reload": 19, "retry": 19, "retire": 16}[key]
        take(actual, code)
        expected_keys.extend([(29, 1), (code, 1), (code, 0), (29, 0)])
        for event in events:
            if isinstance(event, tuple):
                for pattern in event:
                    if actual[:len(pattern)] == pattern:
                        del actual[:len(pattern)]
                        break
                else:
                    raise ValueError(f"wrong observations at {stage}: {actual[:3]!r}")
            else:
                take(actual, event)
    if actual or keys != expected_keys:
        raise ValueError("extra replacement events or incorrect key edges")


def take(actual, expected):
    if not actual or actual.pop(0) != expected:
        raise ValueError(f"missing or misplaced observation {expected!r}")


def verify_reads(stage, row):
    prefix = f"KFILES {stage} "
    if not row.startswith(prefix):
        raise ValueError(f"missing file reads at {stage}")
    try:
        parsed = ast.literal_eval(row[len(prefix):])
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"malformed file reads at {stage}") from error
    expected = FILES[stage]
    alternate = [4 if path == 1 else 1 if path == 4 else path for path in expected]
    if parsed not in ([(path, mask) for path in order for mask in (1, 16)]
                      for order in (expected, alternate)):
        raise ValueError(f"wrong file reads at {stage}")


def check_labels(text, stage):
    selected, inspected, pending = "Event selected", "Build inspected", "Test prompt pending"
    inspect = [selected, inspected]
    first = inspect + [selected, "Preview admitted", "Generation 1 open", pending,
                       "Test prompt expired", pending, "Navigation denied"]
    candidate = first + [selected, "No prepared build"]
    refused = candidate + ["Generation 1 closed"]
    for _ in range(3):
        refused += [selected, "Replace refused"]
    repair = refused + inspect

    def live(n):
        return [f"Generation {n} open", pending, "Stale prompt rejected"]

    second = repair + [selected, "Preview admitted", *live(2)]
    third = second + ["Generation 2 closed", selected, "Reload admitted", *live(3)]
    histories = {"idle": ["No host events"], "inspect": inspect, "1": first,
                 "candidate": candidate, "refused-1": refused[:-4], "refused-2": refused[:-2],
                 "refused-3": refused, "repaired": repair, "2": second, "3": third,
                 "4": third + ["Generation 3 closed", selected, "Reload admitted", *live(4)]}

    text = re.sub(r"\bFrame *(\d+) *bound\b", r"Frame \1 bound", " ".join(text.split()))
    body, heading, history = text.partition("Host history")
    if not heading or history.strip() != " ".join(histories[stage][-8:]):
        raise ValueError(f"wrong replacement history at {stage}: {text!r}")

    generation = stage if stage.isdigit() else ("1" if stage == "candidate" else None)
    refused_stage = stage.startswith("refused-")
    preview_button = "Replace" if stage == "candidate" else "Preview"
    reload_button = "Retry" if refused_stage else "Reload"
    toolbar = f"Open {preview_button} {reload_button} Close"
    if body.count(toolbar) != 1:
        raise ValueError(f"incorrect replacement controls at {stage}: {text!r}")
    body = body.replace(toolbar, "", 1)
    build = ["napplet-web", "Verified fixture", "SHA-256", "4163", "Publisher 68da9b00a6aaf3d5"]
    if generation is not None:
        required = [*build,
                    "Conformant napplet fixture",
                    f"Frame {generation} bound", "Host test prompt pending"]
        if stage == "candidate":
            active, _, candidate = body.partition("Candidate unprepared")
            if build[-1] not in active or "Event 146fbedb0360" not in candidate:
                raise ValueError("active and inspected identities do not match their panels")
            required.extend(["Candidate unprepared", "Event 146fbedb0360", "Publisher 9dccc293d56c"])
    elif refused_stage:
        required = ["Replace refused", "Preview blank", "No bound document", UNPREPARED]
    elif stage == "idle":
        required = ["Open staged build", "No bound document"]
    else:
        required = [*build, "Ready to preview", READY, "Event 871792cc4026"]
    if any(body.count(word) != 1 for word in [*required, "No grant"]):
        raise ValueError(f"missing replacement labels at {stage}: {text!r}")
    status = ("No code ran", "Replace refused", "Preview blank", "No bound document", "Ready to preview",
              "Candidate unprepared", "Candidate refused", READY, "Host test prompt pending", "Conformant napplet fixture",
              "Open staged build", "Starting preview", "Reloading fixture", "Open refused",
              "Preview refused", "Reload refused", UNPREPARED)
    if any((word in body) != (word in required) for word in status):
        raise ValueError(f"conflicting replacement status at {stage}: {text!r}")
    frames = re.findall(r"\bFrame (\d+) bound\b", body)
    if frames != ([generation] if generation else []):
        raise ValueError(f"incorrect active generation at {stage}: {text!r}")
    for label in [*required, "No grant"]:
        body = body.replace(label, "", 1)
    if any(word in body for word in ("napplet-web", "Verified fixture", "SHA-256", "Publisher", "Event ",
                                     "146fbedb0360", "9dccc293d56c", "871792cc4026", "68da9b00a6aa")):
        raise ValueError(f"unexpected build identity at {stage}")
    if (re.search(r"\b(?:grant\w*|permissions?|approv\w*|authoriz\w*|prompt|"
                  r"(?:frame|generation) *\d+\w*|admitted|navigation denied)\b", body, re.IGNORECASE)
            or re.search(r"\b(?:Open|Close|Preview|Replace|Reload|Retry)\b", body)):
        raise ValueError(f"contradictory replacement decision at {stage}: {text!r}")
