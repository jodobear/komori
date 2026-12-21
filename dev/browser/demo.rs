//! Single-fixture WebKit client. Only session.py and owner.rs drive this lab.
use gtk::{glib, prelude::*};
use relm4::prelude::*;
use std::os::unix::fs::FileTypeExt;
use std::path::Path;
use std::time::Duration;
use std::{env, fs, io};

const DIGEST: &str = "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163";

fn main() -> io::Result<()> {
    // SAFETY: getppid takes no arguments and has no prerequisites.
    let parent = unsafe { libc::getppid() };
    if env::args_os().len() != 1
        || env::current_exe()? != Path::new("/lab/demo")
        || fs::read_link(format!("/proc/{parent}/exe"))? != Path::new("/lab/owner")
        || !matches!(
            env::var("CASE").as_deref(),
            Ok("bind-demo"
                | "author-ready"
                | "author-inert"
                | "author-missing"
                | "author-frame"
                | "author-hint"
                | "author-partial")
        )
        || env::var("WAYLAND_DISPLAY").as_deref() != Ok("koodu-test")
        || env::var("XDG_RUNTIME_DIR").as_deref() != Ok("/run/test")
        || env::var("GDK_BACKEND").as_deref() != Ok("wayland")
        || env::var_os("WAYLAND_SOCKET").is_some()
        || !fs::metadata("/run/test/koodu-test")?
            .file_type()
            .is_socket()
        || !fs::read_to_string("/proc/net/dev")?
            .lines()
            .skip(2)
            .filter_map(|row| row.split_once(':').map(|(name, _)| name.trim()))
            .eq(["lo"])
        || glib::compute_checksum_for_data(
            glib::ChecksumType::Sha256,
            &fs::read("/lab/input.html")?,
        )
        .as_deref()
            != Some(DIGEST)
    {
        return Err(io::Error::other("expected isolated fixture supervisor"));
    }
    let app = RelmApp::new("org.koodu.Fixture");
    app.allow_multiple_instances(true);
    app.run::<Demo>(());
    Ok(())
}

mod webkit {
    use super::*;
    use glib::translate::{ToGlibPtr, from_glib, from_glib_full, from_glib_none};
    use std::ffi::{c_char, c_void};
    use std::ptr::{null, null_mut};

    type Ptr = *mut c_void;
    #[link(name = "webkitgtk-6.0")]
    unsafe extern "C" {
        fn webkit_get_major_version() -> u32;
        fn webkit_get_minor_version() -> u32;
        fn webkit_get_micro_version() -> u32;
        fn webkit_web_context_get_default() -> Ptr;
        fn webkit_web_context_set_web_process_extensions_directory(
            context: Ptr,
            path: *const c_char,
        );
        fn webkit_network_session_new_ephemeral() -> *mut glib::gobject_ffi::GObject;
        fn webkit_web_view_get_type() -> glib::ffi::GType;
        fn webkit_web_view_get_settings(view: Ptr) -> *mut glib::gobject_ffi::GObject;
        fn webkit_policy_decision_ignore(decision: Ptr);
        fn webkit_navigation_policy_decision_get_navigation_action(decision: Ptr) -> Ptr;
        fn webkit_navigation_action_get_request(action: Ptr) -> Ptr;
        fn webkit_uri_request_get_uri(request: Ptr) -> *const c_char;
        fn webkit_permission_request_deny(request: Ptr);
        fn webkit_web_view_load_uri(view: Ptr, uri: *const c_char);
        fn webkit_web_view_stop_loading(view: Ptr);
        fn webkit_web_view_evaluate_javascript(
            view: Ptr,
            script: *const c_char,
            length: isize,
            world: *const c_char,
            source: *const c_char,
            cancellable: Ptr,
            callback: gtk::gio::ffi::GAsyncReadyCallback,
            data: Ptr,
        );
    }

    pub(super) struct View(gtk::Widget);

