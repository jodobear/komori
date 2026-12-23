//! Request one local file or folder at a time through the desktop portal.
//! GTK 4.18.6 crashed on a cancelled reply with an empty result dictionary.
use crate::inspect::Pair;
use gtk::{gio, glib, prelude::*};
use std::{cell::Cell, collections::HashMap, path::PathBuf};

pub type Selection = Result<Pair, &'static str>;
pub type RecordingSelection = Result<Folder, &'static str>;
pub const CANCELLED: &str = "Open cancelled";
pub const UNAVAILABLE: &str = "File chooser unavailable";
pub const RECORDING_CANCELLED: &str = "Recording selection cancelled";
const INVALID: &str = "Choose one local file";
const RECORDING_INVALID: &str = "Choose one local recording folder";
const RECORDING_UNAVAILABLE: &str = "Recording chooser unavailable. \
    Start the desktop file chooser portal or use komori --recording DIRECTORY.";
const PORTAL: &str = "org.freedesktop.portal.Desktop";
const DESKTOP: &str = "/org/freedesktop/portal/desktop";
const CHOOSER: &str = "org.freedesktop.portal.FileChooser";
const REQUEST: &str = "org.freedesktop.portal.Request";

#[derive(Clone)]
pub struct Folder(pub PathBuf);

// Relm4 messages may be traced. Keep the selected path out of them.
impl std::fmt::Debug for Folder {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Folder(..)")
    }
}

enum Kind {
    File,
    Folder,
}

fn decode(response: &glib::Variant) -> Result<PathBuf, &'static str> {
    type Response = (u32, HashMap<String, glib::Variant>);
    if !response.is::<Response>() {
        return Err(INVALID);
    }
    let (code, fields) = response.get::<Response>().ok_or(INVALID)?;
    match code {
        1 => return Err(CANCELLED),
        0 => {}
        _ => return Err(UNAVAILABLE),
    }
    if fields.len() != response.child_value(1).n_children() {
        return Err(INVALID);
    }
    let uris = fields
        .get("uris")
        .filter(|v| v.is::<Vec<String>>() && v.n_children() == 1)
        .and_then(|v| v.get::<Vec<String>>())
        .ok_or(INVALID)?;
    let [uri] = uris.as_slice() else {
        return Err(INVALID);
    };
    if !uri.starts_with("file:///") || uri.starts_with("file:////") || uri.contains(['?', '#']) {
        return Err(INVALID);
    }
    let (path, host) = glib::filename_from_uri(uri).map_err(|_| INVALID)?;
    if host.is_some() || !path.is_absolute() {
        return Err(INVALID);
    }
    Ok(path)
}

async fn select_path(
    bus: &gio::DBusConnection,
    owner: &str,
    request: &gio::Cancellable,
    title: &str,
    kind: Kind,
) -> Result<PathBuf, &'static str> {
    if request.is_cancelled() {
        return Err(CANCELLED);
    }
    let token = glib::uuid_string_random().replace('-', "_");
    let sender = bus.unique_name().ok_or(UNAVAILABLE)?;
    let sender = sender.trim_start_matches(':').replace('.', "_");
    let path = format!("/org/freedesktop/portal/desktop/request/{sender}/{token}");
    let mut options = HashMap::from([
        ("handle_token", token.to_variant()),
        ("modal", true.to_variant()),
        ("multiple", false.to_variant()),
    ]);
    if matches!(kind, Kind::Folder) {
        options.insert("directory", true.to_variant());
    }

    // Subscribe before OpenFile, even for a response racing the method return.
    let (tx, rx) = relm4::channel();
    let once = Cell::new(Some(tx));
    let _subscription = bus.subscribe_to_signal(
        Some(owner),
        Some(REQUEST),
        Some("Response"),
        Some(&path),
        None,
        gio::DBusSignalFlags::NONE,
        move |signal| {
            if let Some(tx) = once.take() {
                let _ = tx.send(decode(signal.parameters));
            }
        },
    );
    let connection = bus.clone();
    let handle = path.clone();
    let destination = owner.to_owned();
    let hook = request.connect_cancelled(move |_| {
        let close =
            gio::DBusMessage::new_method_call(Some(&destination), &handle, Some(REQUEST), "Close");
        close.set_flags(
            gio::DBusMessageFlags::NO_REPLY_EXPECTED | gio::DBusMessageFlags::NO_AUTO_START,
        );
        let _ = connection.send_message(&close, gio::DBusSendMessageFlags::NONE);
    });
    let mut opened = false;
    let choose = async {
        let reply = bus
            .call_future(
                Some(owner),
                DESKTOP,
                CHOOSER,
                "OpenFile",
                Some(&("", title, options).to_variant()),
                Some(&<(glib::variant::ObjectPath,)>::static_variant_type()),
                gio::DBusCallFlags::NONE,
                5000,
            )
            .await
            .map_err(|_| UNAVAILABLE)?;
        let (actual,) = reply
            .get::<(glib::variant::ObjectPath,)>()
            .ok_or(UNAVAILABLE)?;
        if actual.as_str() != path {
            return Err(UNAVAILABLE);
        }
        opened = true;
        rx.recv().await.ok_or(UNAVAILABLE)?
    };
    let result = gio::CancellableFuture::new(choose, request.clone()).await;
    // A timed-out call can still leave a dialog. Close only our own predicted
    // request, never an unrelated handle in a malformed reply.
    if !opened {
        request.cancel();
    }
    if let Some(hook) = hook {
        request.disconnect_cancelled(hook);
    }
    result.unwrap_or(Err(UNAVAILABLE))
}

