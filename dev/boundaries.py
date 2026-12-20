"""Frozen U1 dependency boundary. Review any new edge or SDK adoption."""

import json
import tomllib

from host_binding import ROOT, binding, cargo_metadata, native_target, run

PIN = "f128a7309c110a41964d2fb37a8d98ad0851e971"
SOURCE = "https://github.com/jodobear/rustic-applesauce"


def check(package, identity):
    edges = package["dependencies"]
    if sorted(e["name"] for e in edges) != ["applecider", "bitcoin_hashes", "serde", "serde_json"]:
        raise ValueError("unreviewed direct dependency")
    for edge in edges:
        name = edge["name"]
        if (
            edge["kind"]
            or edge["target"]
            or edge["rename"]
            or edge["optional"]
            or not edge["uses_default_features"]
            or edge["features"] != {"serde": ["derive"], "bitcoin_hashes": ["hex"]}.get(name, [])
        ):
            raise ValueError(f"unreviewed edge {name}")
    if (
        any("bin" in target["kind"] for target in package["targets"])
        or package["publish"] != []
    ):
        raise ValueError("unexpected application or publication")
    if (
        identity["sdk"]["sha"] != PIN
        or identity["sdk"]["source"] != f"git+{SOURCE}?rev={PIN}#{PIN}"
        or identity["context"] != {"mode": "git-checkout"}
    ):
        raise ValueError("unexpected SDK selection")


def current():
    if run(["git", "status", "--porcelain"]):
        raise ValueError("clean checkout required")
    manifest = tomllib.loads((ROOT / "Cargo.toml").read_text())
    if manifest["dependencies"]["applecider"] != {"git": SOURCE, "rev": PIN}:
        raise ValueError("changed SDK declaration")
    if manifest["dependencies"]["bitcoin_hashes"] != {"version": "1.2", "features": ["hex"]}:
        raise ValueError("changed hash declaration")
    meta = json.loads(cargo_metadata(native_target()))
    (package,) = [p for p in meta["packages"] if p["id"] == meta["resolve"]["root"]]
    identity = binding()
    check(package, identity)
    return identity


if __name__ == "__main__":
    print("Verified direct dependencies and SDK", current()["sdk"]["sha"])