    impl View {
        pub(super) fn new(sender: ComponentSender<Demo>) -> Self {
            // SAFETY: GTK main thread. Session constructor transfers ownership.
            // Set the extension directory before constructing the first WebView.
            let (session, ty): (glib::Object, glib::Type) = unsafe {
                if Path::new("/lab/frames.so").is_file() {
                    webkit_web_context_set_web_process_extensions_directory(
                        webkit_web_context_get_default(),
                        c"/lab".as_ptr(),
                    );
                }
                (
                    from_glib_full(webkit_network_session_new_ephemeral()),
                    from_glib(webkit_web_view_get_type()),
                )
            };
            let view = glib::Object::builder_with_type(ty)
                .property("network-session", session)
                .build()
                .downcast::<gtk::Widget>()
                .expect("WebKitWebView is a GtkWidget");
            let result = Self(view);
            let settings = result.settings();
            settings.set_property("enable-webrtc", false);
            settings.set_property("enable-media-stream", false);
            result.0.connect_local("permission-request", false, |args| {
                let request = args[1]
                    .get::<glib::Object>()
                    .expect("WebKitPermissionRequest");
                // SAFETY: the signal lends its request until the handler returns.
                unsafe { webkit_permission_request_deny(request.as_ptr().cast()) };
                Some(true.to_value())
            });
            if env::var("CASE").as_deref() != Ok("bind-demo") {
                result.restrict_navigation();
            }
            let input = sender.clone();
            result
                .0
                .connect_local("web-process-terminated", false, move |_| {
                    input.input(Action::Stop("death"));
                    None
                });
            result
                .0
                .connect_notify_local(Some("title"), move |widget, _| {
                    if let Some(title) = widget
                        .property::<Option<String>>("title")
                        .filter(|t| !t.is_empty())
                    {
                        sender.input(Action::Title(title));
                    }
                });
            result
        }

        fn restrict_navigation(&self) {
            let step = std::cell::Cell::new(0);
            self.0.connect_local("decide-policy", false, move |args| {
                let decision = args[1].get::<glib::Object>().expect("WebKitPolicyDecision");
                // SAFETY: decide-policy supplies a WebKitPolicyDecisionType.
                // Only NAVIGATION_ACTION (0) exposes the request used here.
                // WebKit lends all pointers for the duration of the signal.
                let allow = unsafe {
                    match glib::gobject_ffi::g_value_get_enum(args[2].to_glib_none().0) {
                        2 => return Some(false.to_value()), // RESPONSE, default handling
                        0 => {
                            let action = webkit_navigation_policy_decision_get_navigation_action(
                                decision.as_ptr().cast(),
                            );
                            let request = webkit_navigation_action_get_request(action);
                            let uri = webkit_uri_request_get_uri(request);
                            assert!(!uri.is_null(), "missing navigation URI");
                            match std::ffi::CStr::from_ptr(uri).to_bytes() {
                                b"http://127.0.0.1:38765/start" if step.get() == 0 => {
                                    step.set(1);
                                    eprintln!("KNAV start");
                                    true
                                }
                                b"about:srcdoc" if matches!(step.get(), 1 | 3) => {
                                    step.set(step.get() + 1);
                                    eprintln!("KNAV srcdoc");
                                    true
                                }
                                b"http://127.0.0.1:38765/forbidden-navigation"
                                    if step.get() == 2 =>
                                {
                                    step.set(3);
                                    eprintln!("KNAV refused");
                                    false
                                }
                                _ => {
                                    eprintln!("KNAV unexpected");
                                    false
                                }
                            }
                        }
                        _ => {
                            eprintln!("KNAV new-window");
                            false
                        }
                    }
                };
                if !allow {
                    // SAFETY: the decision belongs to this signal invocation.
                    unsafe { webkit_policy_decision_ignore(decision.as_ptr().cast()) };
                }
                Some((!allow).to_value())
            });
        }

        pub(super) fn widget(&self) -> &gtk::Widget {
            &self.0
        }

        fn settings(&self) -> glib::Object {
            // SAFETY: self owns the live WebView, getter lends its settings.
            unsafe { from_glib_none(webkit_web_view_get_settings(self.0.as_ptr().cast())) }
        }

