"""Check tool execution and complete development flags before build work."""
import argparse
import json
import subprocess

TOOLCHAIN = "1.100.1"
NODE_PROBE = """
const {spawnSync} = require('node:child_process');
const result = spawnSync(process.execPath, ['-e', "process.stdout.write('komori-ready')"],
                         {env: {}, encoding: 'utf8', timeout: 5000});
console.log(JSON.stringify({status: result.status,
  error: result.error ? (result.error.code || 'unknown error') : null,
  stdout: result.stdout, stderr: result.stderr}));
"""


def probe(command, advice):
    try:
        result = subprocess.run(command, text=True, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"Environment not ready: {advice} ({type(error).__name__})") from error
    if result.returncode:
        detail = result.stderr.strip()[:2000]
        raise SystemExit(f"Environment not ready: {advice}\n{detail}")
    return result.stdout


def check(mode):
    version = probe(["rustc", "+" + TOOLCHAIN, "--version"],
                    f"make Rust {TOOLCHAIN} available before checking")
    if not version.startswith("rustc " + TOOLCHAIN + " "):
        raise SystemExit(f"Environment not ready: expected Rust {TOOLCHAIN}")
    probe(["cargo", "+" + TOOLCHAIN, "--version"],
          f"make Cargo for Rust {TOOLCHAIN} available before checking")
    if mode in ("desktop", "kehto"):
        advice = "activate GTK 4.12+ development files with complete pkg-config compiler/linker flags"
        probe(["pkg-config", "--atleast-version=4.12", "gtk4"], advice)
        flags = probe(["pkg-config", "--cflags", "--libs", "gtk4", "glib-2.0"], advice)
        if not flags.strip():
            raise SystemExit("Environment not ready: GTK compiler/linker flags are empty")
    if mode == "kehto":
        advice = "Node child execution must work in the approved environment; no comparison has run"
        raw = probe(["node", "-e", NODE_PROBE], advice)
        try:
            result = json.loads(raw)
        except ValueError as error:
            raise SystemExit(f"Environment not ready: {advice}; invalid spawn report") from error
        expected = dict(status=0, error=None, stdout="komori-ready", stderr="")
        if (not isinstance(result, dict) or result != expected
                or type(result.get("status")) is not int):
            raise SystemExit(f"Environment not ready: {advice}; child spawn refused or incomplete")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("native", "desktop", "kehto"))
    args = parser.parse_args()
    check(args.mode)
    print(f"Environment ready: {args.mode}")


if __name__ == "__main__":
    main()
