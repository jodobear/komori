//! GTK owns controls and text only. No renderer or message bridge.
use crate::choose;
use crate::inspect::{POLICY, Pair, Report};
use gtk::{gio, prelude::*};
use relm4::prelude::*;
use std::collections::VecDeque;

const HISTORY_LIMIT: usize = 6;

pub fn run(pair: Option<Pair>) -> std::process::ExitCode {
    if gtk::init().is_err() {
        eprintln!("GTK could not open the display. Use --inspect for offline verification.");
        return std::process::ExitCode::FAILURE;
    }
    let app = RelmApp::new("org.komori.Inspector").with_args(vec!["komori".into()]);
    app.allow_multiple_instances(true);
    app.run::<Window>(pair);
    std::process::ExitCode::SUCCESS
}

struct Window {
    pair: Option<Pair>,
    state: State,
}

impl Window {
    fn sync_actions(&self) {
        let app = relm4::main_application();
        for (name, enabled) in [
            ("open", self.state.can_open()),
            (
                "reload",
                self.state.phase == Phase::Idle && self.pair.is_some(),
            ),
        ] {
            app.lookup_action(name)
                .and_downcast::<gio::SimpleAction>()
                .expect("registered inspector action")
                .set_enabled(enabled);
        }
    }

    fn quit(&mut self) {
        self.state.cancel();
        relm4::main_application().quit();
    }

    fn choose(&mut self) -> Option<gio::Cancellable> {
        if !self.state.can_open() {
            return None;
        }
        if self.pair.take().is_some() {
            self.state.note("Previous inspection cleared");
        }
        self.state.current = None;
        let request = gio::Cancellable::new();
        self.state.phase = Phase::Choosing(request.clone());
        Some(request)
    }

    fn selected(&mut self, request: &gio::Cancellable, result: choose::Selection) -> Option<Pair> {
        // A dismissed chooser may reply after another Open.
        if !matches!(&self.state.phase, Phase::Choosing(active) if active == request) {
            return None;
        }
        match result {
            Ok(pair) => {
                self.state.phase = Phase::Reading;
                self.pair = Some(pair.clone());
                Some(pair)
            }
            Err(reason) => {
                self.state.phase = Phase::Empty(reason);
                self.state.note(reason);
                None
            }
        }
    }
}

#[derive(Default, PartialEq)]
enum Phase {
    Empty(&'static str),
    Choosing(gio::Cancellable),
    #[default]
    Reading,
    Cancelling,
    Idle,
}

#[derive(Default)]
struct State {
    current: Option<Report>,
    phase: Phase,
    history: VecDeque<&'static str>,
}

impl State {
    fn can_open(&self) -> bool {
        matches!(self.phase, Phase::Idle | Phase::Empty(_))
    }

    fn title(&self) -> &'static str {
        match self.phase {
            Phase::Empty(title) => title,
            Phase::Choosing(_) => "Choosing files…",
            Phase::Reading => "Verifying build…",
            Phase::Cancelling => "Cancelling inspection…",
            Phase::Idle => self
                .current
                .as_ref()
                .map_or("Inspection cancelled", |v| v.title),
        }
    }

    fn timeline(&self) -> String {
        self.history
            .iter()
            .copied()
            .collect::<Vec<_>>()
            .join("   ·   ")
    }

    fn note(&mut self, label: &'static str) {
        if self.history.len() == HISTORY_LIMIT {
            self.history.pop_back();
        }
        self.history.push_front(label);
    }

    fn begin(&mut self) -> bool {
        if self.phase != Phase::Idle {
            return false;
        }
        self.current = None;
        self.phase = Phase::Reading;
        self.note("Previous inspection cleared");
        true
    }

    // A running filesystem read cannot be interrupted reliably. Discard its
    // result and wait for completion before allowing a second read.
    fn cancel(&mut self) {
        match &self.phase {
            Phase::Choosing(request) => {
                let request = request.clone();
                self.phase = Phase::Empty(choose::CANCELLED);
                request.cancel();
                self.note(choose::CANCELLED);
            }
            Phase::Reading => self.phase = Phase::Cancelling,
            _ => {}
        }
    }

    fn finish(&mut self, report: Report) {
        if self.phase == Phase::Reading {
            self.current = Some(report);
        }
        self.phase = Phase::Idle;
        self.note(self.title());
    }
}