        pub(super) fn report(&self) {
            let settings = self.settings();
            let session = self.0.property::<glib::Object>("network-session");
            // SAFETY: these return the loaded library's version numbers.
            let (major, minor, micro) = unsafe {
                (
                    webkit_get_major_version(),
                    webkit_get_minor_version(),
                    webkit_get_micro_version(),
                )
            };
            println!(
                "[{major}, {minor}, {micro}, {}, {}, {}]",
                session.property::<bool>("is-ephemeral"),
                settings.property::<bool>("enable-webrtc"),
                settings.property::<bool>("enable-media-stream")
            );
        }

        pub(super) fn start(&self) {
            // SAFETY: live WebView and static URI.
            unsafe {
                webkit_web_view_load_uri(
                    self.0.as_ptr().cast(),
                    c"http://127.0.0.1:38765/start".as_ptr(),
                )
            }
        }

        pub(super) fn evaluate(&self, script: &'static std::ffi::CStr) {
            // SAFETY: static NUL-terminated script on the live WebView. The
            // supervisor observes completion through the parent document title.
            unsafe {
                webkit_web_view_evaluate_javascript(
                    self.0.as_ptr().cast(),
                    script.as_ptr(),
                    -1,
                    null(),
                    null(),
                    null_mut(),
                    None,
                    null_mut(),
                );
            }
        }

        pub(super) fn stop(&self) {
            // SAFETY: stop precedes unparenting the live WebView.
            unsafe { webkit_web_view_stop_loading(self.0.as_ptr().cast()) }
        }
    }
}

#[derive(Debug)]
enum Action {
    Ready,
    Go,
    ClickReload,
    ClickClose,
    Title(String),
    Reload,
    Retire,
    Stop(&'static str),
    Invalid,
}

struct Demo {
    view: webkit::View,
    root: gtk::ApplicationWindow,
    reload: gtk::Button,
    close: gtk::Button,
    status: gtk::Label,
    history: gtk::Label,
    stopping: bool,
}

fn label(text: &str, class: &str) -> gtk::Label {
    gtk::Label::builder()
        .label(text)
        .xalign(0.0)
        .css_classes([class])
        .build()
}

fn controls(sender: ComponentSender<Demo>, reload: gtk::Button, close: gtk::Button) {
    let input = sender.input_sender().clone();
    // Keep blocking pipe reads off GTK's main thread. Accept one fixed sequence.
    std::thread::spawn(move || {
        let mut lines = io::stdin().lines();
        for (expected, action) in [
            ("go", Action::Go),
            ("reload", Action::ClickReload),
            ("retire", Action::ClickClose),
            ("quit", Action::Stop("quit")),
            ("quit", Action::Stop("quit")),
        ] {
            if !matches!(lines.next(), Some(Ok(line)) if line == expected) {
                let _ = input.send(Action::Invalid);
                return;
            }
            if input.send(action).is_err() {
                return;
            }
        }
    });
    let interrupt = sender.clone();
    glib::spawn_future_local(async move {
        if tokio::signal::ctrl_c().await.is_ok() {
            interrupt.input(Action::Stop("interrupt"));
        }
    });
    let click = sender.clone();
    reload.connect_clicked(move |_| click.input(Action::Reload));
    close.connect_clicked(move |_| sender.input(Action::Retire));
}

// Only the fixed black-on-white fixture. Sample inside WebKit so the
// toolbar and timeline cannot make an empty preview look ready. The outer
// checker still requires the exact heading and status in the saved texture.
fn has_ink(pixels: &[u8], stride: usize, bounds: &gtk::graphene::Rect) -> bool {
    let left = bounds.x().ceil() as usize;
    let top = bounds.y().ceil() as usize;
    let right = (bounds.x() + bounds.width()).floor() as usize;
    let bottom = (bounds.y() + bounds.height()).floor() as usize;
    pixels
        .chunks_exact(stride)
        .take(bottom)
        .skip(top)
        .any(|row| {
            row.as_chunks::<4>()
                .0
                .iter()
                .take(right)
                .skip(left)
                .any(|bgra| bgra[3] == 255 && bgra[..3].iter().all(|channel| *channel < 64))
        })
}

#[test]
fn toolbar_cannot_satisfy_preview() {
    let bounds = gtk::graphene::Rect::new(1., 1., 2., 2.);
    let mut rgba = [255; 64];
    rgba[..3].fill(0);
    assert!(!has_ink(&rgba, 16, &bounds));
    rgba[20..23].fill(0);
    assert!(has_ink(&rgba, 16, &bounds));
}

fn capture(
    root: &gtk::ApplicationWindow,
    view: &gtk::Widget,
    heading: bool,
    path: &str,
) -> Result<bool, glib::BoolError> {
    let snapshot = gtk::Snapshot::new();
    let width = root.width();
    let height = root.height();
    gtk::WidgetPaintable::new(Some(root)).snapshot(&snapshot, width.into(), height.into());
    let node = snapshot
        .to_node()
        .ok_or_else(|| glib::bool_error!("empty window"))?;
    let renderer = root
        .renderer()
        .ok_or_else(|| glib::bool_error!("unmapped window"))?;
    let area = gtk::graphene::Rect::new(0., 0., width as f32, height as f32);
    let texture = renderer.render_texture(node, Some(&area));
    let bounds = view
        .compute_bounds(root)
        .ok_or_else(|| glib::bool_error!("unmapped preview"))?;
    let stride = texture.width() as usize * 4;
    let mut pixels = vec![0; stride * texture.height() as usize];
    texture.download(&mut pixels, stride);
    if has_ink(&pixels, stride, &bounds) != heading {
        return Ok(false);
    }
    texture.save_to_png(path)?;
    Ok(true)
}

impl SimpleComponent for Demo {
    type Init = ();
    type Input = Action;
    type Output = ();
    type Root = gtk::ApplicationWindow;
    type Widgets = ();

