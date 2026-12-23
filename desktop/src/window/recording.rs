//! One explicit local recording, with a cancellable read and a remembered pin.
use crate::{
    inspect,
    replay::{Eligibility, Outcome, Selected, SelectionMode},
};
use gtk::{gio, prelude::*};
use komori::admission::VerifiedManifest;
use std::{collections::BTreeSet, path::PathBuf};

#[derive(Clone, Default)]
pub(super) struct Recording {
    pub directory: Option<PathBuf>,
    pending: Option<(gio::Cancellable, Request)>,
    pin_candidate: Option<String>,
    last_selected: Option<String>,
    last_checked: Option<Observation>,
    pinned: bool,
    mode: Option<SelectionMode>,
    pub summary: String,
    pub details_expanded: bool,
}

#[derive(Clone, Copy, Debug)]
pub(super) enum Request {
    Resolve,
    Pin,
    Refresh,
}

impl Request {
    fn label(self) -> &'static str {
        match self {
            Self::Resolve => "Resolve",
            Self::Pin => "Pin",
            Self::Refresh => "Refresh",
        }
    }
}

pub(super) struct Read {
    pub directory: PathBuf,
    pub input: String,
    pub cancel: gio::Cancellable,
}

impl Recording {
    pub fn new(directory: Option<PathBuf>) -> Self {
        Self {
            directory,
            ..Self::default()
        }
    }

    pub fn busy(&self) -> bool {
        self.pending.is_some()
    }

    pub fn accepts(&self, ticket: &gio::Cancellable) -> bool {
        self.pending
            .as_ref()
            .is_some_and(|(active, _)| active == ticket && !ticket.is_cancelled())
    }

    pub fn cancelling(&self) -> bool {
        self.pending
            .as_ref()
            .is_some_and(|(cancel, _)| cancel.is_cancelled())
    }

    pub fn can_pin(&self) -> bool {
        self.pin_candidate.is_some() && !self.pinned
    }

    pub fn detail(&self) -> &'static str {
        if self.pinned {
            return "Pinned event · Resolve retries this pin. Refresh checks the original address.";
        }
        match self.mode {
            Some(SelectionMode::Named) => {
                "Local recording · Resolve follows this named address. Freshness unknown."
            }
            Some(SelectionMode::Exact) => {
                "Local recording · Resolve retries this exact event. Freshness unknown."
            }
            None => "Local recording · Resolve reads the selected folder. Freshness unknown.",
        }
    }

    pub fn reset(&mut self) {
        if let Some((cancel, _)) = &self.pending {
            cancel.cancel();
        }
        self.pin_candidate = None;
        self.last_selected = None;
        self.last_checked = None;
        self.pinned = false;
        self.mode = None;
        self.summary.clear();
        self.details_expanded = false;
    }

    pub fn begin(&mut self, address: &str, request: Request) -> Option<Read> {
        if self.busy() {
            return None;
        }
        let directory = self.directory.clone()?;
        match request {
            Request::Pin if !self.can_pin() => return None,
            Request::Pin => self.pinned = true,
            Request::Refresh => self.pinned = false,
            Request::Resolve => {}
        }
        let input = if self.pinned {
            self.pin_candidate.clone()?
        } else {
            address.to_owned()
        };
        let cancel = gio::Cancellable::new();
        self.pending = Some((cancel.clone(), request));
        self.summary.clear();
        self.mode = None;
        Some(Read {
            directory,
            input,
            cancel,
        })
    }

    pub fn finish(
        &mut self,
        cancel: gio::Cancellable,
        outcome: Outcome,
    ) -> Option<(inspect::Report, String)> {
        let (active, request) = self.pending.as_ref()?;
        if active != &cancel {
            return None;
        }
        let request = *request;
        self.pending = None;
        if cancel.is_cancelled() {
            return None;
        }
        let (mut report, recovery) = outcome.report();
        let selected = outcome.selected();
        self.mode = outcome.mode();
        let decision = match selected {
            Some(selected) => {
                let id = selected.manifest.manifest_id();
                let event = match self.last_selected.as_deref() {
                    None => "First signed event",
                    Some(previous) if previous == id => "Same event as last selection",
                    Some(_) => "Different event from last selection",
                };
                self.last_selected = Some(id.to_owned());
                let result = match selected.eligibility() {
                    Some(Eligibility::Eligible) => "Verified build",
                    Some(Eligibility::RequiredUnavailable) => {
                        "Verified artifact, required domains unavailable"
                    }
                    None => "Verified manifest, artifact refused",
                };
                format!("{}: {result} ({event})", request.label())
            }
            None => format!("{}: {}", request.label(), report.title),
        };
        let selection = selected.map_or_else(
            || "No selected event".into(),
            |selected| format!("Selected event {}", short_id(&selected.manifest)),
        );
        self.summary = format!("{} · {selection} · No active build", outcome.last_stage());
        if !recovery.is_empty() {
            self.summary.push('\n');
            self.summary.push_str(&recovery);
        }
        if let Some(selected) = selected {
            self.pin_candidate = Some(selected.pin.clone());
            if let Some(last) = &self.last_checked {
                let comparison = Comparison::between(last, selected);
                comparison.append_to(&mut report.identity, inspect::domains);
                comparison.append_to(&mut self.summary, compact_domains);
            }
        } else if !self.pinned {
            self.pin_candidate = None;
        }

        if let Some((selected, eligibility)) =
            selected.and_then(|selected| selected.eligibility().map(|status| (selected, status)))
        {
            self.last_checked = Some(Observation {
                manifest: selected.manifest.clone(),
                eligibility,
            });
        } else if let Some(last) = &self.last_checked {
            let eligibility = eligibility_label(last.eligibility);
            report.identity.push_str(&format!(
                "\nLast checked artifact    {} · {eligibility}",
                last.manifest.manifest_id(),
            ));
            self.summary.push_str(&format!(
                "\nLast checked artifact    {} · {eligibility}",
                short_id(&last.manifest),
            ));
        }
        Some((report, decision))
    }
}

