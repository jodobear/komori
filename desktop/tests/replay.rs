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

impl Recording {
    fn json(&self, address: &str, status: i32) -> serde_json::Value {
        let output = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(["--replay", address])
            .arg(&self.0)
            .arg("--json")
            .env_clear()
            .output()
            .unwrap();
        let stdout = String::from_utf8(output.stdout).unwrap();
        assert_eq!(output.status.code(), Some(status), "{stdout}");
        assert!(output.stderr.is_empty());
        assert!(stdout.ends_with('\n'));
        assert_eq!(stdout.lines().count(), 1);
        assert!(stdout.len() < 128 * 1024);
        for secret in [
            "private.example",
            "KOODU_FIRST",
            self.0.to_str().unwrap(),
            "First script observation",
        ] {
            assert!(!stdout.contains(secret));
        }
        let report: serde_json::Value = serde_json::from_str(&stdout).unwrap();
        assert_eq!(report["version"], 1);
        assert_eq!(report["executed"], false);
        assert_eq!(report["freshness"], "unknown");
        if !address.starts_with("nevent") {
            assert!(!stdout.contains(address));
        }
        assert!(report["action"].is_string());
        report
    }
}

#[test]
fn json_preserves_a_pin_across_hash_and_policy_refusals() {
    let record = Recording::new("json-pin");
    record.add("optional");
    let ok = record.json(&pointer(), 0);
    assert_eq!(ok["stage"], "verified");
    assert_eq!(ok["recorded_events"], 2);
    assert_eq!(ok["selection"], "lowest_id_at_newest_timestamp");
    assert_eq!(ok["manifest"]["event_id"], EVENT_ID);
    assert_eq!(ok["manifest"]["sha256"], HASH);
    assert_eq!(ok["manifest"]["required"], serde_json::json!([]));
    assert_eq!(ok["manifest"]["optional"], serde_json::json!([]));
    let pin = ok["manifest"]["pin"].as_str().unwrap();
    assert!(record.replay(pin, 0).contains(EVENT_ID));
    let pinned = record.json(pin, 0);
    assert_eq!(pinned["manifest"], ok["manifest"]);
    assert_eq!(pinned["selection"], "exact");
    assert_eq!(pinned["artifact_bytes"], HTML.len());
    assert_eq!(pinned["artifact_verified"], true);
    fs::remove_file(record.0.join("events/valid")).unwrap();
    let miss = record.json(pin, 1);
    assert_eq!(miss["stage"], "manifest");
    assert_eq!(miss["reason"], "no_match");
    assert_eq!(miss.get("manifest"), Some(&serde_json::Value::Null));
    let changed = record.json(&pointer(), 0);
    assert_eq!(changed["manifest"]["event_id"], OTHER);
    assert_eq!(
        changed["manifest"]["optional"],
        serde_json::json!(["shell"])
    );
    record.add("required");
    let denied = record.json(&pointer(), 1);
    assert_eq!(denied["stage"], "policy");
    assert_eq!(denied["reason"], "required_unavailable");
    assert_eq!(denied["artifact_verified"], true);
    assert_eq!(denied["manifest"]["required"], serde_json::json!(["shell"]));
    fs::write(record.0.join(HASH), b"changed").unwrap();
    let damaged = record.json(&pointer(), 1);
    assert_eq!(damaged["stage"], "artifact");
    assert_eq!(damaged["reason"], "hash_mismatch");
    assert_eq!(damaged["manifest"], denied["manifest"]);
    assert_eq!(damaged["artifact_verified"], false);
}

#[test]
fn json_distinguishes_unreadable_input_from_an_invalid_winner() {
    let record = Recording::new("json-refusals");
    let malformed = record.json("private.example", 1);
    assert_eq!(malformed["stage"], "address");
    assert!(malformed["recorded_events"].is_null());
    record.add("blank");
    let winner = record.json(&pointer(), 1);
    assert_eq!(winner["stage"], "manifest");
    assert_eq!(winner["reason"], "invalid_description");
    assert_eq!(winner["selection"], "lowest_id_at_newest_timestamp");
    assert!(winner["manifest"].is_null());
    fs::rename(record.0.join("events"), record.0.join("moved")).unwrap();
    let unavailable = record.json(&pointer(), 1);
    assert_eq!(unavailable["stage"], "recording");
    assert!(unavailable["recorded_events"].is_null());
}

#[test]
fn help_and_machine_reports_fail_cleanly_when_output_closes() {
    for args in [
        &["--help"][..],
        &["--replay", "invalid", "missing", "--json"],
    ] {
        let (reader, writer) = std::io::pipe().unwrap();
        drop(reader);
        let result = Command::new(env!("CARGO_BIN_EXE_komori"))
            .args(args)
            .env_clear()
            .stdout(writer)
            .output()
            .unwrap();
        assert_eq!(result.status.code(), Some(1));
        assert!(result.stderr.is_empty());
    }
}
