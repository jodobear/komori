//! Retire one preview and retry its exact pin in the same GTK window.
use super::*;
use std::time::Instant;

const DELAY: Duration = Duration::from_millis(500);

pub(super) fn active() -> bool {
    matches!(
        env::var("CASE").as_deref(),
        Ok("author-recover-death" | "author-recover-delay")
    )
}

#[derive(Clone, Copy)]
enum Reason {
    Death,
    Deadline,
}

impl Reason {
    fn label(self) -> &'static str {
        match self {
            Self::Death => "Preview process exited",
            Self::Deadline => "Preview deadline expired",
        }
    }

    fn key(self) -> &'static str {
        match self {
            Self::Death => "death",
            Self::Deadline => "deadline",
        }
    }
}

#[derive(Default)]
struct Release {
    report: bool,
    wrapper: bool,
}

enum Phase {
    Opening,
    Live,
    Draining(Release),
    Terminating,
    WaitingForPeer,
    Retry,
    Closing(Release),
    Closed,
}

pub(super) struct Flow {
    phase: Phase,
    view: u8,
    first_reason: Option<Reason>,
    armed: Option<Instant>,
    held_completion: Option<u8>,
    delivered: bool,
    navigation_denied: bool,
    opening_report: Option<String>,
    details: gtk::Expander,
}

const FIRST: &str = r#"["policy","open-1","bind-1","observed-1","hold-1"]"#;
const FRESH: &str =
    r#"["policy","open-1","bind-1","observed-1","fresh-delivery","already-released"]"#;
const RETIRED: &str = r#"["invalidate-1","close-1","remove-1"]"#;
const DRAINED: &str = r#"["invalidate-1","close-1","remove-1","late-discard"]"#;

impl Flow {
    pub(super) fn new(
        body: &gtk::Box,
        history: &gtk::Label,
        sender: &ComponentSender<Demo>,
    ) -> Self {
        let details = gtk::Expander::new(Some("Host history"));
        details.set_child(Some(history));
        body.append(&details);
        let action = gtk::gio::SimpleAction::new("history", None);
        let input = sender.clone();
        action.connect_activate(move |_, _| input.input(Action::RecoveryDetails));
        let app = relm4::main_application();
        app.add_action(&action);
        app.set_accels_for_action("app.history", &["F12"]);
        Self {
            phase: Phase::Opening,
            view: 1,
            first_reason: None,
            armed: None,
            held_completion: None,
            delivered: false,
            navigation_denied: false,
            opening_report: None,
            details,
        }
    }

    fn capture(&self, demo: &Demo, stage: &str, heading: bool, report: &str) {
        observe!(
            "KRECOVER capture {stage} {} {}",
            demo.root.scale_factor(),
            self.details.is_expanded()
        );
        let widget = demo
            .preview
            .as_ref()
            .unwrap()
            .child()
            .expect("preview content");
        demo.snapshot_widget(&widget, heading, format!("/tmp/{stage}.png"), report.into());
    }

    fn stop_preview(&mut self, demo: &mut Demo, reason: Reason) {
        assert!(matches!(self.phase, Phase::Live) && self.view == 1);
        assert!(self.first_reason.replace(reason).is_none());
        let session = demo.sessions.as_mut().unwrap();
        session.close(1, false);
        assert!(matches!(
            session.host.inspect(session.held.as_ref().unwrap()),
            Err(komori::Error::Revoked)
        ));
        observe!("KRECOVER revoked 1 {}", reason.key());
        demo.reload.set_sensitive(false);
        demo.close.set_sensitive(false);
        demo.status.set_label(reason.label());
        demo.status.add_css_class("refusal");
        demo.name.set_label("Preview paused");
        demo.identity.set_label("");
        demo.publisher
            .set_label("No bound document    ·    No grant");
        demo.decision
            .set_label("Ctrl+R verifies the pinned event and signed HTML again.");
        demo.decision.set_visible(true);
        self.details.set_expanded(false);
        match reason {
            Reason::Death => self.detach(demo),
            Reason::Deadline => {
                self.phase = Phase::Draining(Release::default());
                demo.view
                    .as_ref()
                    .unwrap()
                    .evaluate(c"globalThis.retireRecovery()");
            }
        }
    }

