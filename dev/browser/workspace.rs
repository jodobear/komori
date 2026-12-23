//! A single private workspace, driven by native GTK actions on virtual KWin.
use super::*;
use bech32::{Bech32, Checksum};
use komori::admission::{ARTIFACT_LIMIT, MANIFEST_LIMIT, ManifestTarget, VerifiedManifest};
use pair::read_local;

pub(super) fn active() -> bool {
    env::var("CASE").as_deref() == Ok("author-workspace")
}

// None means the address matched a signed event without a prepared preview.
fn verify(target: ManifestTarget<'_>) -> Result<Option<Build>, Refusal> {
    let raw = read_local(Path::new("/tmp/manifest.json"), MANIFEST_LIMIT).expect("staged manifest");
    let manifest = VerifiedManifest::verify(&raw, target)?;
    // Only this fixture has matching, independently prepared frames.
    let prepared = FixtureSessions::original();
    if manifest.manifest_id() != prepared.manifest_id() {
        return Ok(None);
    }
    let html = read_local(Path::new("/tmp/index.html"), ARTIFACT_LIMIT).expect("staged HTML");
    let build = manifest.verify_artifact(&html)?;

    if build.artifact() != prepared.artifact() {
        return Err(Refusal::Bytes);
    }
    Ok(Some(build))
}

struct Pin {
    event_id: String,
}

pub(super) struct Controls {
    pub open: gtk::Button,
    pub preview: gtk::Button,
    pin: Option<Pin>,
}

impl Controls {
    pub(super) fn inspect(&mut self) -> Result<Option<Build>, Refusal> {
        self.pin = None;
        let raw =
            read_local(Path::new("/tmp/address"), Bech32::CODE_LENGTH).expect("staged address");
        let address = std::str::from_utf8(&raw)
            .ok()
            .and_then(|input| address::decode(input).ok())
            .ok_or(Refusal::Identity)?;
        let target = address.target();
        if !matches!(target, ManifestTarget::Named { .. }) {
            return Err(Refusal::Identity);
        }
        let build = verify(target)?;
        self.pin = build.as_ref().map(|selected| Pin {
            event_id: selected.manifest_id().into(),
        });
        Ok(build)
    }

    pub(super) fn verify(&self) -> Result<Build, Refusal> {
        let pin = self.pin.as_ref().expect("inspected workspace");
        verify(ManifestTarget::Exact {
            event_id: &pin.event_id,
            publisher: None,
        })?
        .ok_or(Refusal::Identity)
    }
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
    Controls {
        open,
        preview,
        pin: None,
    }
}
