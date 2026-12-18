use std::process::Command;
fn output(args: &[&str]) -> String {
    let result = Command::new("git")
        .args(args)
        .output()
        .expect("git required for revision binding");
    assert!(result.status.success(), "git revision binding failed");
    String::from_utf8(result.stdout)
        .expect("git output UTF-8")
        .trim()
        .into()
}
fn main() {
    println!("cargo:rerun-if-changed=.git/HEAD");
    println!("cargo:rerun-if-changed=.git/packed-refs");
    let branch = Command::new("git")
        .args(["symbolic-ref", "HEAD"])
        .output()
        .expect("git required");
    if branch.status.success() {
        let reference = String::from_utf8(branch.stdout).expect("ref UTF-8");
        println!("cargo:rerun-if-changed=.git/{}", reference.trim());
    }
    let inputs = [
        "src/lib.rs",
        "examples/e5.rs",
        "Cargo.toml",
        "Cargo.lock",
        "dev/run-host.py",
        "build.rs",
    ];
    for input in inputs {
        println!("cargo:rerun-if-changed={input}");
    }
    let mut args = vec!["hash-object"];
    args.extend(inputs);
    println!(
        "cargo:rustc-env=UZEL_INPUTS={}",
        output(&args).replace('\n', ",")
    );
    println!(
        "cargo:rustc-env=UZEL_REVISION={}",
        output(&["rev-parse", "HEAD"])
    );
}
