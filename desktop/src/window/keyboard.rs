//! Native keyboard guide and temporary view focus routing for one inspector.
use super::drawer;
use gtk::{gdk, glib, prelude::*};
use std::cell::{Cell, RefCell};
use std::collections::HashSet;
use std::rc::Rc;

pub(super) fn attach(
    window: &gtk::ApplicationWindow,
    menu: &gtk::MenuButton,
    address: &gtk::Entry,
    report: &gtk::ScrolledWindow,
    app: &gtk::Application,
    sessions: &gtk::MenuButton,
    drawer: &drawer::Controls,
) {
    let popover = gtk::Popover::new();
    popover.update_property(&[gtk::accessible::Property::Label("Keyboard guide")]);
    let contents = gtk::Box::new(gtk::Orientation::Vertical, 6);
    contents.append(&label("Keyboard guide"));
    let address_button = gtk::Button::with_label("Focus address");
    address
        .bind_property("sensitive", &address_button, "sensitive")
        .sync_create()
        .build();
    contents.append(&address_button);
    let report_button = gtk::Button::with_label("Focus report");
    contents.append(&report_button);
    contents.append(&shortcut_reference(&popover, &drawer.popover, app));
    let close_button = gtk::Button::with_label("Close guide");
    close_button.update_property(&[gtk::accessible::Property::KeyShortcuts("Escape")]);
    contents.append(&close_button);
    popover.set_child(Some(&contents));
    menu.set_popover(Some(&popover));

    let return_focus = return_focus_on_close(window, menu, &popover);
    let drawer_return = return_focus_on_close(window, sessions, &drawer.popover);
    for (button, target) in [
        (&address_button, address.upcast_ref::<gtk::Widget>()),
        (&report_button, report.upcast_ref::<gtk::Widget>()),
    ] {
        let target = target.downgrade();
        let return_focus = return_focus.clone();
        let popover = popover.downgrade();
        button.connect_clicked(move |_| {
            if let Some(popover) = popover.upgrade() {
                return_focus.set(Some(target.clone()));
                popover.popdown();
            }
        });
    }
    close_button.connect_clicked(glib::clone!(
        #[weak]
        popover,
        move |_| popover.popdown()
    ));

    // A held Escape dismisses one layer. A fresh press can clear the draft.
    let held = Rc::new(RefCell::new(HashSet::new()));
    window.connect_is_active_notify({
        let held = held.clone();
        move |window| {
            if !window.is_active() {
                held.borrow_mut().clear();
            }
        }
    });
    // GTK dispatches the opening press to the window and can dispatch its
    // release to a popover. All three surfaces share the held keys.
    let drawer_popover = &drawer.popover;
    let new_window = &drawer.first;
    for surface in [
        window.upcast_ref::<gtk::Widget>(),
        popover.upcast_ref(),
        drawer_popover.upcast_ref(),
    ] {
        let keys = gtk::EventControllerKey::new();
        keys.set_propagation_phase(gtk::PropagationPhase::Capture);
        keys.connect_key_released({
            let held = held.clone();
            move |_, _, code, _| {
                held.borrow_mut().remove(&code);
            }
        });
        let held = held.clone();
        let return_focus = return_focus.clone();
        let drawer_return = drawer_return.clone();
        keys.connect_key_pressed(glib::clone!(
            #[weak]
            window,
            #[weak]
            menu,
            #[weak]
            popover,
            #[weak]
            address_button,
            #[weak]
            report_button,
            #[weak]
            sessions,
            #[weak]
            drawer_popover,
            #[weak]
            new_window,
            #[upgrade_or]
            glib::Propagation::Proceed,
            move |_, key, code, mods| {
                use glib::Propagation::{Proceed, Stop};

                if held.borrow().contains(&code) {
                    return Stop;
                }
                let mods = mods & gtk::accelerator_get_default_mod_mask();
                let unmodified = mods.is_empty();
                let open_sessions = key.to_lower() == gdk::Key::s && mods == sessions_modifiers();
                if drawer_popover.is_visible() && unmodified && key == gdk::Key::Escape {
                    held.borrow_mut().insert(code);
                    drawer_popover.popdown();
                } else if unmodified && key == gdk::Key::F6 {
                    if popover.is_visible() {
                        held.borrow_mut().insert(code);
                        popover.popdown();
                    } else if menu.is_mapped() && menu.is_sensitive() {
                        held.borrow_mut().insert(code);
                        return_focus.set(take_opener(&window, &sessions, &drawer_return));
                        menu.popup();
                        if !address_button.grab_focus() {
                            report_button.grab_focus();
                        }
                    } else {
                        return Proceed;
                    }
                } else if open_sessions && sessions.is_mapped() && sessions.is_sensitive() {
                    held.borrow_mut().insert(code);
                    if drawer_popover.is_visible() {
                        drawer_popover.popdown();
                    } else {
                        drawer_return.set(take_opener(&window, &menu, &return_focus));
                        sessions.popup();
                        new_window.grab_focus();
                    }
                } else if popover.is_visible() && unmodified && key == gdk::Key::Escape {
                    held.borrow_mut().insert(code);
                    popover.popdown();
                } else if drawer_popover.is_visible()
                    && key.to_lower() == gdk::Key::n
                    && mods == gdk::ModifierType::CONTROL_MASK
                {
                    held.borrow_mut().insert(code);
                    new_window.emit_clicked();
                } else {
                    return Proceed;
                }
                Stop
            }
        ));
        surface.add_controller(keys);
    }
}

type ReturnFocus = Cell<Option<glib::WeakRef<gtk::Widget>>>;

