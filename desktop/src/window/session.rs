//! Owns the GTK application and the live inspector controllers.
use super::{Init, WINDOW_ACTIONS, Window, bar::Mode, drawer::Drawer, shell};
use crate::inspect::Pair;
use gtk::{gio, glib, prelude::*};
use nostr::event::EventId;
use relm4::prelude::*;
use std::{
    cell::{Cell, RefCell},
    collections::BTreeMap,
    ops::Bound::{Excluded, Unbounded},
    path::PathBuf,
    process::ExitCode,
    rc::{Rc, Weak},
};

pub(crate) enum Start {
    Blank,
    Pair(Pair),
    Recording(PathBuf),
}

pub(crate) fn run(start: Start) -> ExitCode {
    if gtk::init().is_err() {
        eprintln!("GTK could not open the display. Use --inspect for offline verification.");
        return ExitCode::FAILURE;
    }
    let app = relm4::main_application();
    app.set_application_id(Some("org.komori.Inspector"));
    app.set_flags(gio::ApplicationFlags::NON_UNIQUE);
    for (name, _, keys) in WINDOW_ACTIONS {
        app.set_accels_for_action(&format!("win.{name}"), keys);
    }
    app.set_accels_for_action("app.quit", &["<Primary>q", "F12"]);

    let _appearance =
        gtk::gdk::Display::default().and_then(|display| shell::Appearance::new(&display));
    let session = Rc::new(Session::default());
    let quit = gio::SimpleAction::new("quit", None);
    quit.connect_activate({
        let owner = Rc::downgrade(&session);
        move |_, _| {
            if let Some(owner) = owner.upgrade() {
                owner.quit();
            }
        }
    });
    app.add_action(&quit);
    app.connect_activate({
        let owner = Rc::downgrade(&session);
        let start = Cell::new(Some(start));
        move |app| {
            if let Some(owner) = owner.upgrade()
                && let Some(start) = start.take()
            {
                owner.open(app, start);
            }
        }
    });
    app.connect_window_removed({
        let owner = Rc::downgrade(&session);
        move |_, root| {
            if let Some(owner) = owner.upgrade() {
                owner.remove(root);
            }
        }
    });

    let signal = relm4::spawn(tokio::signal::ctrl_c());
    let abort_signal = signal.abort_handle();
    let on_interrupt = relm4::spawn_local({
        let owner = Rc::downgrade(&session);
        async move {
            if !matches!(signal.await, Ok(Ok(()))) {
                eprintln!("Unable to monitor SIGINT. Closing inspector.");
            }
            if let Some(owner) = owner.upgrade() {
                owner.quit();
            }
        }
    });
    let result = app.run_with_args(&["komori"]);
    on_interrupt.abort();
    abort_signal.abort();
    result.into()
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub(super) struct InstanceId(u64);

impl InstanceId {
    pub(super) fn title(self) -> String {
        format!("Komori #{}", self.0)
    }
}

#[derive(Default)]
pub(super) struct Session {
    last_id: Cell<u64>,
    stopping: Cell<bool>,
    live: RefCell<BTreeMap<InstanceId, Controller<Window>>>,
    active_close: Cell<Option<InstanceId>>,
    drawers: RefCell<BTreeMap<InstanceId, Weak<Drawer>>>,
    bar_mode: Cell<Mode>,
    selected: RefCell<BTreeMap<InstanceId, EventId>>,
}

impl Session {
    pub(super) fn is_live(&self, id: InstanceId) -> bool {
        !self.stopping.get() && self.live.borrow().contains_key(&id)
    }

    pub(super) fn attach_drawer(&self, id: InstanceId, drawer: &Rc<Drawer>) {
        self.drawers.borrow_mut().insert(id, Rc::downgrade(drawer));
        drawer.set_bar_mode(self.bar_mode.get());
    }

    pub(super) fn set_bar_mode(&self, mode: Mode) {
        if self.bar_mode.replace(mode) != mode {
            for drawer in self.drawers() {
                drawer.set_bar_mode(mode);
            }
        }
    }

    pub(super) fn drawer_windows(&self) -> BTreeMap<InstanceId, bool> {
        if self.stopping.get() {
            return BTreeMap::new();
        }
        self.live
            .borrow()
            .iter()
            .map(|(&id, controller)| (id, controller.widget().is_active()))
            .collect()
    }

    fn drawers(&self) -> Vec<Rc<Drawer>> {
        self.drawers
            .borrow()
            .values()
            .filter_map(Weak::upgrade)
            .collect()
    }

    fn refresh_drawers(&self) {
        let windows = self.drawer_windows();
        for drawer in self.drawers() {
            drawer.refresh(&windows);
        }
    }

    pub(super) fn select(&self, id: InstanceId, event: Option<EventId>) {
        let mut selected = self.selected.borrow_mut();
        if self.is_live(id)
            && let Some(event) = event
        {
            selected.insert(id, event);
        } else {
            selected.remove(&id);
        }
    }

    pub(super) fn matching(&self, origin: InstanceId, event: EventId) -> Vec<InstanceId> {
        self.selected
            .borrow()
            .iter()
            .filter_map(|(&id, &current)| {
                (id != origin && current == event && self.is_live(id)).then_some(id)
            })
            .collect()
    }

    pub(super) fn show_matching(&self, origin: InstanceId, target: InstanceId, event: EventId) {
        if origin == target
            || !self.is_live(origin)
            || !self.is_live(target)
            || self.selected.borrow().get(&target) != Some(&event)
        {
            return;
        }
        self.show(target);
    }

    // Relm4 shutdown is queued. Recheck ownership even between the two file prompts.
    pub(super) fn chooser_owner(
        self: &Rc<Self>,
        id: InstanceId,
    ) -> impl Fn() -> Option<String> + use<> {
        let owner = Rc::downgrade(self);
        move || {
            owner
                .upgrade()
                .filter(|owner| owner.is_live(id))
                .map(|_| id.title())
        }
    }

    pub(super) fn open(self: &Rc<Self>, app: &gtk::Application, start: Start) {
        if self.stopping.get() {
            return;
        }
        let Some(next_id) = self.last_id.get().checked_add(1) else {
            eprintln!("Komori has no remaining window numbers.");
            return;
        };
        self.last_id.set(next_id);
        let id = InstanceId(next_id);
        let controller = Window::builder()
            .launch(Init {
                owner: Rc::downgrade(self),
                id,
                start,
            })
            .detach();
        let root = controller.widget().clone();
        let title = id.title();
        root.set_title(Some(&title));
        root.update_property(&[gtk::accessible::Property::Label(&title)]);
        root.connect_close_request({
            let owner = Rc::downgrade(self);
            move |root| {
                // GTK can clear activation before it emits window-removed.
                if root.is_active()
                    && let Some(owner) = owner.upgrade()
                    && owner.is_live(id)
                {
                    owner.active_close.set(Some(id));
                }
                glib::Propagation::Proceed
            }
        });
        root.connect_is_active_notify({
            let owner = Rc::downgrade(self);
            move |_| {
                if let Some(owner) = owner.upgrade() {
                    owner.refresh_drawers();
                }
            }
        });
        self.live.borrow_mut().insert(id, controller);
        app.add_window(&root);
        self.refresh_drawers();
        root.present();
    }

    pub(super) fn show(&self, id: InstanceId) {
        if let Some(root) = self.live_root(id) {
            root.present();
        }
    }

    pub(super) fn close(&self, id: InstanceId) {
        if let Some(root) = self.live_root(id) {
            root.close();
        }
    }

    fn live_root(&self, id: InstanceId) -> Option<gtk::ApplicationWindow> {
        if self.stopping.get() {
            return None;
        }
        self.live
            .borrow()
            .get(&id)
            .map(|controller| controller.widget().clone())
    }

    fn remove(&self, root: &gtk::Window) {
        let removed = {
            let mut live = self.live.borrow_mut();
            let Some(id) = live.iter().find_map(|(&id, controller)| {
                (controller.widget().upcast_ref::<gtk::Window>() == root).then_some(id)
            }) else {
                return;
            };
            (id, live.remove(&id).expect("found live inspector"))
        };
        let (id, controller) = removed;
        self.selected.borrow_mut().remove(&id);
        self.drawers.borrow_mut().remove(&id);
        // GTK on Wayland can keep the exported action group after window removal.
        // Retire its commands and their senders while we still own the window.
        for (name, _, _) in WINDOW_ACTIONS {
            controller.widget().remove_action(name);
        }
        drop(controller);
        self.refresh_drawers();
        if self.active_close.get() != Some(id) {
            return;
        }
        self.active_close.set(None);
        if self.stopping.get() {
            return;
        }
        let neighbor = {
            let live = self.live.borrow();
            live.range((Excluded(id), Unbounded))
                .next()
                .or_else(|| live.last_key_value())
                .map(|(_, controller)| controller.widget().clone())
        };
        if let Some(neighbor) = neighbor {
            neighbor.present();
        }
    }

    fn quit(&self) {
        if self.stopping.replace(true) {
            return;
        }
        let roots: Vec<_> = self
            .live
            .borrow()
            .values()
            .map(|controller| controller.widget().clone())
            .collect();
        for root in roots {
            root.destroy();
        }
    }
}
