//! GTK owns controls and text only. No renderer or message bridge.
use crate::inspect::{POLICY, Pair, Report};
use gtk::prelude::*;
use relm4::prelude::*;
use std::collections::VecDeque;

const HISTORY_LIMIT: usize = 6;

pub fn run(pair: Pair) -> std::process::ExitCode {
    if gtk::init().is_err() {
        eprintln!("GTK could not open the display. Use --inspect for offline verification.");
        return std::process::ExitCode::FAILURE;
    }
    let app = RelmApp::new("org.koodu.Inspector").with_args(vec!["koodu".into()]);
    app.allow_multiple_instances(true);
    app.run::<Window>(pair);
    std::process::ExitCode::SUCCESS
}

struct Window {
    pair: Pair,
    state: State,
}

#[derive(Default, PartialEq)]
enum Phase {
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
    fn title(&self) -> &'static str {
        match self.phase {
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
        if self.phase == Phase::Reading {
            self.phase = Phase::Cancelling;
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

#[derive(Clone, Copy, Debug)]
enum Action {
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
    type Init = Pair;
    type Input = Action;
    type CommandOutput = Reply;
    type Output = ();

    view! {
        gtk::ApplicationWindow {
            set_title: Some("Koodu"),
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
                        set_label: "Reload",
                        set_tooltip_text: Some("Check both files again (Ctrl+R)"),
                        set_action_name: Some("app.reload"),
                        #[watch]
                        set_sensitive: model.state.phase == Phase::Idle,
                    },
                    gtk::Button {
                        set_label: "Cancel",
                        set_action_name: Some("app.cancel"),
                        #[watch]
                        set_visible: model.state.phase == Phase::Reading,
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

    fn init(pair: Pair, root: Self::Root, sender: ComponentSender<Self>) -> ComponentParts<Self> {
        let app = relm4::main_application();
        for (name, message, keys) in [
            ("reload", Action::Reload, &["<Primary>r", "F5"][..]),
            ("cancel", Action::Cancel, &["Escape"][..]),
            ("quit", Action::Quit, &["<Primary>q", "F12"][..]),
        ] {
            let action = gtk::gio::SimpleAction::new(name, None);
            let sender = sender.clone();
            action.connect_activate(move |_, _| sender.input(message));
            app.add_action(&action);
            app.set_accels_for_action(&format!("app.{name}"), keys);
        }
        sender.oneshot_command(async {
            if tokio::signal::ctrl_c().await.is_err() {
                eprintln!("Unable to monitor SIGINT. Closing inspector.");
            }
            Reply::Interrupt
        });
        load(pair.clone(), &sender);
        let model = Self {
            pair,
            state: State::default(),
        };
        let widgets = view_output!();
        ComponentParts { model, widgets }
    }

    fn update(&mut self, message: Action, sender: ComponentSender<Self>, _: &Self::Root) {
        match message {
            Action::Reload => {
                if self.state.begin() {
                    load(self.pair.clone(), &sender);
                }
            }
            Action::Cancel => self.state.cancel(),
            Action::Quit => relm4::main_application().quit(),
        }
    }

    fn update_cmd(&mut self, reply: Reply, _: ComponentSender<Self>, _: &Self::Root) {
        match reply {
            Reply::Inspected(report) => self.state.finish(report),
            Reply::Interrupt => relm4::main_application().quit(),
        }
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
