//! Pending-work replacement in the isolated recording workspace.
use super::*;

pub(super) fn active() -> bool {
    matches!(
        env::var("CASE").as_deref(),
        Ok("author-replacement" | "author-replacement-close")
    )
}

pub(super) fn notice(name: &str, message: &glib::Object) -> Action {
    if name == "workspace-transition" {
        return message
            .property::<Option<glib::Variant>>("parameters")
            .and_then(|value| value.get::<String>())
            .filter(|report| report.len() <= 192)
            .map_or(Action::Invalid, Action::ReplacementReport);
    }
    match name {
        "workspace-bound-1" => Action::Bound(1),
        "workspace-bound-2" => Action::Bound(2),
        "workspace-bound-3" => Action::Bound(3),
        "workspace-bound-4" => Action::Bound(4),
        "workspace-released-1" => Action::Released(1),
        "workspace-released-2" => Action::Released(2),
        "workspace-released-3" => Action::Released(3),
        "workspace-released-4" => Action::Released(4),
        _ => Action::Invalid,
    }
}

pub(super) fn script(view: &webkit::View, function: &str, generation: u8) {
    view.evaluate(&std::ffi::CString::new(format!("globalThis.{function}({generation})")).unwrap());
}

enum Attempt {
    Candidate,
    Active(workspace::Pin),
    Close,
}

struct Retirement {
    generation: u8,
    attempt: Attempt,
    released: bool,
    report: Option<String>,
}

#[derive(Default)]
enum Phase {
    #[default]
    Idle,
    Opening {
        generation: u8,
        navigation_denied: bool,
        report: Option<String>,
    },
    Live,
    Retiring(Retirement),
    Refused(Attempt),
    Closed,
}

#[derive(Default)]
pub(super) struct Flow {
    phase: Phase,
    active: Option<workspace::Pin>,
    refusals: u32,
}

fn transition(generation: u8, opening: bool) -> String {
    let mut events = if opening {
        if generation == 1 {
            vec![
                "policy".into(),
                "open-1".into(),
                "bind-1".into(),
                "hold-1".into(),
            ]
        } else {
            let mut events = vec![format!("open-{generation}"), format!("bind-{generation}")];
            if generation == 2 {
                events.push("late-discard-1".into());
            }
            events.extend([
                format!("fresh-delivery-{generation}"),
                format!("already-released-{generation}"),
            ]);
            events
        }
    } else {
        vec![
            format!("invalidate-{generation}"),
            format!("close-{generation}"),
            format!("remove-{generation}"),
        ]
    };
    if opening {
        events.push(format!("observed-{generation}"));
    }
    serde_json::to_string(&events).unwrap()
}

impl Flow {
    fn capture(demo: &Demo, stage: &str, heading: bool, report: String) {
        demo.snapshot(
            demo.view.as_ref().unwrap(),
            heading,
            format!("/tmp/{stage}.png"),
            report,
        );
    }

    fn inspect(&mut self, demo: &mut Demo) {
        let live = matches!(self.phase, Phase::Live);
        assert!(live || matches!(self.phase, Phase::Idle | Phase::Refused(_)));
        let controls = demo.workspace.as_mut().unwrap();
        let session = demo.sessions.as_mut().unwrap();
        let inspected = controls.inspect(session.history.as_mut().unwrap());
        let description = match &inspected {
            Ok(Some(build)) => {
                workspace_build("inspect", build);
                session.record(Event::Inspected);
                "Candidate prepared"
            }
            Ok(None) => {
                session.record(Event::OpenRefused);
                "Candidate unprepared"
            }
            Err(reason) => {
                session.record(Event::OpenRefused);
                demo.decision.set_label(&reason.to_string());
                "Candidate refused"
            }
        };
        if let Some(pin) = &controls.pin {
            eprintln!("KPIN candidate {} {}", pin.event_id, pin.publisher);
            let mut label = format!("{description}    ·    Event {}", &pin.event_id[..12]);
            // Before launch the main publisher already names this candidate.
            if live || inspected.as_ref().is_ok_and(Option::is_none) {
                label.push_str(&format!("    ·    Publisher {}", &pin.publisher[..12]));
            }
            demo.decision.set_label(&label);
        }
        demo.decision.set_visible(true);
        if !live {
            self.phase = Phase::Idle;
            self.refusals = 0;
            if let Ok(Some(build)) = inspected {
                identify(&demo.name, &demo.identity, &demo.publisher, &build);
                demo.status.remove_css_class("refusal");
                demo.status.set_label("Ready to preview");
            } else {
                demo.name.set_label("Open refused");
                if controls.pin.is_some() {
                    demo.identity
                        .set_label(&workspace::Failure::Unprepared.to_string());
                } else {
                    demo.identity.set_label(description);
                }
                demo.publisher
                    .set_label("No bound document    ·    No grant");
                demo.status.set_label("Preview blank");
            }
        }
        controls
            .preview
            .set_label(if live { "Replace" } else { "Preview" });
        controls.preview.set_sensitive(if live {
            controls.pin.is_some()
        } else {
            matches!(description, "Candidate prepared")
        });
        controls.open.set_sensitive(true);
        demo.reload.set_sensitive(live);
        demo.reload.set_label("Reload");
        demo.close.set_sensitive(true);
        let stage = if live {
            "candidate"
        } else if session.generation == 0 {
            "inspect"
        } else {
            "repaired"
        };
        Self::capture(demo, stage, live, "[]".into());
    }

