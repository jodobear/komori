//! A single private workspace, driven by native GTK actions on virtual KWin.
use super::*;
use bech32::{Bech32, Checksum};
use komori::admission::{ArtifactAdmission, ManifestTarget, VerifiedManifest};
use pair::read_local;

#[path = "../../desktop/src/replay/artifact.rs"]
mod artifact;
#[path = "../../desktop/src/replay/recording.rs"]
mod recording;
use recording::{Recording, Winner};

const RECORDING: &str = "/tmp/recording";

pub(super) fn active() -> bool {
    env::var("CASE").as_deref() == Ok("author-workspace")
        || sibling_close_active()
        || replacement::active()
        || recovery::active()
        || pending_shutdown()
}

pub(super) fn pending_shutdown() -> bool {
    matches!(
        env::var("CASE").as_deref(),
        Ok("author-quit" | "author-close" | "author-interrupt")
    )
}

#[derive(Debug)]
pub(super) enum Failure {
    Recording,
    Artifact,
    Unprepared,
    Refused(Refusal),
}

impl From<Refusal> for Failure {
    fn from(reason: Refusal) -> Self {
        Self::Refused(reason)
    }
}

impl std::fmt::Display for Failure {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Recording => f.write_str("Cannot read the local recording."),
            Self::Artifact => f.write_str("Cannot read the signed HTML."),
            Self::Unprepared => f.write_str("No prepared preview for this event."),
            Self::Refused(reason) => write!(f, "{reason}"),
        }
    }
}

// None means the address matched a signed event without a prepared preview.
fn verify(
    target: ManifestTarget<'_>,
    history: &mut History,
) -> Result<(Pin, Option<Build>), Failure> {
    let Recording { count, winner } = Recording::select(target, Path::new(RECORDING), &|| false)
        .map_err(|_| Failure::Recording)?;
    let Some(Winner { reason, manifest }) = winner else {
        observe!("KSELECT {count} missing");
        return Err(Refusal::Identity.into());
    };
    observe!("KSELECT {count} {reason:?}");
    let selected = manifest?;
    history.push(Event::Selected);
    let manifest = selected.manifest();
    let pin = Pin {
        event_id: manifest.manifest_id().into(),
        publisher: manifest.publisher().into(),
    };

    // The independent original and plans qualify exactly one signed event.
    match VerifiedManifest::verify(
        FIXTURE_MANIFEST,
        ManifestTarget::Exact {
            event_id: manifest.manifest_id(),
            publisher: Some(manifest.publisher()),
        },
    ) {
        Ok(_) => (),
        Err(Refusal::Identity) => return Ok((pin, None)),
        Err(reason) => return Err(reason.into()),
    }

    let admission = selected.fetch(|| false).map_err(|failure| match failure {
        artifact::Failure::Refused(reason) => Failure::Refused(reason),
        _ => Failure::Artifact,
    })?;
    let build = match admission {
        ArtifactAdmission::Eligible(build) => build,
        ArtifactAdmission::RequiredUnavailable { required, .. } => {
            return Err(Refusal::Required(required).into());
        }
    };
    if build.artifact() != FixtureSessions::original().artifact() {
        return Err(Refusal::Bytes.into());
    }
    Ok((pin, Some(build)))
}

pub(super) struct Pin {
    pub event_id: String,
    pub publisher: String,
}

impl Pin {
    pub(super) fn verify(&self, history: &mut History) -> Result<Build, Failure> {
        if replacement::active() || recovery::active() {
            observe!("KPIN exact {} {}", self.event_id, self.publisher);
        }
        verify(
            ManifestTarget::Exact {
                event_id: &self.event_id,
                publisher: Some(&self.publisher),
            },
            history,
        )?
        .1
        .ok_or(if replacement::active() {
            Failure::Unprepared
        } else {
            Refusal::Identity.into()
        })
    }

    pub(super) fn from_build(build: &Build) -> Self {
        Self {
            event_id: build.manifest_id().into(),
            publisher: build.publisher().into(),
        }
    }
}

pub(super) struct Controls {
    pub open: gtk::Button,
    pub preview: gtk::Button,
    pub(super) pin: Option<Pin>,
}

impl Controls {
    pub(super) fn inspect(&mut self, history: &mut History) -> Result<Option<Build>, Failure> {
        self.pin = None;
        let raw = read_local(Path::new("/tmp/address"), Bech32::CODE_LENGTH)
            .map_err(|_| Failure::Recording)?;
        let address = std::str::from_utf8(&raw)
            .ok()
            .and_then(|input| address::decode(input).ok())
            .ok_or(Refusal::Identity)?;
        let target = address.target();
        if !matches!(target, ManifestTarget::Named { .. }) {
            return Err(Refusal::Identity.into());
        }
        let (pin, build) = verify(target, history)?;
        if replacement::active() || build.is_some() {
            self.pin = Some(pin);
        }
        Ok(build)
    }

    pub(super) fn verify(&self, history: &mut History) -> Result<Build, Failure> {
        self.pin.as_ref().ok_or(Refusal::Identity)?.verify(history)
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
        if name != "close" || !pending_shutdown() {
            app.set_accels_for_action(&format!("app.{name}"), &[key]);
        }
    }
    if pending_shutdown() {
        let quit = gtk::gio::SimpleAction::new("quit", None);
        let input = sender.clone();
        quit.connect_activate(move |_, _| input.input(Action::Stop("quit")));
        app.add_action(&quit);
        app.set_accels_for_action("app.quit", &["<Primary>q"]);
    }
    Controls {
        open,
        preview,
        pin: None,
    }
}
