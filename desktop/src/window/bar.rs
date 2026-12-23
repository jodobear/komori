//! Session bar inside each inspector.
use super::session::InstanceId;
use gtk::{glib, prelude::*};

#[derive(Clone, Copy, Default, PartialEq, Eq)]
pub(super) enum Mode {
    #[default]
    Static,
    Floating,
    Collapsed,
}

pub(super) struct Bar {
    row: glib::WeakRef<gtk::Box>,
    new_window: glib::WeakRef<gtk::Button>,
    name: glib::WeakRef<gtk::Inscription>,
    sessions: glib::WeakRef<gtk::MenuButton>,
}

impl Bar {
    pub(super) fn new(
        row: &gtk::Box,
        new_window: &gtk::Button,
        name: &gtk::Inscription,
        sessions: &gtk::MenuButton,
    ) -> Self {
        Self {
            row: row.downgrade(),
            new_window: new_window.downgrade(),
            name: name.downgrade(),
            sessions: sessions.downgrade(),
        }
    }

    pub(super) fn set_mode(&self, mode: Mode) {
        let (Some(row), Some(new_window), Some(name), Some(sessions)) = (
            self.row.upgrade(),
            self.new_window.upgrade(),
            self.name.upgrade(),
            self.sessions.upgrade(),
        ) else {
            return;
        };
        let collapsed = mode == Mode::Collapsed;
        let inset = if mode == Mode::Floating { 6 } else { 0 };
        row.set_margin_start(inset);
        row.set_margin_end(inset);
        if mode == Mode::Static {
            row.add_css_class("session-bar-static");
        } else {
            row.remove_css_class("session-bar-static");
        }
        row.set_halign(if collapsed {
            gtk::Align::Center
        } else {
            gtk::Align::Fill
        });

        // A mode change from another inspector can hide this one's last focus.
        if collapsed && new_window.is_focus() {
            sessions.grab_focus();
        }
        new_window.set_visible(!collapsed);
        name.set_visible(!collapsed);
    }

    pub(super) fn set_focused(&self, active: Option<InstanceId>) {
        if let Some(name) = self.name.upgrade() {
            let title = active.map(InstanceId::title);
            name.set_text(title.as_deref());
            if let Some(title) = title {
                name.update_property(&[gtk::accessible::Property::Label(&format!(
                    "Focused window {title}"
                ))]);
            } else {
                name.reset_property(gtk::AccessibleProperty::Label);
            }
        }
    }
}
