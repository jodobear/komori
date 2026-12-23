//! Native review for the existing, unanswered workspace test prompt.
use super::*;
use komori::sessions::Scope;
use serde_json::{Value, json};
use std::time::Instant;

const PREVIEW_LABEL: &str = "Preview frame";

pub(super) fn active() -> bool {
    env::var("CASE").as_deref() == Ok("author-workspace")
        && Path::new("/lab/request-review").is_file()
}

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(super) struct ViewId {
    generation: u8,
    serial: u64,
}

#[derive(Clone, Copy, Debug)]
pub(super) enum Message {
    Review(u8),
    Dismiss(ViewId),
    Deny(ViewId),
    Deadline(u8, Duration),
    ReplayDeny,
}

#[derive(Clone, Copy)]
pub(super) enum End {
    Denied,
    Expired,
}

impl End {
    pub(super) fn name(self) -> &'static str {
        match self {
            Self::Denied => "denied",
            Self::Expired => "expired",
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Denied => "Host test request denied",
            Self::Expired => "Host test request expired",
        }
    }
}

struct Review {
    id: ViewId,
    panel: gtk::Box,
}

pub(super) struct Controls {
    window: gtk::ApplicationWindow,
    close: gtk::Button,
    container: gtk::Box,
    row: gtk::Box,
    preview: glib::WeakRef<gtk::Frame>,
    toggle: gtk::Button,
    marker: gtk::Label,
    review_button: Option<gtk::Button>,
    review: Option<Review>,
    serial: u64,
    replay: Option<ViewId>,
    started: Instant,
}

impl Controls {
    pub(super) fn new(
        window: &gtk::ApplicationWindow,
        close: &gtk::Button,
        preview: &gtk::Frame,
        started: Instant,
        sender: &ComponentSender<Demo>,
    ) -> Self {
        let container = gtk::Box::new(gtk::Orientation::Vertical, 4);
        let row = gtk::Box::new(gtk::Orientation::Horizontal, 12);
        let toggle = gtk::Button::with_label("Collapse preview");
        preview.update_property(&[gtk::accessible::Property::Label(PREVIEW_LABEL)]);
        let preview = preview.downgrade();
        toggle.connect_clicked({
            let preview = preview.clone();
            move |toggle| {
                let Some(preview) = preview.upgrade() else {
                    return;
                };
                let collapsed = preview.is_visible();
                preview.set_visible(!collapsed);
                toggle.set_label(if collapsed {
                    "Expand preview"
                } else {
                    "Collapse preview"
                });
            }
        });
        let marker = label("Host test request pending", "state");
        marker.set_hexpand(true);
        row.append(&marker);
        row.append(&toggle);
        container.append(&row);
        container.set_visible(false);

        let replay = gtk::gio::SimpleAction::new("replay-test-deny", None);
        let input = sender.clone();
        replay.connect_activate(move |_, _| input.input(Action::Request(Message::ReplayDeny)));
        let app = relm4::main_application();
        app.add_action(&replay);
        app.set_accels_for_action("app.replay-test-deny", &["F12"]);

        Self {
            window: window.clone(),
            close: close.clone(),
            container,
            row,
            preview,
            toggle,
            marker,
            review_button: None,
            review: None,
            serial: 0,
            replay: None,
            started,
        }
    }

    pub(super) fn widget(&self) -> &gtk::Box {
        &self.container
    }

    pub(super) fn pending(
        &mut self,
        session: &mut FixtureSessions,
        sender: &ComponentSender<Demo>,
    ) {
        let generation = session.generation;
        let (_, scope) = session
            .host
            .inspect(session.held.as_ref().expect("pending review prompt"))
            .expect("new test request");
        let deadline = scope.until();
        let before = gtk::prelude::GtkWindowExt::focus(&self.window);
        let before_name = self.focus_name(before.as_ref());
        self.marker.set_label("Host test request pending");
        let button = gtk::Button::with_label("Review");
        let input = sender.clone();
        button.connect_clicked(move |_| input.input(Action::Request(Message::Review(generation))));
        self.row.insert_child_after(&button, Some(&self.marker));
        assert!(self.review_button.replace(button).is_none());
        self.container.set_visible(true);
        let after = gtk::prelude::GtkWindowExt::focus(&self.window);
        let after_name = self.focus_name(after.as_ref());
        let focus_change = if before == after {
            "unchanged"
        } else {
            "changed"
        };
        observe!("KREQUEST pending {generation} {}", deadline.as_nanos());
        observe!("KREQUEST focus {generation} {focus_change} {before_name} {after_name}");
        self.schedule(generation, deadline, sender);
    }

