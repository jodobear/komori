//! Native, in-memory diagnostics for one lab workspace.
use std::collections::VecDeque;

const LIMIT: usize = 8;

#[derive(Clone, Copy)]
pub(super) enum Event {
    Selected,
    Inspected,
    Unprepared,
    OpenRefused,
    PreviewRefused,
    ReloadRefused,
    ReplaceRefused,
    PreviewAdmitted,
    ReloadAdmitted,
    Opened(u8),
    Closed(u8),
    TestPromptPending,
    TestPromptExpired,
    TestPromptDenied,
    StalePromptRejected,
    NavigationDenied,
}

impl Event {
    fn label(self) -> String {
        match self {
            Self::Selected => "Event selected",
            Self::Inspected => "Build inspected",
            Self::Unprepared => "No prepared build",
            Self::OpenRefused => "Open refused",
            Self::PreviewRefused => "Preview refused",
            Self::ReloadRefused => "Reload refused",
            Self::ReplaceRefused => "Replace refused",
            Self::PreviewAdmitted => "Preview admitted",
            Self::ReloadAdmitted => "Reload admitted",
            Self::Opened(generation) => return format!("Generation {generation} open"),
            Self::Closed(generation) => return format!("Generation {generation} closed"),
            Self::TestPromptPending => "Test prompt pending",
            Self::TestPromptExpired => "Test prompt expired",
            Self::TestPromptDenied => "Test prompt denied",
            Self::StalePromptRejected => "Stale prompt rejected",
            Self::NavigationDenied => "Navigation denied",
        }
        .into()
    }
}

#[derive(Default)]
pub(super) struct History {
    events: VecDeque<Event>,
}

impl History {
    pub(super) fn push(&mut self, event: Event) {
        if self.events.len() == LIMIT {
            self.events.pop_front();
        }
        self.events.push_back(event);
    }

    pub(super) fn label(&self) -> String {
        if self.events.is_empty() {
            return "No host events".into();
        }
        let mut label = String::new();
        for (index, event) in self.events.iter().enumerate() {
            if index != 0 {
                label.push_str(if index % 3 == 0 { "\n" } else { "   " });
            }
            label.push_str(&event.label());
        }
        label
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keeps_eight_latest_events_in_order_in_each_workspace() {
        let mut history = History::default();
        history.push(Event::Inspected);
        for _ in 0..64 {
            history.push(Event::PreviewRefused);
        }
        history.push(Event::Opened(2));
        history.push(Event::TestPromptPending);
        history.push(Event::Closed(2));
        assert_eq!(
            history.label(),
            "Preview refused   Preview refused   Preview refused\n\
             Preview refused   Preview refused   Generation 2 open\n\
             Test prompt pending   Generation 2 closed"
        );
        assert_eq!(History::default().label(), "No host events");
    }
}
