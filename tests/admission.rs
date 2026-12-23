//! Call the production boundary directly with frozen, independently signed bytes.
use komori::admission::{
    ArtifactAdmission, Build, MANIFEST_LIMIT, ManifestTarget, Refusal, SelectionReason,
    VerifiedManifest,
};

const MANIFEST: &[u8] = include_bytes!("../dev/admission/valid.json");
const OPTIONAL: &[u8] = include_bytes!("../dev/admission/optional.json");
const HTML: &[u8] = include_bytes!("../dev/admission/index.html");
const CHANGED_HTML: &[u8] = include_bytes!("../dev/admission/changed.html");
const EVENT_ID: &str = "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1";
const OPTIONAL_ID: &str = "ef297d9a85650f31d0d55fe8fcf388f4d2ffc7658d2a8713d4e0e0c922a2cdcd";
const PUBLISHER: &str = "dfc115eed56fc7e6ecda002391bcde3ebb47c1adc7cc888b6a0070ca958831b9";
const OTHER_PUBLISHER: &str = "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd";
const HASH: &str = "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8";
const TARGET: ManifestTarget<'static> = ManifestTarget::Named {
    publisher: PUBLISHER,
    identifier: "koodu-test",
};
const OLDER: &[u8] = include_bytes!("../dev/admission/replay/older.json");
const NEWER: &[u8] = include_bytes!("../dev/admission/replay/newer.json");
const NEWER_ID: &str = "b2075fafbb7c0b95d712a99e7e7e59fd73603d1030b66d2fb6673ad47fe90f5a";
const OLDER_ID: &str = "3e802cd2181adc7dd025f13311bb3e7e0ca8020abe56f90505c043721e5ca4da";
const REPLAY_TARGET: ManifestTarget<'static> = ManifestTarget::Named {
    publisher: "119a01fa4dd61fb80c949b393442f3e8503ea907ac2aca683d9a22fd1fb1685a",
    identifier: "replay-test",
};

#[test]
fn admission_errors_propagate_without_exposing_domain_text() {
    fn inspect() -> Result<(), Box<dyn std::error::Error>> {
        Build::verify(b"{}", b"")?;
        Ok(())
    }
    let error = inspect().unwrap_err();
    assert_eq!(error.to_string(), "Expected a single valid event object.");
    assert!(error.source().is_none());
    let error: Box<dyn std::error::Error> =
        Refusal::Required(vec!["private\n\u{1b}[31m".into()]).into();
    assert_eq!(error.to_string(), "Required domains unavailable.");
}

#[test]
fn verified_build_preserves_identity_and_exact_bytes_without_authority() {
    let build = Build::verify(MANIFEST, HTML).unwrap();
    assert_eq!(build.manifest_id(), EVENT_ID);
    assert_eq!(build.publisher(), PUBLISHER);
    assert_eq!(build.identifier(), "koodu-test");
    assert_eq!(build.hash(), HASH);
    assert_eq!(build.artifact(), HTML);
    assert!(build.optional().is_empty());
    let optional = Build::verify(OPTIONAL, HTML).unwrap();
    assert_eq!(optional.optional(), ["shell"]);
    let html = include_bytes!("../dev/admission/independent.html");
    let independent =
        Build::verify(include_bytes!("../dev/admission/independent.json"), html).unwrap();
    assert_eq!(independent.artifact(), html);
    assert_eq!(independent.identifier(), "napplet-web");
}

#[test]
fn reject_bad_signatures_ambiguous_fields_and_missing_domains() {
    use Refusal::*;
    for (raw, expected) in [
        (
            include_bytes!("../dev/admission/signature.json").as_slice(),
            Signature,
        ),
        (
            include_bytes!("../dev/admission/required.json"),
            Required(vec!["shell".into()]),
        ),
        (include_bytes!("../dev/admission/duplicate.json"), Hash),
        (
            include_bytes!("../dev/admission/ambiguous.json"),
            Identifier,
        ),
        (include_bytes!("../dev/admission/blank.json"), Description),
        (include_bytes!("../dev/admission/uppercase.json"), Hash),
        (include_bytes!("../dev/admission/kind.json"), Kind),
        (include_bytes!("../dev/admission/missing.json"), Hash),
        (
            include_bytes!("../dev/admission/malformed.json"),
            Declaration,
        ),
    ] {
        if !matches!(expected, Required(_)) {
            assert_eq!(
                VerifiedManifest::verify(raw, TARGET).err().as_ref(),
                Some(&expected)
            );
        }
        assert_eq!(Build::verify(raw, HTML).err(), Some(expected));
    }
    assert_eq!(Build::verify(MANIFEST, CHANGED_HTML).err(), Some(Bytes));
    assert_eq!(
        Build::verify(MANIFEST, &[HTML, b"\n"].concat()).err(),
        Some(Bytes)
    );
    assert!(Build::verify(b"{}", HTML).is_err());
    assert!(Build::verify(&[MANIFEST, b"{}"].concat(), HTML).is_err());
    let duplicate = format!(
        r#"{{"kind":35129,{}"#,
        &std::str::from_utf8(MANIFEST).unwrap()[1..]
    );
    assert!(Build::verify(duplicate.as_bytes(), HTML).is_err());
}

