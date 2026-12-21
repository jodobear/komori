"""Check the Rust trial owner's record against the outer supervisor."""
import subprocess
import tempfile
from pathlib import Path


def build():
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "owner"
        subprocess.run(["rustc", "+1.100.1", "--edition=2024", "-Dwarnings",
                        Path(__file__).with_name("owner.rs"), "-o", binary], check=True)
        return binary.read_bytes()


def check(case, record):
    owner = record["owner"]
    suspended = case == "bind-suspend"
    fields = {"pid", "reaped", "exited"}
    if suspended:
        fields.update(("frozen", "resumed"))
    if (type(owner) is not dict or set(owner) != fields or record["adopted"] != []
            or any(type(owner[k]) is not int for k in fields - {"reaped"})):
        raise ValueError("incomplete ownership or supervisor cleanup")
    pid = owner["pid"]
    if pid <= 1 or pid in (record["client"], record["renderer"], record.get("kwin")):
        raise ValueError("wrong owner PID")
    times = record["timeline"]
    stop = times["stop"]
    if not stop < owner["exited"] <= stop + 5_000_000_000:
        raise ValueError("owner exceeded original deadline")
    if suspended and not (times["pending"] < owner["frozen"] <= stop - 500_000_000
                          and stop < owner["resumed"] < owner["exited"]):
        raise ValueError("deadline outside suspension")

    seen = {pid, record["client"], record.get("kwin")}
    if type(owner["reaped"]) is not list or not owner["reaped"]:
        raise ValueError("missing helper exits")
    for child, status in owner["reaped"]:
        if (type(child) is not int or child <= 1 or child in seen or type(status) is not int
                or status != 0 and not (case == "bind-death" and
                                        child == record["renderer"] and status == 143)):
            raise ValueError("unexpected helper exit")
        seen.add(child)