#[derive(Clone, Debug)]
enum Action {
    Open,
    Chosen(gio::Cancellable, choose::Selection),
    Reload,
    Cancel,
    Quit,
}

#[derive(Debug)]
enum Reply {
    Inspected(Report),
    Interrupt,
}

fn load(pair: Pair, sender: &ComponentSender<Window>) {
    sender.spawn_oneshot_command(move || Reply::Inspected(pair.inspect()));
}

#[relm4::component]
impl Component for Window {
    type Init = Option<Pair>;
    type Input = Action;
    type CommandOutput = Reply;
    type Output = ();

    view! {
        gtk::ApplicationWindow {
            set_title: Some("Komori"),
            set_default_size: (760, 640),

            gtk::Box {
                set_orientation: gtk::Orientation::Vertical,

                gtk::Box {
                    set_margin_all: 16,
                    set_spacing: 10,

                    gtk::Label {
                        add_css_class: "heading",
                        set_label: "Offline inspector",
                        set_hexpand: true,
                        set_xalign: 0.0,
                    },

                    gtk::Button {
                        add_css_class: "suggested-action",
                        set_label: "Open",
                        set_tooltip_text: Some("Choose a signed manifest and HTML file (Ctrl+O)"),
                        set_action_name: Some("app.open"),
                    },
                    gtk::Button {
                        set_label: "Reload",
                        set_tooltip_text: Some("Check both files again (Ctrl+R)"),
                        set_action_name: Some("app.reload"),
                    },
                    gtk::Button {
                        set_label: "Cancel",
                        set_action_name: Some("app.cancel"),
                        #[watch]
                        set_visible: matches!(model.state.phase, Phase::Reading | Phase::Choosing(_)),
                    },
                    gtk::Button {
                        set_label: "Quit",
                        set_tooltip_text: Some("Close inspector (Ctrl+Q)"),
                        set_action_name: Some("app.quit"),
                    },
                },

                gtk::Separator {},

                gtk::ScrolledWindow {
                    set_vexpand: true,
                    set_hscrollbar_policy: gtk::PolicyType::Never,
                    gtk::Box {
                        set_orientation: gtk::Orientation::Vertical,
                        set_margin_all: 24,
                        set_spacing: 16,

                        gtk::Label {
                            add_css_class: "title-1",
                            set_xalign: 0.0,
                            set_wrap: true,
                            #[watch]
                            set_label: model.state.title(),
                        },

                        gtk::Label {
                            set_wrap: true,
                            set_xalign: 0.0,
                            #[watch]
                            set_label: if matches!(model.state.phase, Phase::Empty(choose::UNAVAILABLE)) {
                                "Start the desktop file chooser portal or run komori MANIFEST HTML with two local paths."
                            } else {
                                "Choose Open to select the signed JSON manifest, then its HTML file. Komori checks the signature and exact file bytes offline."
                            },
                            #[watch]
                            set_visible: matches!(model.state.phase, Phase::Empty(_)),
                        },

                        gtk::Label {
                            set_wrap: true,
                            set_xalign: 0.0,
                            set_label: POLICY,
                        },

                        gtk::Frame {
                            #[watch]
                            set_visible: model.state.current.is_some(),
                            gtk::Label {
                                add_css_class: "monospace",
                                set_margin_all: 16,
                                set_selectable: true,
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                                #[watch]
                                set_label: model.state.current.as_ref().map_or("", |v| v.identity.as_str()),
                            },
                        },

                        gtk::Label {
                            set_wrap: true,
                            set_wrap_mode: gtk::pango::WrapMode::WordChar,
                            set_xalign: 0.0,
                            #[watch]
                            set_label: model.state.current.as_ref().map_or("", |v| v.domains.as_str()),
                        },

                        gtk::Separator {},
                        gtk::Label {
                            add_css_class: "heading",
                            set_xalign: 0.0,
                            set_label: "Recent decisions · newest first",
                        },
                        gtk::Label {
                            set_xalign: 0.0,
                            set_wrap: true,
                            #[watch]
                            set_label: &model.state.timeline(),
                        },
                    },
                }
            }
        }
    }

