//! A single private workspace, driven by native GTK actions on virtual KWin.
use super::*;
#[path = "../../desktop/src/pair.rs"]
mod pair;
use pair::{Failure, Pair};

pub(super) fn active() -> bool {
    env::var("CASE").as_deref() == Ok("author-workspace")
}

pub(super) fn verify() -> Result<Build, Refusal> {
    let pair = Pair::new("/tmp/manifest.json", "/tmp/index.html");
    match pair.verify() {
        Ok(build) => {
            // Only this frozen pair has matching, independently prepared frames.
            let pinned = FixtureSessions::original();
            assert_eq!(build.manifest_id(), pinned.manifest_id());
            assert_eq!(build.artifact(), pinned.artifact());
            Ok(build)
        }
        Err(Failure::Refused(reason)) => Err(reason),
        Err(Failure::Unreadable(input)) => panic!("missing staged {input}"),
    }
}

pub(super) struct Controls {
    pub open: gtk::Button,
    pub preview: gtk::Button,
}

pub(super) fn install(
    bar: &gtk::Box,
    sender: &ComponentSender<Demo>,
    reload: &gtk::Button,
    close: &gtk::Button,
) -> Controls {
    let app = relm4::main_application();
    let open = gtk::Button::with_label("Open");
    bar.append(&open);
    let preview = gtk::Button::with_label("Preview");
    bar.append(&preview);
    let buttons = [&open, &preview, reload, close];
    for button in buttons {
        button.set_sensitive(false);
    }
    for (name, button, key, message) in [
        ("open", &open, "<Primary>o", Action::Inspect),
        ("preview", &preview, "<Primary>Return", Action::Preview),
        ("reload", reload, "<Primary>r", Action::Reload),
        ("close", close, "<Primary>q", Action::Retire),
    ] {
        let input = sender.clone();
        let controls = buttons.map(|button| button.downgrade());
        button.connect_clicked(move |button| {
            if button.is_sensitive() {
                for control in controls.iter().filter_map(glib::WeakRef::upgrade) {
                    control.set_sensitive(false);
                }
                input.input(message.clone());
            }
        });
        let action = gtk::gio::SimpleAction::new(name, None);
        let button = button.clone();
        action.connect_activate(move |_, _| {
            if button.is_sensitive() {
                button.emit_clicked();
            }
        });
        app.add_action(&action);
        app.set_accels_for_action(&format!("app.{name}"), &[key]);
    }
    Controls { open, preview }
}
