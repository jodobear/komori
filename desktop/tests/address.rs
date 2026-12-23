use std::{ffi::OsStr, os::unix::ffi::OsStrExt, process::Command};

#[path = "support/pointers.rs"]
mod pointers;
use pointers::*;

#[test]
fn address_report_escapes_and_bounds_identity_and_omits_hints() {
    let identifier = format!("<&>\n\x1b\u{202e}{}", "x".repeat(200));
    let hint = tlv(1, b"wss://redacted.example");
    let payload = [named(PUBLISHER, identifier.as_bytes()), hint.clone(), hint].concat();
    let pointer = encode("naddr", &payload);
    let result = Command::new(env!("CARGO_BIN_EXE_komori"))
        .args(["--inspect-address", &pointer])
        .env_clear()
        .output()
        .unwrap();
    assert_eq!(result.status.code(), Some(0));
    assert!(result.stderr.is_empty());
    let text = String::from_utf8(result.stdout).unwrap();
    let lines: Vec<_> = text.lines().collect();
    assert_eq!(lines.len(), 7);
    assert_eq!(lines[0], "Unverified address");
    let preview = lines[1].strip_prefix("Requested identifier    ").unwrap();
    assert!(preview.starts_with("\\u{3c}\\u{26}\\u{3e}\\n\\u{1b}\\u{202e}"));
    assert!(preview.ends_with('…'));
    assert!(preview.len() <= 128 + '…'.len_utf8());
    assert_eq!(lines[2], format!("Requested publisher     {PUBLISHER}"));
    assert_eq!(lines[3], "Requested event ID      Absent");
    assert_eq!(lines[4], "Requested kind          35129");
    assert_eq!(lines[5], "Relay hints             2");
    assert!(lines[6].contains("Verify both before use."));
    assert!(!text.contains("redacted.example"));
    assert!(!text.contains(&pointer));
}

#[test]
fn exact_address_report_distinguishes_requested_and_absent_fields() {
    for (extra, publisher, kind) in [
        (vec![], "Absent", "Absent"),
        (
            [author(PUBLISHER), tlv(3, &KIND)].concat(),
            PUBLISHER,
            "35129",
        ),
    ] {
        let pointer = encode("nevent", &[exact(EVENT_ID), extra].concat());
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(["--inspect-address", &pointer])
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(0));
        assert!(result.stderr.is_empty());
        let text = String::from_utf8(result.stdout).unwrap();
        assert!(text.contains("Unverified address"));
        assert!(text.contains(&format!("Requested event ID      {EVENT_ID}")));
        assert!(text.contains(&format!("Requested publisher     {publisher}")));
        assert!(text.contains(&format!("Requested kind          {kind}")));
        assert!(text.contains("Requested identifier    Absent"));
        assert!(text.contains("Relay hints             0"));
    }
}

#[test]
fn address_refusal_gives_reason_and_recovery_without_echoing_input() {
    let duplicate = encode("nevent", &[exact(EVENT_ID), exact(EVENT_ID)].concat());
    for (input, reason) in [
        (OsStr::new(&duplicate), "Duplicate address field 0."),
        (OsStr::from_bytes(b"\xff"), "Expected a UTF-8 address."),
        (OsStr::new("invalid\nprivate-input"), "Invalid Bech32"),
    ] {
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .arg("--inspect-address")
            .arg(input)
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(1));
        assert!(result.stdout.is_empty());
        let text = String::from_utf8(result.stderr).unwrap();
        assert!(text.starts_with("Address refused."));
        assert!(text.contains(reason));
        assert!(text.contains("Copy the original bare naddr or nevent."));
        assert_eq!(text.lines().count(), 1);
        assert!(!text.contains(input.to_string_lossy().as_ref()));
    }
}

#[test]
fn address_argument_count_errors_exit_before_gtk() {
    for args in [
        &["--inspect-address"][..],
        &["--inspect-address", "pointer", "extra"],
        &["--inspect-unknown", "pointer"],
        &["--help", "extra"],
    ] {
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(args)
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(2));
        assert!(result.stdout.is_empty());
        let text = String::from_utf8(result.stderr).unwrap();
        assert!(text.starts_with("Usage:"));
        assert!(text.contains("komori --inspect-address ADDRESS"));
        assert!(!text.contains("GTK"));
    }
}