struct Portal {
    proxy: gio::DBusProxy,
    owner: glib::GString,
}

impl Portal {
    async fn connect(request: &gio::Cancellable) -> Result<Self, &'static str> {
        let bus = relm4::main_application()
            .dbus_connection()
            .ok_or(UNAVAILABLE)?;
        // Activate once and bind every choice in this operation to the same owner.
        let connect = gio::DBusProxy::new_future(
            &bus,
            gio::DBusProxyFlags::DO_NOT_LOAD_PROPERTIES
                | gio::DBusProxyFlags::DO_NOT_CONNECT_SIGNALS,
            None,
            Some(PORTAL),
            DESKTOP,
            CHOOSER,
        );
        let proxy = gio::CancellableFuture::new(connect, request.clone())
            .await
            .map_err(|_| CANCELLED)?
            .map_err(|_| UNAVAILABLE)?;
        let owner = proxy.name_owner().ok_or(UNAVAILABLE)?;
        let pending = request.clone();
        proxy.connect_g_name_owner_notify(move |_| pending.cancel());
        Ok(Self { proxy, owner })
    }

    async fn select(
        &self,
        request: &gio::Cancellable,
        window: &impl Fn() -> Option<String>,
        title: &str,
        kind: Kind,
    ) -> Result<PathBuf, &'static str> {
        let current = || self.proxy.name_owner().as_deref() == Some(self.owner.as_str());
        if !current() {
            return Err(UNAVAILABLE);
        }
        let title = prompt(window, title)?;
        let result =
            select_path(&self.proxy.connection(), &self.owner, request, &title, kind).await;
        if !current() {
            return Err(UNAVAILABLE);
        }
        result
    }
}

fn prompt(window: &impl Fn() -> Option<String>, title: &str) -> Result<String, &'static str> {
    let owner = window().ok_or(CANCELLED)?;
    Ok(format!("{title} · {owner}"))
}

pub async fn open(request: &gio::Cancellable, window: impl Fn() -> Option<String>) -> Selection {
    let portal = Portal::connect(request).await?;
    let manifest = portal
        .select(
            request,
            &window,
            "Choose the signed manifest (1 of 2)",
            Kind::File,
        )
        .await?;
    let html = portal
        .select(
            request,
            &window,
            "Choose the napplet HTML (2 of 2)",
            Kind::File,
        )
        .await?;
    Ok(Pair::new(manifest, html))
}

pub async fn recording(
    request: &gio::Cancellable,
    window: impl Fn() -> Option<String>,
) -> RecordingSelection {
    async {
        Portal::connect(request)
            .await?
            .select(request, &window, "Choose a recording folder", Kind::Folder)
            .await
            .map(Folder)
    }
    .await
    .map_err(|reason| match reason {
        CANCELLED => RECORDING_CANCELLED,
        INVALID => RECORDING_INVALID,
        _ => RECORDING_UNAVAILABLE,
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn closing_between_file_prompts_retires_the_owner() {
        let live = Cell::new(true);
        let window = || live.get().then(|| "Komori #2".to_owned());
        assert_eq!(prompt(&window, "Manifest").unwrap(), "Manifest · Komori #2");
        live.set(false);
        assert_eq!(prompt(&window, "HTML"), Err(CANCELLED));
    }

    #[test]
    fn cancelled_portal_reply_needs_no_uris_and_cannot_select_files() {
        let empty = HashMap::<&str, glib::Variant>::new();
        assert_eq!(decode(&(1_u32, &empty).to_variant()), Err(CANCELLED));
        let stale = HashMap::from([("uris", ["file:///private/old.html"].to_variant())]);
        assert_eq!(decode(&(1_u32, stale).to_variant()), Err(CANCELLED));
        assert_eq!(decode(&(0_u32, empty).to_variant()), Err(INVALID));
    }

    #[test]
    fn accepts_one_local_uri_only() {
        let paths = |uris: &[&str]| {
            decode(&(0_u32, HashMap::from([("uris", uris.to_variant())])).to_variant())
        };
        assert_eq!(
            paths(&["file:///tmp/the%20build"]),
            Ok(PathBuf::from("/tmp/the build"))
        );
        for bad in [
            &[][..],
            &["file:///tmp/one", "file:///tmp/two"],
            &["https://example.invalid/file"],
            &["file://example.invalid/tmp/one"],
            &["file:///tmp/one?file=two"],
            &["file:///tmp/one#two"],
            &["file:///tmp/one%00two"],
            &["/tmp/not-a-uri"],
        ] {
            assert_eq!(paths(bad), Err(INVALID));
        }
        let tuple = HashMap::from([("uris", ("file:///tmp/wrong-type",).to_variant())]);
        assert_eq!(decode(&(0_u32, tuple).to_variant()), Err(INVALID));
        let duplicate = ["file:///tmp/old", "file:///tmp/new"]
            .map(|uri| glib::variant::DictEntry::new("uris", [uri].to_variant()));
        assert_eq!(
            decode(&(0_u32, duplicate.as_slice()).to_variant()),
            Err(INVALID)
        );
        assert_eq!(decode(&"unrelated".to_variant()), Err(INVALID));
    }
}
