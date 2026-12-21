//! Offline launch admission for a signed local manifest and a single HTML file.
//! A verified build carries provenance only. Launch and grants remain host decisions.

use applecider::{Event, event::VerifiedEvent};
use bitcoin_hashes::Sha256;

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
            Self::Hash => "Expected one lowercase SHA-256 x tag.",
            Self::Bytes => "HTML differs from the signed hash. Select the exact build.",
            Self::Declaration => "Malformed domain declaration.",
            Self::Required(_) => "Required domains unavailable.",
        };
        f.write_str(message)
    }
}

impl std::error::Error for Refusal {}

/// Immutable verified bytes and signed metadata, independent of the input files.
/// Render all text as untrusted plain text, never markup.
pub struct Build {
    manifest_id: String,
    publisher: String,
    identifier: String,
    hash: String,
    description: String,
    optional: Vec<String>,
    artifact: Box<[u8]>,
}

impl Build {
    /// Verify exact bytes without performing I/O. Callers reading files must also
    /// cap their reads before allocating. No web domain is currently available.
    pub fn verify(manifest: &[u8], artifact: &[u8]) -> Result<Self, Refusal> {
        if manifest.len() > MANIFEST_LIMIT {
            return Err(Refusal::ManifestTooLarge);
        }
        if artifact.len() > ARTIFACT_LIMIT {
            return Err(Refusal::ArtifactTooLarge);
        }
        std::str::from_utf8(artifact).map_err(|_| Refusal::Encoding)?;
        let event: Event = serde_json::from_slice(manifest).map_err(|_| Refusal::Manifest)?;
        let event = VerifiedEvent::try_from(event)
            .map_err(|_| Refusal::Signature)?
            .into_event();
        if event.kind != 35129 {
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
        if Sha256::hash(artifact).to_string() != hash {
            return Err(Refusal::Bytes);
        }
        let required = domains(&event.tags, "R")?;
        let optional = domains(&event.tags, "O")?;
        if !required.is_empty() {
            return Err(Refusal::Required(required));
        }
        Ok(Self {
            manifest_id: event.id,
            publisher: event.pubkey,
            identifier: identifier.to_owned(),
            hash: hash.to_owned(),
            description: event.content,
            optional,
            artifact: artifact.into(),
        })
    }

    /// Signed event ID.
    pub fn manifest_id(&self) -> &str {
        &self.manifest_id
    }

    /// Verified publisher public key.
    pub fn publisher(&self) -> &str {
        &self.publisher
    }

    /// Signed d-tag value.
    pub fn identifier(&self) -> &str {
        &self.identifier
    }

    /// Lowercase SHA-256 of the original artifact.
    pub fn hash(&self) -> &str {
        &self.hash
    }

    /// Signed description, suitable only for plain-text display.
    pub fn description(&self) -> &str {
        &self.description
    }

    /// Requested optional domains. Their presence grants no capability.
    pub fn optional(&self) -> &[String] {
        &self.optional
    }

    /// Original, unmodified UTF-8 bytes. Never reopen the path for execution.
    pub fn artifact(&self) -> &[u8] {
        &self.artifact
    }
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
