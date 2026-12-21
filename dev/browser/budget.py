"""Measure one fixed suspension trial in a fresh, externally limited cgroup v2 scope."""
import os
from pathlib import Path
import subprocess
import sys
import time


def run():
    path, = [line[3:] for line in Path("/proc/self/cgroup").read_text().splitlines()
             if line.startswith("0::")]
    group = Path("/sys/fs/cgroup" + path)

    def read(name):
        return (group / name).read_text().strip()

    def events(name):
        return {key: int(value) for key, value in (line.split() for line in read(name).splitlines())}

    def members():
        return {int(pid) for pid in read("cgroup.procs").split()}

    limits = {name: read(name) for name in ("memory.max", "pids.max", "cpu.max")}
    print(group, limits, flush=True)
    if (limits != {"memory.max": "2147483648", "pids.max": "256", "cpu.max": "200000 100000"}
            or members() != {os.getpid()}):
        raise SystemExit("missing private limits")

    names = set()
    command = [sys.executable, "-B", Path(__file__).with_name("trial.py"), "author-suspend", "--replay"]
    with subprocess.Popen(command) as process:
        while process.poll() is None:
            for pid in members():
                try:
                    names.add(Path(f"/proc/{pid}/comm").read_text().strip())
                except (ProcessLookupError, FileNotFoundError):
                    pass  # Short-lived compiler or helper.
            time.sleep(0.02)

    memory = events("memory.events")
    tasks = events("pids.events")
    print("Members observed", sorted(names))
    print("Peak bytes", read("memory.peak"), "peak tasks", read("pids.peak"))
    print(memory, tasks, events("cpu.stat"))
    if process.returncode or members() != {os.getpid()} or any(memory.values()) or any(tasks.values()):
        raise SystemExit("scope check failed")
    if not {"owner", "demo", "bwrap", "WebKitWebProces", "WebKitNetworkPr", "kwin_wayland"} <= names:
        raise SystemExit("missing scope witness")
    print("Bounded suspension trial passed")


if __name__ == "__main__":
    run()
