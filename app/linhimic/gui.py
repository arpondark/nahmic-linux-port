"""GTK 4 control panel."""
import os
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from . import cli, core  # noqa: E402

EFFECTS = [
    ("surround", "Virtual Surround", "Places sound around you on headphones or speakers"),
    ("loudness", "Smart Loudness", "Raises quiet sounds and tames loud ones"),
    ("voice", "Voice Clarity", "Brings dialogue forward"),
    ("bass", "Bass Boost", "Adds weight to low frequencies"),
    ("treble", "Treble Enhancer", "Adds air and detail"),
]
OUTPUT_NAMES = ["Detect automatically", "Headphones", "External speakers", "Laptop speakers"]
KIND_NAMES = {"headphones": "headphones", "speakers": "external speakers", "internal": "laptop speakers"}
BAND_NAMES = ["31 Hz", "62", "125", "250", "500", "1 kHz", "2k", "4k", "8k", "16k"]

CSS = b"""
.card { padding: 12px 16px; border-radius: 10px; background: alpha(currentColor, 0.05); }
.card.off scale { opacity: 0.45; }
.effect { font-weight: 600; }
.hint { opacity: 0.7; font-size: 0.9em; }
.value { font-feature-settings: "tnum"; }
.profiles button { padding: 8px 6px; }
"""


def box(vertical=True, spacing=12, **kw):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing, **kw)


def label(text, *classes, **kw):
    w = Gtk.Label(label=text, xalign=0, **kw)
    for c in classes:
        w.add_css_class(c)
    return w


