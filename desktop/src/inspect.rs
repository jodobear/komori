//! Render local build and address reports.

use crate::address;
use crate::pair::Failure;
pub use crate::pair::Pair;
use komori::admission::{ManifestTarget, Refusal};
use nostr::event::EventId;

pub const UNVERIFIED_ADDRESS: &str = "Unverified address";

pub fn address_report(input: &str) -> Result<String, address::DecodeError> {
    let identity = address_identity(input)?;
    Ok(format!(
        "{UNVERIFIED_ADDRESS}\n{identity}\n\
         Obtain a signed kind 35129 manifest and its exact HTML from a trusted source. Verify both before use."
    ))
}

pub fn address_identity(input: &str) -> Result<String, address::DecodeError> {
    let address = address::decode(input)?;
    let (identifier, publisher, event_id) = match address.target() {
        ManifestTarget::Named {
            identifier,
            publisher,
        } => (text(identifier), publisher, "Absent"),
        ManifestTarget::Exact {
            event_id,
            publisher,
        } => ("Absent".into(), publisher.unwrap_or("Absent"), event_id),
    };
    let kind = address
        .kind()
        .map_or_else(|| "Absent".into(), |kind| kind.to_string());
    Ok(format!(
        "Requested identifier    {identifier}\n\
         Requested publisher     {publisher}\n\
         Requested event ID      {event_id}\n\
         Requested kind          {kind}\n\
         Relay hints             {}",
        address.hint_count()
    ))
}

pub const POLICY: &str = "No grant · No bound document · No available domains\nExecution blocked until browser containment is verified.";

#[derive(Clone)]
pub struct Report {
    pub title: &'static str,
    pub identity: String,
    pub domains: String,
    pub verified: bool,
    pub(crate) selected_event: Option<EventId>,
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
                selected_event: EventId::from_hex(build.manifest_id()).ok(),
            },
            Err(Failure::Refused(Refusal::Required(names))) => Report {
                title: "Missing required domains",
                identity: "Launch refused. This build requires unavailable domains.".into(),
                domains: format!("Required    {}", domains(&names)),
                verified: false,
                selected_event: None,
            },
            Err(Failure::Refused(reason)) => Report {
                title: "Build refused",
                identity: format!("{reason:?} · {reason}"),
                domains: String::new(),
                verified: false,
                selected_event: None,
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
            selected_event: None,
        }
    }
}

// A signed name can contain markup, bidi controls, terminal escapes or line breaks.
pub(crate) fn text(source: &str) -> String {
    let mut value = String::new();
    for c in source.chars() {
        let start = value.len();
        match c {
            '<' | '>' | '&' => value.extend(c.escape_unicode()),
            _ => value.extend(c.escape_default()),
        }
        if value.len() > 128 {
            value.truncate(start);
            value.push('…');
            break;
        }
    }
    value
}

pub(crate) fn domains(names: &[String]) -> String {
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
        assert_eq!(text("<&>"), "\\u{3c}\\u{26}\\u{3e}");
        assert_eq!(text(&"x".repeat(256)), format!("{}…", "x".repeat(128)));
        assert_eq!(
            text(&format!("{}<", "x".repeat(127))),
            format!("{}…", "x".repeat(127))
        );
        assert!(domains(&vec!["shell".into(); 10]).ends_with("(+2 more)"));
    }
}
