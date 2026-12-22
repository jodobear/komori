use std::{path::Path, process::Command};

#[test]
fn refuse_non_regular_files_without_disclosing_their_paths() {
    let html = Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission/index.html");
    for path in [
        "/dev/null",
        "/proc/self/exe",
        "/tmp",
        "/komori-private-missing-input",
    ] {
        let output = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(["--inspect", path])
            .arg(&html)
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(output.status.code(), Some(1));
        let report = String::from_utf8(output.stdout).unwrap();
        assert!(report.contains("File unavailable"));
        assert!(report.contains("No grant"));
        assert!(!report.contains(path));
        assert!(output.stderr.is_empty());
    }
}
