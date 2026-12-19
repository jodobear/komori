use std::process::Command;
fn main() {
    // Include git refs and explicit archive provenance; never invent a .git directory.
    for path in [
        ".git/HEAD",
        ".git/refs",
        ".git/packed-refs",
        ".uzel-replay.json",
        "src",
        "examples",
        "dev",
        ".github",
        "Cargo.toml",
        "Cargo.lock",
        "build.rs",
    ] {
        println!("cargo:rerun-if-changed={path}");
    }
    println!("cargo:rerun-if-env-changed=CARGO_BUILD_TARGET");
    for script in ["dev/host_binding.py", "dev/desktop_binding.py"] {
        let result = Command::new("python3")
            .arg(script)
            .output()
            .expect("Python binding verifier required");
        assert!(
            result.status.success(),
            "build binding failed: {}",
            String::from_utf8_lossy(&result.stderr)
        );
        for line in String::from_utf8(result.stdout)
            .expect("binding UTF-8")
            .lines()
        {
            println!("cargo:rustc-env={line}");
        }
    }
}
