//! Versioned CLI rendering of a single offline decision. Never copy the
//! supplied pointer, relay hints, paths, raw event or HTML into the report.
use super::*;
use komori::admission::Refusal;
use serde_json::{Value, json};
use std::process::ExitCode;

pub(crate) fn run(input: &OsStr, directory: &Path) -> ExitCode {
    let outcome = resolve(input.to_str().unwrap_or_default(), directory, || false);
    let (report, code) = render(&outcome);
    crate::output(report, code)
}

fn selection(reason: SelectionReason) -> &'static str {
    match reason {
        SelectionReason::Exact => "exact",
        SelectionReason::OnlyMatch => "only_match",
        SelectionReason::NewestTimestamp => "newest_timestamp",
        SelectionReason::LowestIdAtNewestTimestamp => "lowest_id_at_newest_timestamp",
    }
}

fn refusal(reason: &Refusal) -> &'static str {
    match reason {
        Refusal::ManifestTooLarge => "manifest_too_large",
        Refusal::ArtifactTooLarge => "artifact_too_large",
        Refusal::Encoding => "invalid_encoding",
        Refusal::Manifest => "invalid_manifest",
        Refusal::Signature => "invalid_signature",
        Refusal::Kind => "wrong_kind",
        Refusal::Description => "invalid_description",
        Refusal::Identifier => "invalid_identifier",
        Refusal::Identity => "identity_mismatch",
        Refusal::Hash => "invalid_hash",
        Refusal::Bytes => "hash_mismatch",
        Refusal::Declaration => "invalid_declaration",
        Refusal::Required(_) => "required_unavailable",
    }
}

fn artifact_error(failure: &Failure) -> &'static str {
    match failure {
        Failure::Denied | Failure::Redirect => "not_regular",
        Failure::Unavailable => "unavailable",
        Failure::Truncated | Failure::Excess => "length_changed",
        Failure::Timeout => "timeout",
        Failure::Cancelled => "cancelled",
        Failure::Refused(reason) => refusal(reason),
    }
}

fn render(outcome: &Outcome) -> (Value, ExitCode) {
    let mut report = json!({
        "version": 1, "recorded_events": null, "selection": null, "manifest": null,
        "artifact_verified": false, "artifact_bytes": null,
        "freshness": "unknown", "executed": false,
    });
    let (stage, reason, action) = decision(outcome, &mut report);
    report["stage"] = json!(stage);
    report["reason"] = json!(reason);
    report["action"] = json!(action);
    let code = if outcome.selected().and_then(Selected::eligibility) == Some(Eligibility::Eligible)
    {
        ExitCode::SUCCESS
    } else {
        ExitCode::FAILURE
    };
    (report, code)
}

fn decision(outcome: &Outcome, report: &mut Value) -> (&'static str, &'static str, String) {
    let Ok(decoded) = &outcome.0 else {
        return (
            "address",
            "invalid_address",
            "Use a bare naddr or nevent.".into(),
        );
    };
    let recording = match &decoded.recording {
        Ok(recording) => recording,
        Err(failure) => {
            let code = match failure {
                RecordingFailure::Directory => "unavailable_directory",
                RecordingFailure::Events => "incomplete_events",
                RecordingFailure::Cancelled => "cancelled",
            };
            return ("recording", code, failure.detail().into());
        }
    };
    report["recorded_events"] = json!(recording.count);
    let selected = match &recording.selection {
        Ok(selected) => selected,
        Err(failure) => {
            let code = match failure {
                SelectionFailure::NoMatch => "no_match",
                SelectionFailure::Manifest {
                    reason,
                    refusal: error,
                } => {
                    report["selection"] = json!(selection(*reason));
                    refusal(error)
                }
                SelectionFailure::Pin(_) => "pin_unavailable",
            };
            return ("manifest", code, failure.message().1);
        }
    };
    let manifest = &selected.manifest;
    report["selection"] = json!(selection(selected.reason));
    // The signed manifest bounds both lists to 64 KiB in total. Domain
    // validation permits only ASCII lower-case letters, digits and hyphens.
    report["manifest"] = json!({
        "event_id": manifest.manifest_id(), "publisher": manifest.publisher(),
        "created_at": manifest.created_at(), "sha256": manifest.hash(), "pin": selected.pin,
        "required": manifest.required(), "optional": manifest.optional(),
    });
    let checked = match &selected.artifact {
        Ok(checked) => checked,
        Err(error) => return ("artifact", artifact_error(error), artifact_reason(error)),
    };
    report["artifact_verified"] = json!(true);
    report["artifact_bytes"] = json!(checked.bytes);
    match checked.eligibility {
        Eligibility::Eligible => (
            "verified",
            "verified",
            "Replay manifest.pin to check this exact event again.".into(),
        ),
        Eligibility::RequiredUnavailable => ("policy", "required_unavailable", LAUNCH.into()),
    }
}
