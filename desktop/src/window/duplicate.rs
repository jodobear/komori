//! Owns one pending duplicate decision and the initiating window's prior view.
use super::{Action, Inspection, State, Window, session::InstanceId};
use crate::{inspect::Report, replay::Outcome};
use gtk::{gio, glib, prelude::*};
use nostr::event::EventId;
use relm4::ComponentSender;
use std::collections::BTreeMap;

#[derive(Clone, Copy, Debug)]
pub(super) enum Choice {
    Show(InstanceId),
    Keep,
    Cancel,
}

pub(super) struct Transaction {
    pub ticket: gio::Cancellable,
    pub previous: Inspection,
    pub view: View,
    pub repeat: bool,
    pub prompt: Option<(Candidate, Prompt)>,
}

impl Transaction {
    pub fn is_repeat(&self, event: EventId) -> bool {
        self.repeat && self.previous.state.selected_event() == Some(event)
    }
}

pub(super) enum Candidate {
    Pair(Report),
    Recording(Box<Outcome>),
}

impl Candidate {
    pub fn event(&self) -> Option<EventId> {
        match self {
            Self::Pair(report) => report.selected_event,
            Self::Recording(outcome) => outcome.selected_event(),
        }
    }

    pub fn accepts(&self, state: &State, ticket: &gio::Cancellable) -> bool {
        match self {
            Self::Pair(_) => state.accepts_pair(ticket),
            Self::Recording(_) => state.recording.accepts(ticket),
        }
    }

    pub fn apply_choice(
        self,
        current: &mut Inspection,
        previous: Inspection,
        ticket: gio::Cancellable,
        choice: Choice,
    ) -> bool {
        match choice {
            Choice::Keep => {
                self.commit(&mut current.state, ticket);
                false
            }
            Choice::Show(_) | Choice::Cancel => {
                *current = previous;
                true
            }
        }
    }

    pub fn commit(self, state: &mut State, ticket: gio::Cancellable) {
        match self {
            Self::Pair(report) => state.finish(&ticket, report),
            Self::Recording(outcome) => state.replayed(ticket, *outcome),
        }
    }
}

#[derive(Default)]
pub(super) struct View {
    focus: Option<glib::WeakRef<gtk::Widget>>,
    position: i32,
    selection_bound: i32,
    scroll: f64,
}

impl View {
    pub fn save(
        root: &gtk::ApplicationWindow,
        entry: &gtk::Entry,
        report: &gtk::ScrolledWindow,
    ) -> Self {
        Self {
            focus: GtkWindowExt::focus(root).map(|widget| widget.downgrade()),
            position: entry.position(),
            selection_bound: entry.selection_bound(),
            scroll: report.vadjustment().value(),
        }
    }

    pub fn restore(
        self,
        entry: &gtk::Entry,
        report: &gtk::ScrolledWindow,
        pending: &std::cell::Cell<Option<f64>>,
    ) {
        if let Some(target) = self.focus.and_then(|focus| focus.upgrade()) {
            super::keyboard::restore_focus(&target);
        } else {
            entry.grab_focus();
        }
        entry.select_region(self.selection_bound, self.position);
        // The short progress report may still own the scroll range until
        // GTK allocates the restored report. Retry once on that range change.
        let scroll = report.vadjustment();
        scroll.set_value(self.scroll);
        pending.set((scroll.value() < self.scroll).then_some(self.scroll));
    }
}

pub(super) struct Prompt {
    window: gtk::Window,
    targets: BTreeMap<InstanceId, gtk::Button>,
    status: gtk::Label,
    cancel: gtk::Button,
}

impl Prompt {
    pub fn new(
        root: &gtk::ApplicationWindow,
        matches: Vec<InstanceId>,
        ticket: &gio::Cancellable,
        sender: &ComponentSender<Window>,
    ) -> Self {
        let window = gtk::Window::builder()
            .title("Already open")
            .accessible_role(gtk::AccessibleRole::Dialog)
            .modal(true)
            .transient_for(root)
            .destroy_with_parent(true)
            .default_width(360)
            .build();
        window.set_application(root.application().as_ref());
        window.add_css_class("komori-inspector");
        window.update_property(&[gtk::accessible::Property::Label("Already open")]);
        let contents = gtk::Box::builder()
            .orientation(gtk::Orientation::Vertical)
            .spacing(8)
            .margin_top(12)
            .margin_bottom(12)
            .margin_start(12)
            .margin_end(12)
            .build();
        let status = gtk::Label::builder()
            .label("Another window shows this signed event.")
            .xalign(0.0)
            .wrap(true)
            .build();
        contents.append(&status);

        let send = {
            let sender = sender.input_sender().clone();
            let ticket = ticket.clone();
            move |choice| {
                let _ = sender.send(Action::DecideDuplicate(ticket.clone(), choice));
            }
        };
        let button = |label: &str, choice| {
            let button = gtk::Button::with_label(label);
            let send = send.clone();
            button.connect_clicked(move |_| send(choice));
            button
        };
        let rows = gtk::Box::new(gtk::Orientation::Vertical, 6);
        let targets = matches
            .into_iter()
            .map(|id| {
                let target = button(&format!("Show {}", id.title()), Choice::Show(id));
                rows.append(&target);
                (id, target)
            })
            .collect();
        let scroll = gtk::ScrolledWindow::builder()
            .hscrollbar_policy(gtk::PolicyType::Never)
            .max_content_height(180)
            .propagate_natural_height(true)
            .child(&rows)
            .build();
        contents.append(&scroll);
        contents.append(&button("Keep separate in this window", Choice::Keep));
        let cancel = button("Cancel", Choice::Cancel);
        contents.append(&cancel);
        window.set_child(Some(&contents));
        window.connect_close_request({
            let send = send.clone();
            move |_| {
                send(Choice::Cancel);
                glib::Propagation::Stop
            }
        });
        let keys = gtk::EventControllerKey::new();
        keys.set_propagation_phase(gtk::PropagationPhase::Capture);
        keys.connect_key_pressed(|_, key, _, _| {
            if key == gtk::gdk::Key::Escape {
                glib::Propagation::Stop
            } else {
                glib::Propagation::Proceed
            }
        });
        // Keep a held Escape in the prompt until release.
        keys.connect_key_released(move |_, key, _, _| {
            if key == gtk::gdk::Key::Escape {
                send(Choice::Cancel);
            }
        });
        window.add_controller(keys);
        window.present();
        cancel.grab_focus();
        Self {
            window,
            targets,
            status,
            cancel,
        }
    }

    pub fn retire_missing(&self, matching: &[InstanceId]) {
        for (id, button) in &self.targets {
            button.set_visible(matching.contains(id));
        }
        self.status
            .set_label("That window no longer shows this signed event.");
        self.cancel.grab_focus();
    }
}

impl Drop for Prompt {
    fn drop(&mut self) {
        self.window.destroy();
    }
}