fn return_focus_on_close(
    window: &gtk::ApplicationWindow,
    menu: &gtk::MenuButton,
    popover: &gtk::Popover,
) -> Rc<ReturnFocus> {
    let return_focus = Rc::new(ReturnFocus::default());
    popover.connect_closed({
        let return_focus = return_focus.clone();
        let menu = menu.downgrade();
        let window = window.downgrade();
        move |_| {
            let Some(target) = return_focus.take() else {
                return;
            };
            let menu = menu.clone();
            let window = window.clone();
            glib::idle_add_local_once(move || {
                // GTK focuses the menu button as the popover closes. A newer
                // focus request (e.g. Ctrl+L) takes precedence over the opener.
                let (Some(menu), Some(window), Some(target)) =
                    (menu.upgrade(), window.upgrade(), target.upgrade())
                else {
                    return;
                };
                if menu.is_mapped()
                    && menu.is_sensitive()
                    && !menu.popover().is_some_and(|p| p.is_visible())
                    && GtkWindowExt::focus(&window).is_some_and(|w| {
                        w == *menu.upcast_ref::<gtk::Widget>() || w.is_ancestor(&menu)
                    })
                {
                    restore_focus(&target);
                }
            });
        }
    });

    return_focus
}

fn take_opener(
    window: &gtk::ApplicationWindow,
    other: &gtk::MenuButton,
    other_return: &ReturnFocus,
) -> Option<glib::WeakRef<gtk::Widget>> {
    if other.popover().is_some_and(|popover| popover.is_visible()) {
        let opener = other_return
            .take()
            .or_else(|| Some(other.upcast_ref::<gtk::Widget>().downgrade()));
        other.popdown();
        opener
    } else {
        GtkWindowExt::focus(window).map(|widget| widget.downgrade())
    }
}

fn sessions_modifiers() -> gdk::ModifierType {
    gdk::ModifierType::CONTROL_MASK | gdk::ModifierType::SHIFT_MASK
}

pub(super) fn restore_focus(target: &gtk::Widget) -> bool {
    if !target.is_mapped() || !target.is_sensitive() {
        return false;
    }
    if let Some(entry) = target.downcast_ref::<gtk::Entry>() {
        return entry.grab_focus_without_selecting();
    }
    if let Some(text) = target.downcast_ref::<gtk::Text>() {
        return text.grab_focus_without_selecting();
    }
    target.grab_focus()
}

fn shortcut_reference(
    popover: &gtk::Popover,
    drawer: &gtk::Popover,
    app: &gtk::Application,
) -> gtk::Overlay {
    let rows = gtk::Box::new(gtk::Orientation::Vertical, 4);
    let shortcuts = gtk::ShortcutController::new();
    let drawer_shortcuts = gtk::ShortcutController::new();
    for (action, description) in [
        ("win.focus-address", "Select address"),
        ("win.recording", "Choose recording folder"),
        ("win.resolve", "Resolve address"),
        ("win.pin", "Pin selected event"),
        ("win.open", "Open signed file pair"),
        ("win.reload", "Reload files or refresh address"),
        ("win.cancel", "Dismiss popup, cancel or clear address"),
        ("win.new-window", "New window"),
        ("win.close-window", "Close this window"),
        ("app.quit", "Quit all windows"),
    ] {
        let mut labels = Vec::new();
        for accel in app.accels_for_action(action) {
            if let Some((key, mods)) = gtk::accelerator_parse(accel.as_str()) {
                // Both popovers receive input on separate native surfaces.
                // Escape dismisses the current popup before it can cancel a read.
                if action != "win.cancel" {
                    let shortcut = || {
                        gtk::Shortcut::new(
                            Some(gtk::KeyvalTrigger::new(key, mods)),
                            Some(gtk::NamedAction::new(action)),
                        )
                    };
                    shortcuts.add_shortcut(shortcut());
                    // Sessions routes Ctrl+N through its own New window button.
                    if action != "win.new-window" {
                        drawer_shortcuts.add_shortcut(shortcut());
                    }
                }
                labels.push(gtk::accelerator_get_label(key, mods).to_string());
            }
        }
        rows.append(&label(&format!("{} · {description}", labels.join(" / "))));
    }
    let sessions = gtk::accelerator_get_label(gdk::Key::s, sessions_modifiers());
    rows.append(&label(&format!("{sessions} · Sessions")));
    popover.add_controller(shortcuts);
    drawer.add_controller(drawer_shortcuts);

    let scroll = gtk::ScrolledWindow::builder()
        .accessible_role(gtk::AccessibleRole::Group)
        .hscrollbar_policy(gtk::PolicyType::Never)
        .margin_start(4)
        .margin_end(4)
        .margin_top(4)
        .margin_bottom(4)
        .focusable(true)
        .min_content_height(48)
        .max_content_height(172)
        .propagate_natural_height(true)
        .child(&rows)
        .build();
    scroll.update_property(&[gtk::accessible::Property::Label("Inspector shortcuts")]);

    // Changing the scroller's own frame would resize the popup on every Tab.
    let overlay = gtk::Overlay::new();
    overlay.set_child(Some(&scroll));
    let ring = gtk::Frame::builder()
        .accessible_role(gtk::AccessibleRole::Presentation)
        .can_target(false)
        .build();
    ring.add_css_class("komori-shortcuts-focus");
    scroll
        .bind_property("has-focus", &ring, "visible")
        .sync_create()
        .build();
    overlay.add_overlay(&ring);
    overlay
}

fn label(text: &str) -> gtk::Label {
    gtk::Label::builder()
        .label(text)
        .xalign(0.0)
        .wrap(true)
        .wrap_mode(gtk::pango::WrapMode::WordChar)
        .max_width_chars(24)
        .build()
}
