//! Live inspector controls in one window's Sessions popover.
use super::{
    bar::{Bar, Mode},
    session::{InstanceId, Session, Start},
};
use gtk::{glib, prelude::*};
use std::{
    cell::RefCell,
    collections::BTreeMap,
    rc::{Rc, Weak},
};

pub(super) struct Controls {
    pub(super) popover: gtk::Popover,
    pub(super) first: gtk::Button,
}

pub(super) fn attach(
    root: &gtk::ApplicationWindow,
    menu: &gtk::MenuButton,
    owner: &Weak<Session>,
    id: InstanceId,
    bar: Bar,
) -> Controls {
    let popover = gtk::Popover::builder()
        .accessible_role(gtk::AccessibleRole::Group)
        .build();
    popover.update_property(&[gtk::accessible::Property::Label("Sessions")]);
    let list = gtk::Box::new(gtk::Orientation::Vertical, 8);
    let settings = gtk::Expander::new(Some("Session bar"));
    let choices = gtk::Box::new(gtk::Orientation::Vertical, 4);
    let modes = [
        (Mode::Static, gtk::CheckButton::with_label("Static")),
        (Mode::Floating, gtk::CheckButton::with_label("Floating")),
        (Mode::Collapsed, gtk::CheckButton::with_label("Collapsed")),
    ];
    let (_, first_mode) = &modes[0];
    for (_, button) in &modes[1..] {
        button.set_group(Some(first_mode));
    }
    for (_, button) in &modes {
        choices.append(button);
    }
    settings.set_child(Some(&choices));
    let scroll = gtk::ScrolledWindow::builder()
        .hscrollbar_policy(gtk::PolicyType::Never)
        .max_content_height(240)
        .propagate_natural_height(true)
        .focusable(false)
        .child(&list)
        .build();
    if let Some(viewport) = scroll.child().and_downcast::<gtk::Viewport>() {
        viewport.set_scroll_to_focus(true);
    }

    let first = gtk::Button::with_label("New window");
    first.update_property(&[gtk::accessible::Property::KeyShortcuts("Control+n")]);
    let content = gtk::Box::new(gtk::Orientation::Vertical, 8);
    content.append(&first);
    content.append(&scroll);
    content.append(&settings);
    popover.set_child(Some(&content));
    menu.set_popover(Some(&popover));

    let drawer = Rc::new(Drawer {
        owner: owner.clone(),
        id,
        root: root.downgrade(),
        popover: popover.downgrade(),
        list,
        first: first.clone(),
        rows: RefCell::new(BTreeMap::new()),
        bar,
        modes,
    });
    drawer.bind(&first, Action::New);
    for (mode, button) in &drawer.modes {
        let mode = *mode;
        let owner = owner.clone();
        button.connect_toggled(move |button| {
            if button.is_active()
                && button.is_mapped()
                && let Some(owner) = owner.upgrade().filter(|owner| owner.is_live(id))
            {
                owner.set_bar_mode(mode);
            }
        });
    }
    if let Some(owner) = owner.upgrade() {
        owner.attach_drawer(id, &drawer);
    }
    popover.connect_map(move |_| {
        if let Some(owner) = drawer.owner.upgrade() {
            drawer.refresh(&owner.drawer_windows());
        }
        drawer.first.grab_focus();
    });
    Controls { popover, first }
}

pub(super) struct Drawer {
    owner: Weak<Session>,
    id: InstanceId,
    root: glib::WeakRef<gtk::ApplicationWindow>,
    popover: glib::WeakRef<gtk::Popover>,
    list: gtk::Box,
    first: gtk::Button,
    rows: RefCell<BTreeMap<InstanceId, Row>>,
    bar: Bar,
    modes: [(Mode, gtk::CheckButton); 3],
}

impl Drawer {
    pub(super) fn set_bar_mode(&self, mode: Mode) {
        self.bar.set_mode(mode);
        if let Some((_, button)) = self.modes.iter().find(|(choice, _)| *choice == mode) {
            button.set_active(true);
        }
    }

