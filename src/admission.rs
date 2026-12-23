//! Offline verification of signed kind 35129 manifests and exact HTML bytes.
//! A verified build carries provenance only. Launch and grants remain host decisions.

use applecider::{
    Event,
    event::{VerifiedEvent, candidate_wins},
};
use bitcoin_hashes::Sha256;

const MANIFEST_KIND: u64 = 35129;

/// Maximum wire size of the signed event, including extensions.
pub const MANIFEST_LIMIT: usize = 64 * 1024;
/// Maximum byte length of the original HTML file.
pub const ARTIFACT_LIMIT: usize = 4 * 1024 * 1024;

/// Local refusal reason. Treat domain names as untrusted text.
#[derive(Debug, PartialEq, Eq)]
pub enum Refusal {
    ManifestTooLarge,
    ArtifactTooLarge,
    Encoding,
    Manifest,
    Signature,
    Kind,
    Description,
    Identifier,
    Identity,
    Hash,
    Bytes,
    Declaration,
    Required(Vec<String>),
}

// Domain names remain available through the typed refusal, never its message.
impl std::fmt::Display for Refusal {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let message = match self {
            Self::ManifestTooLarge => "Manifest exceeds 64 KiB.",
            Self::ArtifactTooLarge => "HTML exceeds 4 MiB.",
            Self::Manifest => "Expected a single valid event object.",
            Self::Encoding => "Expected UTF-8 HTML.",
            Self::Signature => "Event ID or signature failed verification.",
            Self::Kind => "Expected a kind 35129 manifest.",
            Self::Description => "Missing plain-text description.",
            Self::Identifier => "Expected one nonempty d tag.",
            Self::Identity => "Manifest does not match the requested identity.",
            Self::Hash => "Expected one lowercase SHA-256 x tag.",
            Self::Bytes => "HTML differs from the signed hash. Select the exact build.",
            Self::Declaration => "Malformed domain declaration.",
            Self::Required(_) => "Required domains unavailable.",
        };
        f.write_str(message)
    }
}

impl std::error::Error for Refusal {}

/// Expected identity for a named kind 35129 manifest.
#[derive(Clone, Copy)]
pub enum ManifestTarget<'a> {
    /// Match the signed publisher and literal d-tag value.
    Named {
        publisher: &'a str,
        identifier: &'a str,
    },
    /// Match one signed event ID and constrain its publisher when supplied.
    Exact {
        event_id: &'a str,
        publisher: Option<&'a str>,
    },
}

// Local callers already have bytes and report a mismatch before bad declarations.
enum Input<'a> {
    Local(&'a [u8]),
    Address(ManifestTarget<'a>),
}

impl ManifestTarget<'_> {
    fn matches(self, event: &Event) -> bool {
        match self {
            Self::Named {
                publisher,
                identifier,
            } => event.pubkey == publisher && event.has_tag_value("d", identifier),
            Self::Exact {
                event_id,
                publisher,
            } => event.id == event_id && publisher.is_none_or(|key| event.pubkey == key),
        }
    }
}

/// Why one verified event won in the supplied batch.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SelectionReason {
    Exact,
    OnlyMatch,
    NewestTimestamp,
    LowestIdAtNewestTimestamp,
}

/// The winning event's rank and the result of validating its manifest fields.
/// An invalid manifest never causes another event to be selected.
pub struct RankedManifest {
    pub reason: SelectionReason,
    pub manifest: Result<VerifiedManifest, Refusal>,
}

/// Signed metadata for one kind 35129 event. The artifact remains unverified.
/// Render all text as untrusted plain text.
#[derive(Clone)]
pub struct VerifiedManifest {
    manifest_id: String,
    publisher: String,
    created_at: u64,
    identifier: String,
    hash: String,
    description: String,
    required: Vec<String>,
    optional: Vec<String>,
}

