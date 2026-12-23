//! GTK owns controls and text only. No renderer or message bridge.
mod bar;
mod drawer;
mod duplicate;
mod keyboard;
mod recording;
mod session;
mod shell;
use crate::choose;
use crate::inspect::{POLICY, Pair, Report, UNVERIFIED_ADDRESS, address_identity};
use bech32::Checksum as _;
use duplicate::{Candidate, Choice as DuplicateChoice, Prompt, Transaction, View as SavedView};
use gtk::{gio, prelude::*};
use nostr::event::EventId;
use recording::{Recording, Request};
use relm4::prelude::*;
use session::{InstanceId, Session};
pub(crate) use session::{Start, run};
use std::cell::Cell;
use std::collections::VecDeque;
use std::rc::{Rc, Weak};

const HISTORY_LIMIT: usize = 6;
const RECORDING_POLICY: &str = "No grant · No bound document · No available domains\nPermissions never requested · Execution never attempted.";
const ADDRESS_PROMPT: &str = "Inspect an address";
const NO_RESOLVER: &str = "No resolver configured.";
// GTK caps characters, while the decoder caps bytes. Keep one extra character
// so clipping an oversized paste cannot leave an address the decoder accepts.
const ENTRY_LIMIT: i32 = (bech32::Bech32::CODE_LENGTH + 1) as i32;

struct Init {
    owner: Weak<Session>,
    id: InstanceId,
    start: Start,
}

struct Window {
    owner: Weak<Session>,
    id: InstanceId,
    inspection: Inspection,
    transaction: Option<Transaction>,
    restore_scroll: Rc<Cell<Option<f64>>>,
    // Keep GTK running through model shutdown after the last root is removed.
    _hold: gio::ApplicationHoldGuard,
}

impl Window {
    fn live_owner(&self) -> Option<Rc<Session>> {
        self.owner.upgrade().filter(|owner| owner.is_live(self.id))
    }
}

#[derive(Clone)]
struct Inspection {
    pair: Option<Pair>,
    state: State,
}

impl Inspection {
    fn sync_actions(&self, root: &gtk::ApplicationWindow) {
        for (name, enabled) in [
            ("open", self.state.can_open()),
            ("recording", self.state.can_open()),
            ("resolve", self.state.can_resolve()),
            (
                "pin",
                self.state.can_resolve() && self.state.recording.can_pin(),
            ),
            ("refresh", self.state.can_resolve()),
            (
                "reload",
                (!self.state.choosing_recording()
                    && self.state.phase == Phase::Idle
                    && self.pair.is_some())
                    || self.state.can_resolve(),
            ),
        ] {
            root.lookup_action(name)
                .and_downcast::<gio::SimpleAction>()
                .expect("registered inspector action")
                .set_enabled(enabled);
        }
    }

    fn edit_address(&mut self, input: &str) {
        if !self.state.can_edit_address() {
            return;
        }
        if input.is_empty() {
            self.clear_address();
            return;
        }
        self.clear_build();
        self.state.recording.reset();
        self.state.recording_choice = RecordingChoice::Idle;
        self.state.phase = Phase::Address {
            draft: input.to_owned(),
            identity: address_identity(input)
                .map_err(|error| format!("{error} Press Ctrl+L to replace the address.")),
        };
    }

    fn clear_address(&mut self) {
        if matches!(self.state.phase, Phase::Address { .. }) {
            self.state.recording.reset();
            self.state.recording_choice = RecordingChoice::Idle;
            self.state.current = None;
            self.state.phase = Phase::Empty(ADDRESS_PROMPT);
        }
    }

    fn cancel(&mut self) -> Option<ChoiceFocus> {
        if self.state.cancel_recording_choice() {
            Some(ChoiceFocus::Recording)
        } else if self.state.can_edit_address() && self.pair.is_none() {
            self.clear_address();
            Some(ChoiceFocus::Address)
        } else {
            self.state.cancel();
            None
        }
    }

    fn clear_build(&mut self) {
        if self.pair.take().is_some() {
            self.state.note("Previous inspection cleared");
        }
        self.state.current = None;
    }

    fn choose(&mut self) -> Option<gio::Cancellable> {
        if !self.state.can_open() {
            return None;
        }
        self.clear_build();
        self.state.recording.reset();
        self.state.recording_choice = RecordingChoice::Idle;
        let request = gio::Cancellable::new();
        self.state.phase = Phase::Choosing(request.clone());
        Some(request)
    }

    fn selected(
        &mut self,
        request: &gio::Cancellable,
        result: choose::Selection,
    ) -> Option<(Pair, gio::Cancellable)> {
        // A dismissed chooser may reply after another Open.
        if !matches!(&self.state.phase, Phase::Choosing(active) if active == request) {
            return None;
        }
        match result {
            Ok(pair) => {
                let ticket = self.state.read_pair();
                self.pair = Some(pair.clone());
                Some((pair, ticket))
            }
            Err(reason) => {
                self.state.phase = Phase::Empty(reason);
                self.state.note(reason);
                None
            }
        }
    }

    fn choose_recording(&mut self) -> Option<gio::Cancellable> {
        if !self.state.can_open() {
            return None;
        }
        let request = gio::Cancellable::new();
        self.state.recording_choice = RecordingChoice::Pending(request.clone());
        Some(request)
    }

