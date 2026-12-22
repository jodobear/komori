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

pub(super) fn install(
    bar: &gtk::Box,
    sender: &ComponentSender<Demo>,
    reload: &gtk::Button,
    close: &gtk::Button,
) -> gtk::Button {
    let app = relm4::main_application();
    let open = gtk::Button::with_label("Open");
    bar.append(&open);
    let preview = gtk::Button::with_label("Preview");
    preview.set_sensitive(false);
    bar.append(&preview);
    close.set_sensitive(false);
    for (name, button, key) in [
        ("open", &open, "<Primary>o"),
        ("preview", &preview, "<Primary>Return"),
        ("reload", reload, "<Primary>r"),
        ("close", close, "<Primary>q"),
    ] {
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
    let inspect = sender.clone();
    open.connect_clicked(move |button| {
        button.set_sensitive(false);
        inspect.input(Action::Inspect);
    });
    let launch = sender.clone();
    preview.connect_clicked(move |button| {
        button.set_sensitive(false);
        launch.input(Action::Preview);
    });
    preview
}
