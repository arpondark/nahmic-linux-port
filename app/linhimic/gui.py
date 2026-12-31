"""Thin GTK 4 entry point for the Linhimic control panel."""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk  # noqa: E402

from . import ui  # noqa: E402
from .ui.pages import MainWindow  # noqa: E402


class App(Gtk.Application):
    """GTK 4 application hosting the Linhimic control panel."""

    def __init__(self, backend=None):
        flags = getattr(Gio.ApplicationFlags, "DEFAULT_FLAGS", Gio.ApplicationFlags.FLAGS_NONE)
        super().__init__(application_id="io.github.linhimic.Linhimic", flags=flags)
        self._backend = backend

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            ui.register_fonts()
            if self._backend is None:
                from .backend import Backend
                self._backend = Backend()
            css = Gtk.CssProvider()
            css.load_from_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "style.css"))
            win = MainWindow(self, self._backend)
            Gtk.StyleContext.add_provider_for_display(
                win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            Gtk.Window.set_default_icon_name("linhimic")
        win.present()


def main():
    """Launch the Linhimic control panel."""
    ui.register_fonts()
    from .backend import Backend
    return App(Backend()).run(sys.argv[:1])