fn short_id(manifest: &VerifiedManifest) -> String {
    format!("{}…", &manifest.manifest_id()[..12])
}

#[derive(Clone)]
struct Observation {
    manifest: VerifiedManifest,
    eligibility: Eligibility,
}

struct Comparison {
    event_changed: bool,
    publisher_changed: bool,
    hash_changed: bool,
    required: DomainChanges,
    optional: DomainChanges,
    eligibility: Option<(Eligibility, Eligibility)>,
}

impl Comparison {
    fn between(previous: &Observation, next: &Selected) -> Self {
        let before = &previous.manifest;
        let after = &next.manifest;
        Self {
            event_changed: before.manifest_id() != after.manifest_id(),
            publisher_changed: before.publisher() != after.publisher(),
            hash_changed: before.hash() != after.hash(),
            required: DomainChanges::between(before.required(), after.required()),
            optional: DomainChanges::between(before.optional(), after.optional()),
            eligibility: next.eligibility().map(|next| (previous.eligibility, next)),
        }
    }

    fn append_to(&self, identity: &mut String, domains: fn(&[String]) -> String) {
        identity.push_str("\nSince last verified artifact · ");
        identity.push_str(match (self.event_changed, self.hash_changed) {
            (false, _) => "Same signed event",
            (true, false) => "Different signed event · same HTML hash",
            (true, true) => "Different signed event · different HTML hash",
        });
        if self.publisher_changed {
            identity.push_str("\nDifferent signed publisher");
        }
        self.required
            .append_to(identity, "Required declarations", domains);
        self.optional
            .append_to(identity, "Optional declarations", domains);
        match self.eligibility {
            Some((before, after)) if before != after => {
                identity.push_str(&format!(
                    "\nDomain check    {} → {}",
                    eligibility_label(before),
                    eligibility_label(after),
                ));
            }
            None => identity.push_str("\nDomain check    Unchecked for this read"),
            Some(_) => {}
        }
    }
}

fn compact_domains(names: &[String]) -> String {
    let text = inspect::domains(names);
    if text.len() > 48 {
        format!("{} domains", names.len())
    } else {
        text
    }
}