    fn verify(&mut self, demo: &mut Demo, attempt: Attempt) {
        let session = demo.sessions.as_mut().unwrap();
        let controls = demo.workspace.as_ref().unwrap();
        let view = demo.view.as_ref().unwrap();
        assert!(self.active.is_none() && session.live.is_none());
        assert!(session.admitted.is_none() && session.host.is_empty());
        let history = session.history.as_mut().unwrap();
        let result = match &attempt {
            Attempt::Candidate => controls.verify(history),
            Attempt::Active(pin) => pin.verify(history),
            Attempt::Close => unreachable!(),
        };
        match result {
            Ok(build) => {
                let generation = session.generation + 1;
                let reload = matches!(attempt, Attempt::Active(_));
                workspace_build(if reload { "reload" } else { "preview" }, &build);
                demo.status.remove_css_class("refusal");
                demo.status.set_label("Starting preview");
                identify(&demo.name, &demo.identity, &demo.publisher, &build);
                demo.decision.set_visible(false);
                demo.reload.set_label("Reload");
                session.admitted = Some(build);
                session.record(if reload {
                    Event::ReloadAdmitted
                } else {
                    Event::PreviewAdmitted
                });
                eprintln!("KSESSION admitted {generation}");
                self.phase = Phase::Opening {
                    generation,
                    navigation_denied: generation != 1,
                    report: None,
                };
                view.admit_frame();
                if generation == 1 {
                    view.start(false);
                } else {
                    script(view, "openReplacement", generation);
                }
            }
            Err(reason) => {
                self.refusals += 1;
                let action = if matches!(attempt, Attempt::Active(_)) {
                    "Reload refused"
                } else if session.generation == 0 {
                    "Preview refused"
                } else {
                    "Replace refused"
                };
                demo.name.set_label(action);
                demo.status.set_label("Preview blank");
                demo.status.add_css_class("refusal");
                demo.identity.set_label(&reason.to_string());
                demo.publisher
                    .set_label("No bound document    ·    No grant");
                demo.decision
                    .set_label("Choose another event or retry this one.");
                demo.decision.set_visible(true);
                controls.open.set_sensitive(true);
                demo.reload.set_label("Retry");
                demo.reload.set_sensitive(true);
                demo.close.set_sensitive(true);
                eprintln!("KREPLACE refused {reason}");
                session.record(match action {
                    "Reload refused" => Event::ReloadRefused,
                    "Replace refused" => Event::ReplaceRefused,
                    _ => Event::PreviewRefused,
                });
                self.phase = Phase::Refused(attempt);
                Self::capture(
                    demo,
                    &format!("refused-{}", self.refusals),
                    false,
                    "[]".into(),
                );
            }
        }
    }

    fn retire(&mut self, demo: &mut Demo, attempt: Attempt) {
        assert!(matches!(self.phase, Phase::Live));
        let session = demo.sessions.as_mut().unwrap();
        let generation = session.generation;
        let final_close = matches!(attempt, Attempt::Close);
        session.close(generation, final_close);
        if !final_close {
            assert!(matches!(
                session.host.inspect(session.held.as_ref().unwrap()),
                Err(komori::Error::Revoked)
            ));
            eprintln!("KREPLACE revoked {generation}");
        }
        self.active = None;
        self.phase = Phase::Retiring(Retirement {
            generation,
            attempt,
            released: false,
            report: None,
        });
        demo.status
            .set_label(&format!("Generation {generation} closed"));
        demo.publisher
            .set_label("No bound document    ·    No grant");
        demo.workspace
            .as_ref()
            .unwrap()
            .preview
            .set_label("Preview");
        demo.decision.set_visible(false);
        script(demo.view.as_ref().unwrap(), "retireReplacement", generation);
    }

    fn finish(&mut self, demo: &Demo, report: &str) {
        self.phase = Phase::Closed;
        println!("title {report}");
        println!("retired");
        demo.view
            .as_ref()
            .unwrap()
            .evaluate(c"globalThis.finishReplacement()");
    }