#[test]
fn local_admission_preserves_refusal_order() {
    let oversized_manifest = vec![0xff; 65_537];
    let oversized_html = vec![0xff; 4_194_305];
    assert_eq!(
        Build::verify(&oversized_manifest, &oversized_html).err(),
        Some(Refusal::ManifestTooLarge)
    );
    assert_eq!(
        Build::verify(b"{}", &oversized_html).err(),
        Some(Refusal::ArtifactTooLarge)
    );
    assert_eq!(Build::verify(b"{}", &[0xff]).err(), Some(Refusal::Encoding));

    for raw in [
        include_bytes!("../dev/admission/required.json").as_slice(),
        include_bytes!("../dev/admission/malformed.json"),
    ] {
        assert_eq!(Build::verify(raw, CHANGED_HTML).err(), Some(Refusal::Bytes));
    }
}

#[test]
fn verified_manifest_matches_literal_named_identity_before_receiving_html() {
    for (publisher, identifier) in [
        (OTHER_PUBLISHER, "koodu-test"),
        (PUBLISHER, "KOODU-test"),
        (PUBLISHER, "koodu-test "),
    ] {
        let target = ManifestTarget::Named {
            publisher,
            identifier,
        };
        assert_eq!(
            VerifiedManifest::verify(MANIFEST, target).err(),
            Some(Refusal::Identity)
        );
    }
    let manifest = VerifiedManifest::verify(MANIFEST, TARGET).unwrap();
    assert_eq!(manifest.manifest_id(), EVENT_ID);
    assert_eq!(manifest.publisher(), PUBLISHER);
    assert_eq!(manifest.identifier(), "koodu-test");
    assert_eq!(manifest.hash(), HASH);
    assert_eq!(manifest.created_at(), 1_797_724_800);
    assert!(manifest.required().is_empty());
    assert!(manifest.optional().is_empty());
    assert_eq!(
        manifest.verify_artifact(CHANGED_HTML).err(),
        Some(Refusal::Bytes)
    );
    assert_eq!(
        manifest.verify_artifact(&[HTML, b"\n"].concat()).err(),
        Some(Refusal::Bytes)
    );
    let build = manifest.verify_artifact(HTML).unwrap();
    assert_eq!(build.manifest_id(), EVENT_ID);
    assert_eq!(build.artifact(), HTML);
}

#[test]
fn exact_pin_distinguishes_signed_events_with_the_same_artifact() {
    for publisher in [None, Some(PUBLISHER)] {
        let target = ManifestTarget::Exact {
            event_id: OPTIONAL_ID,
            publisher,
        };
        assert_eq!(
            VerifiedManifest::verify(MANIFEST, target).err(),
            Some(Refusal::Identity)
        );
        let manifest = VerifiedManifest::verify(OPTIONAL, target).unwrap();
        assert_eq!(manifest.manifest_id(), OPTIONAL_ID);
        assert_eq!(manifest.hash(), HASH);
        assert_eq!(manifest.created_at(), 1_797_724_800);
        assert_eq!(
            manifest.verify_artifact(HTML).unwrap().optional(),
            ["shell"]
        );
    }
    let target = ManifestTarget::Exact {
        event_id: OPTIONAL_ID,
        publisher: Some(OTHER_PUBLISHER),
    };
    assert_eq!(
        VerifiedManifest::verify(OPTIONAL, target).err(),
        Some(Refusal::Identity)
    );
}

