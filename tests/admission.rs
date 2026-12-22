//! Call the production boundary directly with frozen, independently signed bytes.
use komori::admission::{Build, Refusal};

const MANIFEST: &[u8] = include_bytes!("../dev/admission/valid.json");
const HTML: &[u8] = include_bytes!("../dev/admission/index.html");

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
    assert_eq!(
        build.manifest_id(),
        "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1"
    );
    assert_eq!(
        build.publisher(),
        "dfc115eed56fc7e6ecda002391bcde3ebb47c1adc7cc888b6a0070ca958831b9"
    );
    assert_eq!(build.identifier(), "koodu-test");
    assert_eq!(
        build.hash(),
        "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8"
    );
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
        assert_eq!(Build::verify(raw, HTML).err(), Some(expected));
    }
    assert_eq!(
        Build::verify(MANIFEST, include_bytes!("../dev/admission/changed.html")).err(),
        Some(Bytes)
    );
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