    fn recording_selected(
        &mut self,
        request: &gio::Cancellable,
        result: choose::RecordingSelection,
    ) -> Option<ChoiceFocus> {
        if !matches!(&self.state.recording_choice, RecordingChoice::Pending(active) if active == request)
        {
            return None;
        }
        match result {
            Ok(choose::Folder(directory)) => {
                self.pair = None;
                self.state.current = None;
                self.state.history.clear();
                self.state.recording = Recording::new(Some(directory));
                self.state.recording_choice = RecordingChoice::Idle;
                if !matches!(self.state.phase, Phase::Address { .. }) {
                    self.state.phase = Phase::Empty(ADDRESS_PROMPT);
                }
                Some(ChoiceFocus::Address)
            }
            Err(reason) => {
                self.state.recording_choice = RecordingChoice::Message(reason);
                Some(ChoiceFocus::Recording)
            }
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
enum ChoiceFocus {
    Address,
    Recording,
}

#[derive(Clone, Default, PartialEq)]
enum Phase {
    Empty(&'static str),
    Address {
        draft: String,
        identity: Result<String, String>,
    },
    Choosing(gio::Cancellable),
    Reading(gio::Cancellable),
    Cancelling(gio::Cancellable),
    #[default]
    Idle,
}

impl Phase {
    fn draft(&self) -> &str {
        match self {
            Self::Address { draft, .. } => draft,
            _ => "",
        }
    }
}

#[derive(Clone, Default)]
enum RecordingChoice {
    #[default]
    Idle,
    Pending(gio::Cancellable),
    Message(&'static str),
}

#[derive(Clone, Default)]
struct State {
    recording: Recording,
    recording_choice: RecordingChoice,
    current: Option<Report>,
    phase: Phase,
    history: VecDeque<String>,
}

impl State {
    fn selected_event(&self) -> Option<EventId> {
        self.current.as_ref()?.selected_event
    }

    fn accepts_pair(&self, ticket: &gio::Cancellable) -> bool {
        !ticket.is_cancelled() && matches!(&self.phase, Phase::Reading(active) if active == ticket)
    }

    fn can_resolve(&self) -> bool {
        self.recording.directory.is_some()
            && !self.recording.busy()
            && !self.choosing_recording()
            && matches!(
                self.phase,
                Phase::Address {
                    identity: Ok(_),
                    ..
                }
            )
    }

    fn can_open(&self) -> bool {
        self.can_edit_address() && !self.recording.busy()
    }

    fn can_edit_address(&self) -> bool {
        !self.choosing_recording()
            && matches!(
                self.phase,
                Phase::Idle | Phase::Empty(_) | Phase::Address { .. }
            )
    }

    fn choosing_recording(&self) -> bool {
        matches!(self.recording_choice, RecordingChoice::Pending(_))
    }

    fn recording_status(&self) -> &'static str {
        match self.recording_choice {
            RecordingChoice::Idle => "",
            RecordingChoice::Pending(_) => "Choosing recording folder…",
            RecordingChoice::Message(reason) => reason,
        }
    }

    fn cancel_recording_choice(&mut self) -> bool {
        let RecordingChoice::Pending(request) = &self.recording_choice else {
            return false;
        };
        request.cancel();
        self.recording_choice = RecordingChoice::Message(choose::RECORDING_CANCELLED);
        true
    }

    fn replayed(&mut self, cancel: gio::Cancellable, outcome: crate::replay::Outcome) {
        if let Some((report, decision)) = self.recording.finish(cancel, outcome) {
            self.note(decision);
            self.current = Some(report);
        }
    }

    fn title(&self) -> &'static str {
        match self.phase {
            Phase::Empty(title) => title,
            Phase::Address {
                identity: Ok(_), ..
            } if self.recording.cancelling() => "Cancelling previous read…",
            Phase::Address {
                identity: Ok(_), ..
            } if self.recording.busy() => "Reading recording…",
            Phase::Address {
                identity: Ok(_), ..
            } => self
                .current
                .as_ref()
                .map_or(UNVERIFIED_ADDRESS, |report| report.title),
            Phase::Address {
                identity: Err(_), ..
            } => "Address refused",
            Phase::Choosing(_) => "Choosing files…",
            Phase::Reading(_) => "Verifying build…",
            Phase::Cancelling(_) => "Cancelling inspection…",
            Phase::Idle => self
                .current
                .as_ref()
                .map_or("Inspection cancelled", |v| v.title),
        }
    }

    fn report_refused(&self) -> bool {
        match &self.phase {
            Phase::Address {
                identity: Err(_), ..
            } => true,
            Phase::Empty(reason) => !matches!(*reason, ADDRESS_PROMPT | choose::CANCELLED),
            _ => self.current.as_ref().is_some_and(|report| !report.verified),
        }
    }

    fn recording_choice_refused(&self) -> bool {
        matches!(self.recording_choice, RecordingChoice::Message(reason) if reason != choose::RECORDING_CANCELLED)
    }

    fn detail(&self) -> &str {
        match &self.phase {
            Phase::Address {
                identity: Ok(_), ..
            } if self.recording.directory.is_some() => self.recording.detail(),
            Phase::Address {
                identity: Ok(_), ..
            } => NO_RESOLVER,
            Phase::Address {
                identity: Err(reason),
                ..
            } => reason,
            Phase::Empty(ADDRESS_PROMPT) if self.recording.directory.is_some() => {
                "Paste an naddr or nevent. Press Ctrl+Enter to check the local recording."
            }
            Phase::Empty(ADDRESS_PROMPT) => {
                "Paste an naddr or nevent, then use Recording… to choose a local folder. Use Open for a signed manifest and HTML."
            }
            Phase::Empty(choose::UNAVAILABLE) => {
                "Start the desktop file chooser portal or run komori MANIFEST HTML with two local paths."
            }
            Phase::Empty(_) => {
                "Choose Open to select the signed JSON manifest, then its HTML file. Komori checks the signature and exact file bytes offline."
            }
            _ => "",
        }
    }

    fn identity(&self) -> &str {
        if self.current.is_none()
            && let Phase::Address {
                identity: Ok(identity),
                ..
            } = &self.phase
        {
            return identity;
        }
        self.current
            .as_ref()
            .map_or("", |report| report.identity.as_str())
    }

    fn policy(&self) -> &'static str {
        if self.recording.directory.is_some()
            && matches!(
                self.phase,
                Phase::Address { .. } | Phase::Empty(ADDRESS_PROMPT)
            )
        {
            RECORDING_POLICY
        } else {
            POLICY
        }
    }

    fn show_identity(&self) -> bool {
        self.recording.summary.is_empty() || self.recording.details_expanded
    }

    fn toggle_recording_details(&mut self) {
        if !self.choosing_recording() && !self.recording.summary.is_empty() {
            self.recording.details_expanded = !self.recording.details_expanded;
        }
    }

    fn timeline(&self) -> String {
        self.history
            .iter()
            .map(String::as_str)
            .collect::<Vec<_>>()
            .join("   ·   ")
    }

    fn note(&mut self, label: impl Into<String>) {
        if self.history.len() == HISTORY_LIMIT {
            self.history.pop_back();
        }
        self.history.push_front(label.into());
    }

    fn begin(&mut self) -> Option<gio::Cancellable> {
        if self.phase != Phase::Idle || self.choosing_recording() {
            return None;
        }
        self.current = None;
        self.recording_choice = RecordingChoice::Idle;
        self.note("Previous inspection cleared");
        Some(self.read_pair())
    }

    fn read_pair(&mut self) -> gio::Cancellable {
        let ticket = gio::Cancellable::new();
        self.phase = Phase::Reading(ticket.clone());
        ticket
    }

    // A running filesystem read may complete after cancellation. Wait for its
    // own ticket before allowing another pair read in this window.
    fn cancel(&mut self) {
        self.cancel_recording_choice();
        self.recording.reset();
        match &self.phase {
            Phase::Choosing(request) => {
                let request = request.clone();
                self.phase = Phase::Empty(choose::CANCELLED);
                request.cancel();
                self.note(choose::CANCELLED);
            }
            Phase::Reading(ticket) => {
                let ticket = ticket.clone();
                self.phase = Phase::Cancelling(ticket.clone());
                ticket.cancel();
            }
            _ => {}
        }
    }

    fn finish(&mut self, ticket: &gio::Cancellable, report: Report) {
        match &self.phase {
            Phase::Reading(active) if active == ticket => self.current = Some(report),
            Phase::Cancelling(active) if active == ticket => {}
            _ => return,
        }
        self.phase = Phase::Idle;
        self.note(self.title());
    }
}

#[derive(Clone, Debug)]
enum Action {
    AddressEdited,
    Replay(Request),
    ToggleRecordingDetails,
    FocusAddress,
    Open,
    Chosen(gio::Cancellable, choose::Selection),
    ChooseRecording,
    RecordingChosen(gio::Cancellable, choose::RecordingSelection),
    Reload,
    Cancel,
    NewWindow,
    CloseWindow,
    DecideDuplicate(gio::Cancellable, DuplicateChoice),
}

impl Action {
    fn interrupts_choice(&self, state: &State) -> bool {
        matches!(self, Self::Cancel)
            || (matches!(self, Self::AddressEdited) && state.can_edit_address())
    }
}

const WINDOW_ACTIONS: &[(&str, Action, &[&str])] = &[
    ("focus-address", Action::FocusAddress, &["<Primary>l"]),
    (
        "resolve",
        Action::Replay(Request::Resolve),
        &["<Primary>Return"],
    ),
    ("pin", Action::Replay(Request::Pin), &["<Primary>p"]),
    ("refresh", Action::Replay(Request::Refresh), &[]),
    ("open", Action::Open, &["<Primary>o"]),
    ("recording", Action::ChooseRecording, &["<Primary><Shift>o"]),
    ("reload", Action::Reload, &["<Primary>r", "F5"]),
    ("cancel", Action::Cancel, &["Escape"]),
    ("new-window", Action::NewWindow, &["<Primary>n"]),
    ("close-window", Action::CloseWindow, &["<Primary>w"]),
];

enum Reply {
    Inspected(gio::Cancellable, Report),
    Replayed(gio::Cancellable, Box<crate::replay::Outcome>),
}

impl std::fmt::Debug for Reply {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(match self {
            Self::Inspected(..) => "Inspected",
            Self::Replayed(..) => "Replayed",
        })
    }
}

fn load(pair: Pair, ticket: gio::Cancellable, sender: &ComponentSender<Window>) {
    sender.spawn_oneshot_command(move || Reply::Inspected(ticket, pair.inspect()));
}

#[relm4::component]
impl Component for Window {
    type Init = Init;
    type Input = Action;
    type CommandOutput = Reply;
    type Output = ();