#[test]
fn staged_verification_checks_original_lengths_and_required_domains() {
    let mut padded_manifest = MANIFEST.to_vec();
    padded_manifest.resize(65_536, b' ');
    assert!(VerifiedManifest::verify(&padded_manifest, TARGET).is_ok());
    padded_manifest.push(0xff);
    assert_eq!(
        VerifiedManifest::verify(&padded_manifest, TARGET).err(),
        Some(Refusal::ManifestTooLarge)
    );

    let required = include_bytes!("../dev/admission/required.json");
    let manifest = VerifiedManifest::verify(required, TARGET).unwrap();
    assert_eq!(manifest.required(), ["shell"]);
    assert_eq!(
        manifest.verify_artifact(&vec![0xff; 4_194_305]).err(),
        Some(Refusal::ArtifactTooLarge)
    );
    assert_eq!(
        manifest.verify_artifact(&[0xff]).err(),
        Some(Refusal::Encoding)
    );
    assert_eq!(
        manifest.verify_artifact(CHANGED_HTML).err(),
        Some(Refusal::Bytes)
    );
    assert_eq!(
        manifest.verify_artifact(HTML).err(),
        Some(Refusal::Required(vec!["shell".into()]))
    );
}

#[test]
fn admission_observes_checked_bytes_on_required_policy_refusal() {
    let required = include_bytes!("../dev/admission/required.json");
    let manifest = VerifiedManifest::verify(required, TARGET).unwrap();
    assert!(matches!(
        manifest.admit_artifact(CHANGED_HTML),
        Err(Refusal::Bytes)
    ));
    let Ok(ArtifactAdmission::RequiredUnavailable { bytes, required }) =
        manifest.admit_artifact(HTML)
    else {
        panic!("expected checked bytes with unavailable required domains");
    };
    assert_eq!(bytes, 119);
    assert_eq!(required, ["shell"]);

    let optional = VerifiedManifest::verify(OPTIONAL, TARGET).unwrap();
    let Ok(ArtifactAdmission::Eligible(build)) = optional.admit_artifact(HTML) else {
        panic!("expected optional-only build to be eligible");
    };
    assert_eq!(build.manifest_id(), OPTIONAL_ID);
    assert_eq!(build.artifact(), HTML);
    assert_eq!(build.optional(), ["shell"]);
}

#[test]
fn selection_reasons_follow_distinct_eligible_candidates() {
    use SelectionReason::*;

    let exact = ManifestTarget::Exact {
        event_id: OPTIONAL_ID,
        publisher: None,
    };
    for (target, candidates, expected, id) in [
        (exact, [MANIFEST, OPTIONAL], Exact, OPTIONAL_ID),
        (TARGET, [MANIFEST, MANIFEST], OnlyMatch, EVENT_ID),
        (
            TARGET,
            [MANIFEST, OPTIONAL],
            LowestIdAtNewestTimestamp,
            EVENT_ID,
        ),
        (REPLAY_TARGET, [OLDER, NEWER], NewestTimestamp, NEWER_ID),
    ] {
        for order in [candidates, [candidates[1], candidates[0]]] {
            let winner = VerifiedManifest::select_with_reason(target, &order)
                .unwrap()
                .unwrap();
            assert_eq!(winner.reason, expected);
            assert_eq!(winner.manifest.unwrap().manifest_id(), id);
        }
    }

    let blank = include_bytes!("../dev/admission/blank.json");
    let winner = VerifiedManifest::select_with_reason(TARGET, &[MANIFEST, OPTIONAL, blank])
        .unwrap()
        .unwrap();
    assert_eq!(winner.reason, LowestIdAtNewestTimestamp);
    assert_eq!(winner.manifest.err(), Some(Refusal::Description));
}

#[test]
fn named_selection_prefers_newer_time_then_lower_id() {
    for candidates in [[OLDER, NEWER], [NEWER, OLDER]] {
        let selected = VerifiedManifest::select(REPLAY_TARGET, &candidates)
            .unwrap()
            .unwrap();
        assert_eq!(selected.manifest_id(), NEWER_ID);
        assert_eq!(selected.created_at(), 1_797_724_801);
    }

    for candidates in [[OPTIONAL, MANIFEST], [MANIFEST, OPTIONAL]] {
        let selected = VerifiedManifest::select(TARGET, &candidates)
            .unwrap()
            .unwrap();
        assert_eq!(selected.manifest_id(), EVENT_ID);
        assert_eq!(selected.created_at(), 1_797_724_800);
    }
}

#[test]
fn named_selection_refuses_invalid_winner_without_fallback() {
    let blank = include_bytes!("../dev/admission/blank.json");
    assert_eq!(
        VerifiedManifest::select(TARGET, &[MANIFEST, blank]).err(),
        Some(Refusal::Description)
    );
    let required = include_bytes!("../dev/admission/required.json");
    let selected = VerifiedManifest::select(TARGET, &[blank, required])
        .unwrap()
        .unwrap();
    assert_eq!(selected.required(), ["shell"]);

    let mixed = include_bytes!("../dev/admission/replay/mixed.json");
    assert_eq!(
        VerifiedManifest::select(REPLAY_TARGET, &[mixed, NEWER]).err(),
        Some(Refusal::Identifier)
    );
}

