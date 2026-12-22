//! Call the production boundary directly with frozen, independently signed bytes.
use komori::admission::{Build, ManifestTarget, Refusal, VerifiedManifest};

const MANIFEST: &[u8] = include_bytes!("../dev/admission/valid.json");
const HTML: &[u8] = include_bytes!("../dev/admission/index.html");
const CHANGED_HTML: &[u8] = include_bytes!("../dev/admission/changed.html");
const EVENT_ID: &str = "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1";
const PUBLISHER: &str = "dfc115eed56fc7e6ecda002391bcde3ebb47c1adc7cc888b6a0070ca958831b9";
const OTHER_PUBLISHER: &str = "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd";
const HASH: &str = "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8";
const TARGET: ManifestTarget<'static> = ManifestTarget::Named {
    publisher: PUBLISHER,
    identifier: "koodu-test",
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
    let optional = Build::verify(include_bytes!("../dev/admission/optional.json"), HTML).unwrap();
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
    let optional_manifest = include_bytes!("../dev/admission/optional.json");
    let pin = "ef297d9a85650f31d0d55fe8fcf388f4d2ffc7658d2a8713d4e0e0c922a2cdcd";
    for publisher in [None, Some(PUBLISHER)] {
        let target = ManifestTarget::Exact {
            event_id: pin,
            publisher,
        };
        assert_eq!(
            VerifiedManifest::verify(MANIFEST, target).err(),
            Some(Refusal::Identity)
        );
        let manifest = VerifiedManifest::verify(optional_manifest, target).unwrap();
        assert_eq!(manifest.manifest_id(), pin);
        assert_eq!(manifest.hash(), HASH);
        assert_eq!(manifest.created_at(), 1_797_724_800);
        assert_eq!(
            manifest.verify_artifact(HTML).unwrap().optional(),
            ["shell"]
        );
    }
    let target = ManifestTarget::Exact {
        event_id: pin,
        publisher: Some(OTHER_PUBLISHER),
    };
    assert_eq!(
        VerifiedManifest::verify(optional_manifest, target).err(),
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