    view! {
        gtk::ApplicationWindow {
            add_css_class: "komori-inspector",
            set_default_size: (760, 640),

            gtk::Box {
                set_orientation: gtk::Orientation::Vertical,

                gtk::Box {
                    add_css_class: "host-controls",
                    set_orientation: gtk::Orientation::Vertical,

                    gtk::Box {
                        set_orientation: gtk::Orientation::Vertical,
                        set_margin_all: 12,
                        set_spacing: 8,

                        #[name(session_bar)]
                        gtk::Box {
                            set_spacing: 8,

                            #[name(new_window_button)]
                            gtk::Button {
                                set_label: "New window",
                                set_action_name: Some("win.new-window"),
                                set_tooltip_text: Some("New window (Ctrl+N)"),
                                update_property: &[gtk::accessible::Property::KeyShortcuts("Control+n")],
                            },

                            #[name(focused_window_name)]
                            gtk::Inscription {
                                set_hexpand: true,
                                set_min_chars: 0,
                                set_text_overflow: gtk::InscriptionOverflow::EllipsizeEnd,
                                set_xalign: 0.5,
                                add_css_class: "heading",
                            },

                            #[name(sessions_button)]
                            gtk::MenuButton {
                                set_label: "Sessions",
                                set_tooltip_text: Some("Sessions (Ctrl+Shift+S)"),
                                update_property: &[
                                    gtk::accessible::Property::Label("Sessions"),
                                    gtk::accessible::Property::KeyShortcuts("Control+Shift+s"),
                                ],
                                #[watch]
                                set_sensitive: !model.inspection.state.choosing_recording() && !matches!(model.inspection.state.phase, Phase::Choosing(_)),
                            },
                        },

                        gtk::Box {
                            set_spacing: 8,

                            #[name(recording_button)]
                            gtk::Button {
                                set_label: "Recording…",
                                set_tooltip_text: Some("Choose a local recording folder (Ctrl+Shift+O)"),
                                set_action_name: Some("win.recording"),
                            },

                            #[name(address_entry)]
                            gtk::Entry {
                                update_property: &[gtk::accessible::Property::Label("Napplet address")],
                                set_hexpand: true,
                                set_width_chars: 6,
                                set_max_width_chars: 28,
                                set_placeholder_text: Some("Paste an naddr or nevent address"),
                                set_tooltip_text: Some("Ctrl+L selects the address. Escape clears it."),
                                set_max_length: ENTRY_LIMIT,
                                set_truncate_multiline: false,
                                set_enable_undo: false,
                                set_input_hints: gtk::InputHints::NO_SPELLCHECK | gtk::InputHints::PRIVATE,
                                #[watch]
                                set_editable: model.inspection.state.can_edit_address(),
                                #[watch]
                                set_sensitive: model.inspection.state.can_edit_address(),
                                connect_changed[sender] => move |_| {
                                    sender.input(Action::AddressEdited);
                                } @address_changed,
                            },
                            #[name(keys_button)]
                            gtk::MenuButton {
                                set_icon_name: "input-keyboard-symbolic",
                                set_tooltip_text: Some("Keyboard guide (F6)"),
                                update_property: &[
                                    gtk::accessible::Property::Label("Keyboard guide"),
                                    gtk::accessible::Property::KeyShortcuts("F6"),
                                ],
                                #[watch]
                                set_sensitive: !model.inspection.state.choosing_recording() && !matches!(model.inspection.state.phase, Phase::Choosing(_)),
                            },
                        },

                        gtk::Box {
                            set_spacing: 8,
                            gtk::Label {
                                add_css_class: "heading",
                                set_label: "Offline",
                                set_hexpand: true,
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                            },

                            gtk::Button {
                                add_css_class: "resolve",
                                set_label: "Resolve",
                                set_action_name: Some("win.resolve"),
                                #[watch]
                                set_tooltip_text: Some(if model.inspection.state.recording.directory.is_some() { "Replay from the selected recording (Ctrl+Enter)" } else { "Choose a recording folder first (Ctrl+Shift+O)" }),
                            },
                            gtk::Button {
                                #[watch]
                                set_visible: model.inspection.state.recording.directory.is_some(),
                                set_label: "Pin",
                                set_action_name: Some("win.pin"),
                                set_tooltip_text: Some("Replay the exact selected event (Ctrl+P)"),
                            },
                            gtk::Button {
                                #[watch]
                                set_visible: model.inspection.state.recording.directory.is_some() && matches!(model.inspection.state.phase, Phase::Address { .. }),
                                set_label: "Refresh",
                                set_action_name: Some("win.refresh"),
                                set_tooltip_text: Some("Check the original address again (Ctrl+R)"),
                            },
                        },

                        gtk::Box {
                            set_spacing: 8,
                            set_halign: gtk::Align::End,
                            gtk::Button {
                                set_label: "Open",
                                set_tooltip_text: Some("Choose a signed manifest and HTML file (Ctrl+O)"),
                                set_action_name: Some("win.open"),
                            },
                            gtk::Button {
                                #[watch]
                                set_visible: !(model.inspection.state.recording.directory.is_some() && matches!(model.inspection.state.phase, Phase::Address { .. })),
                                set_label: "Reload",
                                set_tooltip_text: Some("Check both files again (Ctrl+R)"),
                                set_action_name: Some("win.reload"),
                            },
                            #[name(cancel_button)]
                            gtk::Button {
                                #[watch]
                                set_label: if !model.inspection.state.choosing_recording() && matches!(model.inspection.state.phase, Phase::Address { .. }) {
                                    "Clear address"
                                } else {
                                    "Cancel"
                                },
                                set_action_name: Some("win.cancel"),
                                #[watch]
                                set_visible: model.inspection.state.choosing_recording() || matches!(model.inspection.state.phase, Phase::Address { .. } | Phase::Reading(_) | Phase::Choosing(_)),
                            },
                            gtk::Button {
                                set_label: "Quit",
                                set_tooltip_text: Some("Quit this session and close all its windows (Ctrl+Q)"),
                                set_action_name: Some("app.quit"),
                            },
                        },

                        gtk::Label {
                            set_xalign: 0.0,
                            set_wrap: true,
                            set_wrap_mode: gtk::pango::WrapMode::WordChar,
                            add_css_class: "recording-status",
                            #[watch]
                            shell::set_refusal: model.inspection.state.recording_choice_refused(),
                            #[watch]
                            set_label: model.inspection.state.recording_status(),
                            #[watch]
                            set_visible: !model.inspection.state.recording_status().is_empty(),
                        },
                    },
                },

                gtk::Separator {},

                #[name(report)]
                gtk::ScrolledWindow {
                    add_css_class: "report",
                    set_accessible_role: gtk::AccessibleRole::Group,
                    update_property: &[gtk::accessible::Property::Label("Inspection report")],
                    set_focusable: true,
                    set_vexpand: true,
                    set_hscrollbar_policy: gtk::PolicyType::Never,
                    set_min_content_height: 64,
                    gtk::Box {
                        set_orientation: gtk::Orientation::Vertical,
                        set_margin_all: 16,
                        set_spacing: 10,

                        gtk::Box {
                            set_orientation: gtk::Orientation::Vertical,
                            set_spacing: 6,
                            add_css_class: "report-status",
                            #[watch]
                            shell::set_refusal: model.inspection.state.report_refused(),

                            #[name(report_title)]
                            gtk::Label {
                                add_css_class: "heading",
                                add_css_class: "report-title",
                                set_xalign: 0.0,
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                #[watch]
                                set_label: model.inspection.state.title(),
                            },

                            gtk::Label {
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                                #[watch]
                                set_label: model.inspection.state.detail(),
                                #[watch]
                                set_visible: !model.inspection.state.detail().is_empty(),
                            },

                            gtk::Label {
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                                #[watch]
                                set_label: model.inspection.state.policy(),
                            },

                            gtk::Label {
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                                #[watch]
                                set_visible: !model.inspection.state.recording.summary.is_empty(),
                                #[watch]
                                set_label: &model.inspection.state.recording.summary,
                            },
                        },

                        #[name(details_button)]
                        gtk::Button {
                            set_halign: gtk::Align::Start,
                            #[watch]
                            set_sensitive: !model.inspection.state.choosing_recording(),
                            #[watch]
                            set_visible: !model.inspection.state.recording.summary.is_empty(),
                            #[watch]
                            set_label: if model.inspection.state.recording.details_expanded {
                                "Hide recording details"
                            } else {
                                "Show recording details"
                            },
                            connect_clicked => Action::ToggleRecordingDetails,
                        },

                        gtk::Frame {
                            add_css_class: "identity",
                            #[watch]
                            set_visible: model.inspection.state.show_identity() && !model.inspection.state.identity().is_empty(),
                            gtk::Label {
                                add_css_class: "monospace",
                                set_margin_all: 12,
                                set_selectable: true,
                                set_wrap: true,
                                set_wrap_mode: gtk::pango::WrapMode::WordChar,
                                set_xalign: 0.0,
                                #[watch]
                                set_label: model.inspection.state.identity(),
                            },
                        },

                        gtk::Label {
                            set_wrap: true,
                            set_wrap_mode: gtk::pango::WrapMode::WordChar,
                            set_xalign: 0.0,
                            #[watch]
                            set_visible: model.inspection.state.show_identity(),
                            #[watch]
                            set_label: model.inspection.state.current.as_ref().map_or("", |v| v.domains.as_str()),
                        },

                        gtk::Separator {},
                        gtk::Label {
                            add_css_class: "heading",
                            add_css_class: "secondary",
                            set_xalign: 0.0,
                            set_wrap: true,
                            set_wrap_mode: gtk::pango::WrapMode::WordChar,
                            set_label: "Recent decisions · newest first",
                        },
                        gtk::Label {
                            add_css_class: "secondary",
                            set_xalign: 0.0,
                            set_wrap: true,
                            set_wrap_mode: gtk::pango::WrapMode::WordChar,
                            #[watch]
                            set_label: &model.inspection.state.timeline(),
                        },
                    },
                }
            }
        }
    }