#[test]
fn named_selection_skips_malformed_and_unverified_events_before_ranking() {
    let mut modified: serde_json::Value = serde_json::from_slice(NEWER).unwrap();
    let older: serde_json::Value = serde_json::from_slice(OLDER).unwrap();
    modified["sig"] = older["sig"].clone();
    let bad_signature = serde_json::to_vec(&modified).unwrap();
    assert_eq!(
        VerifiedManifest::verify(&bad_signature, REPLAY_TARGET).err(),
        Some(Refusal::Signature)
    );
    let selected = VerifiedManifest::select(REPLAY_TARGET, &[b"{", &bad_signature, OLDER])
        .unwrap()
        .unwrap();
    assert_eq!(selected.manifest_id(), OLDER_ID);
    // An invalid copy must not mask the valid event with the same ID.
    let selected = VerifiedManifest::select(REPLAY_TARGET, &[&bad_signature, NEWER])
        .unwrap()
        .unwrap();
    assert_eq!(selected.manifest_id(), NEWER_ID);
}

#[test]
fn named_selection_filters_kind_publisher_and_literal_identifier() {
    let wrong_kind = include_bytes!("../dev/admission/kind.json");
    assert!(
        VerifiedManifest::select(TARGET, &[wrong_kind])
            .unwrap()
            .is_none()
    );
    for (publisher, identifier) in [(OTHER_PUBLISHER, "koodu-test"), (PUBLISHER, "Koodu-test")] {
        let target = ManifestTarget::Named {
            publisher,
            identifier,
        };
        assert!(
            VerifiedManifest::select(target, &[MANIFEST])
                .unwrap()
                .is_none()
        );
    }
    assert!(VerifiedManifest::select(TARGET, &[]).unwrap().is_none());
}

#[test]
fn exact_selection_preserves_distinct_pins_and_requires_supplied_publisher() {
    for (event_id, publisher, optional) in [
        (EVENT_ID, Some(PUBLISHER), [].as_slice()),
        (OPTIONAL_ID, None, ["shell"].as_slice()),
    ] {
        let target = ManifestTarget::Exact {
            event_id,
            publisher,
        };
        let selected = VerifiedManifest::select(target, &[MANIFEST, OPTIONAL])
            .unwrap()
            .unwrap();
        assert_eq!(selected.manifest_id(), event_id);
        assert_eq!(selected.hash(), HASH);
        assert_eq!(selected.optional(), optional);
    }
    let missing = ManifestTarget::Exact {
        event_id: OPTIONAL_ID,
        publisher: None,
    };
    assert!(
        VerifiedManifest::select(missing, &[MANIFEST])
            .unwrap()
            .is_none()
    );
    let wrong_publisher = ManifestTarget::Exact {
        event_id: OPTIONAL_ID,
        publisher: Some(OTHER_PUBLISHER),
    };
    assert!(
        VerifiedManifest::select(wrong_publisher, &[OPTIONAL])
            .unwrap()
            .is_none()
    );
    let wrong_kind = ManifestTarget::Exact {
        event_id: "7f8c92221ee76f0f84e85bf916e95c8031b8638567d831a18542a6930f16fd9d",
        publisher: Some(PUBLISHER),
    };
    let raw = include_bytes!("../dev/admission/kind.json");
    assert!(
        VerifiedManifest::select(wrong_kind, &[raw])
            .unwrap()
            .is_none()
    );
}

#[test]
fn selection_checks_original_byte_budget_for_every_candidate() {
    // Deserializing to Event discards this extension and hides its wire size.
    let mut event: serde_json::Value = serde_json::from_slice(MANIFEST).unwrap();
    event["extension"] = "".into();
    let remaining = MANIFEST_LIMIT - serde_json::to_vec(&event).unwrap().len();
    event["extension"] = "a".repeat(remaining).into();
    let mut padded = serde_json::to_vec(&event).unwrap();
    assert_eq!(padded.len(), MANIFEST_LIMIT);
    let selected = VerifiedManifest::select(TARGET, &[&padded])
        .unwrap()
        .unwrap();
    assert_eq!(selected.manifest_id(), EVENT_ID);
    padded.push(b' ');
    for oversized in [padded, vec![0xff; MANIFEST_LIMIT + 1]] {
        assert_eq!(
            VerifiedManifest::select(TARGET, &[MANIFEST, &oversized]).err(),
            Some(Refusal::ManifestTooLarge)
        );
    }
}