    fn progress(&mut self, demo: &mut Demo) {
        match &mut self.phase {
            Phase::Opening {
                generation,
                navigation_denied: true,
                report: Some(_),
            } => {
                let generation = *generation;
                let Phase::Opening {
                    report: Some(report),
                    ..
                } = std::mem::replace(&mut self.phase, Phase::Live)
                else {
                    unreachable!()
                };
                let controls = demo.workspace.as_ref().unwrap();
                controls.open.set_sensitive(true);
                demo.reload.set_sensitive(true);
                demo.close.set_sensitive(true);
                demo.view.as_ref().unwrap().widget().set_focusable(true);
                Self::capture(demo, &format!("demo-{generation}"), true, report);
            }
            Phase::Retiring(Retirement {
                released: true,
                report: Some(_),
                ..
            }) => {
                let Phase::Retiring(Retirement {
                    generation,
                    attempt,
                    report: Some(report),
                    ..
                }) = std::mem::take(&mut self.phase)
                else {
                    unreachable!()
                };
                eprintln!("KREPLACE retired {generation}");
                if matches!(attempt, Attempt::Close) {
                    self.finish(demo, &report);
                } else {
                    self.verify(demo, attempt);
                }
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
            Action::Title(_) => (),
            Action::Go => {
                demo.workspace.as_ref().unwrap().open.set_sensitive(true);
                demo.workspace.as_ref().unwrap().open.grab_focus();
                Self::capture(demo, "idle", false, "[]".into());
            }
            Action::Inspect => self.inspect(demo),
            Action::Preview if matches!(self.phase, Phase::Live) => {
                assert!(demo.workspace.as_ref().unwrap().pin.is_some());
                self.retire(demo, Attempt::Candidate);
            }
            Action::Preview => {
                assert!(matches!(self.phase, Phase::Idle));
                self.verify(demo, Attempt::Candidate);
            }
            Action::Reload if matches!(self.phase, Phase::Live) => {
                let pin = self.active.take().expect("active exact pin");
                self.retire(demo, Attempt::Active(pin));
            }
            Action::Reload => {
                let Phase::Refused(attempt) = std::mem::take(&mut self.phase) else {
                    panic!("retry without a refused attempt");
                };
                self.verify(demo, attempt);
            }
            Action::Bound(number) => {
                assert!(
                    matches!(self.phase, Phase::Opening { generation, .. } if generation == number)
                );
                let session = demo.sessions.as_mut().unwrap();
                let pin = workspace::Pin::from_build(session.admitted.as_ref().expect("admitted"));
                assert!(self.active.replace(pin).is_none());
                session.bind(number, demo.view.as_ref().unwrap(), sender);
                demo.status.set_label(&format!(
                    "Frame {number} bound    ·    Host test prompt pending"
                ));
            }
            Action::NavigationBlocked => {
                let Phase::Opening {
                    generation: 1,
                    navigation_denied,
                    ..
                } = &mut self.phase
                else {
                    panic!("navigation refusal outside first launch");
                };
                assert!(!std::mem::replace(navigation_denied, true));
                demo.sessions
                    .as_mut()
                    .unwrap()
                    .record(Event::NavigationDenied);
                self.progress(demo);
            }
            Action::ReplacementReport(raw) => {
                match &mut self.phase {
                    Phase::Opening {
                        generation, report, ..
                    } => {
                        let session = demo.sessions.as_mut().unwrap();
                        assert_eq!(session.generation, *generation);
                        assert!(self.active.is_some() && session.live.is_some());
                        session
                            .host
                            .inspect(session.held.as_ref().unwrap())
                            .expect("pending prompt survived renderer completion");
                        assert_eq!(raw, transition(*generation, true));
                        eprintln!("KREPLACE prompt live {generation}");
                        eprintln!("KREPLACE renderer {raw}");
                        assert!(report.replace(raw).is_none());
                    }
                    Phase::Retiring(Retirement {
                        generation, report, ..
                    }) => {
                        assert_eq!(raw, transition(*generation, false));
                        eprintln!("KREPLACE renderer {raw}");
                        assert!(report.replace(raw).is_none());
                    }
                    _ => panic!("renderer report outside transition"),
                }
                self.progress(demo);
            }
            Action::Released(generation) => {
                let Phase::Retiring(retiring) = &mut self.phase else {
                    panic!("wrapper release outside retirement");
                };
                assert_eq!(generation, retiring.generation);
                assert!(!std::mem::replace(&mut retiring.released, true));
                eprintln!("KREPLACE released {generation}");
                self.progress(demo);
            }
            Action::Retire if matches!(self.phase, Phase::Live) => {
                self.retire(demo, Attempt::Close)
            }
            Action::Retire => {
                assert!(matches!(self.phase, Phase::Idle | Phase::Refused(_)));
                let session = demo.sessions.as_mut().unwrap();
                assert!(session.host.is_empty() && session.live.is_none());
                if let Some(held) = session.held.take() {
                    assert_eq!(session.host.reject(held), Err(komori::Error::Revoked));
                }
                eprintln!("KSESSION empty");
                eprintln!("KREPLACE closed blank");
                if session.generation == 0 {
                    // No WebKit host page exists before the initial Preview.
                    self.phase = Phase::Closed;
                    println!("retired");
                } else {
                    self.finish(demo, r#"["closed-blank"]"#);
                }
            }
            Action::Stop(reason) => {
                assert!(
                    matches!(self.phase, Phase::Closed),
                    "stopped before retirement"
                );
                return Some(Action::Stop(reason));
            }
            action => return Some(action),
        }
        None
    }
}