impl VerifiedManifest {
    /// Check the original event JSON, signature, requested identity and signed
    /// declarations before exposing the artifact hash. Performs no I/O.
    /// Bound reads at [`MANIFEST_LIMIT`] before allocating.
    ///
    /// ```
    /// use komori::admission::{ManifestTarget, Refusal, VerifiedManifest};
    ///
    /// fn artifact_hash(raw: &[u8], publisher: &str, identifier: &str) -> Result<String, Refusal> {
    ///     let target = ManifestTarget::Named { publisher, identifier };
    ///     Ok(VerifiedManifest::verify(raw, target)?.hash().to_owned())
    /// }
    /// ```
    pub fn verify(manifest: &[u8], target: ManifestTarget<'_>) -> Result<Self, Refusal> {
        Self::check(manifest, Input::Address(target))
    }

    /// Select from a complete, bounded batch of original event JSON. Performs no I/O.
    /// Limit the event count and total bytes before allocating. Reject the
    /// entire batch if any event exceeds [`MANIFEST_LIMIT`].
    ///
    /// Skip malformed JSON, unverified events, and events outside the requested
    /// identity and kind. Rank matching events newest first, then lowest event ID.
    /// Return `Ok(None)` on a miss. A winning event that fails manifest checks
    /// returns its refusal.
    ///
    /// ```
    /// use komori::admission::{ManifestTarget, Refusal, VerifiedManifest};
    ///
    /// fn selected_hash(
    ///     target: ManifestTarget<'_>,
    ///     candidates: &[&[u8]],
    /// ) -> Result<Option<String>, Refusal> {
    ///     Ok(VerifiedManifest::select(target, candidates)?.map(|winner| winner.hash().to_owned()))
    /// }
    /// ```
    pub fn select(
        target: ManifestTarget<'_>,
        candidates: &[&[u8]],
    ) -> Result<Option<Self>, Refusal> {
        Self::select_with_reason(target, candidates)?
            .map(|winner| winner.manifest)
            .transpose()
    }

    /// Select with the reason observed in the supplied batch. Duplicate copies
    /// of an event do not count as distinct matches or create a timestamp tie.
    /// See [`Self::select`] for the input limits and verification rules.
    pub fn select_with_reason(
        target: ManifestTarget<'_>,
        candidates: &[&[u8]],
    ) -> Result<Option<RankedManifest>, Refusal> {
        if candidates.iter().any(|raw| raw.len() > MANIFEST_LIMIT) {
            return Err(Refusal::ManifestTooLarge);
        }
        let mut winner: Option<VerifiedEvent> = None;
        let mut multiple = false;
        let mut tied_at_newest = false;
        for raw in candidates {
            let Ok(candidate) = verify_event(raw) else {
                continue;
            };
            let event = candidate.as_event();
            if event.kind != MANIFEST_KIND || !target.matches(event) {
                continue;
            }
            let Some(current) = winner.as_ref().map(VerifiedEvent::as_event) else {
                winner = Some(candidate);
                continue;
            };
            if event.id == current.id {
                continue;
            }
            multiple = true;
            if event.created_at >= current.created_at {
                tied_at_newest = event.created_at == current.created_at;
            }
            if candidate_wins(event, current) {
                winner = Some(candidate);
            }
        }
        Ok(winner.map(|event| RankedManifest {
            reason: match target {
                ManifestTarget::Exact { .. } => SelectionReason::Exact,
                ManifestTarget::Named { .. } if tied_at_newest => {
                    SelectionReason::LowestIdAtNewestTimestamp
                }
                ManifestTarget::Named { .. } if multiple => SelectionReason::NewestTimestamp,
                ManifestTarget::Named { .. } => SelectionReason::OnlyMatch,
            },
            manifest: Self::check_event(event, Input::Address(target)),
        }))
    }

    fn check(manifest: &[u8], input: Input<'_>) -> Result<Self, Refusal> {
        if manifest.len() > MANIFEST_LIMIT {
            return Err(Refusal::ManifestTooLarge);
        }
        if let Input::Local(artifact) = input {
            check_artifact_input(artifact)?;
        }
        Self::check_event(verify_event(manifest)?, input)
    }

