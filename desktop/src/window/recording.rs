//! One explicit local recording, with a cancellable read and a remembered pin.
use crate::replay::{Outcome, Version};
use gtk::{gio, prelude::*};
use std::path::PathBuf;

#[derive(Default)]
pub(super) struct Recording {
    pub directory: Option<PathBuf>,
    pending: Option<gio::Cancellable>,
    previous: Option<Version>,
    pinned: bool,
}

#[derive(Clone, Copy, Debug)]
pub(super) enum Request {
    Resolve,
    Pin,
    Refresh,
}

pub(super) struct Read {
    pub directory: PathBuf,
    pub input: String,
    pub cancel: gio::Cancellable,
}

impl Recording {
    pub fn busy(&self) -> bool {
        self.pending.is_some()
    }

    pub fn cancelling(&self) -> bool {
        self.pending
            .as_ref()
            .is_some_and(|cancel| cancel.is_cancelled())
    }

    pub fn pinned(&self) -> bool {
        self.pinned
    }

    pub fn can_pin(&self) -> bool {
        self.previous.is_some() && !self.pinned
    }

    pub fn reset(&mut self) {
        if let Some(cancel) = &self.pending {
            cancel.cancel();
        }
        self.previous = None;
        self.pinned = false;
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
            self.previous.as_ref()?.pin.clone()
        } else {
            address.to_owned()
        };
        let cancel = gio::Cancellable::new();
        self.pending = Some(cancel.clone());
        Some(Read {
            directory,
            input,
            cancel,
        })
    }

    pub fn finish(
        &mut self,
        cancel: gio::Cancellable,
        mut outcome: Outcome,
    ) -> Option<crate::inspect::Report> {
        if self.pending.as_ref() != Some(&cancel) {
            return None;
        }
        self.pending = None;
        if cancel.is_cancelled() {
            return None;
        }
        if let Some(next) = outcome.version {
            if let Some(prev) = self.previous.as_ref() {
                let difference = if next.event_id == prev.event_id {
                    "Same signed event"
                } else if next.hash == prev.hash {
                    "Different signed event · same HTML hash"
                } else {
                    "Different signed event · different HTML hash"
                };
                outcome.report.identity.push_str(&format!("\n{difference}"));
            }
            self.previous = Some(next);
        } else if !self.pinned {
            self.previous = None;
        }
        Some(outcome.report)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::inspect::Report;

    fn result(id: &str, hash: &str) -> Outcome {
        Outcome {
            report: Report {
                title: "Verified build",
                identity: id.to_owned(),
                domains: String::new(),
                verified: true,
            },
            version: Some(Version {
                pin: format!("pin-{id}"),
                event_id: id.into(),
                hash: hash.into(),
            }),
        }
    }

    fn recording() -> Recording {
        Recording {
            directory: Some("fixture".into()),
            ..Recording::default()
        }
    }

    #[test]
    fn cancellation_retires_held_results_and_allows_a_fresh_read() {
        let mut source = recording();
        let first = source.begin("a", Request::Resolve).unwrap();
        let held = result("first", "old");
        source.reset();
        assert!(first.cancel.is_cancelled());
        assert!(source.begin("b", Request::Resolve).is_none());
        assert!(source.finish(first.cancel.clone(), held).is_none());
        assert!(!source.can_pin());
        let second = source.begin("b", Request::Resolve).unwrap();
        assert!(
            source
                .finish(first.cancel, result("first", "old"))
                .is_none()
        );
        assert!(source.busy());
        let report = source.finish(second.cancel, result("next", "new")).unwrap();
        assert_eq!(report.identity, "next");
        assert!(source.can_pin());
    }

    #[test]
    fn pinned_retry_and_named_refresh_keep_version_and_hash_distinct() {
        let mut source = recording();
        assert!(source.begin("name", Request::Pin).is_none());
        let first = source.begin("name", Request::Resolve).unwrap();
        source.finish(first.cancel, result("a", "html")).unwrap();
        for request in [Request::Pin, Request::Resolve, Request::Resolve] {
            let read = source.begin("name", request).unwrap();
            assert_eq!(read.input, "pin-a");
            let report = source.finish(read.cancel, result("a", "html")).unwrap();
            assert!(report.identity.contains("Same signed event"));
        }
        let read = source.begin("name", Request::Refresh).unwrap();
        assert_eq!(read.input, "name");
        let report = source.finish(read.cancel, result("b", "html")).unwrap();
        assert!(
            report
                .identity
                .contains("Different signed event · same HTML hash")
        );
        let read = source.begin("name", Request::Refresh).unwrap();
        let report = source.finish(read.cancel, result("c", "changed")).unwrap();
        assert!(report.identity.contains("different HTML hash"));
        source.reset();
        assert!(!source.can_pin() && !source.pinned());
    }
}
