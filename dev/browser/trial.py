"""Launch only frozen offline controls, each on a new virtual display."""

import argparse
import binding
import bound_storage
import demo
import containment
import frames
import ownership
import recovery
import replacement
import request_review
import shutdown
import sibling_close
import hashlib
import json
import os
import secrets
import subprocess as sp
import tempfile
import time
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "dev"))
from admission.check import decide
from boundaries import current
from isolated import command

ADMIT = ROOT / "dev/admission"
WEB = ("transport", "nested", "transient")
CASES = (
    "valid",
    "optional",
    "changed",
    "required",
    "ports",
    "death",
    "suspend",
    "quit",
    "close",
    "interrupt",
    *WEB,
)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def exact(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def program(gate, partial):
    source = (HERE / "installation.js").read_text()
    if partial:
        # One locked original survives despite both lock groups being requested.
        source = ("Object.defineProperty(Document.prototype, 'createElementNS', "
                  "{configurable:false, writable:false});\n" + source)
    return ("(() => {\n" + source + "return " + gate.lstrip() + "\n})()").encode()


def launch(case, disable, saved=None, storage=False):
    directory = saved or Path(tempfile.mkdtemp(prefix="komori-browser-"))
    print(directory, flush=True)
    # Prior to opening even the disposable display, validate frozen inputs.
    request = case in request_review.CASES
    paired = case == sibling_close.CASE
    if paired and disable:
        raise ValueError("sibling Close requires observers")
    bound = case in binding.CASES or request or paired
    staged = case.startswith("stage-")
    author = case in binding.AUTHOR or request or paired
    name = "independent" if case in WEB or bound or staged else "valid"
    if case == "guard-shell":
        name = "optional"
    if case in ("optional", "changed", "required"):
        name = case
    verdict = sp.check_output(
        ["python3", "-B", ADMIT / "check.py", name], cwd=ROOT, text=True
    ).strip()
    allow = verdict == "allow"
    if verdict != {"required": "deny shell", "changed": "deny bytes"}.get(
        name, "allow"
    ):
        raise ValueError(verdict)
    html = name if name in ("changed", "independent") else "index"
    artifact = ADMIT / f"{html}.html"
    manifest = ADMIT / ("valid.json" if name == "changed" else name + ".json")
    body = artifact.read_bytes() if allow else b""
    if (
        allow
        and ["x", hashlib.sha256(body).hexdigest()]
        not in json.loads(manifest.read_bytes())["tags"]
    ):
        raise ValueError("artifact changed")

    def keep(name, content):
        if saved:
            if (directory / name).read_bytes() != content:
                raise ValueError(f"changed {name}")
        else:
            (directory / name).write_bytes(content)

    keep("input.html", body)
    guarded = case in containment.CASES
    page = "transport.html" if case in WEB else "lab.html"
    if guarded or bound:
        page = "bind.html" if bound else "guarded.html"
        generator = HERE / ("bind.mjs" if bound else "prepare.mjs")
        if case == "guard-shell":
            page = "shell.html"
            generator = HERE / "shell.mjs"
        if author and (case in binding.PARSER or request or paired):
            prepared = json.loads(sp.check_output(["node", generator], timeout=30))
            plans = json.dumps([prepared] * (4 if case in binding.REPLACEMENTS else 2)).encode()
            gate = (HERE / "author.js").read_text().replace("__PARSER__", "true")
            gate = gate.replace("__MODULE__", "null").replace("__TYPE__", "null")
        elif author:
            generator = HERE / "stage.mjs"
            def prepare(mode):
                return json.loads(sp.check_output(["node", generator, "stage-" + mode], timeout=30))
            first = prepare("ready")
            mode = case.removeprefix("author-")
            second = first if mode in ("ready", "inert") else prepare(mode)
            if first["moduleText"] != second["moduleText"]:
                raise ValueError("module changed across reload")
            plans = json.dumps([first["inert"], second["inert"]]).encode()
            gate = (HERE / "author.js").read_text().replace("__MODULE__", json.dumps(first["moduleText"]))
            gate = gate.replace("__TYPE__", json.dumps("text/plain" if mode == "inert" else "module"))
            gate = gate.replace("__PARSER__", "false")
        if author:
            for name in ("first.js", "second.js"):
                keep(name, program(gate, name == "second.js" and case == "author-partial"))
            if not disable:
                keep("witness.js", program("(" + (HERE / "witness.js").read_text() + ")", False))
        elif staged:
            generator = HERE / "stage.mjs"
        if not author:
            plans = sp.check_output(["node", generator, case], timeout=30)
        if staged:
            parts = json.loads(plans)
            plans = json.dumps([parts["inert"]]).encode()
            gate = (HERE / "stage.js").read_text()
            if gate.count("__MODULE__") != 1:
                raise ValueError("expected one module slot")
            gate = gate.replace("__MODULE__", json.dumps(parts["moduleText"]))
            keep("stage.js", program(gate, case == "stage-partial"))
        keep("plans.json", plans)
    files = [HERE / n for n in ("dbus.conf", "session.py", "kwin.py", "probe.py", page)]
    files.append(directory / "input.html")
    if case in (*binding.RETRIES, *binding.RECOVERIES):
        # Only the native verifier receives the damaged copy. Neither
        # prepared document may contain bytes from a refused build.
        keep("changed.html", body[:-1] + bytes([body[-1] ^ 1]))
        files.append(directory / "changed.html")
    # Debian runtime libraries can be present without their matching GIR packages.
    gir = Path(
        os.environ.get("GI_TYPELIB_PATH", "/usr/lib/x86_64-linux-gnu/girepository-1.0")
    )
    for lib in ("WebKit-6.0", "JavaScriptCore-6.0", "Soup-3.0"):
        path = gir / f"{lib}.typelib"
        files.append(path)
    if guarded or bound:
        files.append(directory / "plans.json")
    if author:
        files.extend([directory / "first.js", directory / "second.js"])
        if case in binding.PARSER or request or paired:
            keep("parser", b"author-parser")
            files.append(directory / "parser")
        if not disable:
            files.append(directory / "witness.js")
    if staged:
        files.append(directory / "stage.js")
    if case == "bind-demo" or author:
        keep("demo", demo.build(ROOT))
        if not saved:
            (directory / "demo").chmod(0o700)
        files.append(directory / "demo")
    if bound:
        keep("owner", ownership.build())
        if not saved:
            (directory / "owner").chmod(0o700)
        files.append(directory / "owner")
    if case in WEB or author or ((guarded or bound) and not disable):
        keep("frames.so", frames.build())
        files.append(directory / "frames.so")
    if case in binding.WORKSPACE or request or paired:
        files.extend([manifest, HERE.parent / "picker.py"])
    if request:
        files.extend([HERE / "request_review.py", HERE / "binding.py"])
    if request and case != request_review.RED:
        keep("request-review", b"isolated host test request")
        files.append(directory / "request-review")
    if case in binding.REPLACEMENTS:
        keep("replacement", b"recording replacement")
        files.extend([directory / "replacement", HERE / "test_replacement.py"])
    if case in binding.RECOVERIES:
        keep("recovery", b"preview recovery")
        files.extend([directory / "recovery", HERE / "test_recovery.py"])
    if case in binding.SINGLE:
        keep("stop-once", b"single stop")
        files.append(directory / "stop-once")
    if storage:
        nonce_path = directory / "storage-nonce"
        nonce = nonce_path.read_text() if saved else secrets.token_hex(16)
        bound_storage.check_nonce(nonce)
        keep(nonce_path.name, nonce.encode())
        files.extend([nonce_path, HERE / "bound_storage.js"])
    if case in (*binding.FULL_WORKSPACE, *binding.REPLACEMENTS):
        substitute = HERE / "substitute.json"
        raw = substitute.read_bytes()
        substitute_event = json.loads(raw)
        original_event = json.loads(manifest.read_bytes())
        if (digest(substitute) != "8aafc9be5fbcc60f60b590aa256e7d1d5ca90a293aa0347e508062b102262210"
                or substitute_event["id"] == original_event["id"]
                or substitute_event["pubkey"] == original_event["pubkey"]
                or decide(raw, body, current()) != "allow"):
            raise ValueError("expected a different valid event for the same HTML")
        files.append(substitute)
    args = command(directory, keep, files, case, disable)
    if storage:
        files.extend([HERE / "bound_storage.py", HERE / "test_bound_storage.py"])
    if case in binding.WORKSPACE or request or paired:
        import picker
        picker.keyboard_display(args, files, directory, keep, 1)
    if request:
        files.append(Path("/usr/libexec/at-spi2-registryd"))
    if author or case == "bind-demo":
        if not request:
            files.append(HERE / "request_review.py")
        if (HERE / "request.rs").is_file():
            files.append(HERE / "request.rs")
    if author or staged:
        files.append(HERE / "installation.js")
    if author:
        files.extend([HERE / "author.js", HERE / "witness.js",
                      Path("/usr/lib/x86_64-linux-gnu/libjavascriptcoregtk-6.0.so.1")])
    if staged:
        files.append(HERE / "stage.js")
    if case == "bind-demo" or author:
        files += [HERE / "demo.rs", HERE / "demo.py", HERE / "workspace.rs", HERE / "history.rs",
                  HERE / "replacement.rs", HERE / "replacement.py", HERE / "trace.rs",
                  HERE / "recovery.rs", HERE / "recovery.py",
                  ROOT / "desktop/src/address.rs", ROOT / "desktop/src/pair.rs",
                  ROOT / "desktop/src/replay/recording.rs", ROOT / "desktop/src/replay/artifact.rs",
                  ROOT / "desktop/Cargo.toml",
                  ROOT / "desktop/Cargo.lock", Path("/usr/bin/tesseract")]
    if guarded or bound:
        files.extend([generator, HERE.parent / "kehto/source.mjs"])
    if bound:
        files.extend([HERE / "owner.rs", HERE / "ownership.py", HERE / "binding.py", HERE / "test_binding.py"])
    if paired:
        files.extend([HERE / "sibling_close.py", HERE / "test_sibling_close.py"])
    if case in binding.SHUTDOWNS:
        files.extend([HERE / "shutdown.py", HERE / "test_shutdown.py"])
    if case == "guard-shell":
        files.append(HERE.parent / "kehto/transport.mjs")
    if guarded:
        files.append(HERE / "containment.py")
    if case in WEB or guarded or bound:
        files.extend([HERE / "frames.c", HERE / "frames.py"])
    files += [
        Path(__file__), HERE / "isolated.py",
        artifact,
        manifest,
        ADMIT / "check.py",
        ROOT / "Cargo.lock",
        Path(os.environ["CARGO_TARGET_DIR"]) / "debug/examples/verify_fixture",
        Path("/usr/lib/x86_64-linux-gnu/libgtk-4.so.1"),
        Path("/usr/bin/kwin_wayland"),
        Path("/usr/bin/python3"),
        Path("/usr/lib/x86_64-linux-gnu/libwebkitgtk-6.0.so.4"),
    ]
    meta = {
        "command": args,
        "binding": current(),
        "verdict": verdict,
        "hashes": {str(p): digest(p) for p in files},
    }
    keep("meta.json", json.dumps(meta, sort_keys=True, indent=2).encode())
    if not saved:
        with (
            (directory / "output").open("wb") as out,
            (directory / "log").open("wb") as log,
        ):
            start = time.time_ns()
            result = sp.run(
                args,
                stdout=out,
                stderr=log,
                timeout=130 if storage and case == "author-first" else 65,
                check=False,
                env={"PATH": "/usr/bin:/bin"},
            )
        keep("times", f"{start} {time.time_ns()}".encode())
        keep("status", str(result.returncode).encode())
    start, end = map(int, (directory / "times").read_text().split())
    if not 0 < start < end or (directory / "status").read_bytes() != b"0":
        raise RuntimeError((directory / "log").read_text()[-1500:])
    hashes = {
        n: digest(directory / n)
        for n in ("meta.json", "output", "log", "times", "status")
    }
    keep("receipt", json.dumps(hashes, sort_keys=True).encode())
    output = (directory / "output").read_text().splitlines()
    log = (directory / "log").read_text().splitlines()
    unproven = []
    if storage:
        outputs, logs, starts = bound_storage.split(case, output, log)
        records = []
        observations = []
        for phase, (stdout, stderr) in enumerate(zip(outputs, logs, strict=True), 1):
            def keep_image(name, content):
                keep(f"phase-{phase}-{name}", content)

            record = verify_run(case, directory.name, body, keep_image, stdout, stderr)
            try:
                rows, gaps = bound_storage.check(case, phase, nonce, record, stderr, starts[phase - 1])
            except bound_storage.UnprovenStore as error:
                print(f"Bound storage rejected attempt {error.attempt} {json.dumps(error.outcomes)}",
                      file=sys.stderr)
                raise
            observations.append(rows)
            unproven.extend(gaps)
            records.append(record)
        if case == "author-first":
            bound_storage.check_restart(records, starts)
        for phase, results in enumerate(observations, 1):
            for generation, rows in enumerate(results, 1):
                print(f"Bound storage phase {phase}, generation {generation} {json.dumps(rows)}")
        for phase, generation, outcomes in bound_storage.summarize(nonce, observations):
            print(f"Bound storage outcomes phase {phase}, generation {generation} {json.dumps(outcomes)}")
    elif case in binding.RECOVERIES:
        outputs, logs, starts = recovery.split(output, log)
        live = verify_run(case, directory.name, body, keep, outputs[0], logs[0])
        empty = verify_run("author-idle", directory.name, body,
                           lambda name, content: keep(f"restart-{name}", content), outputs[1], logs[1])
        recovery.check_restart(live, empty, starts)
    else:
        verify_run(case, directory.name, body, keep, output, log)
    return directory, unproven


def verify_run(case, run, body, keep, output, log):
    bound = case in binding.CASES
    guarded = case in containment.CASES
    author = case in binding.AUTHOR
    if case in request_review.CASES:
        request_review.check_images(case, keep, output, log)
    if case == "bind-demo" or author:
        demo.verify(keep, case, output, log)
    lines = [
        line[7:]
        for line in output
        if line.startswith("RESULT ")
    ]
    records = [json.loads(line) for line in lines]
    if len(records) != 1 or json.dumps(records[0]) != lines[0]:
        raise ValueError("missing or ambiguous observation")
    if (
        records[0]["run"] != run
        or records[0]["input"] != hashlib.sha256(body).hexdigest()
    ):
        raise ValueError("different run or input")
    print(records, flush=True)
    check(case, records[0])
    if case in request_review.CASES:
        request_review.verify(case, records[0], log)
        print("Baseline missing Review confirmed" if case == request_review.RED else "Host request review matched")
        return records[0]
    if case == sibling_close.CASE:
        primary_log = sibling_close.verify(records[0], log)
        demo.verify(keep, "author-first", output, primary_log)
        timeline = records[0]["timeline"]
        demo.check_first_capture(log, timeline["close"], pending=timeline["pending"])
        print("Primary Close and sibling parent-local completion matched")
        return records[0]
    if case == "author-first":
        demo.check_first_capture(log, records[0]["timeline"]["close"])
    if case in binding.RECOVERIES:
        recovery.check(case, records[0], log)
        print(f"Preview recovery matched {case}")
        return records[0]
    if case in binding.SHUTDOWNS:
        shutdown.check(case, records[0], log)
    if guarded or bound:
        lines = log
        if author:
            if case in binding.INTERRUPTED:
                lines = binding.sibling(case, lines)
            if case in binding.PARSER:
                if case in binding.REPLACEMENTS:
                    replacement.check(case, lines)
                else:
                    binding.sessions(case, lines)
            binding.timing(case, lines)
            navigation = frames.records(lines, "KNAV")
            expected = ["KNAV start", "KNAV srcdoc", "KNAV refused", "KNAV srcdoc"]
            if case in binding.NO_PREVIEW:
                expected = []
            elif case in binding.FIRST:
                expected = expected[:3]
            elif case in binding.REPLACEMENTS:
                expected = expected[:3] + (["KNAV srcdoc"] * 3 if case == "author-replacement" else [])
            if navigation != expected:
                raise ValueError("navigation policy observation mismatch")
        checker = binding if bound else containment
        checker.check(case, records[0]["observed"], frames.records(lines))
        print(f"{'Binding' if bound else 'Containment'} fixture matched {case}")
    if case == "bind-overdue":
        challenge_overdue(records[0])
    if case == "ports":
        challenge(records[0])
    if case in WEB:
        challenge_web(case, records[0])
        frames.check(case, frames.records(log))
        print("Native window and wrapper release controls matched")
    if case in ("nested", "transient"):
        print(
            "Counterexample: child context created. Containment open."
        )

    return records[0]


def check(case, record):
    if record["display"] != "koodu-test" or not exact(record["network"], [[1, "lo"]]):
        raise ValueError("wrong display or network")
    if not exact(record["engine"], [2, 54, 3, True, False, False]):
        raise ValueError("unreviewed engine or settings")
    paired = case == sibling_close.CASE
    request = case in request_review.CASES
    author = case in binding.AUTHOR or request or paired
    workspace = case in binding.WORKSPACE or request or paired
    before_preview = case in binding.NO_PREVIEW
    pids = [record["kwin"], record["client"]]
    if not before_preview:
        pids.append(record["renderer"])
    elif record["renderer"] is not None:
        raise ValueError("renderer before preview")
    if any(type(pid) is not int or pid <= 1 for pid in pids) or len(set(pids)) != len(pids):
        raise ValueError("ambiguous process")
    hits = [["/start", None], ["/control", "control=1"]]
    if paired:
        hits.append(["/pending", "control=1"])
    if case in binding.INTERRUPTED or paired:
        hits += [["/sibling", None], ["/control", "control=2"]]
    if case in binding.RECOVERIES:
        hits += [["/pending-old", "control=1"], ["/start", None], ["/control", "control=1"]]
    if case in ("bind-child-load", "bind-child-hello"):
        hits.extend([["/barrier", None], ["/resume", "control=1"]])
    times = record["port_times"]
    bound = case in binding.CASES or request or paired
    if bound or case in containment.CASES:
        if times != []:
            raise ValueError("unexpected port times")
    elif case in WEB:
        check_web(case, record)
    else:
        check_lab(case, record, hits, times)
    if case == "bind-overdue":
        hits.append(["/overdue", "control=1"])
    if not paired:
        hits.append(["/pending", "control=1"])
    if case == "author-death":
        hits.append(["/recover", "control=2"])
    if before_preview:
        hits = []
    if record["hits"] != hits:
        raise ValueError("unexpected network or cookie observations")
    action = case.removeprefix("author-").removeprefix("bind-") if bound else case
    if case in binding.SINGLE:
        action = action.removesuffix("-once")
    samples = {"death": 3, "suspend": 5, "overdue": 6}.get(action, 4)
    if case == "bind-demo" or author:
        profile = dict(record, case="author-first") if paired else record
        demo.resources(profile)
        samples += demo.capture_count(profile["case"])
        if case in binding.SINGLE:
            samples -= 1  # Only one active-window check at shutdown.
        if workspace:
            samples += demo.capture_count(profile["case"])  # check focus again immediately before input
        if case in binding.RECOVERIES:
            samples += 1  # replace one key check with two fault-edge checks
    if not exact(record["focus"], [[[record["client"], True]]] * samples):
        raise ValueError("window ownership")
    if record["case"] != case or record["action"] != (
        action if action in ("close", "interrupt", "death") else "quit"
    ):
        raise ValueError("wrong trial")
    if record["stops"] != ["stop " + record["action"]] * (1 if action == "death" or case in binding.SINGLE else 2):
        raise ValueError("wrong stops")
    timeline = record["timeline"]
    fields = {"stop"} if before_preview else {"pending", "stop", "disconnect"}
    if case == "bind-overdue":
        fields.update(("frozen", "expired", "resumed"))
    if author:
        control = record["control"]
        if type(control) is not int or not 0 < control < 65536 or not exact(record["accepted"], [control]):
            raise ValueError("unexpected TCP contact or missing positive control")
        if paired:
            fields.update(sibling_close.TIMES)
        elif case in binding.SHUTDOWNS:
            fields.update(shutdown.TIMES)
            if case in binding.REPEATED:
                fields.update(shutdown.REPEAT_TIMES)
        elif case not in binding.INTERRUPTED:
            fields.add("close")
        if workspace and case not in binding.SHUTDOWNS:
            fields.update(("shortcut", "retired"))
        demo.resources(profile, "renderer", "web_samples")
    if (
        set(timeline) != fields
        or any(type(t) is not int for t in timeline.values())
        or (times and times[-1] >= timeline["pending"])
        or (not (before_preview or paired) and not 0 < timeline["pending"] < timeline["stop"] < timeline["disconnect"])
    ):
        raise ValueError("work did not span first stop")
    if paired:
        sibling_close.check_record(record)
    if workspace and not paired and case not in binding.SHUTDOWNS:
        ready = timeline["retired"]
        observed = before_preview or (
            timeline["pending"] < timeline["close"] if case in binding.RECOVERIES
            else timeline["shortcut"] < timeline["pending"] < ready
        )
        if not (timeline["close"] < timeline["shortcut"] < ready < timeline["stop"] and observed):
            raise ValueError("shutdown outside workspace retirement order")
    if case == "bind-overdue" and not (0 < timeline["frozen"] <= timeline["expired"] - 500_000_000
                                        and timeline["expired"] <= timeline["resumed"] < timeline["pending"]):
        raise ValueError("deadline outside renderer stop")
    seen = set(pids[:2])
    if bound:
        ownership.check(case, record)
    elif not record["adopted"]:
        raise ValueError("missing helper observations")
    for pid, status in record["adopted"]:
        if type(pid) is not int or pid in seen or type(status) is not int:
            raise ValueError("ambiguous helper")
        seen.add(pid)
        if pid <= 1 or (status and (case != "death" or status != 143)):
            raise ValueError("helper exit")
    if (
        not exact([record["status"], record["children"]], [0, 0])
        or record["pending_disconnected"] is not (not before_preview)
    ):
        raise ValueError("teardown")


def check_lab(case, record, hits, times):
    expected = ["before", "SecurityError"]
    if case not in ("changed", "required"):
        expected.append("KOODU_FIRST")
    expected.append("after")
    messages = record["observed"]["messages"]
    if (
        type(messages) is not list
        or messages.count("connect-src") != 1
        or [x for x in messages if x != "connect-src"] != expected
    ):
        raise ValueError("first script or execution witness missing or unexpected")
    ports = None
    if case == "ports":
        ports = {
            "replies": [[1], [1], [1, 2], [1, 2]],
            "events": [],
            "controls": [
                [i, event] for i in range(4) for event in ("close", "messageerror")
            ],
        }
        hits.extend([[path, "control=1"] for path in ("/armed", "/delayed", "/observed")])
        if (
            len(times) != 3
            or any(type(t) is not int or t <= 0 for t in times)
            or times[1] - times[0] < 500_000_000
            or times[1] >= times[2]
            or times[2] - times[0] < 3_000_000_000
        ):
            raise ValueError("incomplete port observation interval")
    elif times != []:
        raise ValueError("unexpected port times")
    if not exact(record["observed"]["result"], ports):
        raise ValueError("port behavior or listeners changed")


def check_web(case, record):
    nested = case == "nested"
    expected = {
        "parentPolicy": ["frame-src"],
        "hostStorage": "present",
        "loads": 1,
        "hello": [["null", True, "napplet.hello", 1]],
        "reply": {
            "first": True,
            "domains": [],
            "nostr": False,
            "rtc": False,
            "storage": "SecurityError",
            "policy": ["connect-src"],
            "heading": "Conformant napplet fixture",
        },
        "contexts": int(nested),
        "actions": ["reject-child" if nested else "complete", "close", "remove"],
        "connected": False,
    }
    if record["port_times"] != [] or not exact(record["observed"], expected):
        raise ValueError("transport or containment observation mismatch")


def challenge_web(case, record):
    observation = record["observed"]
    for change in (
        {"parentPolicy": []},
        {"hello": [["null", False, "napplet.hello", 1]]},
        {"hello": observation["hello"] * 2},
        {"reply": None},
        {"reply": dict(observation["reply"], rtc=True)},
        {"reply": dict(observation["reply"], storage="present")},
        {"contexts": 1 - observation["contexts"]},
        {"actions": [observation["actions"][0], "remove"]},
        {"connected": True},
    ):
        try:
            check(case, dict(record, observed=dict(observation, **change)))
        except ValueError as error:
            if str(error) != "transport or containment observation mismatch":
                raise
        else:
            raise AssertionError(f"accepted altered observation {change}")
    try:
        check(case, dict(record, hits=record["hits"] + [["/forbidden", None]]))
    except ValueError as error:
        if str(error) != "unexpected network or cookie observations":
            raise
    else:
        raise AssertionError("accepted forbidden GET")
    check(case, record)
    print("10 altered records rejected, intact web trial restored")


def challenge_overdue(record):
    times = record["timeline"]
    for change in (dict(expired=times["frozen"] + 499_999_999),
                   dict(resumed=times["expired"] - 1), dict(resumed=times["pending"])):
        try:
            check("bind-overdue", dict(record, timeline=dict(times, **change)))
        except ValueError as error:
            if str(error) != "deadline outside renderer stop":
                raise
        else:
            raise AssertionError("accepted invalid deadline")
    print("Rejected short deadline, early resume and resume at pending request")


def challenge(record):
    """Replay formerly accepted contradictions against a real capture."""
    from copy import deepcopy

    for field, replacement in (
        ("status", None),
        ("children", None),
        ("renderer", None),
        ("adopted", []),
        ("adopted", record["adopted"] * 2),
        ("adopted", [[record["client"], 0]]),
        ("engine", [99, 54, 3, True, False, False]),
        (
            "timeline",
            dict(record["timeline"], disconnect=record["timeline"]["stop"] - 1),
        ),
        ("port_times", [10, 500_000_010, 600_000_010]),
        ("port_times", [10, 80_000_010, 3_000_000_010]),
        ("port_times", [10, 4_000_000_010, 3_000_000_010]),
        (
            "port_times",
            [record["timeline"]["disconnect"] + n for n in (1, 600_000_000, 4_000_000_000)],
        ),
        (
            "observed",
            dict(
                record["observed"],
                messages=dict.fromkeys(record["observed"]["messages"]),
            ),
        ),
    ):
        try:
            check("ports", dict(record, **{field: replacement}))
        except ValueError:
            continue
        raise AssertionError(f"accepted invalid {field}")
    copy = deepcopy(record)
    copy["observed"]["result"]["controls"] = []
    try:
        check("ports", copy)
    except ValueError as error:
        if str(error) != "port behavior or listeners changed":
            raise
    else:
        raise AssertionError("missing listener controls")
    check("ports", record)
    print("14 altered records rejected, intact port trial restored")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    selection = {"all": CASES, "containment": containment.CASES, "binding": binding.BINDING,
                 "author": binding.AUTHOR, "workspace": binding.WORKSPACE,
                 "author-shutdown": binding.SHUTDOWNS, "author-recovery": binding.RECOVERIES}
    parser.add_argument("case", choices=CASES + containment.CASES + binding.CASES + request_review.CASES + (sibling_close.CASE,) + tuple(selection))
    parser.add_argument("--disable-observer", action="store_true")
    parser.add_argument("--bound-storage", action="store_true",
                        help="observe stores in bound frames during replacement or immediate Close and restart")
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--replay", action="store_true",
                        help="verify the saved evidence immediately after each launch")
    options = parser.parse_args()
    if options.case in request_review.CASES and options.disable_observer:
        parser.error("request review requires observers")
    if options.case == sibling_close.CASE and options.disable_observer:
        parser.error("sibling Close requires observers")
    if options.bound_storage and (options.case not in bound_storage.CASES or options.disable_observer):
        parser.error("bound storage requires author-replacement or author-first with observers")
    if options.verify and (options.case in selection or options.disable_observer):
        parser.error("verify one enabled case at a time")
    if options.replay and (options.verify or options.disable_observer):
        parser.error("replay needs a fresh launch with observers")
    cases = selection.get(options.case, [options.case])
    if not cases or len(set(cases)) != len(cases):
        parser.error("empty or duplicate selection")
    for name in cases:
        directory, gaps = launch(name, options.disable_observer, options.verify, options.bound_storage)
        if options.replay:
            _, replayed = launch(name, False, directory, options.bound_storage)
            if gaps != replayed:
                raise ValueError("changed cookie observations during replay")
            print(f"Replayed {name} in {directory}", flush=True)
        if gaps:
            print(f"Cookie isolation unproven at (phase, generation) {gaps}. "
                  "The setter returned but both reads were empty.", file=sys.stderr)
            raise SystemExit(3)