    fn check_event(event: VerifiedEvent, input: Input<'_>) -> Result<Self, Refusal> {
        let event = event.into_event();
        if event.kind != MANIFEST_KIND {
            return Err(Refusal::Kind);
        }
        if event.content.trim().is_empty() {
            return Err(Refusal::Description);
        }
        let identifier = singleton(&event.tags, "d").ok_or(Refusal::Identifier)?;
        let hash = singleton(&event.tags, "x").ok_or(Refusal::Hash)?;
        if hash.len() != 64 || !hash.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
            return Err(Refusal::Hash);
        }
        match input {
            Input::Local(artifact) => check_artifact_hash(artifact, hash)?,
            Input::Address(target) => {
                if !target.matches(&event) {
                    return Err(Refusal::Identity);
                }
            }
        }
        Ok(Self {
            manifest_id: event.id,
            publisher: event.pubkey,
            created_at: event.created_at,
            identifier: identifier.to_owned(),
            hash: hash.to_owned(),
            description: event.content,
            required: domains(&event.tags, "R")?,
            optional: domains(&event.tags, "O")?,
        })
    }

    /// Check size, UTF-8 encoding and exact bytes before domain availability.
    /// Performs no I/O. Bound reads at [`ARTIFACT_LIMIT`] before allocating.
    pub fn verify_artifact(&self, artifact: &[u8]) -> Result<Build, Refusal> {
        self.admit_artifact(artifact)?.into_result()
    }

    /// Check the original bytes before evaluating required domains. A policy
    /// refusal carries the verified length and unavailable names, with no build.
    /// Performs no I/O. Bound reads at [`ARTIFACT_LIMIT`] before allocating.
    pub fn admit_artifact(&self, artifact: &[u8]) -> Result<ArtifactAdmission, Refusal> {
        check_artifact_input(artifact)?;
        check_artifact_hash(artifact, &self.hash)?;
        Ok(self.clone().admit(artifact))
    }

    /// Signed event ID.
    pub fn manifest_id(&self) -> &str {
        &self.manifest_id
    }

    /// Verified publisher public key.
    pub fn publisher(&self) -> &str {
        &self.publisher
    }

    /// Signed event timestamp in Unix seconds.
    pub fn created_at(&self) -> u64 {
        self.created_at
    }

    /// Signed d-tag value.
    pub fn identifier(&self) -> &str {
        &self.identifier
    }

    /// Signed lowercase SHA-256 artifact hash.
    pub fn hash(&self) -> &str {
        &self.hash
    }

    /// Signed description, suitable only for plain-text display.
    pub fn description(&self) -> &str {
        &self.description
    }

    /// Declared required domains.
    pub fn required(&self) -> &[String] {
        &self.required
    }

    /// Declared optional domains. Their presence grants no capability.
    pub fn optional(&self) -> &[String] {
        &self.optional
    }

    fn admit(self, artifact: &[u8]) -> ArtifactAdmission {
        if !self.required.is_empty() {
            return ArtifactAdmission::RequiredUnavailable {
                bytes: artifact.len(),
                required: self.required,
            };
        }
        ArtifactAdmission::Eligible(Build {
            manifest: self,
            artifact: artifact.into(),
        })
    }
}

/// Result after checking exact UTF-8 HTML bytes. Eligibility grants no domain
/// and leaves execution to the host.
pub enum ArtifactAdmission {
    Eligible(Build),
    RequiredUnavailable { bytes: usize, required: Vec<String> },
}

impl ArtifactAdmission {
    fn into_result(self) -> Result<Build, Refusal> {
        match self {
            Self::Eligible(build) => Ok(build),
            Self::RequiredUnavailable { required, .. } => Err(Refusal::Required(required)),
        }
    }
}

/// Immutable verified bytes and signed metadata, independent of the input files.
/// Render all text as untrusted plain text.
pub struct Build {
    manifest: VerifiedManifest,
    artifact: Box<[u8]>,
}

impl Build {
    /// Verify a local manifest and its exact artifact bytes without performing
    /// I/O. Callers reading files must also cap their reads before allocating.
    /// No web domain is currently available.
    pub fn verify(manifest: &[u8], artifact: &[u8]) -> Result<Self, Refusal> {
        VerifiedManifest::check(manifest, Input::Local(artifact))?
            .admit(artifact)
            .into_result()
    }

    /// Signed event ID.
    pub fn manifest_id(&self) -> &str {
        self.manifest.manifest_id()
    }

    /// Verified publisher public key.
    pub fn publisher(&self) -> &str {
        self.manifest.publisher()
    }