    fn init_root() -> Self::Root {
        gtk::ApplicationWindow::builder()
            .title("Koodu")
            .decorated(false)
            .default_width(904)
            .default_height(564)
            .build()
    }

    fn init(_: (), root: Self::Root, sender: ComponentSender<Self>) -> ComponentParts<Self> {
        relm4::set_global_css(
            "
            window { background: #eef2f5; color: #182e40; font: 15px sans-serif; }
            .bar { background: #192f43; padding: 16px 24px; color: white; }
            .brand { font-weight: bold; color: #83e2ce; }
            .name { font-size: 21px; font-weight: bold; }
            .body { padding: 22px 24px; }
            .meta { color: #476070; font-size: 14px; }
            .state { color: #00634f; font-weight: bold; }
            .section { font-weight: bold; font-size: 16px; }
            .events { color: #243d52; font: 14px monospace; }
            frame { border: 1px solid #bbcbd3; background: white; padding: 14px; }
            button { padding: 7px 18px; font-weight: bold; }
        ",
        );
        let page = gtk::Box::new(gtk::Orientation::Vertical, 0);
        let bar = gtk::Box::new(gtk::Orientation::Horizontal, 16);
        bar.add_css_class("bar");
        bar.append(&label("Koodu   /   WebKit lab", "brand"));
        let name = label("napplet-web", "name");
        name.set_hexpand(true);
        bar.append(&name);
        let reload = gtk::Button::with_label("Reload");
        reload.add_css_class("suggested-action");
        reload.set_sensitive(false);
        bar.append(&reload);
        let close = gtk::Button::with_label("Close");
        bar.append(&close);
        page.append(&bar);

        let body = gtk::Box::new(gtk::Orientation::Vertical, 14);
        body.add_css_class("body");
        let info = gtk::Box::new(gtk::Orientation::Horizontal, 24);
        let status = label("Waiting for supervisor", "state");
        status.set_hexpand(true);
        info.append(&status);
        info.append(&label(
            &format!(
                "Verified fixture   ·   SHA-256  {}…{}",
                &DIGEST[..12],
                &DIGEST[60..]
            ),
            "meta",
        ));
        info.append(&label("No domains", "section"));
        body.append(&info);

        let view = webkit::View::new(sender.clone());
        let preview = gtk::Frame::new(None);
        preview.set_vexpand(true);
        preview.set_child(Some(view.widget()));
        body.append(&preview);
        body.append(&label("Fixture timeline", "section"));
        let history = label("", "events");
        history.set_wrap(true);
        body.append(&history);
        page.append(&body);
        root.set_child(Some(&page));

        let window = root.clone();
        let report = sender.clone();
        glib::timeout_add_local(Duration::from_millis(100), move || {
            if !window.is_active() {
                return glib::ControlFlow::Continue;
            }
            report.input(Action::Ready);
            glib::ControlFlow::Break
        });
        controls(sender.clone(), reload.clone(), close.clone());
        root.connect_close_request(move |_| {
            sender.input(Action::Stop("close"));
            glib::Propagation::Stop
        });
        let model = Self {
            view,
            root,
            reload,
            close,
            status,
            history,
            stopping: false,
        };
        ComponentParts { model, widgets: () }
    }

    fn update(&mut self, message: Action, _: ComponentSender<Self>) {
        match message {
            Action::Ready => self.view.report(),
            Action::ClickReload if self.reload.is_sensitive() => self.reload.emit_clicked(),
            Action::ClickReload => std::process::exit(1),
            Action::ClickClose => self.close.emit_clicked(),
            Action::Go => self.view.start(),
            Action::Reload => {
                self.reload.set_sensitive(false);
                self.status.set_label("Reloading fixture");
                self.view.evaluate(c"globalThis.reloadFixture()");
            }
            Action::Retire => {
                self.close.set_sensitive(false);
                self.view.evaluate(c"globalThis.retireFixture()");
            }
            Action::Title(title) => {
                if title.len() > 384 || title.chars().any(char::is_control) {
                    std::process::exit(1);
                }
                self.history
                    .set_label(&title.replace(['[', ']', '"'], "").replace(',', " · "));
                let (status, path) =
                    if title.ends_with("\"bind-1\"]") || title.ends_with("\"released-1\"]") {
                        self.reload.set_sensitive(true);
                        ("Frame 1 bound", "/tmp/demo-1.png")
                    } else if title.ends_with("\"refused-2\"]") {
                        ("Frame 2 refused", "/tmp/demo-2.png")
                    } else if title.ends_with("\"bind-2\"]") || title.ends_with("\"released-2\"]") {
                        ("Frame 2 bound", "/tmp/demo-2.png")
                    } else {
                        if title.ends_with("\"remove-2\"]") {
                            self.status.set_label("Frame 2 retired");
                        } else if title.ends_with("\"refused-2\",\"closed\"]") {
                            self.status.set_label("Closed after refusal");
                        } else {
                            eprintln!("unexpected fixture report");
                            std::process::exit(1);
                        }
                        println!("title {title}");
                        return;
                    };
                self.status.set_label(status);
                let window = self.root.clone();
                let view = self.view.widget().clone();
                let heading = !title.ends_with("\"refused-2\"]");
                let deadline = std::time::Instant::now() + Duration::from_secs(3);
                glib::timeout_add_local(Duration::from_millis(100), move || {
                    match capture(&window, &view, heading, path) {
                        Ok(_) if std::time::Instant::now() >= deadline => {
                            eprintln!("preview paint deadline expired");
                            std::process::exit(1);
                        }
                        Ok(true) => {
                            println!("title {title}");
                            glib::ControlFlow::Break
                        }
                        Ok(false) => glib::ControlFlow::Continue,
                        Err(err) => {
                            eprintln!("snapshot failed: {err}");
                            std::process::exit(1);
                        }
                    }
                });
            }
            Action::Stop(reason) => {
                println!("stop {reason}");
                if !self.stopping {
                    self.stopping = true;
                    self.view.stop();
                    self.root.set_child(gtk::Widget::NONE);
                    glib::timeout_add_local_once(Duration::from_millis(250), || {
                        relm4::main_application().quit();
                    });
                }
            }
            Action::Invalid => {
                eprintln!("invalid fixture control sequence");
                std::process::exit(1)
            }
        }
    }
}