    fn detach(&mut self, demo: &mut Demo) {
        let old = demo.view.take().expect("old view");
        old.stop();
        demo.preview
            .as_ref()
            .unwrap()
            .set_child(Some(&gtk::Box::new(gtk::Orientation::Vertical, 0)));
        drop(old);
        self.view = 0;
        self.phase = Phase::WaitingForPeer;
        observe!("KRECOVER detached 1");
        println!("detached");
    }

    fn retry(&mut self, demo: &mut Demo, sender: ComponentSender<Demo>) {
        assert!(matches!(self.phase, Phase::Retry) && self.view == 0);
        let session = demo.sessions.as_mut().unwrap();
        assert!(session.host.is_empty() && session.live.is_none() && session.admitted.is_none());
        let verified = demo
            .workspace
            .as_ref()
            .unwrap()
            .verify(session.history.as_mut().unwrap());
        let build = match verified {
            Ok(build) => build,
            Err(reason) => {
                observe!("KRECOVER refused {reason}");
                session.record(Event::ReloadRefused);
                demo.name.set_label("Retry refused");
                demo.identity.set_label(&reason.to_string());
                demo.reload.set_sensitive(true);
                demo.reload.grab_focus();
                self.capture(demo, "recovery-refused", false, "[]");
                return;
            }
        };
        workspace_build("reload", &build);
        identify(&demo.name, &demo.identity, &demo.publisher, &build);
        demo.status.remove_css_class("refusal");
        demo.status.set_label("Starting preview");
        demo.decision.set_visible(false);
        demo.reload.set_label("Reload");
        session.admitted = Some(build);
        session.record(Event::ReloadAdmitted);
        self.view = 2;
        self.phase = Phase::Opening;
        self.navigation_denied = false;
        let view = webkit::View::with_generation(sender, false, self.view);
        view.widget().set_focusable(false);
        demo.preview
            .as_ref()
            .unwrap()
            .set_child(Some(view.widget()));
        demo.view = Some(view);
        observe!("KSESSION admitted 2");
        demo.view.as_ref().unwrap().start(false);
    }

    fn report(&mut self, demo: &mut Demo, report: String) {
        observe!("KRECOVER report {} {report}", self.view);
        match &mut self.phase {
            Phase::Opening => {
                assert!(self.opening_report.replace(report).is_none());
                self.finish_open(demo);
            }
            Phase::Draining(release) => {
                assert_eq!(report, DRAINED);
                assert!(!std::mem::replace(&mut release.report, true));
                self.progress(demo);
            }
            Phase::Closing(release) => {
                assert_eq!(report, RETIRED);
                assert!(!std::mem::replace(&mut release.report, true));
                self.progress(demo);
            }
            _ => panic!("unexpected recovery renderer report"),
        }
    }

    fn finish_open(&mut self, demo: &mut Demo) {
        if !self.navigation_denied {
            return;
        }
        let Some(report) = self.opening_report.take() else {
            return;
        };
        let session = demo.sessions.as_mut().unwrap();
        session
            .host
            .inspect(session.held.as_ref().unwrap())
            .expect("live prompt");
        if self.view == 1 {
            assert_eq!(report, FIRST);
            self.held_completion = Some(self.view);
        } else {
            assert_eq!(report, FRESH);
            let old = self.held_completion.take().unwrap();
            self.complete(old);
            self.complete(self.view);
            self.complete(self.view);
        }
        self.phase = Phase::Live;
        demo.view.as_ref().unwrap().widget().set_focusable(true);
        demo.close.set_sensitive(true);
        self.capture(demo, &format!("demo-{}", self.view), true, &report);
    }

    fn complete(&mut self, generation: u8) {
        if generation != self.view {
            observe!("KRECOVER stale completion {generation}");
        } else if std::mem::replace(&mut self.delivered, true) {
            observe!("KRECOVER duplicate completion {generation}");
        } else {
            observe!("KRECOVER delivered {generation}");
        }
    }

    fn progress(&mut self, demo: &mut Demo) {
        match self.phase {
            Phase::Draining(Release {
                report: true,
                wrapper: true,
            }) => {
                self.phase = Phase::Terminating;
                observe!("KRECOVER terminate retired 1");
                demo.view.as_ref().unwrap().terminate();
            }
            Phase::Closing(Release {
                report: true,
                wrapper: true,
            }) => {
                self.phase = Phase::Closed;
                demo.retirement = Some(WorkspaceRetirement::Frame {
                    generation: 2,
                    released: true,
                    removal_reported: true,
                });
                println!("title {RETIRED}");
                println!("released");
            }
            _ => (),
        }
    }