    fn init(
        pair: Option<Pair>,
        root: Self::Root,
        sender: ComponentSender<Self>,
    ) -> ComponentParts<Self> {
        let app = relm4::main_application();
        for (name, message, keys) in [
            ("open", Action::Open, &["<Primary>o"][..]),
            ("reload", Action::Reload, &["<Primary>r", "F5"][..]),
            ("cancel", Action::Cancel, &["Escape"][..]),
            ("quit", Action::Quit, &["<Primary>q", "F12"][..]),
        ] {
            let action = gtk::gio::SimpleAction::new(name, None);
            let sender = sender.clone();
            action.connect_activate(move |_, _| sender.input(message.clone()));
            app.add_action(&action);
            app.set_accels_for_action(&format!("app.{name}"), keys);
        }
        sender.oneshot_command(async {
            if tokio::signal::ctrl_c().await.is_err() {
                eprintln!("Unable to monitor SIGINT. Closing inspector.");
            }
            Reply::Interrupt
        });
        let mut state = State::default();
        if let Some(pair) = &pair {
            load(pair.clone(), &sender);
        } else {
            state.phase = Phase::Empty("Inspect a local napplet");
        }
        let model = Self { pair, state };
        model.sync_actions();
        let widgets = view_output!();
        ComponentParts { model, widgets }
    }

    fn update(&mut self, message: Action, sender: ComponentSender<Self>, _: &Self::Root) {
        match message {
            Action::Open => {
                if let Some(request) = self.choose() {
                    let input = sender.input_sender().clone();
                    gtk::glib::spawn_future_local(async move {
                        let result = choose::open(&request).await;
                        let _ = input.send(Action::Chosen(request, result));
                    });
                }
            }
            Action::Chosen(request, result) => {
                if let Some(pair) = self.selected(&request, result) {
                    load(pair, &sender);
                }
            }
            Action::Reload => {
                if let Some(pair) = &self.pair
                    && self.state.begin()
                {
                    load(pair.clone(), &sender);
                }
            }
            Action::Cancel => self.state.cancel(),
            Action::Quit => return self.quit(),
        }
        self.sync_actions();
    }

    fn shutdown(&mut self, _: &mut Self::Widgets, _: relm4::Sender<Self::Output>) {
        self.state.cancel();
    }

    fn update_cmd(&mut self, reply: Reply, _: ComponentSender<Self>, _: &Self::Root) {
        match reply {
            Reply::Inspected(report) => self.state.finish(report),
            Reply::Interrupt => return self.quit(),
        }
        self.sync_actions();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reload_drops_the_old_identity_even_on_failure() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let bad = Pair::new(dir.join("valid.json"), dir.join("changed.html"));
        let mut state = State::default();
        state.finish(good.inspect());
        assert!(state.current.as_ref().unwrap().verified);
        assert!(state.begin());
        assert!(state.current.is_none());
        assert!(!state.begin());
        state.finish(bad.inspect());
        assert!(!state.current.as_ref().unwrap().verified);
        assert!(
            !state
                .current
                .as_ref()
                .unwrap()
                .identity
                .contains("koodu-test")
        );
        for _ in 0..12 {
            assert!(state.begin());
            state.finish(good.inspect());
        }
        assert_eq!(state.history.len(), 6);
        assert!(!state.timeline().contains("koodu-test"));
    }

    #[test]
    fn replacing_a_build_discards_paths_identity_and_late_choices() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let bad = Pair::new(dir.join("valid.json"), dir.join("changed.html"));
        let mut window = Window {
            pair: Some(good.clone()),
            state: State::default(),
        };
        window.state.finish(good.inspect());

        let old = window.choose().unwrap();
        assert!(window.state.current.is_none());
        assert!(window.pair.is_none());
        assert!(!window.state.begin());
        assert!(window.choose().is_none());
        window.state.cancel();
        assert!(old.is_cancelled());
        assert!(window.pair.is_none());

        let fresh = window.choose().unwrap();
        assert!(window.selected(&old, Ok(good)).is_none());
        assert!(window.pair.is_none());
        let selected = window.selected(&fresh, Ok(bad)).unwrap();
        assert!(window.choose().is_none());
        window.state.finish(selected.inspect());
        assert_eq!(window.state.title(), "Build refused");
        assert!(!window.pair.unwrap().inspect().verified);
        assert!(!window.state.timeline().contains("koodu-test"));
    }

    #[test]
    fn cancel_discards_the_pending_report() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let mut state = State::default();
        state.cancel();
        assert!(!state.begin());
        state.finish(good.inspect());
        assert_eq!(state.title(), "Inspection cancelled");
        assert!(state.current.is_none());
        assert!(state.begin());
        state.finish(good.inspect());
        assert_eq!(state.title(), "Verified build");
    }
}