    fn init(
        Init { owner, id, start }: Self::Init,
        root: Self::Root,
        sender: ComponentSender<Self>,
    ) -> ComponentParts<Self> {
        let app = relm4::main_application();
        // A transient decision belongs to its inspector, not every open window.
        gtk::WindowGroup::new().add_window(&root);
        for (name, message, _) in WINDOW_ACTIONS {
            let action = gio::SimpleAction::new(name, None);
            let sender = sender.input_sender().clone();
            let message = message.clone();
            action.connect_activate(move |_, _| {
                let _ = sender.send(message.clone());
            });
            root.add_action(&action);
        }
        let (pair, directory) = match start {
            Start::Blank => (None, None),
            Start::Pair(pair) => (Some(pair), None),
            Start::Recording(directory) => (None, Some(directory)),
        };
        let mut state = State {
            recording: Recording::new(directory),
            phase: Phase::Empty(ADDRESS_PROMPT),
            ..State::default()
        };
        // Another inspector may finish first while the startup pair is being read.
        let transaction = pair.as_ref().map(|pair| {
            let previous = Inspection {
                pair: None,
                state: state.clone(),
            };
            let ticket = state.read_pair();
            load(pair.clone(), ticket.clone(), &sender);
            Transaction {
                ticket,
                previous,
                view: SavedView::default(),
                repeat: false,
                prompt: None,
            }
        });
        let model = Self {
            owner,
            id,
            inspection: Inspection { pair, state },
            transaction,
            restore_scroll: Rc::default(),
            _hold: app.hold(),
        };
        model.inspection.sync_actions(&root);

        let widgets = view_output!();
        let bar = bar::Bar::new(
            &widgets.session_bar,
            &widgets.new_window_button,
            &widgets.focused_window_name,
            &widgets.sessions_button,
        );
        let drawer = drawer::attach(&root, &widgets.sessions_button, &model.owner, id, bar);
        keyboard::attach(
            &root,
            &widgets.keys_button,
            &widgets.address_entry,
            &widgets.report,
            &app,
            &widgets.sessions_button,
            &drawer,
        );
        if let Some(viewport) = widgets.report.child().and_downcast::<gtk::Viewport>() {
            viewport.set_scroll_to_focus(true);
        }
        // A new result can replace a scrolled report without moving focus.
        let scroll = widgets.report.vadjustment();
        let pending = model.restore_scroll.clone();
        scroll.connect_changed(move |adjustment| {
            if let Some(value) = pending.take() {
                adjustment.set_value(value);
            }
        });
        let pending = model.restore_scroll.clone();
        widgets.report_title.connect_label_notify(move |_| {
            pending.set(None);
            scroll.set_value(scroll.lower());
        });
        for button in [&widgets.details_button, &widgets.cancel_button] {
            if let Some(label) = button.child().and_downcast::<gtk::Label>() {
                label.set_wrap(true);
                label.set_wrap_mode(gtk::pango::WrapMode::WordChar);
            }
        }
        if model.inspection.state.can_edit_address() {
            widgets.address_entry.grab_focus();
        }
        ComponentParts { model, widgets }
    }

