use super::*;
use bech32::{Bech32m, Fe32, Hrp, primitives::iter::Fe32IterExt};
use komori::admission::{Refusal, VerifiedManifest};
use nostr::nips::nip19::{FromBech32, Nip19Coordinate, Nip19Event};

#[path = "pointers.rs"]
mod pointers;
use pointers::*;

#[test]
fn decode_matches_upstream_identity_and_keeps_opaque_hints_in_wire_order() {
    let first = "wss://one.example";
    let second = "wss://two.example";
    let payload = [
        tlv(1, first.as_bytes()),
        named(PUBLISHER, b" koodu-test "),
        tlv(127, &[0xff]),
        tlv(1, second.as_bytes()),
        tlv(1, first.as_bytes()),
    ]
    .concat();
    let raw = encode("naddr", &payload);
    let reference = Nip19Coordinate::from_bech32(&raw).unwrap();
    let decoded = decode(&raw.to_ascii_uppercase()).unwrap();
    let ManifestTarget::Named {
        publisher,
        identifier,
    } = decoded.target()
    else {
        panic!("expected named address");
    };
    assert_eq!(publisher, PUBLISHER);
    assert_eq!(publisher, reference.coordinate.public_key.to_hex());
    assert_eq!(identifier, " koodu-test ");
    assert_eq!(identifier, reference.coordinate.identifier);
    assert_eq!(decoded.kind(), Some(35129));
    assert_eq!(decoded.hints, [first, second, first]);

    let payload = [
        exact(EVENT_ID),
        author(PUBLISHER),
        tlv(3, &KIND),
        tlv(1, first.as_bytes()),
    ]
    .concat();
    let raw = encode("nevent", &payload);
    let reference = Nip19Event::from_bech32(&raw).unwrap();
    let decoded = decode(&raw).unwrap();
    let ManifestTarget::Exact {
        event_id,
        publisher,
    } = decoded.target()
    else {
        panic!("expected exact pin");
    };
    assert_eq!(event_id, EVENT_ID);
    assert_eq!(event_id, reference.event_id.to_hex());
    assert_eq!(publisher, Some(PUBLISHER));
    assert_eq!(publisher, Some(reference.author.unwrap().to_hex().as_str()));
    assert_eq!(decoded.kind(), Some(35129));
    assert_eq!(decoded.hints, [first]);
    let opaque = [exact(EVENT_ID), tlv(1, b"opaque hint")].concat();
    assert_eq!(
        decode(&encode("nevent", &opaque)).unwrap().hints,
        ["opaque hint"]
    );
}

#[test]
fn reject_malformed_identity_and_tlvs() {
    use DecodeError::*;
    let base = exact(pointers::EVENT_ID);
    for (extra, error) in [
        (vec![128], Truncated),
        (vec![128, 3, 0, 1], Truncated),
        (base.clone(), Duplicate(0)),
        (
            [author(PUBLISHER), author(PUBLISHER)].concat(),
            Duplicate(2),
        ),
        ([tlv(3, &KIND), tlv(3, &KIND)].concat(), Duplicate(3)),
        (tlv(1, &[0xff]), Hint),
        (tlv(2, &[0xff; 31]), Author),
        (tlv(2, &[0xff; 32]), Author),
        (tlv(3, &[0, 1]), Kind),
        (tlv(3, &15129u32.to_be_bytes()), UnsupportedKind),
        (tlv(3, &5129u32.to_be_bytes()), UnsupportedKind),
        (tlv(3, &65536u32.to_be_bytes()), UnsupportedKind),
    ] {
        let raw = encode("nevent", &[base.as_slice(), &extra].concat());
        assert_eq!(decode(&raw).err(), Some(error));
    }
    for payload in [vec![], tlv(0, &[0; 31]), tlv(0, &[0; 33])] {
        assert_eq!(decode(&encode("nevent", &payload)).err(), Some(EventId));
    }
    for identifier in [b"".as_slice(), b" \t", &[0xff]] {
        let raw = encode("naddr", &named(PUBLISHER, identifier));
        assert_eq!(decode(&raw).err(), Some(Identifier));
    }
    let duplicate = [named(PUBLISHER, b"koodu-test"), tlv(0, b"koodu-test")].concat();
    assert_eq!(
        decode(&encode("naddr", &duplicate)).err(),
        Some(Duplicate(0))
    );
    let no_author = [tlv(0, b"koodu-test"), tlv(3, &KIND)].concat();
    assert_eq!(decode(&encode("naddr", &no_author)).err(), Some(Author));
    let no_kind = [tlv(0, b"koodu-test"), author(PUBLISHER)].concat();
    assert_eq!(decode(&encode("naddr", &no_kind)).err(), Some(Kind));
}