fn eligibility_label(eligibility: Eligibility) -> &'static str {
    match eligibility {
        Eligibility::Eligible => "No required domains",
        Eligibility::RequiredUnavailable => "Required domains unavailable",
    }
}

struct DomainChanges {
    added: Vec<String>,
    removed: Vec<String>,
}

impl DomainChanges {
    fn between(before: &[String], after: &[String]) -> Self {
        let before: BTreeSet<_> = before.iter().collect();
        let after: BTreeSet<_> = after.iter().collect();
        Self {
            added: after
                .difference(&before)
                .map(|name| (**name).clone())
                .collect(),
            removed: before
                .difference(&after)
                .map(|name| (**name).clone())
                .collect(),
        }
    }

    fn append_to(&self, identity: &mut String, label: &str, domains: fn(&[String]) -> String) {
        if !self.added.is_empty() || !self.removed.is_empty() {
            identity.push_str(&format!(
                "\n{label}    Added {} · Removed {}",
                domains(&self.added),
                domains(&self.removed),
            ));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        pointers::{EVENT_ID, PUBLISHER, encode, exact, named},
        replay,
        window::fixture,
    };
    use std::fs;

    fn source(record: &fixture::Recording) -> Recording {
        Recording {
            directory: Some(record.0.clone()),
            ..Recording::default()
        }
    }

    fn read(source: &mut Recording, address: &str, request: Request) -> inspect::Report {
        let read = source.begin(address, request).unwrap();
        let outcome = replay::resolve(&read.input, &read.directory, || read.cancel.is_cancelled());
        source.finish(read.cancel, outcome).unwrap().0
    }

    fn address() -> String {
        encode("naddr", &named(PUBLISHER, b"koodu-test"))
    }

    #[test]
    fn cancellation_retires_held_results_and_allows_a_fresh_read() {
        let record = fixture::Recording::new("cancel");
        record.add("optional");
        let mut source = source(&record);
        let first = source.begin(&address(), Request::Resolve).unwrap();
        let held = replay::resolve(&first.input, &first.directory, || false);
        source.reset();
        assert!(first.cancel.is_cancelled());
        let replacement = encode("nevent", &exact(fixture::OTHER));
        assert!(source.begin(&replacement, Request::Resolve).is_none());
        assert!(source.finish(first.cancel.clone(), held).is_none());
        assert!(!source.can_pin());
        assert!(source.last_selected.is_none());

        let second = source.begin(&replacement, Request::Resolve).unwrap();
        let stale = replay::resolve(&first.input, &first.directory, || false);
        assert!(source.finish(first.cancel, stale).is_none());
        assert!(source.busy());
        assert!(source.last_selected.is_none());
        let outcome = replay::resolve(&second.input, &second.directory, || false);
        let (report, decision) = source.finish(second.cancel, outcome).unwrap();
        assert_eq!(decision, "Resolve: Verified build (First signed event)");
        assert!(report.identity.contains(fixture::OTHER));
        assert!(!report.identity.contains(EVENT_ID));
        assert!(source.can_pin());
    }

    #[test]
    fn pinned_retry_and_named_refresh_show_domain_change_with_the_same_hash() {
        let record = fixture::Recording::new("refresh");
        record.add("optional");
        let mut source = source(&record);
        let address = address();
        assert!(source.begin(&address, Request::Pin).is_none());
        let first = read(&mut source, &address, Request::Resolve);
        assert!(
            first
                .identity
                .contains("Lowest signed event ID at newest timestamp")
        );
        assert!(first.identity.contains(EVENT_ID));
        assert!(
            read(&mut source, &address, Request::Pin)
                .identity
                .contains("Same signed event")
        );

        fs::remove_file(record.0.join("events/valid")).unwrap();
        for _ in 0..2 {
            let report = read(&mut source, &address, Request::Resolve);
            assert_eq!(report.title, "No matching manifest");
            assert!(
                report
                    .identity
                    .contains(&format!("Last checked artifact    {EVENT_ID}"))
            );
            assert!(!report.identity.contains(fixture::OTHER));
            assert!(source.pinned);
        }

        let next = read(&mut source, &address, Request::Refresh);
        assert!(next.identity.contains(fixture::OTHER));
        assert!(
            next.identity
                .contains("Different signed event · same HTML hash")
        );
        assert!(
            next.identity
                .contains("Optional declarations    Added shell · Removed None")
        );
        assert!(!next.identity.contains("Domain check"));
        assert!(!source.pinned);
    }

    #[test]
    fn comparison_distinguishes_publisher_and_html_changes() {
        let record = fixture::Recording::new("different-build");
        record.add("independent");
        let original = replay::resolve(&address(), &record.0, || false);
        let previous = original.selected().unwrap();
        let before = Observation {
            manifest: previous.manifest.clone(),
            eligibility: previous.eligibility().unwrap(),
        };
        let other = encode(
            "nevent",
            &exact("871792cc402640ff79a43e36928cfb9d0f0424cc7f3c7e2ab1ac43671a249b20"),
        );
        let next = replay::resolve(&other, &record.0, || false);
        let mut text = String::new();
        Comparison::between(&before, next.selected().unwrap())
            .append_to(&mut text, inspect::domains);
        assert!(text.contains("Different signed event · different HTML hash"));
        assert!(text.contains("Different signed publisher"));
        assert!(text.contains("Unchecked for this read"));
    }

    #[test]
    fn failed_refresh_keeps_checked_baseline_without_pinning_stale_selection() {
        let record = fixture::Recording::new("refresh-failure");
        let mut source = source(&record);
        let address = address();
        assert!(read(&mut source, &address, Request::Resolve).verified);
        fs::remove_file(record.0.join("events/valid")).unwrap();
        let miss = read(&mut source, &address, Request::Refresh);
        assert_eq!(miss.title, "No matching manifest");
        assert!(
            miss.identity
                .contains(&format!("Last checked artifact    {EVENT_ID}"))
        );
        assert!(!source.can_pin());

        record.add("required");
        fs::remove_file(record.0.join(fixture::HASH)).unwrap();
        let refresh = source.begin(&address, Request::Refresh).unwrap();
        let outcome = replay::resolve(&refresh.input, &refresh.directory, || false);
        let (missing, decision) = source.finish(refresh.cancel, outcome).unwrap();
        assert_eq!(
            decision,
            "Refresh: Verified manifest, artifact refused (Different event from last selection)"
        );
        assert_eq!(missing.title, "Artifact refused");
        assert!(
            missing
                .identity
                .contains(&format!("Last checked artifact    {EVENT_ID}"))
        );
        assert!(
            missing
                .identity
                .contains("Required declarations    Added shell · Removed None")
        );
        assert!(
            missing
                .identity
                .contains("Domain check    Unchecked for this read")
        );
        assert!(
            source
                .summary
                .starts_with("Verified manifest · Selected event 2c3c376cee17… · No active build")
        );
        assert!(
            source
                .summary
                .contains("Last checked artifact    eb0e03ae3dc7… · No required domains")
        );
        assert!(
            source
                .summary
                .contains("Required declarations    Added shell · Removed None")
        );
        assert!(source.can_pin());

        fs::write(record.0.join(fixture::HASH), fixture::HTML).unwrap();
        let pinned = source.begin(&address, Request::Pin).unwrap();
        let outcome = replay::resolve(&pinned.input, &pinned.directory, || false);
        let (policy, decision) = source.finish(pinned.cancel, outcome).unwrap();
        assert!(decision.contains("Same event as last selection"));
        assert!(
            source
                .summary
                .contains("Since last verified artifact · Different signed event")
        );
        assert_eq!(policy.title, "Launch refused");
        assert!(
            source
                .summary
                .starts_with("Verified artifact · Selected event 2c3c376cee17…")
        );
        assert!(policy.identity.contains("Verified artifact · 119 bytes"));
        assert!(
            policy
                .identity
                .contains("Domain check    No required domains → Required domains unavailable")
        );
        assert!(!policy.identity.contains("Last checked artifact"));
        assert!(!policy.verified);
    }
}
