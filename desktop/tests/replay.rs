//! Exercise the CLI contract with one explicitly selected recording.
use std::{fs, os::unix::fs::symlink, process::Command};

#[path = "support/pointers.rs"]
mod pointers;
use pointers::*;

#[path = "support/recording.rs"]
mod recording;
use recording::{HASH, HTML, OTHER, Recording};

impl Recording {
    fn replay(&self, address: &str, status: i32) -> String {
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(["--replay", address])
            .arg(&self.0)
            .env_clear()
            .output()
            .unwrap();
        let text = String::from_utf8(result.stdout).unwrap();
        assert_eq!(result.status.code(), Some(status), "{text}");
        assert!(result.stderr.is_empty());
        assert!(text.contains("No grant"));
        for secret in ["private.example", "KOODU_FIRST", self.0.to_str().unwrap()] {
            assert!(!text.contains(secret));
        }
        text
    }
}

fn pointer() -> String {
    encode(
        "naddr",
        &[
            named(PUBLISHER, b"koodu-test"),
            tlv(1, b"wss://private.example"),
        ]
        .concat(),
    )
}

#[test]
fn replay_pins_the_selected_event_even_when_another_has_identical_html() {
    let record = Recording::new("pin");
    record.add("optional");
    let report = record.replay(&pointer(), 0);
    for expected in [
        "Offline replay",
        EVENT_ID,
        HASH,
        "Verified build",
        "freshness unknown",
        "Reason         Lowest signed event ID at newest timestamp",
    ] {
        assert!(report.contains(expected));
    }
    let pin = report
        .lines()
        .find_map(|line| line.strip_prefix("Pin "))
        .unwrap()
        .trim();
    assert!(pin.starts_with("nevent1"));
    let pinned = record.replay(pin, 0);
    assert!(pinned.contains(EVENT_ID));
    assert!(pinned.contains("Reason         Matched the exact signed event ID"));
    fs::remove_file(record.0.join("events/valid")).unwrap();
    assert!(record.replay(pin, 1).contains("No matching manifest"));
    let replacement = record.replay(&pointer(), 0);
    assert!(
        replacement.contains(OTHER) && replacement.contains(HASH) && replacement.contains("shell")
    );
    assert!(
        record
            .replay(&encode("nevent", &exact(OTHER)), 0)
            .contains(OTHER)
    );
}

#[test]
fn replay_rechecks_the_artifact_and_refuses_a_link_to_the_correct_bytes() {
    let record = Recording::new("bytes");
    let file = record.0.join(HASH);
    fs::write(&file, include_bytes!("../../dev/admission/changed.html")).unwrap();
    let report = record.replay(&pointer(), 1);
    assert!(
        report.contains(EVENT_ID)
            && report.contains("Artifact refused")
            && report.contains("signed hash")
    );
    fs::write(&file, HTML).unwrap();
    assert!(record.replay(&pointer(), 0).contains("Verified build"));
    fs::rename(&file, record.0.join("other")).unwrap();
    symlink("other", &file).unwrap();
    assert!(record.replay(&pointer(), 1).contains("Artifact refused"));
}

#[test]
fn replay_refuses_incomplete_recordings_without_using_the_valid_sibling() {
    let record = Recording::new("bounds");
    let extra = record.0.join("events/extra");
    fs::write(&extra, vec![b' '; 65537]).unwrap();
    assert!(record.replay(&pointer(), 1).contains("Recording refused"));
    fs::remove_file(&extra).unwrap();
    symlink("valid", &extra).unwrap();
    assert!(record.replay(&pointer(), 1).contains("Recording refused"));
    fs::remove_file(&extra).unwrap();
    for i in 1..16 {
        fs::write(record.0.join(format!("events/{i}")), []).unwrap();
    }
    assert!(record.replay(&pointer(), 0).contains("Verified build"));
    fs::write(&extra, []).unwrap();
    assert!(record.replay(&pointer(), 1).contains("Recording refused"));
}

#[test]
fn missing_required_domains_are_distinct_from_a_hash_failure() {
    let record = Recording::new("required");
    record.add("required");
    let verified = record.replay(&pointer(), 1);
    assert!(verified.contains("Verified artifact. Launch refused."));
    assert!(verified.contains("shell"));
    fs::write(record.0.join(HASH), b"changed").unwrap();
    let refused = record.replay(&pointer(), 1);
    assert!(refused.contains("Artifact refused"));
    assert!(!refused.contains("Verified artifact"));
}

#[test]
fn invalid_winner_stops_before_artifact_and_event_directory_links_are_refused() {
    let record = Recording::new("invalid");
    record.add("blank");
    fs::remove_file(record.0.join(HASH)).unwrap();
    let refused = record.replay(&pointer(), 1);
    assert!(refused.contains("Manifest refused") && !refused.contains("Artifact refused"));
    assert!(refused.contains("Reason         Lowest signed event ID at newest timestamp"));

    let events = record.0.join("events");
    fs::rename(&events, record.0.join("other")).unwrap();
    symlink("other", &events).unwrap();
    assert!(record.replay(&pointer(), 1).contains("Recording refused"));
}

#[test]
fn replay_requires_both_address_and_recording_before_opening_gtk() {
    for args in [
        &["--replay"][..],
        &["--replay", "address"],
        &["--replay", "address", "folder", "extra"],
    ] {
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(args)
            .env_clear()
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(2));
        assert!(String::from_utf8_lossy(&result.stderr).contains("--replay ADDRESS DIRECTORY"));
    }
}