    pub(super) fn refresh(self: &Rc<Self>, windows: &BTreeMap<InstanceId, bool>) {
        self.bar.set_focused(
            windows
                .iter()
                .find_map(|(&id, &active)| active.then_some(id)),
        );
        let Some(root) = self.root.upgrade() else {
            return;
        };
        let Some(popover) = self.popover.upgrade().filter(WidgetExt::is_mapped) else {
            return;
        };
        if !windows.contains_key(&self.id) {
            popover.popdown();
            return;
        }

        for (&id, &active) in windows {
            let marker = self.rows.borrow().get(&id).map(|row| row.active.clone());
            if let Some(marker) = marker {
                marker.set_visible(active);
            } else {
                let row = self.row(id, active);
                self.list.append(&row.content);
                self.rows.borrow_mut().insert(id, row);
            }
        }
        let removed = {
            let mut rows = self.rows.borrow_mut();
            let ids: Vec<_> = rows
                .keys()
                .copied()
                .filter(|id| !windows.contains_key(id))
                .collect();
            ids.into_iter()
                .filter_map(|id| rows.remove(&id).map(|row| (id, row)))
                .collect::<Vec<_>>()
        };
        if let Some(focus) = GtkWindowExt::focus(&root)
            && let Some((id, _)) = removed
                .iter()
                .find(|(_, row)| focus.is_ancestor(&row.content))
        {
            // A targeted close can remove the focused button during its click handler.
            let next = {
                let rows = self.rows.borrow();
                rows.range(*id..)
                    .next()
                    .or_else(|| rows.last_key_value())
                    .map(|(_, row)| row.show.clone())
            };
            next.unwrap_or_else(|| self.first.clone()).grab_focus();
        }
        for (_, row) in removed {
            self.list.remove(&row.content);
        }
    }

    fn row(self: &Rc<Self>, id: InstanceId, active: bool) -> Row {
        let title = id.title();
        let content = gtk::Box::new(gtk::Orientation::Vertical, 4);
        let heading = gtk::Box::new(gtk::Orientation::Horizontal, 8);
        let name = label(&title);
        name.set_hexpand(true);
        heading.append(&name);
        let marker = label("Active");
        marker.set_visible(active);
        heading.append(&marker);
        content.append(&heading);
        let buttons = gtk::Box::new(gtk::Orientation::Horizontal, 6);
        buttons.set_homogeneous(true);
        let action = |text| {
            let caption = gtk::Label::new(Some(text));
            let button = gtk::Button::builder().child(&caption).build();
            button.update_relation(&[gtk::accessible::Relation::LabelledBy(&[
                caption.upcast_ref(),
                name.upcast_ref(),
            ])]);
            button
        };
        let show = action("Show");
        let close = action("Close");
        buttons.append(&show);
        buttons.append(&close);
        self.bind(&show, Action::Show(id));
        self.bind(&close, Action::Close(id));
        content.append(&buttons);
        Row {
            content,
            show,
            active: marker,
        }
    }

    fn bind(self: &Rc<Self>, button: &gtk::Button, action: Action) {
        let drawer = Rc::downgrade(self);
        button.connect_clicked(move |_| {
            if let Some(drawer) = drawer.upgrade() {
                drawer.activate(action);
            }
        });
    }

    fn activate(&self, action: Action) {
        let Some(owner) = self.owner.upgrade().filter(|owner| owner.is_live(self.id)) else {
            return;
        };
        let Some(popover) = self.popover.upgrade().filter(WidgetExt::is_mapped) else {
            return;
        };
        match action {
            Action::New => {
                if let Some(app) = self.root.upgrade().and_then(|root| root.application()) {
                    // GDK needs the popup surface for the activation request.
                    owner.open(&app, Start::Blank);
                    popover.popdown();
                }
            }
            Action::Show(id) => {
                let Some(root) = self.root.upgrade().filter(|_| owner.is_live(id)) else {
                    return;
                };
                popover.popdown();
                if id == self.id {
                    return;
                }
                // KWin declines activation while the popup owns keyboard input.
                // Let focus return to the inspector before requesting the switch.
                gtk::prelude::WidgetExt::display(&root).sync();
                if root.is_active() && owner.is_live(self.id) {
                    owner.show(id);
                }
            }
            Action::Close(id) => owner.close(id),
        }
    }
}

#[derive(Clone, Copy)]
enum Action {
    New,
    Show(InstanceId),
    Close(InstanceId),
}

struct Row {
    content: gtk::Box,
    show: gtk::Button,
    active: gtk::Label,
}

fn label(text: &str) -> gtk::Label {
    gtk::Label::builder()
        .label(text)
        .xalign(0.0)
        .wrap(true)
        .wrap_mode(gtk::pango::WrapMode::WordChar)
        .max_width_chars(18)
        .build()
}