def named(widget, text):
    """Give a control without a text label a name for screen readers."""
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Linhimic", default_width=780, default_height=760)
        self.state = core.load_state()
        self.loading = False
        self.pending = 0

        self.power = named(Gtk.Switch(valign=Gtk.Align.CENTER, tooltip_text="Turn all processing on or off"), "All processing")
        self.power.connect("notify::active", lambda w, _: self.change(lambda s: s.update(power=w.get_active())))
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, vexpand=True)
        for name, title, page in (("audio", "Audio", self.audio_page()), ("eq", "Equalizer", self.eq_page()),
                                  ("mic", "Microphone", self.mic_page()), ("device", "Device", self.device_page())):
            scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=page)
            self.stack.add_titled(scroll, name, title)
        head = Gtk.HeaderBar(title_widget=Gtk.StackSwitcher(stack=self.stack))
        head.pack_start(self.power)
        self.set_titlebar(head)

        self.status = label("", "hint", margin_start=20, margin_end=20, margin_top=8, margin_bottom=8, wrap=True)
        outer = box(spacing=0)
        outer.append(self.stack)
        outer.append(Gtk.Separator())
        outer.append(self.status)
        self.set_child(outer)
        self.show_state()
        self.tick()
        self.timer = GLib.timeout_add(1000, self.tick)
        self.connect("close-request", self.closing)

    # -- saving ----------------------------------------------------------
    def closing(self, *_):
        GLib.source_remove(self.timer)
        if self.pending:
            self.flush()
        return False

    def change(self, edit):
        """Apply edit(state) and save shortly after, so dragging stays smooth."""
        if self.loading:
            return
        edit(self.state)
        if not self.pending:
            self.pending = GLib.timeout_add(60, self.flush)
        self.dim()

    def flush(self):
        self.pending = 0
        try:
            core.save_state(self.state)
        except OSError as e:
            self.status.set_text(f"Settings could not be saved: {e}")
        return GLib.SOURCE_REMOVE

    @property
    def profile(self):
        return self.state["profiles"][self.state["profile"]]

    # -- building blocks -------------------------------------------------
    def page(self):
        return box(spacing=12, margin_top=18, margin_bottom=18, margin_start=20, margin_end=20)

    def scale(self, lo, hi, step, fmt, changed, name):
        w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, lo, hi, step)
        w.set_hexpand(True)
        named(w, name)
        value = label("", "value", width_chars=7)
        value.set_xalign(1)

        def on(s):
            value.set_text(fmt(s.get_value()))
            changed(s.get_value())
        w.connect("value-changed", on)
        w.refresh = lambda v: (w.set_value(v), value.set_text(fmt(v)))
        if lo < 0 < hi:
            w.add_mark(0, Gtk.PositionType.BOTTOM, None)
        row = box(False, 8)
        row.append(w)
        row.append(value)
        return w, row

    def switch_row(self, title, hint, changed):
        sw = named(Gtk.Switch(valign=Gtk.Align.CENTER), title)
        sw.connect("notify::active", lambda w, _: changed(w.get_active()))
        text = box(spacing=2, hexpand=True)
        text.append(label(title, "effect"))
        text.append(label(hint, "hint", wrap=True))
        row = box(False, 12)
        row.append(text)
        row.append(sw)
        return sw, row

    # -- pages -----------------------------------------------------------
    def audio_page(self):
        page = self.page()
        bar = box(False, 0, homogeneous=True)
        bar.add_css_class("linked")
        bar.add_css_class("profiles")
        self.profile_buttons, first = {}, None
        for name in core.PROFILES:
            b = Gtk.ToggleButton(label=name, group=first)
            first = first or b
            b.connect("toggled", self.pick_profile, name)
            self.profile_buttons[name] = b
            bar.append(b)
        page.append(bar)

        self.effects = {}
        for key, title, hint in EFFECTS:
            field = cli.EFFECTS[key]
            card = box(spacing=6)
            card.add_css_class("card")
            sw, row = self.switch_row(title, hint, lambda on, k=key: self.change(lambda s: self.profile[k].update(on=on)))
            card.append(row)
            if field == "db":
                w, line = self.scale(-12, 12, 1, lambda v: f"{v:+.0f} dB",
                                     lambda v, k=key: self.change(lambda s: self.profile[k].update(db=round(v, 1))), title + " amount")
            else:
                w, line = self.scale(0, 100, 5, lambda v: f"{v:.0f} %",
                                     lambda v, k=key, f=field: self.change(lambda s: self.profile[k].update({f: v / 100})), title + " amount")
            card.append(line)
            if key == "surround":
                self.reverb = Gtk.CheckButton(label="Room reverb")
                self.reverb.connect("toggled", lambda w: self.change(lambda s: self.profile["surround"].update(reverb=w.get_active())))
                card.append(self.reverb)
            self.effects[key] = (card, sw, w)
            page.append(card)

        card = box(spacing=6)
        card.add_css_class("card")
        card.append(label("Volume Boost", "effect"))
        self.boost, line = self.scale(0, 6, 1, lambda v: f"{v:+.0f} dB",
                                      lambda v: self.change(lambda s: self.profile.update(boost_db=v)), "Volume Boost")
        card.append(line)
        page.append(card)
        reset = Gtk.Button(label="Restore this profile", halign=Gtk.Align.START)
        reset.connect("clicked", self.reset_profile)
        page.append(reset)
        return page

    def eq_page(self):
        page = self.page()
        self.eq_on, row = self.switch_row("Equalizer", "Ten bands, saved separately for each profile",
                                          lambda on: self.change(lambda s: self.profile["eq"].update(on=on)))
        page.append(row)
        self.eq_names = ["Custom"] + list(core.EQ_PRESETS)
        self.eq_pick = named(Gtk.DropDown.new_from_strings(self.eq_names), "Equalizer preset")
        self.eq_pick.connect("notify::selected", self.pick_eq)
        line = box(False, 12)
        line.append(label("Preset"))
        line.append(self.eq_pick)
        page.append(line)
        grid = box(False, 0, homogeneous=True, vexpand=True)
        grid.add_css_class("card")
        self.bands = []
        for i, name in enumerate(BAND_NAMES):
            col = box(spacing=6)
            value = Gtk.Label(label="0")
            value.add_css_class("value")
            w = Gtk.Scale.new_with_range(Gtk.Orientation.VERTICAL, -12, 12, 1)
            w.set_inverted(True)
            w.set_vexpand(True)
            w.set_size_request(-1, 260)
            w.set_halign(Gtk.Align.CENTER)
            w.add_mark(0, Gtk.PositionType.RIGHT, None)
            named(w, f"{name} band")
            w.connect("value-changed", self.band_moved, i, value)
            for x in (value, w, Gtk.Label(label=name)):
                col.append(x)
            self.bands.append((w, value))
            grid.append(col)
        page.append(grid)
        return page

    def mic_page(self):
        page = self.page()

        def edit(key, conv=lambda v: v):
            return lambda v: self.change(lambda s: s["mic"].update({key: conv(v)}))
        self.mic = {}
        for key, title, hint in (
                ("enabled", "Clean up my microphone", "Adds a \"Linhimic microphone\" and makes it the default input"),
                ("ns", "Static Noise Suppression", "Removes fans, hiss and hum"),
                ("stabilizer", "Voice Stabilizer", "Evens out loud and quiet speech"),
                ("gate", "Noise Gate", "Mutes the microphone while you are not speaking"),
                ("echo", "Echo Cancellation", "Stops your speakers from being heard by others. Not needed with headphones")):
            self.mic[key], row = self.switch_row(title, hint, edit(key))
            card = box(spacing=6)
            card.add_css_class("card")
            card.append(row)
            slider = {"ns": (0, 40, 1, "{:.0f} dB", "floor", -1), "stabilizer": (0, 100, 5, "{:.0f} %", "level", 100),
                      "gate": (-60, -10, 1, "{:.0f} dB", "gate_db", 1)}.get(key)
            if slider:
                lo, hi, step, fmt, field, div = slider
                w, line = self.scale(lo, hi, step, fmt.format, edit(field, lambda v, d=div: v / d), title + " amount")
                self.mic[field] = (w, div)
                card.append(line)
            page.append(card)
        card = box(spacing=6)
        card.add_css_class("card")
        card.append(label("Microphone Gain", "effect"))
        w, line = self.scale(-12, 24, 1, "{:+.0f} dB".format, edit("gain"), "Microphone Gain")
        self.mic["gain"] = (w, 1)
        card.append(line)
        page.append(card)
        return page

    def device_page(self):
        page = self.page()
        card = box(spacing=8)
        card.add_css_class("card")
        card.append(label("What you listen on", "effect"))
        self.device = label("", "hint", wrap=True)
        card.append(self.device)
        self.output = named(Gtk.DropDown.new_from_strings(OUTPUT_NAMES), "What you listen on")
        self.output.set_halign(Gtk.Align.START)
        self.output.connect("notify::selected", lambda w, _: self.change(lambda s: s.update(output=core.OUTPUTS[w.get_selected()])))
        card.append(self.output)
        card.append(label("To use another sound card, choose it in your system's sound settings. Linhimic follows it.", "hint", wrap=True))
        page.append(card)

        card = box(spacing=8)
        card.add_css_class("card")
        self.corr, row = self.switch_row("Speaker correction", "Fixes the tone of your laptop's own speakers, using a filter made for that model",
                                         lambda on: self.change(lambda s: s.update(correction=on)))
        card.append(row)
        self.corr_info = label("", "hint", wrap=True)
        card.append(self.corr_info)
        pick = Gtk.Button(label="Choose a filter (WAV)", halign=Gtk.Align.START)
        pick.connect("clicked", self.choose_filter)
        card.append(pick)
        page.append(card)

        card = box()
        card.add_css_class("card")
        self.wide, row = self.switch_row("7.1 for games and films", "Offers apps eight channels. Turn it on, then restart the game",
                                         lambda on: self.change(lambda s: s.update(surround71=on)))
        card.append(row)
        page.append(card)
        return page

    # -- actions ---------------------------------------------------------
    def pick_profile(self, button, name):
        if button.get_active() and not self.loading:
            self.change(lambda s: s.update(profile=name))
            self.show_state()

    def reset_profile(self, _):
        name = self.state["profile"]
        self.change(lambda s: s["profiles"].update({name: core.default_state()["profiles"][name]}))
        self.show_state()

    def pick_eq(self, w, _):
        i = w.get_selected()
        if self.loading or not i:
            return
        bands = [float(x) for x in core.EQ_PRESETS[self.eq_names[i]]]
        self.change(lambda s: self.profile.update(eq={"on": True, "bands": bands}))
        self.show_state()

    def band_moved(self, w, i, value):
        v = round(w.get_value())
        value.set_text(f"{v:+d}" if v else "0")
        if self.loading:
            return
        self.change(lambda s: self.profile["eq"]["bands"].__setitem__(i, float(v)))
        self.match_preset()

    def match_preset(self):
        bands = self.profile["eq"]["bands"]
        i = next((n for n, name in enumerate(self.eq_names) if n and list(map(float, core.EQ_PRESETS[name])) == bands), 0)
        was, self.loading = self.loading, True
        self.eq_pick.set_selected(i)
        self.loading = was

    def choose_filter(self, _):
        f = Gtk.FileFilter()
        f.set_name("WAV audio")
        f.add_pattern("*.wav")
        self.chooser = Gtk.FileChooserNative(title="Choose a correction filter", transient_for=self, modal=True,
                                             action=Gtk.FileChooserAction.OPEN)
        self.chooser.add_filter(f)
        self.chooser.connect("response", self.filter_chosen)
        self.chooser.show()

    def filter_chosen(self, dialog, response):
        if response != Gtk.ResponseType.ACCEPT:
            return
        try:
            cli.import_correction(dialog.get_file().get_path())
        except (OSError, ValueError, TypeError) as e:
            self.corr_info.set_text(f"That filter could not be used: {e}")
            return
        self.change(lambda s: s.update(correction=True))
        self.show_state()

    # -- display ---------------------------------------------------------
    def show_state(self):
        self.loading = True
        s, p = self.state, self.profile
        self.power.set_active(s["power"])
        self.profile_buttons[s["profile"]].set_active(True)
        for key, (_, sw, w) in self.effects.items():
            f = cli.EFFECTS[key]
            sw.set_active(p[key]["on"])
            w.refresh(p[key][f] * (1 if f == "db" else 100))
        self.reverb.set_active(p["surround"]["reverb"])
        self.boost.refresh(p["boost_db"])
        self.eq_on.set_active(p["eq"]["on"])
        for (w, value), v in zip(self.bands, p["eq"]["bands"]):
            w.set_value(v)
            value.set_text(f"{v:+.0f}" if v else "0")
        self.match_preset()
        for key, w in self.mic.items():
            if isinstance(w, tuple):
                w[0].refresh(s["mic"][key] * w[1])
            else:
                w.set_active(s["mic"][key])
        self.output.set_selected(core.OUTPUTS.index(s["output"]))
        self.corr.set_active(s["correction"])
        self.wide.set_active(s["surround71"])
        self.loading = False
        self.dim()

    def dim(self):
        for key, (card, _, _) in self.effects.items():
            (card.remove_css_class if self.profile[key]["on"] else card.add_css_class)("off")

    def tick(self):
        st = core.read_status()
        if not st:
            self.status.set_text("The audio engine is not running. Starting it…")
            self.device.set_text("")
        else:
            kind = KIND_NAMES.get(st["kind"], st["kind"])
            self.device.set_text(f"{st['device_name']}, treated as {kind}" if st["device_name"] else "No sound card found")
            self.status.set_text(f"Playing through {st['device_name']}" if st["device_name"]
                                 else "No sound card found. Run “linhimic doctor” in a terminal for help.")
        if not os.path.exists(core.correction_file()):
            self.corr_info.set_text("No filter installed")
        elif st and not st["correction"]:
            self.corr_info.set_text("Filter installed. It is used only while the laptop's own speakers are playing")
        else:
            self.corr_info.set_text("Filter installed and in use" if st else "Filter installed")
        return GLib.SOURCE_CONTINUE


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="io.github.linhimic.Linhimic", flags=Gio.ApplicationFlags.DEFAULT_FLAGS
                         if hasattr(Gio.ApplicationFlags, "DEFAULT_FLAGS") else Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self):
        win = self.get_active_window()
        if not win:
            css = Gtk.CssProvider()
            css.load_from_data(CSS)
            win = Window(self)
            Gtk.StyleContext.add_provider_for_display(win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            Gtk.Window.set_default_icon_name("linhimic")
            cli.start_engine()
        win.present()


def main():
    return App().run(sys.argv[:1])