    fn update_with_view(
        &mut self,
        widgets: &mut Self::Widgets,
        message: Action,
        sender: ComponentSender<Self>,
        root: &Self::Root,
    ) {
        let Some(owner) = self.live_owner() else {
            return;
        };
        let entry = &widgets.address_entry;
        if let Action::DecideDuplicate(ticket, choice) = message {
            let Some(transaction) = &mut self.transaction else {
                return;
            };
            let Some((candidate, prompt)) = &transaction.prompt else {
                return;
            };
            if transaction.ticket != ticket || !candidate.accepts(&self.inspection.state, &ticket) {
                return;
            }
            let target = match choice {
                DuplicateChoice::Show(target) => {
                    let event = candidate
                        .event()
                        .expect("duplicate candidate has a signed event");
                    let matching = owner.matching(self.id, event);
                    if !matching.contains(&target) {
                        prompt.retire_missing(&matching);
                        return;
                    }
                    Some((target, event))
                }
                _ => None,
            };
            let mut transaction = self
                .transaction
                .take()
                .expect("active duplicate transaction");
            let (candidate, prompt) = transaction.prompt.take().expect("active duplicate prompt");
            // Request activation while the dialog still owns the input event.
            if let Some((target, event)) = target {
                owner.show_matching(self.id, target, event);
            }
            drop(prompt);
            let restore = candidate
                .apply_choice(&mut self.inspection, transaction.previous, ticket, choice)
                .then_some(transaction.view);
            if restore.is_some() {
                entry.block_signal(&widgets.address_changed);
                entry.set_text(self.inspection.state.phase.draft());
                entry.unblock_signal(&widgets.address_changed);
            }
            owner.select(self.id, self.inspection.state.selected_event());
            self.inspection.sync_actions(root);
            self.update_view(widgets, sender);
            if let Some(view) = restore {
                view.restore(
                    &widgets.address_entry,
                    &widgets.report,
                    &self.restore_scroll,
                );
            }
            return;
        }
        // Relm4 can deliver a worker result ahead of a queued inspector
        // cancellation or address edit. Drain that result after cancelling its
        // ticket. The prompt itself sends DecideDuplicate, handled above.
        let held = if let Some(transaction) = self.transaction.as_mut()
            && transaction.prompt.is_some()
        {
            match message {
                Action::CloseWindow => return owner.close(self.id),
                _ if message.interrupts_choice(&self.inspection.state) => {}
                _ => return,
            }
            let (candidate, prompt) = transaction.prompt.take().expect("active duplicate prompt");
            drop(prompt);
            Some((candidate, transaction.ticket.clone()))
        } else {
            None
        };
        let inspection = &mut self.inspection;
        let snapshot = |ticket: &gio::Cancellable, previous, repeat| Transaction {
            ticket: ticket.clone(),
            previous,
            view: SavedView::save(root, entry, &widgets.report),
            repeat,
            prompt: None,
        };
        let message = match message {
            Action::Reload if inspection.state.can_resolve() => Action::Replay(Request::Refresh),
            other => other,
        };
        let mut choice_focus = None;
        match message {
            Action::AddressEdited => {
                if inspection.state.can_edit_address() {
                    self.transaction = None;
                    inspection.edit_address(&entry.text());
                } else if entry.text() != inspection.state.phase.draft() {
                    // Only suppress our own restoration. Pasting the same
                    // address is still an edit and must retire the pin.
                    entry.block_signal(&widgets.address_changed);
                    entry.set_text(inspection.state.phase.draft());
                    entry.unblock_signal(&widgets.address_changed);
                }
            }
            Action::FocusAddress => {
                if inspection.state.can_edit_address() {
                    widgets.sessions_button.popdown();
                    widgets.keys_button.popdown();
                    entry.grab_focus();
                    entry.select_region(0, -1);
                }
            }
            Action::Open => {
                if inspection.state.can_open() {
                    let previous = inspection.clone();
                    let request = inspection.choose().expect("open is available");
                    self.transaction = Some(snapshot(&request, previous, false));
                    widgets.sessions_button.popdown();
                    widgets.keys_button.popdown();
                    // Let GtkText receive focus-out before the entry becomes insensitive.
                    if gtk::prelude::GtkWindowExt::focus(root)
                        .is_some_and(|focus| focus == *entry || focus.is_ancestor(entry))
                    {
                        gtk::prelude::GtkWindowExt::set_focus(root, gtk::Widget::NONE);
                    }
                    entry.block_signal(&widgets.address_changed);
                    entry.set_text("");
                    entry.unblock_signal(&widgets.address_changed);
                    let input = sender.input_sender().clone();
                    let window = owner.chooser_owner(self.id);
                    gtk::glib::spawn_future_local(async move {
                        let result = choose::open(&request, window).await;
                        let _ = input.send(Action::Chosen(request, result));
                    });
                }
            }
            Action::Chosen(request, result) => match inspection.selected(&request, result) {
                Some((pair, ticket)) => {
                    if let Some(transaction) = &mut self.transaction {
                        transaction.ticket = ticket.clone();
                    }
                    load(pair, ticket, &sender);
                }
                None if self
                    .transaction
                    .as_ref()
                    .is_some_and(|open| open.ticket == request) =>
                {
                    self.transaction = None;
                }
                None => {}
            },
            Action::ChooseRecording => {
                if let Some(request) = inspection.choose_recording() {
                    widgets.sessions_button.popdown();
                    widgets.keys_button.popdown();
                    let input = sender.input_sender().clone();
                    let window = owner.chooser_owner(self.id);
                    gtk::glib::spawn_future_local(async move {
                        let result = choose::recording(&request, window).await;
                        let _ = input.send(Action::RecordingChosen(request, result));
                    });
                }
            }
            Action::RecordingChosen(request, result) => {
                choice_focus = inspection.recording_selected(&request, result);
            }
            Action::Replay(request) => {
                if inspection.state.can_resolve() {
                    let previous = inspection.clone();
                    let Some(read) = inspection
                        .state
                        .recording
                        .begin(inspection.state.phase.draft(), request)
                    else {
                        return;
                    };
                    self.transaction = Some(snapshot(&read.cancel, previous, true));
                    inspection.state.current = None;
                    inspection.state.recording_choice = RecordingChoice::Idle;
                    sender.spawn_oneshot_command(move || {
                        let outcome = crate::replay::resolve(&read.input, &read.directory, || {
                            read.cancel.is_cancelled()
                        });
                        Reply::Replayed(read.cancel, Box::new(outcome))
                    });
                }
            }
            Action::ToggleRecordingDetails => inspection.state.toggle_recording_details(),
            Action::Reload => {
                if let Some(pair) = inspection.pair.clone() {
                    let previous = inspection.clone();
                    if let Some(ticket) = inspection.state.begin() {
                        self.transaction = Some(snapshot(&ticket, previous, true));
                        load(pair, ticket, &sender);
                    }
                }
            }
            Action::Cancel => {
                self.transaction = None;
                choice_focus = inspection.cancel();
                if choice_focus == Some(ChoiceFocus::Address) {
                    entry.set_text("");
                }
            }
            Action::NewWindow => return owner.open(&relm4::main_application(), Start::Blank),
            Action::CloseWindow => return owner.close(self.id),
            Action::DecideDuplicate(..) => unreachable!("duplicate decision already handled"),
        }
        if let Some((candidate, ticket)) = held {
            candidate.commit(&mut inspection.state, ticket);
        }
        owner.select(self.id, inspection.state.selected_event());
        inspection.sync_actions(root);
        self.update_view(widgets, sender);
        match choice_focus {
            Some(ChoiceFocus::Address) => widgets.address_entry.grab_focus(),
            Some(ChoiceFocus::Recording) => widgets.recording_button.grab_focus(),
            None => false,
        };
    }

    fn shutdown(&mut self, _: &mut Self::Widgets, _: relm4::Sender<Self::Output>) {
        self.transaction = None;
        self.restore_scroll.set(None);
        self.inspection.state.cancel();
    }

    fn update_cmd_with_view(
        &mut self,
        widgets: &mut Self::Widgets,
        reply: Reply,
        sender: ComponentSender<Self>,
        root: &Self::Root,
    ) {
        let Some(owner) = self.live_owner() else {
            return;
        };
        let (ticket, candidate) = match reply {
            Reply::Replayed(ticket, outcome) => (ticket, Candidate::Recording(outcome)),
            Reply::Inspected(ticket, report) => (ticket, Candidate::Pair(report)),
        };
        if let Some(transaction) = &mut self.transaction
            && transaction.ticket == ticket
        {
            if transaction.prompt.is_some() {
                return;
            }
            if candidate.accepts(&self.inspection.state, &ticket)
                && let Some(event) = candidate.event()
                && !transaction.is_repeat(event)
            {
                let matching = owner.matching(self.id, event);
                if !matching.is_empty() {
                    widgets.sessions_button.popdown();
                    let prompt = Prompt::new(root, matching, &ticket, &sender);
                    transaction.prompt = Some((candidate, prompt));
                    return;
                }
            }
            self.transaction = None;
        }
        candidate.commit(&mut self.inspection.state, ticket);
        owner.select(self.id, self.inspection.state.selected_event());
        self.inspection.sync_actions(root);
        self.update_view(widgets, sender);
    }
}

#[cfg(test)]
#[path = "../tests/support/recording.rs"]
mod fixture;

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pointers::{EVENT_ID, PUBLISHER, encode, exact, named, tlv};

    #[test]
    fn inspector_cancel_drains_a_held_duplicate_reply_without_applying_it() {
        let record = fixture::Recording::new("duplicate-held-cancel");
        let mut inspection = Inspection {
            pair: None,
            state: State {
                recording: Recording::new(Some(record.0.clone())),
                ..State::default()
            },
        };
        let draft = encode("nevent", &exact(EVENT_ID));
        inspection.edit_address(&draft);
        let read = inspection
            .state
            .recording
            .begin(&draft, Request::Resolve)
            .unwrap();
        let held = Candidate::Recording(Box::new(crate::replay::resolve(
            &read.input,
            &read.directory,
            || false,
        )));
        assert!(held.event().is_some());
        assert!(Action::Cancel.interrupts_choice(&inspection.state));
        assert!(Action::AddressEdited.interrupts_choice(&inspection.state));
        assert!(!Action::Open.interrupts_choice(&inspection.state));
        assert_eq!(inspection.cancel(), Some(ChoiceFocus::Address));
        assert!(read.cancel.is_cancelled());
        held.commit(&mut inspection.state, read.cancel);
        assert_eq!(inspection.state.title(), ADDRESS_PROMPT);
        assert!(inspection.state.current.is_none());
        assert!(inspection.state.history.is_empty());
        assert!(inspection.state.can_open());

        let request = inspection.choose().unwrap();
        let pair = Pair::new(record.0.join("events/valid"), record.0.join(fixture::HASH));
        let (pair, ticket) = inspection.selected(&request, Ok(pair)).unwrap();
        let held = Candidate::Pair(pair.inspect());
        assert!(held.event().is_some());
        assert!(Action::Cancel.interrupts_choice(&inspection.state));
        assert!(!Action::AddressEdited.interrupts_choice(&inspection.state));
        assert_eq!(inspection.cancel(), None);
        assert!(ticket.is_cancelled());
        held.commit(&mut inspection.state, ticket);
        assert_eq!(inspection.state.title(), "Inspection cancelled");
        assert!(inspection.state.current.is_none());
        assert!(inspection.state.can_open());
    }