#[test]
fn validate_original_checksum_padding_case_and_length() {
    let base = exact(EVENT_ID);
    let raw = encode("nevent", &base);
    let checked = CheckedHrpstring::new::<Bech32>(&raw).unwrap();
    let hrp = checked.hrp();
    let words: Vec<_> = checked.fe32_iter().collect();

    let mut changed = words.clone();
    let last = changed.last_mut().unwrap();
    *last = Fe32::try_from(last.to_u8() | 1).unwrap();
    assert_ne!(changed, words);
    let extra_field = [base.as_slice(), &tlv(128, &[0; 4])].concat();
    let extra_field = encode("nevent", &extra_field);
    assert!(decode(&extra_field).is_ok());
    let extra_field = CheckedHrpstring::new::<Bech32>(&extra_field).unwrap();
    let mut excessive: Vec<_> = extra_field.fe32_iter().collect();
    excessive.push(Fe32::Q);
    for malformed in [changed, excessive] {
        let malformed: String = malformed
            .into_iter()
            .with_checksum::<Bech32>(&hrp)
            .chars()
            .collect();
        assert!(CheckedHrpstring::new::<Bech32>(&malformed).is_ok());
        assert_eq!(decode(&malformed).err(), Some(DecodeError::Padding));
    }

    let mut bad_checksum = raw.clone();
    let dropped = bad_checksum.pop().unwrap();
    bad_checksum.push(if dropped == 'q' { 'p' } else { 'q' });
    for malformed in [
        bad_checksum,
        format!("N{}", &raw[1..]),
        format!("nostr:{raw}"),
        format!("{raw} "),
        bech32::encode::<Bech32m>(Hrp::parse("nevent").unwrap(), &base).unwrap(),
    ] {
        assert_eq!(decode(&malformed).err(), Some(DecodeError::Bech32));
    }
    assert_eq!(
        decode(&encode("npub", &base)).err(),
        Some(DecodeError::Prefix)
    );

    let boundary = encode(
        "nevent",
        &[
            base,
            tlv(128, &[0; 255]),
            tlv(128, &[0; 255]),
            tlv(128, &[0; 81]),
        ]
        .concat(),
    );
    assert_eq!(boundary.len(), 1023);
    assert!(decode(&boundary).is_ok());
    assert_eq!(decode(&(boundary + "q")).err(), Some(DecodeError::TooLong));
}

#[test]
fn decoded_targets_bind_only_matching_signed_manifests() {
    const MANIFEST: &[u8] = include_bytes!("../../../dev/admission/valid.json");
    const OTHER_PUBLISHER: &str =
        "68da9b00a6aaf3d5cf997f3bb802048c41aca5b446328aa2326238318e4ce0dd";
    const OPTIONAL_ID: &str = "ef297d9a85650f31d0d55fe8fcf388f4d2ffc7658d2a8713d4e0e0c922a2cdcd";

    for (prefix, payload, accepted) in [
        ("naddr", named(PUBLISHER, b"koodu-test"), true),
        ("naddr", named(OTHER_PUBLISHER, b"koodu-test"), false),
        ("naddr", named(PUBLISHER, b"koodu-test "), false),
        ("nevent", exact(EVENT_ID), true),
        (
            "nevent",
            [exact(EVENT_ID), author(PUBLISHER)].concat(),
            true,
        ),
        (
            "nevent",
            [exact(EVENT_ID), author(OTHER_PUBLISHER)].concat(),
            false,
        ),
        (
            "nevent",
            [exact(OPTIONAL_ID), author(PUBLISHER)].concat(),
            false,
        ),
    ] {
        let address = decode(&encode(prefix, &payload)).unwrap();
        let result = VerifiedManifest::verify(MANIFEST, address.target());
        if accepted {
            let verified = result.unwrap();
            assert_eq!(verified.publisher(), PUBLISHER);
            assert_eq!(verified.manifest_id(), EVENT_ID);
        } else {
            assert_eq!(result.err(), Some(Refusal::Identity));
        }
    }

    let address = decode(&encode(
        "nevent",
        &[exact(EVENT_ID), author(PUBLISHER)].concat(),
    ))
    .unwrap();
    let bad_signature = include_bytes!("../../../dev/admission/signature.json");
    let event = nostr::event::Event::from_json(bad_signature).unwrap();
    assert_eq!(event.id.to_hex(), EVENT_ID);
    assert_eq!(event.pubkey.to_hex(), PUBLISHER);
    assert_eq!(
        VerifiedManifest::verify(bad_signature, address.target()).err(),
        Some(Refusal::Signature)
    );
}