    fn focus_name(&self, widget: Option<&gtk::Widget>) -> Value {
        let Some(widget) = widget else {
            return Value::Null;
        };
        let button = widget.clone().downcast::<gtk::Button>().ok().or_else(|| {
            widget
                .ancestor(gtk::Button::static_type())?
                .downcast::<gtk::Button>()
                .ok()
        });
        if let Some(label) = button.and_then(|button| button.label())
            && !label.is_empty()
        {
            return Value::String(label.to_string());
        }
        if self
            .preview
            .upgrade()
            .is_some_and(|preview| widget == preview.upcast_ref::<gtk::Widget>())
        {
            return Value::String(PREVIEW_LABEL.to_owned());
        }
        json!({
            "unlabelled": true,
            "gtk_role": format!("{:?}", widget.accessible_role()),
            "gtk_type": widget.type_().name()
        })
    }

    fn schedule(&self, generation: u8, deadline: Duration, sender: &ComponentSender<Demo>) {
        let remaining = deadline.saturating_sub(self.started.elapsed());
        // GLib takes whole milliseconds. Round up and recheck with the host clock.
        let delay = Duration::from_millis(remaining.as_nanos().div_ceil(1_000_000) as u64);
        let input = sender.clone();
        glib::timeout_add_local_once(delay, move || {
            input.input(Action::Request(Message::Deadline(generation, deadline)));
        });
    }

    pub(super) fn retire(&mut self, reloading: bool) {
        if let Some(id) = self.close_review()
            && reloading
        {
            // The fixture replays this same ID after the next bind via F12.
            self.replay = Some(id);
        }
        self.remove_button();
        self.container.set_visible(false);
        if reloading && let Some(preview) = self.preview.upgrade() {
            // The existing bound capture needs the fresh preview visible.
            preview.set_visible(true);
            self.toggle.set_label("Collapse preview");
        }
    }

    fn close_review(&mut self) -> Option<ViewId> {
        let review = self.review.take()?;
        self.window.set_default_widget(gtk::Widget::NONE);
        self.container.remove(&review.panel);
        Some(review.id)
    }

    fn remove_button(&mut self) {
        if let Some(button) = self.review_button.take() {
            self.row.remove(&button);
        }
    }

    fn finish(&mut self, session: &mut FixtureSessions, end: End) {
        session.request_end = Some(end);
        session.record(match end {
            End::Denied => Event::TestPromptDenied,
            End::Expired => Event::TestPromptExpired,
        });
        self.close_review();
        self.remove_button();
        self.marker.set_label(end.label());
    }

    fn expired(&mut self, session: &mut FixtureSessions) {
        session.held.take();
        self.finish(session, End::Expired);
        observe!("KREQUEST expired {}", session.generation);
    }

    fn deadline(&mut self, session: &mut FixtureSessions) -> Option<Duration> {
        let held = session.held.as_ref().expect("pending review prompt");
        match session.host.inspect(held) {
            Ok((_, scope)) => Some(scope.until()),
            Err(komori::Error::Revoked) => {
                self.expired(session);
                None
            }
            Err(error) => panic!("check test request deadline: {error:?}"),
        }
    }

