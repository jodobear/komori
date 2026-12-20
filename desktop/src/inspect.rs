//! The CLI and GTK share one admission path. Only display projections leave it.

use koodu::admission::{ARTIFACT_LIMIT, Build, MANIFEST_LIMIT, Refusal};
use std::{
    fs::File,
    io::{self, Read},
    os::unix::fs::OpenOptionsExt,
    path::{Path, PathBuf},
};

pub const POLICY: &str = "No grant · No bound document · No available domains\nExecution blocked until browser containment is verified.";

#[derive(Clone)]
pub struct Pair {
    manifest: PathBuf,
    html: PathBuf,
}

// Relm4 messages may be traced. Never include selected paths.
impl std::fmt::Debug for Pair {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Pair(..)")
    }
}

pub struct Report {
    pub title: &'static str,
    pub identity: String,
    pub domains: String,
    pub verified: bool,
}

impl Pair {
    pub fn new(manifest: impl Into<PathBuf>, html: impl Into<PathBuf>) -> Self {
        Self {
            manifest: manifest.into(),
            html: html.into(),
        }
    }

    pub fn inspect(&self) -> Report {
        let Ok(manifest) = read_local(&self.manifest, MANIFEST_LIMIT) else {
            return Report::unreadable("manifest");
        };
        let Ok(html) = read_local(&self.html, ARTIFACT_LIMIT) else {
            return Report::unreadable("HTML file");
        };
        match Build::verify(&manifest, &html) {
            Ok(build) => Report {
                title: "Verified build",
                identity: format!(
                    "Identifier    {}\nPublisher     {}\nManifest ID   {}\nSHA-256       {}",
                    text(build.identifier()),
                    build.publisher(),
                    build.manifest_id(),
                    build.hash()
                ),
                domains: format!(
                    "Required    None\nOptional    {}",
                    domains(build.optional())
                ),
                verified: true,
            },
            Err(Refusal::Required(names)) => Report {
                title: "Missing required domains",
                identity: "Launch refused. This build requires unavailable domains.".into(),
                domains: format!("Required    {}", domains(&names)),
                verified: false,
            },
            Err(reason) => Report {
                title: "Build refused",
                identity: format!("{reason:?} · {}", explanation(&reason)),
                domains: String::new(),
                verified: false,
            },
        }
    }
}

impl Report {
    fn unreadable(input: &str) -> Self {
        Self {
            title: "File unavailable",
            identity: format!(
                "Cannot read the {input}. Choose a local regular file, not a link or device."
            ),
            domains: String::new(),
            verified: false,
        }
    }
}

fn explanation(reason: &Refusal) -> &'static str {
    match reason {
        Refusal::ManifestTooLarge => "Manifest exceeds 64 KiB.",
        Refusal::ArtifactTooLarge => "HTML exceeds 4 MiB.",
        Refusal::Manifest => "Expected a single valid event object.",
        Refusal::Encoding => "Expected UTF-8 HTML.",
        Refusal::Signature => "Event ID or signature failed verification.",
        Refusal::Kind => "Expected a kind 35129 manifest.",
        Refusal::Description => "Missing plain-text description.",
        Refusal::Identifier => "Expected one nonempty d tag.",
        Refusal::Hash => "Expected one lowercase SHA-256 x tag.",
        Refusal::Bytes => "HTML differs from the signed hash. Select the exact build.",
        Refusal::Declaration => "Malformed domain declaration.",
        Refusal::Required(_) => "Required domains unavailable.",
    }
}

fn read_local(path: &Path, limit: usize) -> io::Result<Vec<u8>> {
    if !path.symlink_metadata()?.is_file() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    // Avoid blocking if a FIFO is swapped in between metadata and open.
    let file = File::options()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_NOFOLLOW | libc::O_NOCTTY)
        .open(path)?;
    if !file.metadata()?.is_file() {
        return Err(io::ErrorKind::InvalidInput.into());
    }
    let mut bytes = Vec::new();
    file.take(limit as u64 + 1).read_to_end(&mut bytes)?;
    Ok(bytes)
}

// A signed name can contain markup, bidi controls, terminal escapes or line breaks.
fn text(source: &str) -> String {
    let mut value = String::new();
    for c in source.chars() {
        if value.len() >= 128 {
            value.push('…');
            break;
        }
        value.extend(c.escape_default());
    }
    value
}

fn domains(names: &[String]) -> String {
    if names.is_empty() {
        return "None".into();
    }
    let mut rendered = names
        .iter()
        .take(8)
        .map(|name| text(name))
        .collect::<Vec<_>>()
        .join(", ");
    if names.len() > 8 {
        rendered.push_str(&format!(" (+{} more)", names.len() - 8));
    }
    rendered
}

impl std::fmt::Debug for Report {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(self.title)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn untrusted_fields_are_short_and_cannot_inject_terminal_or_bidi_controls() {
        assert_eq!(text("a\n\u{202e}\x1b"), "a\\n\\u{202e}\\u{1b}");
        assert_eq!(text(&"x".repeat(256)), format!("{}…", "x".repeat(128)));
        assert!(domains(&vec!["shell".into(); 10]).ends_with("(+2 more)"));
    }
}