    #[test]
    fn duplicate_identity_is_the_full_verified_event_across_sources() {
        let record = fixture::Recording::new("duplicate-event");
        let pair = |name| {
            Pair::new(
                record.0.join("events").join(name),
                record.0.join(fixture::HASH),
            )
            .inspect()
        };
        record.add("optional");
        let original = EventId::from_hex(EVENT_ID).unwrap();
        assert_eq!(pair("valid").selected_event, Some(original));
        assert_eq!(
            pair("optional").selected_event,
            Some(EventId::from_hex(fixture::OTHER).unwrap())
        );

        std::fs::remove_file(record.0.join(fixture::HASH)).unwrap();
        assert_eq!(pair("valid").selected_event, None);
        let draft = encode("nevent", &exact(EVENT_ID));
        let refused = crate::replay::resolve(&draft, &record.0, || false);
        assert_eq!(refused.report().0.title, "Artifact refused");
        assert_eq!(refused.selected_event(), Some(original));
        std::fs::remove_file(record.0.join("events/valid")).unwrap();
        let absent = crate::replay::resolve(&draft, &record.0, || false);
        assert_eq!(absent.report().0.title, "No matching manifest");
        assert_eq!(absent.selected_event(), None);
    }

    #[test]
    fn cancelling_a_duplicate_pair_restores_the_pinned_recording() {
        let record = fixture::Recording::new("duplicate-pair-cancel");
        let draft = encode("naddr", &named(PUBLISHER, b"koodu-test")).to_ascii_uppercase();
        let mut window = Inspection {
            pair: None,
            state: State {
                recording: Recording::new(Some(record.0.clone())),
                ..State::default()
            },
        };
        window.edit_address(&draft);
        for request in [Request::Resolve, Request::Pin] {
            let read = window.state.recording.begin(&draft, request).unwrap();
            let outcome = crate::replay::resolve(&read.input, &read.directory, || false);
            window.state.replayed(read.cancel, outcome);
        }
        window.state.toggle_recording_details();
        let saved = window.clone();
        let summary = window.state.recording.summary.clone();
        let history = window.state.timeline();
        let identity = window.state.identity().to_owned();

        let request = window.choose().unwrap();
        let pair = Pair::new(record.0.join("events/valid"), record.0.join(fixture::HASH));
        let (pair, ticket) = window.selected(&request, Ok(pair)).unwrap();
        let candidate = Candidate::Pair(pair.inspect());
        assert!(candidate.accepts(&window.state, &ticket));
        assert_eq!(candidate.event(), saved.state.selected_event());
        assert!(candidate.apply_choice(
            &mut window,
            saved,
            ticket.clone(),
            DuplicateChoice::Cancel
        ));
        assert!(!Candidate::Pair(pair.inspect()).accepts(&window.state, &ticket));
        assert!(window.pair.is_none());
        assert_eq!(window.state.recording.directory.as_ref(), Some(&record.0));
        assert_eq!(window.state.phase.draft(), draft);
        assert_eq!(window.state.recording.summary, summary);
        assert_eq!(window.state.timeline(), history);
        assert_eq!(window.state.identity(), identity);
        assert!(window.state.recording.details_expanded);
        let read = window
            .state
            .recording
            .begin(&draft, Request::Resolve)
            .unwrap();
        assert_eq!(read.input, encode("nevent", &exact(EVENT_ID)));
    }

    #[test]
    fn keeping_a_duplicate_recording_commits_the_artifact_refusal_and_pin_candidate() {
        let record = fixture::Recording::new("duplicate-recording-keep");
        std::fs::remove_file(record.0.join(fixture::HASH)).unwrap();
        let draft = encode("naddr", &named(PUBLISHER, b"koodu-test"));
        let mut window = Inspection {
            pair: None,
            state: State {
                recording: Recording::new(Some(record.0.clone())),
                ..State::default()
            },
        };
        window.edit_address(&draft);
        let saved = window.clone();
        let read = window
            .state
            .recording
            .begin(&draft, Request::Resolve)
            .unwrap();
        let resolve = || crate::replay::resolve(&read.input, &read.directory, || false);
        let candidate = Candidate::Recording(Box::new(resolve()));
        assert!(candidate.accepts(&window.state, &read.cancel));
        assert!(!candidate.apply_choice(
            &mut window,
            saved,
            read.cancel.clone(),
            DuplicateChoice::Keep
        ));
        assert_eq!(window.state.title(), "Artifact refused");
        assert_eq!(window.state.phase.draft(), draft);
        assert!(window.state.recording.can_pin());
        assert_eq!(
            window.state.selected_event(),
            Some(EventId::from_hex(EVENT_ID).unwrap())
        );
        let history = window.state.timeline();
        Candidate::Recording(Box::new(resolve())).commit(&mut window.state, read.cancel);
        assert_eq!(window.state.timeline(), history);
    }