    fn show(
        &mut self,
        session: &mut FixtureSessions,
        generation: u8,
        sender: &ComponentSender<Demo>,
    ) {
        if session.generation != generation || self.review.is_some() || self.review_button.is_none()
        {
            return;
        }
        let held = session.held.as_ref().expect("pending review prompt");
        let (deadline, fields) = match session.host.inspect(held) {
            Ok((build, scope)) => (scope.until(), review_fields(generation, build, scope)),
            Err(komori::Error::Revoked) => {
                self.expired(session);
                return;
            }
            Err(error) => panic!("inspect test request: {error:?}"),
        };
        self.serial = self.serial.checked_add(1).expect("test review ID");
        let id = ViewId {
            generation,
            serial: self.serial,
        };
        let panel = gtk::Box::new(gtk::Orientation::Vertical, 0);
        for field in fields {
            let field = label(&field, "meta");
            field.set_wrap(true);
            field.set_wrap_mode(gtk::pango::WrapMode::WordChar);
            panel.append(&field);
        }
        let buttons = gtk::Box::new(gtk::Orientation::Horizontal, 8);
        let deny = gtk::Button::with_label("Deny");
        let dismiss = gtk::Button::with_label("Dismiss");
        for (button, action) in [(&deny, Message::Deny(id)), (&dismiss, Message::Dismiss(id))] {
            let input = sender.clone();
            button.connect_clicked(move |_| input.input(Action::Request(action)));
            buttons.append(button);
        }
        panel.append(&buttons);
        self.container.append(&panel);
        self.review_button.as_ref().unwrap().set_sensitive(false);
        self.review = Some(Review { id, panel });
        self.window.set_default_widget(Some(&deny));
        deny.grab_focus();
        observe!(
            "KREQUEST review {generation} {} {}",
            id.serial,
            deadline.as_nanos()
        );
    }

    pub(super) fn dispatch(
        &mut self,
        message: Message,
        session: &mut FixtureSessions,
        sender: &ComponentSender<Demo>,
    ) {
        match message {
            Message::Review(generation) => self.show(session, generation, sender),
            Message::Dismiss(id) if self.review.as_ref().is_some_and(|review| review.id == id) => {
                if self.deadline(session).is_some() {
                    self.replay = self.close_review();
                    let button = self.review_button.as_ref().expect("pending review");
                    button.set_sensitive(true);
                    button.grab_focus();
                    observe!("KREQUEST dismiss {} {}", id.generation, id.serial);
                }
            }
            Message::Deny(id) => self.deny(session, id),
            Message::Deadline(generation, deadline)
                if session.generation == generation && self.review_button.is_some() =>
            {
                if let Some(until) = self.deadline(session) {
                    assert_eq!(until, deadline);
                    self.schedule(generation, until, sender);
                } else {
                    observe!(
                        "KREQUEST deadline {generation} {} {}",
                        deadline.as_nanos(),
                        self.started.elapsed().as_nanos()
                    );
                }
            }
            Message::ReplayDeny if self.review.is_some() => {
                if let Some(id) = self.replay.take() {
                    self.deny(session, id);
                }
            }
            _ => (),
        }
    }

    fn deny(&mut self, session: &mut FixtureSessions, id: ViewId) {
        if self.review.as_ref().is_none_or(|review| review.id != id) {
            observe!("KREQUEST stale {} {}", id.generation, id.serial);
            return;
        }
        let held = session.held.take().expect("review of pending test request");
        match session.host.reject(held) {
            Ok(()) => {
                self.finish(session, End::Denied);
                self.close.grab_focus();
                observe!("KREQUEST denied {} {}", id.generation, id.serial);
            }
            Err(komori::Error::Revoked) => self.expired(session),
            Err(error) => panic!("reject test request: {error:?}"),
        }
    }
}

fn review_fields(generation: u8, build: &Build, scope: &Scope) -> [String; 9] {
    let deadline = scope.until();
    [
        format!("Generation {generation}"),
        format!("Identifier {}", build.identifier()),
        format!("Event ID {}", build.manifest_id()),
        format!("Publisher {}", build.publisher()),
        format!("HTML SHA-256 {}", build.hash()),
        "Operation kind-0 profile read".into(),
        format!("Target author {}", scope.author()),
        format!("Destination {}", scope.source()),
        format!(
            "Expires at {}.{:09} s on lab clock",
            deadline.as_secs(),
            deadline.subsec_nanos()
        ),
    ]
}