    pub(super) fn dispatch(
        &mut self,
        demo: &mut Demo,
        action: Action,
        sender: ComponentSender<Demo>,
    ) -> Option<Action> {
        match action {
            Action::FromView(id, action) if id == self.view => match *action {
                Action::Title(_) => (),
                Action::Bound(1) => {
                    assert!(matches!(self.phase, Phase::Opening));
                    observe!("KRECOVER bound view {id} local 1");
                    return Some(Action::Bound(id));
                }
                Action::NavigationBlocked => {
                    assert!(matches!(self.phase, Phase::Opening));
                    assert!(!std::mem::replace(&mut self.navigation_denied, true));
                    demo.dispatch(Action::NavigationBlocked, sender);
                    self.finish_open(demo);
                }
                Action::Expire if matches!(self.phase, Phase::Opening) && id == 1 => {
                    return Some(Action::Expire);
                }
                Action::ReplacementReport(report) => self.report(demo, report),
                Action::RendererTerminated(reason) => {
                    observe!("KRECOVER termination {id} {reason}");
                    match self.phase {
                        Phase::Live if id == 1 => self.stop_preview(demo, Reason::Death),
                        Phase::Terminating => self.detach(demo),
                        _ => panic!("unexpected preview process exit"),
                    }
                }
                Action::RecoveryDeadline if matches!(self.phase, Phase::Live) => {
                    let elapsed = self.armed.unwrap().elapsed();
                    assert!(elapsed >= DELAY);
                    observe!("KRECOVER deadline {id} {}", elapsed.as_nanos());
                    self.stop_preview(demo, Reason::Deadline);
                    println!("deadline-revoked");
                }
                Action::Released(1) => {
                    let (Phase::Draining(release) | Phase::Closing(release)) = &mut self.phase
                    else {
                        panic!("release outside retirement");
                    };
                    assert!(!std::mem::replace(&mut release.wrapper, true));
                    observe!("KRECOVER wrapper {id} 1");
                    self.progress(demo);
                }
                _ => panic!("unexpected recovery view event"),
            },
            Action::FromView(id, _) => observe!("KRECOVER stale view {id}"),
            Action::ArmRecovery => {
                assert!(matches!(self.phase, Phase::Live) && self.view == 1);
                let session = demo.sessions.as_mut().unwrap();
                session
                    .host
                    .inspect(session.held.as_ref().unwrap())
                    .expect("live at interruption");
                assert_eq!(self.held_completion, Some(1));
                assert!(self.armed.replace(Instant::now()).is_none());
                if env::var("CASE").as_deref() == Ok("author-recover-delay") {
                    glib::timeout_add_local_once(DELAY, move || {
                        sender.input(Action::RecoveryDeadline.from_view(1));
                    });
                }
                observe!("KRECOVER armed 1");
                println!("recovery-armed");
            }
            Action::RecoveryPeerGone => {
                assert!(matches!(self.phase, Phase::WaitingForPeer));
                observe!("KRECOVER old peer gone");
                self.phase = Phase::Retry;
                demo.reload.set_label("Retry");
                demo.reload.set_sensitive(true);
                demo.reload.grab_focus();
                self.capture(demo, "recovery", false, "[]");
            }
            Action::RecoveryDetails => {
                self.details.set_expanded(!self.details.is_expanded());
                if matches!(self.phase, Phase::Retry) && self.details.is_expanded() {
                    self.capture(demo, "recovery-details", false, "[]");
                }
            }
            Action::Reload => self.retry(demo, sender),
            Action::Retire if self.view == 2 && matches!(self.phase, Phase::Live) => {
                let session = demo.sessions.as_mut().unwrap();
                session.close(2, true);
                demo.status.set_label("Generation 2 closed");
                demo.publisher
                    .set_label("No bound document    ·    No grant");
                self.phase = Phase::Closing(Release::default());
                demo.view
                    .as_ref()
                    .unwrap()
                    .evaluate(c"globalThis.retireRecovery()");
            }
            other => return Some(other),
        }
        None
    }
}