    #[test]
    fn recording_choice_keeps_the_pin_on_refusal_and_retires_it_on_same_folder_commit() {
        let record = fixture::Recording::new("recording-choice");
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                recording: Recording::new(Some(record.0.clone())),
                ..State::default()
            },
        };
        let draft = encode("naddr", &named(PUBLISHER, b"koodu-test")).to_ascii_uppercase();
        window.edit_address(&draft);
        let read = |window: &mut Inspection, request| {
            let state = &mut window.state;
            let read = state.recording.begin(state.phase.draft(), request).unwrap();
            let outcome = crate::replay::resolve(&read.input, &read.directory, || false);
            state.replayed(read.cancel, outcome);
        };
        read(&mut window, Request::Resolve);
        read(&mut window, Request::Pin);
        window.state.toggle_recording_details();
        let summary = window.state.recording.summary.clone();
        let history = window.state.timeline();
        let identity = window.state.identity().to_owned();

        let cancelled = window.choose_recording().unwrap();
        assert_eq!(
            window.state.recording_status(),
            "Choosing recording folder…"
        );
        assert!(!window.state.can_resolve());
        assert!(window.choose_recording().is_none());
        assert!(window.choose().is_none());
        window.edit_address("invalid");
        window.state.toggle_recording_details();
        assert!(window.state.cancel_recording_choice());
        assert!(cancelled.is_cancelled());
        assert_eq!(
            window.state.recording_status(),
            "Recording selection cancelled"
        );
        assert!(!window.state.recording_choice_refused());
        assert!(!window.state.report_refused());
        assert!(window.state.can_resolve());

        let bad = window.choose_recording().unwrap();
        let folder = || Ok(choose::Folder(record.0.clone()));
        assert_eq!(window.recording_selected(&cancelled, folder()), None);
        assert!(window.state.choosing_recording());
        let invalid = "Choose one local recording folder";
        assert_eq!(
            window.recording_selected(&bad, Err(invalid)),
            Some(ChoiceFocus::Recording)
        );
        assert_eq!(window.state.recording_status(), invalid);
        assert!(window.state.recording_choice_refused());
        assert!(!window.state.report_refused());
        assert_eq!(window.state.phase.draft(), draft);
        assert_eq!(window.state.recording.directory.as_ref(), Some(&record.0));
        assert_eq!(window.state.recording.summary, summary);
        assert_eq!(window.state.timeline(), history);
        assert_eq!(window.state.identity(), identity);
        assert!(window.state.recording.details_expanded);
        assert!(window.state.detail().starts_with("Pinned event"));

        let fresh = window.choose_recording().unwrap();
        assert_eq!(
            window.recording_selected(&fresh, folder()),
            Some(ChoiceFocus::Address)
        );
        assert_eq!(window.state.phase.draft(), draft);
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        assert!(!window.state.recording_choice_refused());
        assert!(!window.state.report_refused());
        assert!(window.state.can_resolve());
        assert!(!window.state.recording.busy());
        assert!(!window.state.recording.can_pin());
        assert!(!window.state.recording.details_expanded);
        assert!(window.state.recording.summary.is_empty());
        assert!(window.state.timeline().is_empty());
        assert!(!window.state.identity().contains(EVENT_ID));
        read(&mut window, Request::Resolve);
        assert_eq!(
            window.state.timeline(),
            "Resolve: Verified build (First signed event)"
        );
        read(&mut window, Request::Pin);
        window.edit_address(&draft);
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        assert!(window.state.recording.summary.is_empty());
        assert!(!window.state.recording.can_pin());
    }

    #[test]
    fn recording_choice_waits_for_a_cancelled_read_and_defers_folder_checks() {
        let record = fixture::Recording::new("recording-choice-held");
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                recording: Recording::new(Some(record.0.clone())),
                ..State::default()
            },
        };
        let draft = encode("nevent", &exact(EVENT_ID));
        window.edit_address(&draft);
        let read = window
            .state
            .recording
            .begin(&draft, Request::Resolve)
            .unwrap();
        let held = crate::replay::resolve(&read.input, &read.directory, || false);
        assert!(held.report().0.verified);
        assert!(window.choose_recording().is_none());
        assert!(window.choose().is_none());
        window.clear_address();
        assert!(read.cancel.is_cancelled());
        assert!(window.choose_recording().is_none());
        window.state.replayed(read.cancel, held);
        assert_eq!(window.state.title(), ADDRESS_PROMPT);
        assert!(window.state.timeline().is_empty());

        window.edit_address(&draft);
        let request = window.choose_recording().unwrap();
        let missing = record.0.join("missing");
        assert_eq!(
            window.recording_selected(&request, Ok(choose::Folder(missing.clone()))),
            Some(ChoiceFocus::Address)
        );
        assert!(window.state.can_resolve());
        assert!(!window.state.recording.busy());
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        let read = window
            .state
            .recording
            .begin(&draft, Request::Resolve)
            .unwrap();
        assert_eq!(read.directory, missing);
        let outcome = crate::replay::resolve(&read.input, &read.directory, || false);
        window.state.replayed(read.cancel, outcome);
        assert_eq!(window.state.title(), "Recording refused");
    }

    #[test]
    fn recording_choice_keeps_the_pair_until_commit() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let pair = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let mut window = Inspection {
            pair: Some(pair.clone()),
            state: State::default(),
        };
        let ticket = window.state.read_pair();
        window.state.finish(&ticket, pair.inspect());
        let request = window.choose_recording().unwrap();
        assert!(window.state.begin().is_none());
        assert_eq!(
            window.recording_selected(&request, Err(choose::RECORDING_CANCELLED)),
            Some(ChoiceFocus::Recording)
        );
        assert!(window.pair.is_some());
        assert_eq!(window.state.title(), "Verified build");
        assert_eq!(window.state.timeline(), "Verified build");

        let request = window.choose_recording().unwrap();
        assert_eq!(
            window.recording_selected(&request, Ok(choose::Folder(dir))),
            Some(ChoiceFocus::Address)
        );
        assert!(window.pair.is_none());
        assert!(window.state.current.is_none());
        assert_eq!(window.state.title(), ADDRESS_PROMPT);
        assert!(window.state.timeline().is_empty());
        assert!(!window.state.can_resolve());
    }

    #[test]
    fn recording_details_share_the_summary_without_retaining_a_replaced_selection() {
        let fixture = fixture::Recording::new("summary");
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                ..State::default()
            },
        };
        window.state.recording.directory = Some(fixture.0.clone());
        let address = encode("naddr", &named(PUBLISHER, b"koodu-test"));
        window.edit_address(&address);
        let resolve = |state: &mut State| {
            let read = state.recording.begin(&address, Request::Resolve).unwrap();
            let outcome = crate::replay::resolve(&read.input, &read.directory, || false);
            state.replayed(read.cancel, outcome);
        };
        resolve(&mut window.state);
        assert_eq!(window.state.title(), "Verified build");
        assert_eq!(
            window.state.recording.summary,
            "Verified artifact · Selected event eb0e03ae3dc7… · No active build",
        );
        assert_eq!(
            window.state.detail(),
            "Local recording · Resolve follows this named address. Freshness unknown."
        );
        assert!(!window.state.show_identity());
        window.state.toggle_recording_details();
        assert!(window.state.show_identity());
        assert!(window.state.identity().contains(EVENT_ID));

        std::fs::remove_file(fixture.0.join("events/valid")).unwrap();
        resolve(&mut window.state);
        assert!(window.state.show_identity());
        assert_eq!(window.state.title(), "No matching manifest");
        let refusal = "Recording read · No selected event · No active build\n\
            Check the recording or request a different address.\n\
            Last checked artifact    eb0e03ae3dc7… · No required domains";
        assert_eq!(window.state.recording.summary, refusal);
        window.state.toggle_recording_details();
        assert!(!window.state.show_identity());
        assert_eq!(window.state.recording.summary, refusal);

        fixture.add("blank");
        resolve(&mut window.state);
        assert_eq!(window.state.title(), "Manifest refused");
        assert!(!window.state.show_identity());
        assert_eq!(
            window.state.recording.summary,
            "Recording read · No selected event · No active build\n\
             Missing plain-text description. Restore a valid signed recording.\n\
             Last checked artifact    eb0e03ae3dc7… · No required domains",
        );
        assert!(!window.state.recording.can_pin());

        window.state.toggle_recording_details();
        window.edit_address(&encode("nevent", &exact(fixture::OTHER)));
        assert!(window.state.recording.summary.is_empty());
        assert!(!window.state.recording.details_expanded);
        assert!(!window.state.identity().contains(EVENT_ID));
    }

    #[test]
    fn replacement_discards_a_completed_replay_before_presenting_the_new_pin() {
        let record = fixture::Recording::new("held");
        record.add("optional");
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                ..State::default()
            },
        };
        window.state.recording.directory = Some(record.0.clone());
        let address = encode("naddr", &named(PUBLISHER, b"koodu-test"));
        window.edit_address(&address);
        assert!(window.state.can_resolve());
        let resolve = |window: &mut Inspection, input| {
            let read = window
                .state
                .recording
                .begin(input, Request::Resolve)
                .unwrap();
            let outcome =
                crate::replay::resolve(&read.input, &read.directory, || read.cancel.is_cancelled());
            assert!(outcome.report().0.verified);
            (read.cancel, outcome)
        };

        let (old, held) = resolve(&mut window, &address);
        assert!(held.report().0.identity.contains(EVENT_ID));
        let replacement = encode("nevent", &exact(fixture::OTHER));
        window.edit_address(&replacement);
        assert!(old.is_cancelled());
        assert!(!window.state.can_resolve());
        window.state.replayed(old.clone(), held);
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        assert!(window.state.timeline().is_empty());
        assert!(window.state.identity().contains(fixture::OTHER));
        assert!(!window.state.identity().contains(EVENT_ID));
        assert!(!window.state.recording.can_pin());
        assert!(window.state.can_resolve());

        let (fresh, report) = resolve(&mut window, &replacement);
        let stale = || crate::replay::resolve(&address, &record.0, || false);
        window.state.replayed(old.clone(), stale());
        assert_eq!(window.state.title(), "Reading recording…");
        assert!(!window.state.can_resolve());
        assert!(window.state.recording.summary.is_empty());
        assert!(window.state.timeline().is_empty());

        window.state.replayed(fresh, report);
        let summary = window.state.recording.summary.clone();
        window.state.replayed(old.clone(), stale());
        assert_eq!(window.state.title(), "Verified build");
        assert!(window.state.identity().contains(fixture::OTHER));
        assert!(!window.state.identity().contains(EVENT_ID));
        assert_eq!(window.state.recording.summary, summary);
        assert_eq!(
            window.state.detail(),
            "Local recording · Resolve retries this exact event. Freshness unknown."
        );
        assert_eq!(
            window.state.timeline(),
            "Resolve: Verified build (First signed event)"
        );

        window.edit_address("invalid");
        window.state.replayed(old, stale());
        assert_eq!(window.state.title(), "Address refused");
        assert!(window.state.identity().is_empty());
        assert!(window.state.recording.summary.is_empty());
        assert!(!window.state.recording.can_pin());
        assert!(!window.state.can_resolve());
        assert_eq!(
            window.state.timeline(),
            "Resolve: Verified build (First signed event)"
        );
    }

    #[test]
    fn recording_history_keeps_refusals_distinct_without_copying_identity() {
        let record = fixture::Recording::new("private-history");
        record.add("required");
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                ..State::default()
            },
        };
        window.state.recording.directory = Some(record.0.clone());
        std::fs::remove_file(record.0.join("events/valid")).unwrap();
        let artifact = record.0.join(fixture::HASH);
        std::fs::remove_file(&artifact).unwrap();
        let address = encode(
            "naddr",
            &[
                named(PUBLISHER, b"koodu-test"),
                tlv(1, b"wss://hint.example/private"),
            ]
            .concat(),
        );
        window.edit_address(&address);
        let replay = |state: &mut State, request| {
            let read = state.recording.begin(&address, request).unwrap();
            let outcome = crate::replay::resolve(&read.input, &read.directory, || false);
            state.replayed(read.cancel, outcome);
        };
        replay(&mut window.state, Request::Resolve);
        assert_eq!(window.state.title(), "Artifact refused");
        assert!(window.state.report_refused());
        assert!(window.state.identity().contains("Verified manifest"));
        assert!(window.state.recording.can_pin());
        assert_eq!(
            window.state.timeline(),
            "Resolve: Verified manifest, artifact refused (First signed event)"
        );

        std::fs::write(artifact, fixture::HTML).unwrap();
        replay(&mut window.state, Request::Pin);
        assert_eq!(window.state.title(), "Launch refused");
        assert!(window.state.report_refused());
        assert_eq!(
            window.state.detail(),
            "Pinned event · Resolve retries this pin. Refresh checks the original address."
        );
        assert_eq!(
            window.state.timeline(),
            "Pin: Verified artifact, required domains unavailable (Same event as last selection)   ·   \
             Resolve: Verified manifest, artifact refused (First signed event)"
        );
    }

    #[test]
    fn replacing_and_refusing_an_address_clears_the_previous_identity() {
        let hint = "wss://hint.example/private";
        let named = encode(
            "naddr",
            &[named(PUBLISHER, b"first-address"), tlv(1, hint.as_bytes())].concat(),
        );
        let exact = encode("nevent", &exact(EVENT_ID));
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                ..State::default()
            },
        };
        window.edit_address(&named);
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        assert_eq!(window.state.detail(), NO_RESOLVER);
        assert!(window.state.identity().contains("first-address"));
        assert!(
            window
                .state
                .identity()
                .ends_with("Relay hints             1")
        );
        assert!(!window.state.identity().contains(hint));

        window.edit_address(&exact);
        assert_eq!(
            window.state.identity(),
            format!(
                "Requested identifier    Absent\n\
                 Requested publisher     Absent\n\
                 Requested event ID      {EVENT_ID}\n\
                 Requested kind          Absent\n\
                 Relay hints             0"
            )
        );

        window.edit_address(&format!("{exact}\n"));
        assert_eq!(window.state.title(), "Address refused");
        assert!(window.state.report_refused());
        assert_eq!(
            window.state.detail(),
            "Invalid Bech32 encoding or checksum. Press Ctrl+L to replace the address."
        );
        assert!(window.state.identity().is_empty());
        window.clear_address();
        assert_eq!(window.state.title(), ADDRESS_PROMPT);
        assert!(!window.state.report_refused());

        window.edit_address(&exact);
        assert_eq!(window.state.title(), UNVERIFIED_ADDRESS);
        assert!(window.state.identity().contains(EVENT_ID));
        assert!(window.state.timeline().is_empty());
    }

    #[test]
    fn local_operations_exclude_address_edits_and_retire_after_replacement() {
        let address = encode("nevent", &exact(EVENT_ID));
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let mut window = Inspection {
            pair: None,
            state: State {
                phase: Phase::Empty(ADDRESS_PROMPT),
                ..State::default()
            },
        };
        window.edit_address(&address);
        let request = window.choose().unwrap();
        window.edit_address(&address);
        assert_eq!(window.state.title(), "Choosing files…");
        assert!(window.state.identity().is_empty());

        let (pair, ticket) = window.selected(&request, Ok(good.clone())).unwrap();
        window.edit_address(&address);
        assert_eq!(window.state.title(), "Verifying build…");
        assert!(window.state.identity().is_empty());
        window.state.cancel();
        window.edit_address(&address);
        assert_eq!(window.state.title(), "Cancelling inspection…");
        assert!(window.state.identity().is_empty());
        window.state.finish(&ticket, pair.inspect());
        assert!(window.state.identity().is_empty());

        let ticket = window.state.begin().unwrap();
        window.state.finish(&ticket, good.inspect());
        assert_eq!(window.state.title(), "Verified build");
        window.edit_address("invalid");
        assert!(window.pair.is_none());
        assert!(window.state.current.is_none());
        assert!(window.state.identity().is_empty());
        assert!(window.state.begin().is_none());
        assert!(!window.state.timeline().contains(EVENT_ID));
    }

    #[test]
    fn reload_drops_the_old_identity_even_on_failure() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let bad = Pair::new(dir.join("valid.json"), dir.join("changed.html"));
        let mut state = State::default();
        let ticket = state.read_pair();
        state.finish(&ticket, good.inspect());
        assert!(state.current.as_ref().unwrap().verified);
        let ticket = state.begin().unwrap();
        assert!(state.current.is_none());
        assert!(state.begin().is_none());
        state.finish(&ticket, bad.inspect());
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
            let ticket = state.begin().unwrap();
            state.finish(&ticket, good.inspect());
        }
        assert_eq!(state.history.len(), 6);
        assert!(!state.timeline().contains("koodu-test"));
    }

    #[test]
    fn replacing_a_build_discards_paths_identity_and_late_choices() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let bad = Pair::new(dir.join("valid.json"), dir.join("changed.html"));
        let mut window = Inspection {
            pair: Some(good.clone()),
            state: State::default(),
        };
        let ticket = window.state.read_pair();
        window.state.finish(&ticket, good.inspect());

        let old = window.choose().unwrap();
        assert!(window.state.current.is_none());
        assert!(window.pair.is_none());
        assert!(window.state.begin().is_none());
        assert!(window.choose().is_none());
        window.state.cancel();
        assert!(old.is_cancelled());
        assert!(window.pair.is_none());

        let fresh = window.choose().unwrap();
        assert!(window.selected(&old, Ok(good)).is_none());
        assert!(window.pair.is_none());
        let (selected, ticket) = window.selected(&fresh, Ok(bad)).unwrap();
        assert!(window.choose().is_none());
        window.state.finish(&ticket, selected.inspect());
        assert_eq!(window.state.title(), "Build refused");
        assert!(!window.pair.unwrap().inspect().verified);
        assert!(!window.state.timeline().contains("koodu-test"));
    }

    #[test]
    fn cancel_discards_the_pending_report() {
        let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../dev/admission");
        let good = Pair::new(dir.join("valid.json"), dir.join("index.html"));
        let bad = Pair::new(dir.join("valid.json"), dir.join("changed.html"));
        let mut state = State::default();
        let old = state.read_pair();
        state.cancel();
        assert!(old.is_cancelled());
        state.finish(&gio::Cancellable::new(), good.inspect());
        assert_eq!(state.title(), "Cancelling inspection…");
        assert!(state.begin().is_none());
        state.finish(&old, good.inspect());
        assert_eq!(state.title(), "Inspection cancelled");
        assert!(state.current.is_none());

        let fresh = state.begin().unwrap();
        let history = state.timeline();
        state.finish(&old, bad.inspect());
        assert_eq!(state.title(), "Verifying build…");
        assert_eq!(state.timeline(), history);
        assert!(state.current.is_none());
        state.finish(&fresh, good.inspect());
        assert_eq!(state.title(), "Verified build");
        state.finish(&old, bad.inspect());
        assert_eq!(state.title(), "Verified build");
    }
}
