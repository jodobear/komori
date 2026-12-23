//! Inspector colors follow the desktop’s high contrast preference.
use gtk::{gdk, gio, glib, prelude::*};
use std::{cell::Cell, rc::Rc};

const HIGH_CONTRAST: &str = "high-contrast";

pub(super) fn attach_appearance(window: &gtk::ApplicationWindow) {
    let appearance = Cell::new(Appearance::new(window));
    window.connect_destroy(move |_| drop(appearance.take()));
}

pub(super) fn set_refusal(widget: impl AsRef<gtk::Widget>, refused: bool) {
    let widget = widget.as_ref();
    if refused {
        widget.add_css_class("refusal");
    } else {
        widget.remove_css_class("refusal");
    }
}

struct Appearance {
    palette: Rc<Palette>,
    theme: Option<(gtk::Settings, glib::SignalHandlerId)>,
    contrast: Option<(gio::Settings, glib::SignalHandlerId)>,
}

impl Appearance {
    fn new(window: &gtk::ApplicationWindow) -> Option<Self> {
        // GTK_THEME overrides the effective theme without updating GtkSettings.
        if std::env::var_os("GTK_THEME").is_some_and(|value| !value.is_empty()) {
            return None;
        }
        let display = WidgetExt::display(window);
        let theme = gtk::Settings::for_display(&display);
        let contrast = gio::SettingsSchemaSource::default()
            .and_then(|source| source.lookup("org.gnome.desktop.a11y.interface", true))
            .filter(|schema| schema.has_key(HIGH_CONTRAST))
            .map(|schema| gio::Settings::new_full(&schema, None::<&gio::SettingsBackend>, None));

        let provider = gtk::CssProvider::new();
        let invalid = Rc::new(Cell::new(false));
        let parse_id = provider.connect_parsing_error({
            let invalid = invalid.clone();
            move |_, _, error| {
                invalid.set(true);
                eprintln!("Unable to load inspector styling ({error}).");
            }
        });
        provider.load_from_string(include_str!("inspector.css"));
        provider.disconnect(parse_id);
        if invalid.get() {
            return None;
        }
        let palette = Rc::new(Palette {
            provider,
            display,
            installed: Cell::new(false),
        });

        let high_contrast = |settings: Option<&gio::Settings>| {
            settings.is_some_and(|settings| settings.boolean(HIGH_CONTRAST))
        };
        let theme_id = theme.connect_gtk_theme_name_notify({
            let palette = palette.clone();
            let contrast = contrast.clone();
            move |theme| palette.update(theme, high_contrast(contrast.as_ref()))
        });
        let contrast = contrast.map(|settings| {
            let palette = palette.clone();
            let theme = theme.clone();
            let id = settings.connect_changed(Some(HIGH_CONTRAST), move |settings, key| {
                palette.update(&theme, settings.boolean(key));
            });
            (settings, id)
        });

        // GSettings emits changes for keys read after the handler connects.
        palette.update(
            &theme,
            high_contrast(contrast.as_ref().map(|(settings, _)| settings)),
        );

        Some(Self {
            palette,
            theme: Some((theme, theme_id)),
            contrast,
        })
    }
}

impl Drop for Appearance {
    fn drop(&mut self) {
        // Disconnect both signals before releasing the display provider.
        if let Some((theme, id)) = self.theme.take() {
            theme.disconnect(id);
        }
        if let Some((settings, id)) = self.contrast.take() {
            settings.disconnect(id);
        }
        self.palette.set_installed(false);
    }
}

struct Palette {
    provider: gtk::CssProvider,
    display: gdk::Display,
    installed: Cell<bool>,
}

impl Palette {
    fn update(&self, theme: &gtk::Settings, high_contrast: bool) {
        let theme_high_contrast = theme
            .gtk_theme_name()
            .is_some_and(|name| name.starts_with("HighContrast") || name.starts_with("Adwaita-hc"));
        self.set_installed(!(high_contrast || theme_high_contrast));
    }

    fn set_installed(&self, install: bool) {
        if self.installed.replace(install) == install {
            return;
        }
        if install {
            gtk::style_context_add_provider_for_display(
                &self.display,
                &self.provider,
                gtk::STYLE_PROVIDER_PRIORITY_APPLICATION,
            );
        } else {
            gtk::style_context_remove_provider_for_display(&self.display, &self.provider);
        }
    }
}
