//! Single-fixture WebKit client. Only session.py and owner.rs drive this lab.
use gtk::{glib, prelude::*};
use komori::admission::{Build, Refusal};
use komori::sessions::{Port, Prompt, Sessions};
use relm4::prelude::*;
use std::os::unix::fs::FileTypeExt;
use std::path::Path;
use std::time::Duration;
use std::{env, fs, io};

mod trace;

macro_rules! observe {
    ($($args:tt)*) => {
        $crate::trace::record(&mut std::io::stderr().lock(), format_args!($($args)*))
    };
}

#[path = "../../desktop/src/address.rs"]
pub mod address;
mod history;
#[path = "../../desktop/src/pair.rs"]
pub mod pair;
mod recovery;
mod replacement;
mod request;
mod workspace;
use history::{Event, History};

const FIXTURE_MANIFEST: &[u8] = include_bytes!("../admission/independent.json");
const DIGEST: &str = "13fc55bcceac5403c653aa12c11739be0ce7ed685ec7630523baebbf9e384163";

fn sibling_close_active() -> bool {
    env::var("CASE").as_deref() == Ok("author-sibling-close")
}

fn quit_after_disposal() {
    glib::timeout_add_local_once(Duration::from_millis(250), || {
        relm4::main_application().quit();
    });
}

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
                | "author-parser"
                | "author-retry"
                | "author-workspace"
                | "author-quit"
                | "author-close"
                | "author-interrupt"
                | "author-replacement"
                | "author-replacement-close"
                | "author-death"
                | "author-suspend"
                | "author-sibling-close"
                | "author-recover-death"
                | "author-recover-delay"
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
    let app = RelmApp::new("org.komori.Fixture");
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
        fn webkit_web_view_terminate_web_process(view: Ptr);
        fn webkit_user_message_new(name: *const c_char, parameters: Ptr) -> Ptr;
        fn webkit_web_view_send_message_to_page(
            view: Ptr,
            message: Ptr,
            cancellable: Ptr,
            callback: gtk::gio::ffi::GAsyncReadyCallback,
            data: Ptr,
        );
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

    pub(super) struct View(gtk::Widget, std::rc::Rc<std::cell::Cell<bool>>);

    impl View {
        pub(super) fn new(sender: ComponentSender<Demo>, sibling: bool) -> Self {
            Self::with_generation(sender, sibling, if recovery::active() { 1 } else { 0 })
        }

        pub(super) fn with_generation(
            sender: ComponentSender<Demo>,
            sibling: bool,
            generation: u8,
        ) -> Self {
            // SAFETY: GTK main thread. Session constructor transfers ownership.
            // Set the extension directory before constructing the first WebView.
            let (session, ty): (glib::Object, glib::Type) = unsafe {
                if !sibling && Path::new("/lab/frames.so").is_file() {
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
            let result = Self(view, Default::default());
            let settings = result.settings();
            settings.set_property("enable-webrtc", false);
            settings.set_property("enable-media-stream", false);
            assert!(
                result
                    .0
                    .property::<glib::Object>("network-session")
                    .property::<bool>("is-ephemeral")
            );
            assert!(!settings.property::<bool>("enable-webrtc"));
            assert!(!settings.property::<bool>("enable-media-stream"));
            result.0.connect_local("permission-request", false, |args| {
                let request = args[1]
                    .get::<glib::Object>()
                    .expect("WebKitPermissionRequest");
                // SAFETY: the signal lends its request until the handler returns.
                unsafe { webkit_permission_request_deny(request.as_ptr().cast()) };
                Some(true.to_value())
            });
            if env::var("CASE").as_deref() != Ok("bind-demo") {
                result.restrict_navigation(sender.clone(), sibling, generation);
            }
            if Path::new("/lab/parser").is_file() {
                let binding = sender.clone();
                result
                    .0
                    .connect_local("user-message-received", false, move |args| {
                        let message = args[1].get::<glib::Object>().expect("WebKitUserMessage");
                        let name = message.property::<String>("name");
                        let action = if replacement::active() || generation != 0 {
                            replacement::notice(&name, &message)
                        } else {
                            match name.as_str() {
                                "workspace-released-1" if sibling && sibling_close_active() => {
                                    Action::SiblingReleased
                                }
                                "workspace-released-1" if workspace::active() => {
                                    Action::Released(1)
                                }
                                "workspace-released-2" if workspace::active() => {
                                    Action::Released(2)
                                }
                                "fixture-first" if sibling => Action::SiblingBound,
                                "fixture-first" => Action::Bound(1),
                                "fixture-second" if sibling => Action::RecoveryBound,
                                "fixture-second" => Action::Bound(2),
                                _ => Action::Invalid,
                            }
                        };
                        binding.input(action.from_view(generation));
                        Some(true.to_value())
                    });
            }
            let input = sender.clone();
            result
                .0
                .connect_local("web-process-terminated", false, move |args| {
                    input.input(if generation != 0 {
                        // SAFETY: the signal's second argument is a WebKit termination enum.
                        let reason = unsafe {
                            glib::gobject_ffi::g_value_get_enum(args[1].to_glib_none().0)
                        };
                        Action::RendererTerminated(reason).from_view(generation)
                    } else if sibling {
                        Action::Invalid
                    } else {
                        Action::Stop("death")
                    });
                    None
                });
            result
                .0
                .connect_notify_local(Some("title"), move |widget, _| {
                    if let Some(title) = widget
                        .property::<Option<String>>("title")
                        .filter(|t| !t.is_empty())
                    {
                        if title.len() > 384 || title.chars().any(char::is_control) {
                            if workspace::active() {
                                return;
                            }
                            std::process::exit(1);
                        }
                        sender.input(if sibling {
                            Action::SiblingClosed(title)
                        } else {
                            Action::Title(title).from_view(generation)
                        });
                    }
                });
            result
        }

        fn restrict_navigation(
            &self,
            sender: ComponentSender<Demo>,
            sibling: bool,
            generation: u8,
        ) {
            let step = std::cell::Cell::new(0);
            let ticket = self.1.clone();
            self.0.connect_local("decide-policy", false, move |args| {
                let decision = args[1].get::<glib::Object>().expect("WebKitPolicyDecision");
                let mut blocked_probe = false;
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
                                b"http://127.0.0.1:38765/sibling" if sibling && step.get() == 0 => {
                                    step.set(1);
                                    observe!("KNAV sibling");
                                    true
                                }
                                b"http://127.0.0.1:38765/start" if !sibling && step.get() == 0 => {
                                    step.set(1);
                                    observe!("KNAV start");
                                    true
                                }
                                b"about:srcdoc" if replacement::active() => {
                                    if matches!(step.get(), 1 | 3) && ticket.replace(false) {
                                        if step.get() == 1 {
                                            step.set(2);
                                        }
                                        observe!("KNAV srcdoc");
                                        true
                                    } else {
                                        observe!("KNAV unexpected");
                                        false
                                    }
                                }
                                b"about:srcdoc" if matches!(step.get(), 1 | 3) => {
                                    step.set(step.get() + 1);
                                    observe!("KNAV srcdoc");
                                    true
                                }
                                b"http://127.0.0.1:38765/forbidden-navigation"
                                    if step.get() == 2 =>
                                {
                                    step.set(3);
                                    blocked_probe = true;
                                    false
                                }
                                _ => {
                                    observe!("KNAV unexpected");
                                    false
                                }
                            }
                        }
                        _ => {
                            observe!("KNAV new-window");
                            false
                        }
                    }
                };
                if !allow {
                    // SAFETY: the decision belongs to this signal invocation.
                    unsafe { webkit_policy_decision_ignore(decision.as_ptr().cast()) };
                    if blocked_probe {
                        if sibling {
                            observe!("KSIBLING refused");
                            sender.input(Action::SiblingProgress);
                        } else {
                            observe!("KNAV refused");
                            sender.input(Action::NavigationBlocked.from_view(generation));
                        }
                    }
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

        pub(super) fn start(&self, sibling: bool) {
            // SAFETY: live WebView and static URI.
            unsafe {
                webkit_web_view_load_uri(
                    self.0.as_ptr().cast(),
                    if sibling {
                        c"http://127.0.0.1:38765/sibling"
                    } else {
                        c"http://127.0.0.1:38765/start"
                    }
                    .as_ptr(),
                )
            }
        }

        pub(super) fn evaluate(&self, script: &std::ffi::CStr) {
            // SAFETY: WebKit copies the NUL-terminated script for this live view.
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

        pub(super) fn observe_storage(&self, generation: u8) {
            if Path::new("/lab/bound_storage.js").is_file() {
                let name = std::ffi::CString::new(format!("bound-storage-{generation}")).unwrap();
                // SAFETY: The live view consumes the floating message reference.
                unsafe {
                    let message = webkit_user_message_new(name.as_ptr(), null_mut());
                    webkit_web_view_send_message_to_page(
                        self.0.as_ptr().cast(),
                        message,
                        null_mut(),
                        None,
                        null_mut(),
                    );
                }
            }
        }

        pub(super) fn admit_frame(&self) {
            assert!(!self.1.replace(true));
        }

        pub(super) fn stop(&self) {
            // SAFETY: stop precedes unparenting the live WebView.
            unsafe { webkit_web_view_stop_loading(self.0.as_ptr().cast()) }
        }

        pub(super) fn terminate(&self) {
            // SAFETY: the caller still owns the live WebView on GTK's thread.
            unsafe { webkit_web_view_terminate_web_process(self.0.as_ptr().cast()) }
        }
    }
}

#[derive(Clone, Debug)]
enum Action {
    Ready,
    Go,
    Inspect,
    Preview,
    Released(u8),
    ReplacementReport(String),
    ClickReload,
    ClickClose,
    Hold,
    SiblingBound,
    SiblingProgress,
    ProgressSibling,
    SiblingReleased,
    RecoveryBound,
    SiblingClosed(String),
    NavigationBlocked,
    Title(String),
    Bound(u8),
    Expire,
    Request(request::Message),
    Reload,
    Retire,
    InspectStop,
    FromView(u8, Box<Action>),
    RendererTerminated(i32),
    ArmRecovery,
    RecoveryDeadline,
    RecoveryPeerGone,
    RecoveryDetails,
    Stop(&'static str),
    Invalid,
}

impl Action {
    fn from_view(self, generation: u8) -> Self {
        if generation == 0 {
            self
        } else {
            Self::FromView(generation, Box::new(self))
        }
    }
}

// Only native WebKit messages from the fixed extension can open a session.
// Exercise unanswered host decisions without approving or dispatching a read.
#[derive(Default)]
struct FixtureSessions {
    host: Sessions,
    admitted: Option<Build>,
    generation: u8,
    live: Option<Port>,
    held: Option<Prompt>,
    request_end: Option<request::End>,
    disconnected: std::rc::Rc<std::cell::Cell<bool>>,
    history: Option<History>,
}

impl FixtureSessions {
    fn record(&mut self, event: Event) {
        if let Some(history) = &mut self.history {
            history.push(event);
        }
    }

    fn pending(&mut self, ttl: Duration) -> Prompt {
        let port = self.live.as_ref().expect("live fixture");
        let prompt = self
            .host
            .prompt(port, "ws://127.0.0.1:38765/", &"ab".repeat(32), ttl)
            .expect("local unanswered prompt");
        let (build, _) = self.host.inspect(&prompt).expect("pending decision");
        assert_eq!(build.hash(), DIGEST);
        self.record(Event::TestPromptPending);
        prompt
    }

    fn bind(&mut self, generation: u8, view: &webkit::View, sender: ComponentSender<Demo>) {
        assert!(self.live.is_none() && self.host.is_empty());
        assert_eq!(generation, self.generation + 1);
        self.generation = generation;
        let build = self.admitted.take().expect("verified before assignment");
        if workspace::active() {
            workspace_build(&format!("bind-{generation}"), &build);
        }
        let ended = self.disconnected.clone();
        self.live = Some(
            self.host
                .open(build, move || {
                    observe!("KSESSION disconnect {generation}");
                    assert!(!ended.replace(true));
                })
                .expect("fresh document"),
        );
        observe!("KSESSION open {generation}");
        self.record(Event::Opened(generation));
        if generation == 1 {
            self.held = Some(self.pending(Duration::from_millis(150)));
            glib::timeout_add_local_once(Duration::from_millis(175), move || {
                sender.input(Action::Expire.from_view(if recovery::active() {
                    generation
                } else {
                    0
                }));
            });
        } else {
            let fresh = self.pending(Duration::from_secs(20));
            let previous_end = self.request_end.take();
            if let Some(old) = self.held.take() {
                assert_eq!(self.host.reject(old), Err(komori::Error::Revoked));
                self.host.inspect(&fresh).expect("fresh decision survived");
                observe!("KSESSION stale rejected");
                self.record(Event::StalePromptRejected);
            } else {
                assert!(previous_end.is_some(), "held across reload");
            }
            self.held = Some(fresh);
            view.observe_storage(generation);
            if replacement::active() {
                replacement::script(view, "confirmFixture", generation);
            } else if recovery::active() {
                view.evaluate(c"globalThis.confirmFixture(1, true)");
            } else {
                view.evaluate(c"globalThis.confirmFixture(2)");
            }
        }
    }

    fn verify(path: &str) -> Result<Build, Refusal> {
        let build = Build::verify(FIXTURE_MANIFEST, &fs::read(path).expect("fixed artifact"))?;
        assert_eq!(build.hash(), DIGEST);
        assert!(build.optional().is_empty());
        Ok(build)
    }

    fn original() -> Build {
        Self::verify("/lab/input.html").expect("verified fixture")
    }

    fn expire(&mut self, view: &webkit::View) {
        assert_eq!(self.generation, 1);
        self.host.tick().expect("monotonic clock");
        let expired = self.held.take().expect("pending deadline");
        assert_eq!(self.host.reject(expired), Err(komori::Error::Revoked));
        observe!("KSESSION expired");
        self.record(Event::TestPromptExpired);
        self.held = Some(self.pending(Duration::from_secs(20)));
        view.observe_storage(1);
        view.evaluate(c"globalThis.confirmFixture(1)");
    }

    fn withdraw(&mut self, generation: u8) -> Port {
        assert_eq!(self.generation, generation);
        let port = self.live.take().expect("bound generation");
        if let Some(held) = &self.held {
            match self.host.inspect(held) {
                Ok(_) => (),
                Err(komori::Error::Revoked) if request::active() => {
                    self.held.take();
                    self.request_end = Some(request::End::Expired);
                    self.record(Event::TestPromptExpired);
                    observe!("KREQUEST expired {generation}");
                }
                Err(error) => panic!("pending prompt at close: {error:?}"),
            }
        } else {
            assert!(self.request_end.is_some(), "pending prompt");
        }
        self.host.close(&port).expect("close once");
        assert!(self.disconnected.replace(false));
        self.record(Event::Closed(generation));
        port
    }

    fn close(&mut self, generation: u8, final_close: bool) {
        self.withdraw(generation);
        assert!(self.host.is_empty());
        if final_close {
            if let Some(held) = self.held.take() {
                assert_eq!(self.host.reject(held), Err(komori::Error::Revoked));
            } else {
                let end = self.request_end.expect("resolved test request");
                observe!("KREQUEST terminal {generation} {}", end.name());
            }
            observe!("KSESSION empty");
        }
    }
}

// A second ephemeral view in the same host. Only the fixed lab parent
// waits on confirmation. No authority or clock comes from either renderer.
struct Sibling {
    view: webkit::View,
    admitted: Option<Build>,
    pending: Option<(Port, Prompt)>,
    reason: Option<&'static str>,
}

impl Sibling {
    fn prompt(host: &mut Sessions, port: &Port) -> Prompt {
        let prompt = host
            .prompt(
                port,
                "ws://127.0.0.1:38765/",
                &"cd".repeat(32),
                Duration::from_secs(20),
            )
            .unwrap();
        host.inspect(&prompt).expect("live sibling");
        prompt
    }

    fn inspect(host: &mut Sessions, prompt: &Prompt) {
        let (build, scope) = host
            .inspect(prompt)
            .expect("original sibling prompt survived");
        assert_eq!(build.hash(), DIGEST);
        assert_eq!(scope.author(), "cd".repeat(32));
    }
}

enum WorkspaceRetirement {
    Blank,
    Frame {
        generation: u8,
        released: bool,
        removal_reported: bool,
    },
}

#[derive(PartialEq, Eq)]
enum SiblingClose {
    Binding,
    Ready,
    PrimaryDetached,
    Progress,
    Retiring { removed: bool, released: bool },
    Retired,
}

struct Demo {
    sibling: Option<Sibling>,
    sibling_close: Option<SiblingClose>,
    view: Option<webkit::View>,
    sessions: Option<FixtureSessions>,
    root: gtk::ApplicationWindow,
    workspace: Option<workspace::Controls>,
    replacement: Option<replacement::Flow>,
    recovery: Option<recovery::Flow>,
    request: Option<request::Controls>,
    preview: Option<gtk::Frame>,
    retirement: Option<WorkspaceRetirement>,
    shutdown: Option<(&'static str, u8)>,
    reload: gtk::Button,
    close: gtk::Button,
    status: gtk::Label,
    name: gtk::Label,
    identity: gtk::Label,
    publisher: gtk::Label,
    decision: gtk::Label,
    refused: bool,
    history: gtk::Label,
    title_probe: Option<String>,
}

const PROBE_TITLE: &str = r#"["Untrusted title marker","observed-2"]"#;

fn identify(name: &gtk::Label, identity: &gtk::Label, publisher: &gtk::Label, build: &Build) {
    name.set_label(build.identifier());
    let hash = build.hash();
    identity.set_label(&format!(
        "Verified fixture   ·   SHA-256  {}…{}",
        &hash[..12],
        &hash[60..]
    ));
    publisher.set_label(&format!(
        "Publisher   {}    ·    No grant",
        build.publisher()
    ));
}

fn label(text: &str, class: &str) -> gtk::Label {
    gtk::Label::builder()
        .label(text)
        .xalign(0.0)
        .css_classes([class])
        .build()
}

fn workspace_build(action: &str, build: &Build) {
    observe!(
        "KBUILD {action} {} {} {} {}",
        build.manifest_id(),
        build.publisher(),
        build.hash(),
        build.artifact().len()
    );
}

fn controls(sender: ComponentSender<Demo>, reload: gtk::Button, close: gtk::Button) {
    let input = sender.input_sender().clone();
    // Keep blocking pipe reads off GTK's main thread. Accept one fixed sequence.
    std::thread::spawn(move || {
        let mut lines = io::stdin().lines();
        let retry = env::var("CASE").as_deref() == Ok("author-retry");
        let automated = !workspace::active();
        let commands = std::iter::once(("go", Action::Go))
            .chain(automated.then_some(("reload", Action::ClickReload)))
            .chain(retry.then_some(("retry", Action::ClickReload)))
            .chain(automated.then_some(match env::var("CASE").as_deref() {
                Ok("author-death" | "author-suspend") => ("hold", Action::Hold),
                _ => ("retire", Action::ClickClose),
            }))
            .chain(sibling_close_active().then_some(("hold", Action::Hold)))
            .chain(sibling_close_active().then_some(("progress-sibling", Action::ProgressSibling)));
        let stop = if workspace::pending_shutdown() {
            &[("inspect-stop", Action::InspectStop)][..]
        } else {
            &[
                ("quit", Action::Stop("quit")),
                ("quit", Action::Stop("quit")),
            ][..]
        };
        let recovery_commands = [
            ("arm-recovery", Action::ArmRecovery),
            ("recovery-cleared", Action::RecoveryPeerGone),
        ];
        let commands = commands
            .chain(
                recovery::active()
                    .then_some(recovery_commands)
                    .into_iter()
                    .flatten(),
            )
            .chain(stop.iter().cloned());
        for (expected, action) in commands {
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
        let mut interrupts =
            tokio::signal::unix::signal(tokio::signal::unix::SignalKind::interrupt())
                .expect("listen for SIGINT");
        while interrupts.recv().await.is_some() {
            interrupt.input(Action::Stop("interrupt"));
        }
    });
    if !workspace::active() {
        let click = sender.clone();
        reload.connect_clicked(move |_| click.input(Action::Reload));
        close.connect_clicked(move |_| sender.input(Action::Retire));
    }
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

#[derive(Debug, PartialEq)]
enum Paint {
    EmptyTree,
    MissingInk,
    RetainedInk,
    Saved,
}

impl Paint {
    fn complete(&self, elapsed: Duration) -> Result<bool, &'static str> {
        if elapsed >= Duration::from_secs(3) {
            return Err("preview paint deadline expired");
        }
        Ok(*self == Self::Saved)
    }
}

#[test]
fn only_a_timely_saved_preview_completes_capture() {
    let limit = Duration::from_secs(3);
    for paint in [
        Paint::EmptyTree,
        Paint::MissingInk,
        Paint::RetainedInk,
        Paint::Saved,
    ] {
        assert_eq!(
            paint.complete(limit - Duration::from_nanos(1)),
            Ok(paint == Paint::Saved)
        );
        assert_eq!(paint.complete(limit), Err("preview paint deadline expired"));
        assert!(paint.complete(limit + Duration::from_nanos(1)).is_err());
    }
}

fn capture(
    snapshot: gtk::Snapshot,
    root: &gtk::ApplicationWindow,
    view: &gtk::Widget,
    heading: bool,
    path: &str,
) -> Result<Paint, glib::BoolError> {
    // GTK can have a mapped window but no paint node yet. Even a refusal
    // needs a real toolbar and a blank preview in the same frame.
    let Some(node) = snapshot.to_node() else {
        return Ok(Paint::EmptyTree);
    };
    let width = root.width();
    let height = root.height();
    let surface = root
        .surface()
        .ok_or_else(|| glib::bool_error!("unmapped window"))?;
    let area = gtk::graphene::Rect::new(0., 0., width as f32, height as f32);
    // The first offscreen render on the window's GL renderer can block
    // the main loop for most of the capture budget. Rasterize the same
    // widget snapshot with Cairo. Keep the live display renderer untouched.
    let renderer = gtk::gsk::CairoRenderer::new();
    renderer
        .realize(Some(&surface))
        .map_err(|err| glib::bool_error!("capture renderer: {err}"))?;
    let texture = renderer.render_texture(node, Some(&area));
    renderer.unrealize();
    let bounds = view
        .compute_bounds(root)
        .ok_or_else(|| glib::bool_error!("unmapped preview"))?;
    let stride = texture.width() as usize * 4;
    let mut pixels = vec![0; stride * texture.height() as usize];
    texture.download(&mut pixels, stride);
    if has_ink(&pixels, stride, &bounds) != heading {
        return Ok(if heading {
            Paint::MissingInk
        } else {
            Paint::RetainedInk
        });
    }
    texture.save_to_png(path)?;
    Ok(Paint::Saved)
}

impl Demo {
    fn snapshot(&self, view: &webkit::View, heading: bool, path: impl Into<String>, title: String) {
        self.snapshot_widget(view.widget(), heading, path, title);
    }

    fn snapshot_widget(
        &self,
        view: &gtk::Widget,
        heading: bool,
        path: impl Into<String>,
        title: String,
    ) {
        let path = path.into();
        let window = self.root.clone();
        let view = view.clone();
        let labels = replacement::active().then(|| (self.identity.clone(), self.publisher.clone()));
        let started = std::time::Instant::now();
        // Negative control before each live capture, including refusals.
        assert!(matches!(
            capture(gtk::Snapshot::new(), &window, &view, heading, &path),
            Ok(Paint::EmptyTree)
        ));
        glib::timeout_add_local(Duration::from_millis(100), move || {
            let before = started.elapsed();
            let snapshot = gtk::Snapshot::new();
            gtk::WidgetPaintable::new(Some(&window)).snapshot(
                &snapshot,
                window.width().into(),
                window.height().into(),
            );
            let paint = capture(snapshot, &window, &view, heading, &path).unwrap_or_else(|err| {
                eprintln!("snapshot failed: {err}");
                std::process::exit(1);
            });
            let after = started.elapsed();
            observe!(
                "KPAINT {path} {paint:?} start_us={} end_us={}",
                before.as_micros(),
                after.as_micros()
            );
            match paint.complete(after) {
                Ok(true) => {
                    if let Some((identity, publisher)) = &labels {
                        observe!(
                            "KIDENTITY {path} {:?} {:?}",
                            identity.text().as_str(),
                            publisher.text().as_str()
                        );
                    }
                    println!("title {title}");
                    glib::ControlFlow::Break
                }
                Ok(false) => glib::ControlFlow::Continue,
                Err(err) => {
                    eprintln!("{err}");
                    std::process::exit(1);
                }
            }
        });
    }

    fn workspace_report(&mut self, title: String) {
        // The parent title is replay evidence. Native session state owns the
        // labels. The supervisor correlates the raw report with frame release.
        let session = self.sessions.as_ref().expect("workspace");
        if let Some(WorkspaceRetirement::Frame {
            generation,
            removal_reported,
            ..
        }) = &mut self.retirement
        {
            let suffix = if *generation == 1 {
                "\"remove-1\",\"late-discard\"]"
            } else {
                "\"remove-2\"]"
            };
            if !*removal_reported && title.ends_with(suffix) {
                *removal_reported = true;
                println!("title {title}");
            }
            return;
        }

        let view = self.view.as_ref().expect("live view");
        match (session.generation, session.live.is_some(), self.refused) {
            (1, true, false) if title == PROBE_TITLE => {
                if let Some(raw) = self.title_probe.take() {
                    observe!("KDIAG title probe");
                    self.reload.set_sensitive(self.sibling_close.is_none());
                    view.widget().set_focusable(true);
                    self.close.set_sensitive(self.sibling_close.is_none());
                    self.snapshot(view, true, "/tmp/demo-1.png", raw);
                }
            }
            (1, true, false) if title.ends_with("\"observed-1\"]") => {
                if self.title_probe.is_none() && !self.reload.is_sensitive() {
                    // Keep the honest report for replay. Capture while the
                    // WebView title contains a forged generation and marker.
                    self.title_probe = Some(title);
                    view.evaluate(
                        c"document.title = '[\"Untrusted title marker\",\"observed-2\"]'",
                    );
                }
            }
            (1, false, true) if title.ends_with("\"remove-1\"]") => {
                self.reload.set_label("Retry");
                self.reload.set_sensitive(true);
                self.snapshot(view, false, "/tmp/refusal.png", title);
            }
            (2, true, false) if title.ends_with("\"observed-2\"]") => {
                self.close.set_sensitive(true);
                self.snapshot(view, true, "/tmp/demo-2.png", title);
            }
            _ => (),
        }
    }
}

impl SimpleComponent for Demo {
    type Init = ();
    type Input = Action;
    type Output = ();
    type Root = gtk::ApplicationWindow;
    type Widgets = ();

    fn init_root() -> Self::Root {
        gtk::ApplicationWindow::builder()
            .title("Komori")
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
        if workspace::active() {
            relm4::set_global_css("
                .bar button { background: #00634f; color: white; border: 1px solid #438f83; }
                .bar button:disabled { background: #354d60; color: #cbdce5; border-color: #50697b; opacity: 1; }
                .bar button:hover:not(:disabled) { background: #007b65; }
                .bar button:focus-visible { outline: 2px solid #53dabb; outline-offset: 3px; }
                .refusal { color: #9f361a; }
            ");
        }
        let page = gtk::Box::new(gtk::Orientation::Vertical, 0);
        let bar = gtk::Box::new(gtk::Orientation::Horizontal, 16);
        bar.add_css_class("bar");
        bar.append(&label("Komori   /   WebKit lab", "brand"));
        let name = label("", "name");
        name.set_hexpand(true);
        bar.append(&name);
        let reload = gtk::Button::with_label("Reload");
        reload.add_css_class("suggested-action");
        reload.set_sensitive(false);
        let close = gtk::Button::with_label("Close");
        let launch =
            workspace::active().then(|| workspace::install(&bar, &sender, &reload, &close));
        bar.append(&reload);
        bar.append(&close);
        page.append(&bar);

        let body = gtk::Box::new(gtk::Orientation::Vertical, 14);
        body.add_css_class("body");
        let info = gtk::Box::new(gtk::Orientation::Horizontal, 24);
        let status = label("Waiting for supervisor", "state");
        status.set_hexpand(true);
        info.append(&status);
        let identity = label("", "meta");
        info.append(&identity);
        info.append(&label("No domains", "section"));
        body.append(&info);
        let publisher = label("", "meta");
        body.append(&publisher);
        let original = if launch.is_some() {
            name.set_label("Workspace");
            status.set_label("Open staged build");
            publisher.set_label("No bound document    ·    No grant");
            None
        } else {
            let build = FixtureSessions::original();
            identify(&name, &identity, &publisher, &build);
            Some(build)
        };

        let view = webkit::View::new(sender.clone(), false);
        if launch.is_some() {
            // Keep shortcuts off WebKit's initial blank document while the
            // toolbar is disabled. The first document must be the lab host.
            view.widget().set_focusable(false);
        }
        let preview = gtk::Frame::new(None);
        preview.set_vexpand(true);
        preview.set_child(Some(view.widget()));
        let started = std::time::Instant::now();
        let request = request::active().then(|| {
            let controls = request::Controls::new(&root, &close, &preview, started, &sender);
            body.append(controls.widget());
            controls
        });
        body.append(&preview);
        let decision = label("", "state");
        decision.set_visible(false);
        if replacement::active() {
            decision.set_wrap(true);
        }
        body.append(&decision);
        let history = label("", "events");
        if launch.is_some() {
            history.set_label(&History::default().label());
        }
        history.set_wrap(true);
        let recovery = if recovery::active() {
            Some(recovery::Flow::new(&body, &history, &sender))
        } else {
            body.append(&label(
                if launch.is_some() {
                    "Host history"
                } else {
                    "Fixture timeline"
                },
                "section",
            ));
            body.append(&history);
            None
        };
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
        let request_close = request.as_ref().map(|_| close.clone());
        root.connect_close_request(move |_| {
            if let Some(close) = &request_close {
                close.emit_clicked();
            } else {
                sender.input(Action::Stop("close"));
            }
            glib::Propagation::Stop
        });
        let model = Self {
            sessions: (Path::new("/lab/parser").is_file()).then(|| FixtureSessions {
                host: if request.is_some() {
                    Sessions::with_clock(move || started.elapsed())
                } else {
                    Sessions::default()
                },
                admitted: original,
                history: launch.as_ref().map(|_| History::default()),
                ..FixtureSessions::default()
            }),
            workspace: launch,
            replacement: replacement::active().then(replacement::Flow::default),
            recovery,
            request,
            preview: (recovery::active() || sibling_close_active()).then_some(preview),
            retirement: None,
            shutdown: None,
            sibling: None,
            sibling_close: sibling_close_active().then_some(SiblingClose::Binding),
            view: Some(view),
            root,
            reload,
            close,
            status,
            name,
            identity,
            publisher,
            decision,
            refused: false,
            history,
            title_probe: None,
        };
        ComponentParts { model, widgets: () }
    }

    fn update(&mut self, message: Action, sender: ComponentSender<Self>) {
        if self.shutdown.is_some()
            && !matches!(
                &message,
                Action::Title(_) | Action::Released(_) | Action::Stop(_)
            )
        {
            return;
        }
        if let Some(mut flow) = self.recovery.take() {
            if let Some(message) = flow.dispatch(self, message, sender.clone()) {
                self.dispatch(message, sender);
            }
            self.recovery = Some(flow);
        } else if let Some(mut flow) = self.replacement.take() {
            if let Some(message) = flow.dispatch(self, message, sender.clone()) {
                self.dispatch(message, sender);
            }
            self.replacement = Some(flow);
        } else {
            let message = match message {
                Action::SiblingClosed(title) if self.sibling_close.is_some() => {
                    self.sibling_close_report(title);
                    return;
                }
                Action::ProgressSibling => {
                    assert!(self.sibling_close == Some(SiblingClose::PrimaryDetached));
                    self.sibling_close = Some(SiblingClose::Progress);
                    observe!("KPAIR progress B");
                    self.sibling
                        .as_ref()
                        .unwrap()
                        .view
                        .evaluate(c"globalThis.completeSibling()");
                    return;
                }
                Action::SiblingReleased => {
                    let Some(SiblingClose::Retiring { released, .. }) = &mut self.sibling_close
                    else {
                        panic!("unexpected sibling release");
                    };
                    assert!(!*released);
                    *released = true;
                    println!("sibling released");
                    self.finish_sibling_retirement();
                    return;
                }
                Action::Stop(reason) if self.sibling_close.is_some() => {
                    self.stop_sibling_close(reason);
                    return;
                }
                Action::Title(title) if self.workspace.is_some() && self.view.is_some() => {
                    self.workspace_report(title);
                    self.finish_shutdown();
                    self.finish_primary_retirement();
                    return;
                }
                message => message,
            };
            self.dispatch(message, sender);
        }
        self.finish_shutdown();
        self.finish_primary_retirement();
        if let Some(history) = self
            .sessions
            .as_ref()
            .and_then(|session| session.history.as_ref())
        {
            self.history.set_label(&history.label());
        }
    }
}

impl Demo {
    fn finish_primary_retirement(&mut self) {
        if self.sibling_close != Some(SiblingClose::Ready)
            || !matches!(
                self.retirement,
                Some(WorkspaceRetirement::Frame {
                    released: true,
                    removal_reported: true,
                    ..
                })
            )
        {
            return;
        }
        let view = self.view.take().expect("primary view");
        view.stop();
        self.preview
            .as_ref()
            .expect("primary preview")
            .set_child(gtk::Widget::NONE);
        drop(view);
        self.sibling_close = Some(SiblingClose::PrimaryDetached);
        observe!("KPAIR detached A");
        println!("primary detached");
    }

    fn sibling_close_report(&mut self, title: String) {
        let sibling = self.sibling.as_mut().expect("sibling view");
        let session = self.sessions.as_mut().expect("workspace");
        match &mut self.sibling_close {
            Some(SiblingClose::Binding) => {
                assert!(title.ends_with("\"hold-B-1\"]"));
                assert_eq!(session.host.len(), 2);
                let (build, scope) = session
                    .host
                    .inspect(session.held.as_ref().expect("primary prompt"))
                    .expect("live primary prompt");
                assert_eq!(build.hash(), DIGEST);
                assert_eq!(scope.author(), "ab".repeat(32));
                let (_, prompt) = sibling.pending.as_ref().expect("sibling prompt");
                Sibling::inspect(&mut session.host, prompt);
                self.sibling_close = Some(SiblingClose::Ready);
                self.close.set_sensitive(true);
                observe!("KPAIR pending A B");
                println!("sibling ready {title}");
            }
            Some(SiblingClose::Progress) => {
                assert!(title.ends_with("\"complete-B-1\"]"));
                assert_eq!(session.host.len(), 1);
                assert!(session.live.is_none() && session.held.is_none());
                let (port, prompt) = sibling.pending.take().expect("original sibling prompt");
                Sibling::inspect(&mut session.host, &prompt);
                println!("sibling progress {title}");
                session.host.reject(prompt).expect("deny sibling once");
                observe!("KPAIR reject B");
                session.host.close(&port).expect("close sibling once");
                assert!(session.host.is_empty());
                assert_eq!(session.host.deny(&port), Err(komori::Error::Revoked));
                observe!("KPAIR closed B");
                observe!("KSESSION empty");
                self.sibling_close = Some(SiblingClose::Retiring {
                    removed: false,
                    released: false,
                });
                sibling.view.evaluate(c"globalThis.retireSibling()");
            }
            Some(SiblingClose::Retiring { removed, .. }) => {
                assert!(!*removed && title.ends_with("\"remove-1\"]"));
                *removed = true;
                println!("sibling retired {title}");
                self.finish_sibling_retirement();
            }
            _ => panic!("unexpected sibling report"),
        }
    }

    fn finish_sibling_retirement(&mut self) {
        if self.sibling_close
            == Some(SiblingClose::Retiring {
                removed: true,
                released: true,
            })
        {
            let sibling = self.sibling.take().expect("retired sibling view");
            assert!(sibling.pending.is_none());
            sibling.view.stop();
            drop(sibling);
            self.sibling_close = Some(SiblingClose::Retired);
            observe!("KPAIR detached B");
        }
    }

    fn stop_sibling_close(&mut self, reason: &'static str) {
        assert_eq!(reason, "quit");
        assert!(self.sibling_close == Some(SiblingClose::Retired));
        assert!(self.view.is_none() && self.sibling.is_none());
        if let Some((_, count)) = &mut self.shutdown {
            assert_eq!(*count, 1);
            *count = 2;
            let session = self.sessions.as_mut().expect("workspace");
            assert!(session.host.is_empty());
            session.host.stop();
            observe!("KSESSION stopped");
            quit_after_disposal();
        } else {
            self.shutdown = Some((reason, 1));
        }
        println!("stop {reason}");
    }

    fn acknowledge_shutdown(&mut self, reason: &'static str) {
        if let Some((first, count)) = &mut self.shutdown {
            assert_eq!(reason, *first);
            assert_eq!(*count, 1);
            *count = 2;
        } else {
            let session = self.sessions.as_mut().expect("workspace");
            let held = session.held.take().expect("pending decision at stop");
            session.host.inspect(&held).expect("live at stop");
            observe!("KSTOP live {reason}");
            let port = session.live.take().expect("bound port at stop");
            session.host.stop();
            assert!(session.host.is_empty() && session.disconnected.replace(false));
            assert_eq!(session.host.reject(held), Err(komori::Error::Revoked));
            assert_eq!(session.host.deny(&port), Err(komori::Error::Revoked));
            assert!(session.admitted.is_none());
            observe!("KSTOP stale {reason}");
            observe!("KSESSION empty");
            session.record(Event::Closed(session.generation));
            session.record(Event::StalePromptRejected);
            let controls = self.workspace.as_mut().expect("workspace");
            controls.pin = None;
            for button in [&controls.open, &controls.preview, &self.reload, &self.close] {
                button.set_sensitive(false);
            }
            self.retirement = Some(WorkspaceRetirement::Frame {
                generation: session.generation,
                released: false,
                removal_reported: false,
            });
            self.shutdown = Some((reason, 1));
            self.view
                .as_ref()
                .expect("live view")
                .evaluate(c"globalThis.retireFixture()");
        }
        let (_, count) = self.shutdown.unwrap();
        observe!("KSTOP ack {reason} {count}");
        println!("stop {reason}");
    }

    fn finish_shutdown(&mut self) {
        let ready = matches!(self.shutdown, Some((_, 2)))
            || (self.shutdown.is_some() && Path::new("/lab/stop-once").is_file());
        if ready
            && matches!(
                self.retirement,
                Some(WorkspaceRetirement::Frame {
                    released: true,
                    removal_reported: true,
                    ..
                })
            )
            && self.view.is_some()
        {
            observe!("KSESSION stopped");
            self.dispose_view();
        }
    }

    fn dispose_view(&mut self) {
        self.view.as_ref().unwrap().stop();
        if let Some(preview) = &self.preview {
            preview.set_child(gtk::Widget::NONE);
        }
        self.root.set_child(gtk::Widget::NONE);
        // Drop the view while GTK can still report main-frame disposal.
        self.view.take();
        quit_after_disposal();
    }

    fn dispatch(&mut self, message: Action, sender: ComponentSender<Self>) {
        let Some(view) = self.view.as_ref() else {
            if let Action::Stop(reason) = message {
                println!("stop {reason}");
            }
            return;
        };
        match message {
            Action::Ready => view.report(),
            Action::InspectStop => {
                assert!(workspace::pending_shutdown());
                let session = self.sessions.as_mut().expect("workspace");
                let (build, _) = session
                    .host
                    .inspect(session.held.as_ref().expect("pending decision"))
                    .expect("live decision");
                assert_eq!(build.hash(), DIGEST);
                observe!("KSTOP inspected");
                println!("pending decision");
            }
            Action::NavigationBlocked => {
                if let Some(session) = &mut self.sessions {
                    session.record(Event::NavigationDenied);
                }
                self.decision
                    .set_label("Host navigation blocked. Only the local preview is allowed.");
                self.decision.set_visible(true);
            }
            Action::ClickReload if self.reload.is_sensitive() => self.reload.emit_clicked(),
            Action::ClickReload => std::process::exit(1),
            Action::ClickClose => self.close.emit_clicked(),
            Action::Hold => {
                assert!(self.sibling.is_none());
                observe!("KSIBLING launch");
                let admitted = if self.sibling_close.is_some() {
                    assert!(self.sibling_close == Some(SiblingClose::Binding));
                    let build = self
                        .workspace
                        .as_ref()
                        .expect("workspace")
                        .verify(&mut History::default())
                        .expect("exact prepared sibling");
                    workspace_build("sibling", &build);
                    build
                } else {
                    FixtureSessions::original()
                };
                let view = webkit::View::new(sender, true);
                view.start(true);
                self.sibling = Some(Sibling {
                    view,
                    admitted: Some(admitted),
                    pending: None,
                    reason: None,
                });
            }
            Action::SiblingBound => {
                let sibling = self.sibling.as_mut().unwrap();
                let host = &mut self.sessions.as_mut().unwrap().host;
                assert!(sibling.pending.is_none() && host.len() == 1);
                let port = host
                    .open(sibling.admitted.take().expect("verified sibling"), || {
                        observe!("KSIBLING disconnect")
                    })
                    .unwrap();
                let prompt = Sibling::prompt(host, &port);
                sibling.pending = Some((port, prompt));
                observe!("KSIBLING bound");
                if self.sibling_close.is_some() {
                    sibling.view.evaluate(c"globalThis.confirmFixture(1)");
                } else {
                    view.evaluate(c"globalThis.holdFixture()");
                }
            }
            Action::SiblingProgress => {
                let sibling = self.sibling.as_mut().unwrap();
                assert!(sibling.reason.is_some());
                let host = &mut self.sessions.as_mut().unwrap().host;
                let (port, prompt) = sibling.pending.take().unwrap();
                Sibling::inspect(host, &prompt);
                host.reject(prompt).unwrap();
                observe!("KSIBLING resolved");
                if sibling.reason == Some("death") {
                    host.close(&port).unwrap();
                    assert!(host.is_empty());
                    sibling.admitted = Some(FixtureSessions::original());
                    observe!("KSIBLING verified replacement");
                    sibling.view.evaluate(c"globalThis.recoverSibling()");
                    return;
                }
                let unanswered = Sibling::prompt(host, &port);
                observe!("KSIBLING pending at stop");
                host.stop();
                assert!(host.is_empty());
                assert_eq!(host.reject(unanswered), Err(komori::Error::Revoked));
                observe!("KSIBLING final stale rejected");
                observe!("KSESSION empty");
                sibling.view.evaluate(c"globalThis.retireSibling()");
            }
            Action::RecoveryBound => {
                let sibling = self.sibling.as_mut().unwrap();
                assert_eq!(sibling.reason, Some("death"));
                let session = self.sessions.as_mut().unwrap();
                assert!(session.host.is_empty() && session.live.is_none());
                session.live = Some(
                    session
                        .host
                        .open(
                            sibling.admitted.take().expect("verified replacement"),
                            || observe!("KSIBLING replacement disconnect"),
                        )
                        .unwrap(),
                );
                let fresh = session.pending(Duration::from_secs(20));
                let old = session.held.take().expect("held across renderer death");
                assert_eq!(session.host.reject(old), Err(komori::Error::Revoked));
                session.host.inspect(&fresh).expect("live replacement");
                session.held = Some(fresh);
                observe!("KSIBLING stale rejected");
                sibling.view.evaluate(c"globalThis.confirmFixture(2)");
            }
            Action::SiblingClosed(title) if title == "recovered" => {
                let sibling = self.sibling.as_ref().unwrap();
                assert_eq!(sibling.reason, Some("death"));
                let session = self.sessions.as_mut().unwrap();
                let fresh = session.held.take().unwrap();
                session.host.inspect(&fresh).expect("fresh at stop");
                observe!("KSIBLING pending at stop");
                session.host.stop();
                assert!(session.host.is_empty());
                assert_eq!(session.host.reject(fresh), Err(komori::Error::Revoked));
                observe!("KSIBLING final stale rejected");
                observe!("KSESSION empty");
                sibling.view.evaluate(c"globalThis.retireSibling()");
            }
            Action::SiblingClosed(title) => {
                let sibling = self.sibling.take().unwrap();
                assert!(sibling.pending.is_none());
                observe!("KSIBLING closed {title}");
                sibling.view.stop();
                sender.input(Action::Stop(sibling.reason.unwrap()));
            }
            Action::Released(generation) => {
                if let Some(WorkspaceRetirement::Frame {
                    generation: closing,
                    released,
                    ..
                }) = &mut self.retirement
                    && generation == *closing
                {
                    assert!(!*released);
                    *released = true;
                    println!("released");
                }
            }
            Action::Go if self.workspace.is_some() => {
                let open = &self.workspace.as_ref().unwrap().open;
                open.set_sensitive(true);
                open.grab_focus();
                self.close.set_sensitive(true);
                self.snapshot(view, false, "/tmp/idle.png", "[]".into());
            }
            Action::Inspect => {
                let controls = self.workspace.as_mut().expect("workspace");
                let history = self.sessions.as_mut().unwrap().history.as_mut().unwrap();
                let build = match controls.inspect(history) {
                    Ok(Some(build)) => build,
                    refusal => {
                        let (reason, log, path) = match refusal {
                            Ok(None) => (
                                "No prepared preview for this event.".into(),
                                "KSESSION unqualified",
                                "/tmp/unqualified.png",
                            ),
                            Err(reason) => (
                                reason.to_string(),
                                "KSESSION address refused",
                                "/tmp/miss.png",
                            ),
                            Ok(Some(_)) => unreachable!(),
                        };
                        self.name.set_label("Open refused");
                        self.status.set_label("No code ran");
                        self.status.add_css_class("refusal");
                        self.identity.set_label(&reason);
                        self.publisher
                            .set_label("No bound document    ·    No grant");
                        self.decision.set_visible(false);
                        controls.open.set_sensitive(true);
                        self.close.set_sensitive(true);
                        observe!("{log}");
                        history.push(Event::OpenRefused);
                        self.snapshot(view, false, path, "[]".into());
                        return;
                    }
                };
                self.status.remove_css_class("refusal");
                identify(&self.name, &self.identity, &self.publisher, &build);
                self.status.set_label("Ready to preview");
                self.decision.set_label(
                    "Required: none    Optional: none    Available: none    No bound document",
                );
                self.decision.set_visible(true);
                controls.preview.set_sensitive(true);
                self.close.set_sensitive(true);
                workspace_build("inspect", &build);
                observe!("KSESSION inspected");
                history.push(Event::Inspected);
                self.snapshot(view, false, "/tmp/inspect.png", "[]".into());
            }
            Action::Preview => {
                let session = self.sessions.as_mut().expect("workspace");
                assert!(session.admitted.is_none() && session.host.is_empty());
                let controls = self.workspace.as_ref().expect("workspace");
                let build = match controls.verify(session.history.as_mut().unwrap()) {
                    Ok(build) => build,
                    Err(reason) => {
                        let (input, log, path) = match &reason {
                            workspace::Failure::Refused(Refusal::Identity) => {
                                ("manifest", "KSESSION identity refused", "/tmp/swapped.png")
                            }
                            workspace::Failure::Recording => {
                                ("recording", "KSESSION preview refused", "/tmp/blocked.png")
                            }
                            _ => ("HTML", "KSESSION preview refused", "/tmp/blocked.png"),
                        };
                        self.name.set_label("Preview refused");
                        self.status.set_label("No code ran");
                        self.status.add_css_class("refusal");
                        self.identity.set_label(&reason.to_string());
                        self.publisher
                            .set_label("No bound document    ·    No grant");
                        self.decision
                            .set_label(&format!("Restore the signed {input}, then retry Preview."));
                        self.decision.set_visible(true);
                        controls.preview.set_sensitive(true);
                        self.close.set_sensitive(true);
                        observe!("{log}");
                        session.record(Event::PreviewRefused);
                        self.snapshot(view, false, path, "[]".into());
                        return;
                    }
                };
                self.status.remove_css_class("refusal");
                identify(&self.name, &self.identity, &self.publisher, &build);
                self.decision.set_visible(false);
                workspace_build("preview", &build);
                session.admitted = Some(build);
                self.status.set_label("Starting preview");
                observe!("KSESSION admitted 1");
                session.record(Event::PreviewAdmitted);
                view.start(false);
            }
            Action::Go => {
                if self.sessions.is_some() {
                    observe!("KSESSION admitted 1");
                }
                view.start(false);
            }
            Action::Bound(number) => {
                let session = self.sessions.as_mut().expect("parser trial");
                session.bind(number, view, sender.clone());
                if self.workspace.is_some() {
                    if let Some(request) = &mut self.request {
                        self.status.set_label(&format!("Frame {number} bound"));
                        if number == 2 {
                            request.pending(session, &sender);
                        }
                    } else {
                        self.status.set_label(&format!(
                            "Frame {number} bound    ·    Host test prompt pending"
                        ));
                    }
                }
            }
            Action::Expire => {
                let session = self.sessions.as_mut().expect("parser trial");
                session.expire(view);
                if let Some(request) = &mut self.request {
                    request.pending(session, &sender);
                }
            }
            Action::Request(message) => {
                if let Some(request) = &mut self.request {
                    request.dispatch(
                        message,
                        self.sessions.as_mut().expect("parser trial"),
                        &sender,
                    );
                }
            }
            Action::Reload => {
                if let Some(request) = &mut self.request {
                    request.retire(true);
                }
                self.reload.set_sensitive(false);
                self.status.set_label("Reloading fixture");
                if let Some(session) = &mut self.sessions {
                    if !self.refused {
                        session.close(1, false);
                    }
                    assert!(session.host.is_empty() && session.admitted.is_none());
                    let result = if let Some(controls) = &self.workspace {
                        controls.verify(session.history.as_mut().unwrap())
                    } else if !self.refused && env::var("CASE").as_deref() == Ok("author-retry") {
                        FixtureSessions::verify("/lab/changed.html").map_err(Into::into)
                    } else {
                        FixtureSessions::verify("/lab/input.html").map_err(Into::into)
                    };
                    let build = match result {
                        Ok(build) => build,
                        Err(reason) => {
                            let log = match &reason {
                                workspace::Failure::Refused(Refusal::Bytes) => {
                                    "KSESSION rejected bytes"
                                }
                                workspace::Failure::Refused(Refusal::Identity) => {
                                    "KSESSION identity refused"
                                }
                                _ => "KSESSION reload refused",
                            };
                            if let Some(held) = &session.held {
                                assert!(matches!(
                                    session.host.inspect(held),
                                    Err(komori::Error::Revoked)
                                ));
                            } else {
                                assert!(session.request_end.is_some(), "resolved test request");
                            }
                            self.name.set_label("Reload refused");
                            self.status.add_css_class("refusal");
                            self.identity.set_label(&reason.to_string());
                            self.publisher
                                .set_label("No bound document    ·    No grant");
                            self.refused = true;
                            observe!("{log}");
                            if self.workspace.is_some() {
                                self.status.set_label("Generation 1 closed");
                                session.record(Event::ReloadRefused);
                            }
                            view.evaluate(c"globalThis.reloadFixture(true)");
                            return;
                        }
                    };
                    identify(&self.name, &self.identity, &self.publisher, &build);
                    if self.workspace.is_some() {
                        workspace_build("reload", &build);
                    }
                    session.admitted = Some(build);
                    observe!("KSESSION admitted 2");
                    session.record(Event::ReloadAdmitted);
                    if self.refused {
                        self.status.remove_css_class("refusal");
                        self.refused = false;
                        self.reload.set_label("Reload");
                        view.evaluate(c"globalThis.retryFixture()");
                        return;
                    }
                }
                view.evaluate(c"globalThis.reloadFixture()");
            }
            Action::Retire => {
                if let Some(request) = &mut self.request {
                    request.retire(false);
                }
                self.close.set_sensitive(false);
                if self.workspace.is_some() {
                    assert!(self.retirement.is_none());
                    let session = self.sessions.as_mut().expect("workspace");
                    assert!(session.admitted.is_none());
                    let generation = session.generation;
                    if generation == 0 {
                        assert!(session.host.is_empty() && session.live.is_none());
                        self.retirement = Some(WorkspaceRetirement::Blank);
                        observe!("KSESSION empty");
                        println!("retired");
                        return;
                    }
                    if self.sibling_close.is_some() {
                        assert!(self.sibling_close == Some(SiblingClose::Ready));
                        assert_eq!(generation, 1);
                        assert_eq!(session.host.len(), 2);
                        observe!("KPAIR close A");
                        let port = session.withdraw(generation);
                        let prompt = session.held.take().expect("primary prompt");
                        assert_eq!(session.host.reject(prompt), Err(komori::Error::Revoked));
                        assert_eq!(session.host.deny(&port), Err(komori::Error::Revoked));
                        observe!("KPAIR stale A prompt port");
                        assert_eq!(session.host.len(), 1);
                        let (_, prompt) = self
                            .sibling
                            .as_ref()
                            .and_then(|sibling| sibling.pending.as_ref())
                            .expect("original sibling prompt");
                        Sibling::inspect(&mut session.host, prompt);
                        observe!("KPAIR pending B");
                        self.workspace.as_mut().unwrap().pin = None;
                    } else {
                        session.close(generation, true);
                    }
                    self.status
                        .set_label(&format!("Generation {generation} closed"));
                    self.publisher
                        .set_label("No bound document    ·    No grant");
                    self.retirement = Some(WorkspaceRetirement::Frame {
                        generation,
                        released: false,
                        removal_reported: false,
                    });
                } else if let Some(session) = &mut self.sessions {
                    session.close(2, true);
                }
                view.evaluate(c"globalThis.retireFixture()");
            }
            Action::Title(title) => {
                self.history
                    .set_label(&title.replace(['[', ']', '"'], "").replace(',', " · "));
                let (status, path) = if self.refused && title.ends_with("\"remove-1\"]") {
                    self.reload.set_label("Retry");
                    self.reload.set_sensitive(true);
                    ("Frame 1 retired", "/tmp/refusal.png")
                } else if title.ends_with("\"bind-1\"]")
                    || title.ends_with("\"released-1\"]")
                    || title.ends_with("\"observed-1\"]")
                {
                    self.reload.set_sensitive(true);
                    ("Frame 1 bound", "/tmp/demo-1.png")
                } else if title.ends_with("\"refused-2\"]") {
                    ("Frame 2 refused", "/tmp/demo-2.png")
                } else if title.ends_with("\"bind-2\"]")
                    || title.ends_with("\"released-2\"]")
                    || title.ends_with("\"observed-2\"]")
                {
                    self.close.set_sensitive(true);
                    ("Frame 2 bound", "/tmp/demo-2.png")
                } else {
                    if title.ends_with("\"pending\"]") {
                        self.status.set_label("Frame 2 pending");
                    } else if title.ends_with("\"remove-2\"]") {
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
                let heading = !self.refused && !title.ends_with("\"refused-2\"]");
                self.snapshot(view, heading, path, title);
            }
            Action::Stop(reason) => {
                if workspace::pending_shutdown() {
                    self.acknowledge_shutdown(reason);
                    return;
                }
                if self.workspace.is_some()
                    && !replacement::active()
                    && !matches!(
                        self.retirement,
                        Some(
                            WorkspaceRetirement::Blank
                                | WorkspaceRetirement::Frame {
                                    released: true,
                                    removal_reported: true,
                                    ..
                                }
                        )
                    )
                {
                    eprintln!("workspace stopped before retirement");
                    std::process::exit(1);
                }
                if let Some(sibling) = &mut self.sibling {
                    assert!(sibling.reason.replace(reason).is_none());
                    let session = self.sessions.as_mut().unwrap();
                    assert_eq!(session.generation, 2);
                    assert_eq!(session.host.len(), 2);
                    let held = session.held.take().unwrap();
                    session.host.inspect(&held).expect("live at stop");
                    observe!("KSESSION pending at stop");
                    session.host.close(&session.live.take().unwrap()).unwrap();
                    assert!(session.disconnected.replace(false));
                    if reason == "death" {
                        assert!(matches!(
                            session.host.inspect(&held),
                            Err(komori::Error::Revoked)
                        ));
                        session.held = Some(held);
                    } else {
                        assert_eq!(session.host.reject(held), Err(komori::Error::Revoked));
                    }
                    observe!("KSIBLING original stale rejected");
                    assert_eq!(session.host.len(), 1);
                    observe!("KSIBLING release {reason}");
                    sibling.view.evaluate(c"globalThis.confirmFixture(1)");
                    return;
                }
                if let Some(session) = &mut self.sessions {
                    assert!(session.host.is_empty());
                    session.host.stop();
                    observe!("KSESSION stopped");
                }
                self.dispose_view();
                println!("stop {reason}");
            }
            Action::Invalid
            | Action::ProgressSibling
            | Action::SiblingReleased
            | Action::ReplacementReport(_)
            | Action::FromView(..)
            | Action::RendererTerminated(_)
            | Action::ArmRecovery
            | Action::RecoveryDeadline
            | Action::RecoveryPeerGone
            | Action::RecoveryDetails => {
                eprintln!("invalid fixture control sequence");
                std::process::exit(1)
            }
        }
    }
}