    /// Signed d-tag value.
    pub fn identifier(&self) -> &str {
        self.manifest.identifier()
    }

    /// Lowercase SHA-256 of the original artifact.
    pub fn hash(&self) -> &str {
        self.manifest.hash()
    }

    /// Signed description, suitable only for plain-text display.
    pub fn description(&self) -> &str {
        self.manifest.description()
    }

    /// Requested optional domains. Their presence grants no capability.
    pub fn optional(&self) -> &[String] {
        self.manifest.optional()
    }

    /// Original, unmodified UTF-8 bytes. Never reopen the path for execution.
    pub fn artifact(&self) -> &[u8] {
        &self.artifact
    }
}

fn verify_event(raw: &[u8]) -> Result<VerifiedEvent, Refusal> {
    let event: Event = serde_json::from_slice(raw).map_err(|_| Refusal::Manifest)?;
    VerifiedEvent::try_from(event).map_err(|_| Refusal::Signature)
}

fn check_artifact_input(artifact: &[u8]) -> Result<(), Refusal> {
    if artifact.len() > ARTIFACT_LIMIT {
        return Err(Refusal::ArtifactTooLarge);
    }
    std::str::from_utf8(artifact).map_err(|_| Refusal::Encoding)?;
    Ok(())
}

fn check_artifact_hash(artifact: &[u8], hash: &str) -> Result<(), Refusal> {
    if Sha256::hash(artifact).to_string() != hash {
        return Err(Refusal::Bytes);
    }
    Ok(())
}

fn values<'a>(tags: &'a [Vec<String>], name: &'a str) -> impl Iterator<Item = Option<&'a str>> {
    tags.iter()
        .filter(move |tag| tag.first().is_some_and(|key| key == name))
        .map(|tag| match tag.as_slice() {
            [_, value] if !value.trim().is_empty() => Some(value.as_str()),
            _ => None,
        })
}

fn singleton<'a>(tags: &'a [Vec<String>], name: &'a str) -> Option<&'a str> {
    let mut entries = values(tags, name);
    let value = entries.next()??;
    entries.next().is_none().then_some(value)
}

fn domains(tags: &[Vec<String>], name: &str) -> Result<Vec<String>, Refusal> {
    values(tags, name)
        // Local profile accepts bare lower-case domain names only.
        .map(|value| {
            let name = value.ok_or(Refusal::Declaration)?;
            if !name.starts_with(|c: char| c.is_ascii_lowercase())
                || !name
                    .bytes()
                    .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'-')
            {
                return Err(Refusal::Declaration);
            }
            Ok(name.to_owned())
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    const EVENT: &[u8] = include_bytes!("../dev/admission/valid.json");
    const HTML: &[u8] = include_bytes!("../dev/admission/index.html");

    #[test]
    fn byte_limits_are_inclusive_and_apply_before_parsing() {
        let mut event = EVENT.to_vec();
        event.resize(65_536, b' ');
        let mut html = HTML.to_vec();
        let build = Build::verify(&event, &html).unwrap();
        event.push(b' ');
        assert_eq!(
            Build::verify(&event, &html).err(),
            Some(Refusal::ManifestTooLarge)
        );
        html.resize(4_194_304, b' ');
        assert_eq!(Build::verify(EVENT, &html).err(), Some(Refusal::Bytes));
        html.push(0xff);
        assert_eq!(
            Build::verify(EVENT, &html).err(),
            Some(Refusal::ArtifactTooLarge)
        );
        assert_eq!(Build::verify(EVENT, &[0xff]).err(), Some(Refusal::Encoding));
        assert_eq!(build.artifact(), HTML);
    }
}

#[cfg(test)]
#[test]
fn domains_are_bare_names() {
    for value in [
        "NAP-RELAY",
        "relay storage",
        "relay.read",
        " relay",
        "shell\n",
        "🪶",
    ] {
        let tags = vec![vec!["O".into(), value.into()]];
        assert_eq!(domains(&tags, "O"), Err(Refusal::Declaration), "{value:?}");
    }
    let tags = vec![
        vec!["R".into(), "relay".into()],
        vec!["R".into(), "shell".into()],
    ];
    assert_eq!(domains(&tags, "R").unwrap(), ["relay", "shell"]);
}
