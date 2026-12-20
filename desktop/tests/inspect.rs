//! CLI and native shell must inspect exactly the same immutable input.
use std::{path::Path, process::Command};
#[test]
fn inspect_offline_without_a_renderer() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
    for (manifest, file, expected, ok) in [
        (
            "valid",
            "index",
            "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8",
            true,
        ),
        ("optional", "index", "shell", true),
        ("valid", "changed", "Bytes", false),
        ("required", "index", "shell", false),
        ("signature", "index", "Signature", false),
    ] {
        let result = Command::new(env!("CARGO_BIN_EXE_koodu"))
            .arg("--inspect")
            .arg(dir.join(format!("{manifest}.json")))
            .arg(dir.join(format!("{file}.html")))
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(if ok { 0 } else { 1 }));
        let text = String::from_utf8(result.stdout).unwrap();
        assert!(text.contains(expected), "{text}");
        assert!(text.contains("No grant"));
        assert!(!text.contains("KOODU_FIRST"));
    }
}
