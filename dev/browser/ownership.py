"""Check the Rust trial owner's record against the outer supervisor."""
import subprocess
import tempfile
from pathlib import Path

from binding import INTERRUPTED, NO_PREVIEW, RECOVERIES, SHUTDOWNS
from sibling_close import CASE as SIBLING_CLOSE


def build():
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "owner"
        subprocess.run(["rustc", "+1.100.1", "--edition=2024", "-Dwarnings",
                        Path(__file__).with_name("owner.rs"), "-o", binary], check=True)
        return binary.read_bytes()


def check(case, record):
    owner = record["owner"]
    suspended = case in ("bind-suspend", "author-suspend")
    before_preview = case in NO_PREVIEW
    fields = {"pid", "reaped", "exited"}
    if not before_preview:
        fields.update(("parent", "helper"))
    pair_close = case == SIBLING_CLOSE
    paired = case in INTERRUPTED or pair_close
    if paired:
        fields.update(("sibling", "sibling_parent"))
    if suspended:
        fields.update(("frozen", "resumed"))
    if (type(owner) is not dict or set(owner) != fields or record["adopted"] != []
            or (not before_preview and owner["helper"] != "bwrap")
            or any(type(owner[k]) is not int for k in fields - {"reaped", "helper"})):
        raise ValueError("incomplete ownership or supervisor cleanup")
    pid = owner["pid"]
    if pid <= 1 or pid in (record["client"], record["renderer"], record.get("kwin")):
        raise ValueError("wrong owner PID")
    times = record["timeline"]
    stop = times["stop"]
    if not stop < owner["exited"] <= stop + 5_000_000_000:
        raise ValueError("owner exceeded original deadline")
    if not (before_preview or pair_close) and not stop < times["disconnect"] <= stop + 5_000_000_000:
        raise ValueError("late disconnect")
    if before_preview:
        if not 0 < times["close"] < stop or owner["exited"] > times["close"] + 5_000_000_000:
            raise ValueError("owner exceeded Close budget")
    elif case in SHUTDOWNS:
        if not 0 < times["armed"] < stop or owner["exited"] > times["armed"] + 5_000_000_000:
            raise ValueError("owner exceeded armed deadline")
    elif case.startswith("author-") and case not in INTERRUPTED and not pair_close:
        close = times["close"]
        if not (type(close) is int
                and (0 < times["pending"] < close if case in RECOVERIES else 0 < close < times["pending"])
                and max(owner["exited"], times["disconnect"]) <= close + 5_000_000_000):
            raise ValueError("owner exceeded Close budget")
    if suspended and not (times["pending"] < owner["frozen"] <= stop - 500_000_000
                          and stop < owner["resumed"] < owner["exited"]):
        raise ValueError("deadline outside suspension")

    seen = {pid, record["client"], record["renderer"], record.get("kwin")}
    parent = owner.get("parent")
    if not before_preview and parent in seen:
        raise ValueError("unexpected renderer parent")
    if paired:
        peer, helper = owner["sibling"], owner["sibling_parent"]
        if (min(peer, helper) <= 1 or peer == helper
                or {peer, helper} & (seen | {parent})):
            raise ValueError("ambiguous sibling")
        seen.add(peer)
    if case in RECOVERIES:
        old = record["recovery"]
        if (type(old["renderer"]) is not int or old["renderer"] <= 1
                or old["renderer"] in (seen | {parent, old["parent"]})
                or old["parent"] in (seen | {parent})):
            raise ValueError("ambiguous retired renderer")
        seen.add(old["renderer"])
    if type(owner["reaped"]) is not list or (owner["reaped"] == []) != before_preview:
        raise ValueError("unexpected helper count for shutdown phase")
    for child, status in owner["reaped"]:
        expected = 143 if case in ("bind-death", "author-death") and child == parent else 0
        if case in RECOVERIES and child == old["parent"]:
            # The supervisor sends SIGTERM on loss. After a deadline and
            # wrapper release, WebKit terminates its old process with SIGKILL.
            expected = 143 if case == "author-recover-death" else 137
        if (type(child) is not int or child <= 1 or child in seen or type(status) is not int
                or status != expected):
            raise ValueError("unexpected helper exit")
        seen.add(child)
    if (not before_preview and parent not in seen) or (paired and helper not in seen):
        raise ValueError("renderer parent not reaped")
    if case in RECOVERIES and old["parent"] not in seen:
        raise ValueError("retired renderer parent not reaped")
