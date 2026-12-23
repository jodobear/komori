//! Read one recorded artifact through a route chosen by the host.
use komori::admission::{ARTIFACT_LIMIT, ArtifactAdmission, Refusal, VerifiedManifest};
use std::io::Read;

#[derive(Debug, PartialEq, Eq)]
pub(super) enum Failure {
    Denied,
    Redirect,
    Unavailable,
    Truncated,
    Excess,
    Timeout,
    Cancelled,
    Refused(Refusal),
}

/// The opener receives the signed hash and returns a nonblocking local reader
/// and the length from its metadata. The host checks a single deadline
/// around synchronous operations and before reporting verified bytes.
pub(super) fn fetch<R: Read>(
    manifest: &VerifiedManifest,
    open: impl FnOnce(&str) -> Result<(R, u64), Failure>,
    cancelled: impl Fn() -> bool,
    expired: impl Fn() -> bool,
) -> Result<ArtifactAdmission, Failure> {
    let check = || {
        if cancelled() {
            Err(Failure::Cancelled)
        } else if expired() {
            Err(Failure::Timeout)
        } else {
            Ok(())
        }
    };
    check()?;
    let opened = open(manifest.hash());
    check()?;
    let (mut reader, length) = opened?;
    if length > ARTIFACT_LIMIT as u64 {
        return Err(Failure::Refused(Refusal::ArtifactTooLarge));
    }

    let mut read = |buffer: &mut [u8]| {
        check()?;
        let result = reader.read(buffer);
        check()?;
        result.map_err(|_| Failure::Unavailable)
    };
    let mut bytes = vec![0; length as usize];
    let mut offset = 0;
    while offset < bytes.len() {
        let end = (offset + 8192).min(bytes.len());
        let count = read(&mut bytes[offset..end])?;
        if count == 0 {
            return Err(Failure::Truncated);
        }
        offset += count;
    }
    if read(&mut [0])? != 0 {
        return Err(Failure::Excess);
    }

    drop(reader);
    check()?;
    let result = manifest.admit_artifact(&bytes).map_err(Failure::Refused);
    check()?;
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use komori::admission::ManifestTarget;
    use std::{cell::Cell, io};

    const MANIFEST: &[u8] = include_bytes!("../../../dev/admission/valid.json");
    const HTML: &[u8; 119] = include_bytes!("../../../dev/admission/index.html");
    const CHANGED: &[u8; 119] = include_bytes!("../../../dev/admission/changed.html");
    const EVENT: &str = "eb0e03ae3dc74b24050b989b0ca88ffb6c88e24e9b3b510aaea6f9a6c13602d1";
    const HASH: &str = "a714daf7e639bc250b95c83983bfe84d37692a3a170a36a29905a679cc94bcf8";

    fn manifest() -> VerifiedManifest {
        VerifiedManifest::verify(
            MANIFEST,
            ManifestTarget::Exact {
                event_id: EVENT,
                publisher: None,
            },
        )
        .unwrap()
    }

    #[derive(Default)]
    struct Observed {
        reads: Cell<usize>,
        bytes: Cell<usize>,
        drops: Cell<usize>,
    }

    impl Observed {
        fn open<'a>(&'a self, key: &str, bytes: &'a [u8], length: u64) -> (Source<'a>, u64) {
            assert_eq!(key, HASH);
            (
                Source {
                    observed: self,
                    bytes,
                },
                length,
            )
        }
    }

    struct Source<'a> {
        observed: &'a Observed,
        bytes: &'a [u8],
    }

    impl Read for Source<'_> {
        fn read(&mut self, buffer: &mut [u8]) -> io::Result<usize> {
            let limit = buffer.len().min(64);
            let count = self.bytes.read(&mut buffer[..limit])?;
            self.observed.reads.set(self.observed.reads.get() + 1);
            self.observed.bytes.set(self.observed.bytes.get() + count);
            Ok(count)
        }
    }

    impl Drop for Source<'_> {
        fn drop(&mut self) {
            self.observed.drops.set(self.observed.drops.get() + 1);
        }
    }

    #[test]
    fn verifies_exact_bytes_at_signed_hash() {
        let observed = Observed::default();
        let build = fetch(
            &manifest(),
            |key| Ok(observed.open(key, HTML, 119)),
            || false,
            || false,
        )
        .unwrap();
        let ArtifactAdmission::Eligible(build) = build else {
            panic!("expected preview eligibility");
        };
        assert_eq!(build.manifest_id(), EVENT);
        assert_eq!(build.artifact(), HTML);
        assert_eq!(observed.reads.get(), 3);
        assert_eq!(observed.bytes.get(), 119);
        assert_eq!(observed.drops.get(), 1);
    }

    #[test]
    fn a_redirect_cannot_request_another_source() {
        let result = fetch::<Source<'_>>(
            &manifest(),
            |key| {
                assert_eq!(key, HASH);
                Err(Failure::Redirect)
            },
            || false,
            || false,
        );
        assert_eq!(result.err(), Some(Failure::Redirect));
    }

    #[test]
    fn deadline_during_read_closes_reader_and_discards_bytes() {
        let observed = Observed::default();
        let result = fetch(
            &manifest(),
            |key| Ok(observed.open(key, HTML, 119)),
            || false,
            || observed.reads.get() == 1,
        );
        assert_eq!(result.err(), Some(Failure::Timeout));
        assert_eq!(observed.bytes.get(), 64);
        assert_eq!(observed.drops.get(), 1);
    }

    #[test]
    fn oversized_declaration_closes_before_read() {
        let observed = Observed::default();
        let result = fetch(
            &manifest(),
            |key| Ok(observed.open(key, HTML, 4 * 1024 * 1024 + 1)),
            || false,
            || false,
        );
        assert_eq!(
            result.err(),
            Some(Failure::Refused(Refusal::ArtifactTooLarge))
        );
        assert_eq!(observed.reads.get(), 0);
        assert_eq!(observed.drops.get(), 1);
    }

    #[test]
    fn checks_eof_without_buffering_excess() {
        let excess = [b'x'; 256];
        for (bytes, consumed, expected) in [
            (&HTML[..118], 118, Failure::Truncated),
            (&excess[..], 120, Failure::Excess),
            (&CHANGED[..], 119, Failure::Refused(Refusal::Bytes)),
        ] {
            let observed = Observed::default();
            let result = fetch(
                &manifest(),
                |key| Ok(observed.open(key, bytes, 119)),
                || false,
                || false,
            );
            assert_eq!(result.err(), Some(expected));
            assert_eq!(observed.bytes.get(), consumed);
            assert_eq!(observed.drops.get(), 1);
        }
    }

    #[test]
    fn cancellation_after_first_chunk_closes_before_retry() {
        let manifest = manifest();
        let observed = Observed::default();
        let result = fetch(
            &manifest,
            |key| Ok(observed.open(key, HTML, 119)),
            || observed.reads.get() != 0,
            || false,
        );
        assert_eq!(result.err(), Some(Failure::Cancelled));
        assert_eq!(observed.reads.get(), 1);
        assert_eq!(observed.bytes.get(), 64);
        assert_eq!(observed.drops.get(), 1);

        let retry = fetch(
            &manifest,
            |key| Ok(observed.open(key, HTML, 119)),
            || false,
            || false,
        )
        .unwrap();
        let ArtifactAdmission::Eligible(retry) = retry else {
            panic!("expected preview eligibility on retry");
        };
        assert_eq!(retry.artifact(), HTML);
        assert_eq!(observed.reads.get(), 4);
        assert_eq!(observed.drops.get(), 2);
    }

    #[test]
    fn reader_opened_after_cancellation_closes_without_read() {
        let observed = Observed::default();
        let cancelled = Cell::new(false);
        let result = fetch(
            &manifest(),
            |key| {
                let opened = observed.open(key, HTML, 119);
                cancelled.set(true);
                Ok(opened)
            },
            || cancelled.get(),
            || false,
        );
        assert_eq!(result.err(), Some(Failure::Cancelled));
        assert_eq!(observed.reads.get(), 0);
        assert_eq!(observed.drops.get(), 1);
    }

    #[test]
    fn cancellation_on_close_prevents_late_delivery() {
        let observed = Observed::default();
        let result = fetch(
            &manifest(),
            |key| Ok(observed.open(key, HTML, 119)),
            || observed.drops.get() != 0,
            || false,
        );
        assert_eq!(result.err(), Some(Failure::Cancelled));
        assert_eq!(observed.reads.get(), 3);
        assert_eq!(observed.bytes.get(), 119);
        assert_eq!(observed.drops.get(), 1);
    }

    #[test]
    fn expired_deadline_prevents_open() {
        let result = fetch::<Source<'_>>(
            &manifest(),
            |_| panic!("opened after the deadline"),
            || false,
            || true,
        );
        assert_eq!(result.err(), Some(Failure::Timeout));
    }
}
