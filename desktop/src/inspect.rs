//! The CLI and GTK share one admission path. Only display projections leave it.

use crate::pair::Failure;
pub use crate::pair::Pair;
use komori::admission::Refusal;

pub const POLICY: &str = "No grant · No bound document · No available domains\nExecution blocked until browser containment is verified.";

pub struct Report {
    pub title: &'static str,
    pub identity: String,
    pub domains: String,
    pub verified: bool,
}

impl Pair {
    pub fn inspect(&self) -> Report {
        match self.verify() {
            Err(Failure::Unreadable(input)) => Report::unreadable(input),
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
            Err(Failure::Refused(Refusal::Required(names))) => Report {
                title: "Missing required domains",
                identity: "Launch refused. This build requires unavailable domains.".into(),
                domains: format!("Required    {}", domains(&names)),
                verified: false,
            },
            Err(Failure::Refused(reason)) => Report {
                title: "Build refused",
                identity: format!("{reason:?} · {reason}"),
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
