"""Pages, popups, and main window layout for Linhimic."""
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .. import __version__  # noqa: E402
from . import art, widgets  # noqa: E402

REPO_URL = "https://github.com/arpondark/nahmic-linux-port"
ISSUES_URL = f"{REPO_URL}/issues"

PROFILES = ["Music", "Movie", "Communication", "Gaming", "Smart"]
MIC_PROFILES = ["Chat", "Conference"]
OUTPUT_KEYS = ["auto", "headphones", "speakers", "internal"]
OUTPUT_LABELS = ["Detect automatically", "Headphones", "External speakers", "Laptop speakers"]
BAND_LABELS = ["32Hz", "64Hz", "125Hz", "250Hz", "500Hz", "1kHz", "2kHz", "4kHz", "8kHz", "16kHz"]
NAV_ITEMS = [
    ("audio", "Audio"),
    ("microphone", "Microphone"),
    ("easy_surround", "Easy Surround"),
    ("sound_tracker", "Sound Tracker"),
    ("sound_sharing", "Sound Sharing"),
    ("settings", "Settings"),
]


def _box(vertical=True, spacing=0, **kw):
    orient = Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL
    return Gtk.Box(orientation=orient, spacing=spacing, **kw)


def _h_div():
    d = Gtk.Box()
    d.add_css_class("lh-divider-h")
    return d


def _v_div():
    d = Gtk.Box()
    d.add_css_class("lh-divider-v")
    return d


def _tile_with_hex(body_widget, hex_toggle, sep_right=False, sep_bottom=False):
    """Wrap tile content in Gtk.Overlay placing the 34x38 HexToggle at (top=23, right=21)."""
    ov = Gtk.Overlay(hexpand=True, vexpand=True)
    if sep_right:
        ov.add_css_class("lh-tile-sep-r")
    if sep_bottom:
        ov.add_css_class("lh-tile-sep-b")
    ov.set_child(body_widget)
    hex_toggle.set_halign(Gtk.Align.END)
    hex_toggle.set_valign(Gtk.Align.START)
    hex_toggle.set_margin_top(23)
    hex_toggle.set_margin_end(21)
    ov.add_overlay(hex_toggle)
    return ov


def _open_url(win, url):
    if hasattr(Gtk, "UriLauncher"):
        Gtk.UriLauncher.new(url).launch(win, None, None, None)
    else:
        Gtk.show_uri(win, url, Gdk.CURRENT_TIME)


def _pick_wav(win, title, on_path):
    """Open a WAV file picker compatible with GTK 4.8 through 4.24."""
    filt = Gtk.FileFilter()
    filt.set_name("WAV audio (*.wav)")
    filt.add_pattern("*.wav")
    filt.add_pattern("*.WAV")
    if hasattr(Gtk, "FileDialog"):
        dlg = Gtk.FileDialog(title=title)
        store = Gio.ListStore.new(Gtk.FileFilter)
        store.append(filt)
        dlg.set_filters(store)

        def _done(d, res):
            try:
                f = d.open_finish(res)
                if f and f.get_path():
                    on_path(f.get_path())
            except GLib.Error:
                pass

        dlg.open(win, None, _done)
        win._active_file_dlg = dlg
        return

    chooser = Gtk.FileChooserNative(
        title=title, transient_for=win, modal=True, action=Gtk.FileChooserAction.OPEN
    )
    chooser.add_filter(filt)

    def _resp(d, resp):
        if resp == Gtk.ResponseType.ACCEPT and d.get_file():
            p = d.get_file().get_path()
            if p:
                on_path(p)
        win._active_file_dlg = None

    chooser.connect("response", _resp)
    win._active_file_dlg = chooser
    chooser.show()


def _icon_button(draw_fn, label_text, on_click, icon_w=24, icon_h=24, css_class="lh-btn-flat"):
    btn = Gtk.Button()
    btn.add_css_class(css_class)
    widgets.named(btn, label_text)
    box = _box(spacing=4, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
    area = Gtk.DrawingArea(content_width=icon_w, content_height=icon_h, halign=Gtk.Align.CENTER)
    area.set_draw_func(draw_fn)
    lbl = widgets.make_label(label_text, "lh-small", xalign=0.5)
    box.append(area)
    box.append(lbl)
    btn.set_child(box)
    btn.connect("clicked", lambda *_: on_click())
    return btn, area, lbl


def _centered_dropdown(model, label_text):
    """DropDown with centered selected text."""
    dd = widgets.named(Gtk.DropDown(model=model), label_text)
    factory = Gtk.SignalListItemFactory()

    def _setup(_f, item):
        lbl = Gtk.Label(xalign=0.5, ellipsize=Pango.EllipsizeMode.END)
        item.set_child(lbl)

    def _bind(_f, item):
        obj = item.get_item()
        item.get_child().set_text(obj.get_string() if obj else "")

    factory.connect("setup", _setup)
    factory.connect("bind", _bind)
    dd.set_factory(factory)
    return dd


class VolumePanel(Gtk.Box):
    """95px vertical device + mute + volume column."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8, hexpand=False)
        self.win = app_win
        self.add_css_class("lh-volume-col")
        self.set_size_request(95, -1)
        self._which = "output"
        self._kind = "headphones"
        self._muted = False

        self.dev_icon = Gtk.DrawingArea(content_width=38, content_height=34, halign=Gtk.Align.CENTER, margin_top=10)
        self.dev_icon.set_draw_func(lambda _a, cr, w, h: art.draw_device_icon(cr, w, h, self._kind, self._muted, self.win.is_light))

        self.dev_name = widgets.make_label("No device", "lh-device-name", xalign=0.5, wrap=True, ellipsize=True, lines=2)
        self.dev_name.set_justify(Gtk.Justification.CENTER)
        self.dev_name.set_max_width_chars(11)
        self.dev_name.set_size_request(82, 34)

        self.mute_btn = Gtk.Button(halign=Gtk.Align.CENTER)
        self.mute_btn.add_css_class("lh-mute-btn")
        widgets.named(self.mute_btn, "Mute", Gtk.AccessibleRole.TOGGLE_BUTTON)
        mbox = _box(spacing=2, halign=Gtk.Align.CENTER)
        self.mute_icon = Gtk.DrawingArea(content_width=24, content_height=22, halign=Gtk.Align.CENTER)
        self.mute_icon.set_draw_func(lambda _a, cr, w, h: art.draw_mute_icon(cr, w, h, self._muted, self.win.is_light))
        mbox.append(self.mute_icon)
        mbox.append(widgets.make_label("Mute", xalign=0.5))
        self.mute_btn.set_child(mbox)
        self.mute_btn.connect("clicked", self._toggle_mute)

        self.slider = widgets.VolumeSlider("Volume", self._on_slide)
        self.slider.set_halign(Gtk.Align.CENTER)

        for w in (self.dev_icon, self.dev_name, self.mute_btn, self.slider):
            self.append(w)

    def set_mode(self, which):
        self._which = which
        self.refresh_volume()

    def update_status(self, st):
        if self._which == "input":
            name = (st or {}).get("mic_name") or ""
            self._kind = "mic" if name else "none"
            self.dev_name.set_text(name or "No microphone")
            self.dev_name.set_tooltip_text(name or "No microphone")
        else:
            name = (st or {}).get("device_name") or ""
            self._kind = (st or {}).get("kind") or ("headphones" if name else "none")
            self.dev_name.set_text(name or "No device")
            self.dev_name.set_tooltip_text(name or "No device")
        self.dev_icon.queue_draw()

    def refresh_volume(self):
        which = self._which

        def _cb(vol, muted):
            if which != self._which or self.slider.dragging:
                return
            self._muted = bool(muted)
            self.slider.set_muted(self._muted)
            self.slider.set_value(vol, emit=False)
            (self.mute_btn.add_css_class if self._muted else self.mute_btn.remove_css_class)("muted")
            self.mute_icon.queue_draw()
            self.dev_icon.queue_draw()

        self.win.backend.get_volume(which, _cb)

    def _toggle_mute(self, *_):
        self._muted = not self._muted
        self.slider.set_muted(self._muted)
        (self.mute_btn.add_css_class if self._muted else self.mute_btn.remove_css_class)("muted")
        self.mute_icon.queue_draw()
        self.dev_icon.queue_draw()
        self.win.backend.set_mute(self._which, self._muted)

    def _on_slide(self, v):
        self.win.backend.set_volume(self._which, v)

    def set_light(self, light):
        self.slider.set_light(light)
        self.dev_icon.queue_draw()
        self.mute_icon.queue_draw()


class AudioPage(Gtk.Box):
    """Audio page: 2/3+1/3 Row 1 (280px), 1/3 each Row 2, profile tabs, Smart panel."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = app_win
        self._kind = "headphones"

        # Top header
        top = _box(vertical=False, spacing=12, margin_start=16, margin_end=16, margin_top=10, margin_bottom=10)
        self.power = widgets.HexToggle("Effects power", self._on_power, 34, 38)
        self.power_lbl = widgets.make_label("Effects ON", "lh-small", valign=Gtk.Align.CENTER)
        left_grp = _box(vertical=False, spacing=10, valign=Gtk.Align.CENTER)
        left_grp.append(self.power)
        left_grp.append(self.power_lbl)

        title = widgets.make_label("AUDIO", "lh-heading", xalign=0.5, hexpand=True, valign=Gtk.Align.CENTER)
        feedback = Gtk.Button(label="Give us your feedback", valign=Gtk.Align.CENTER)
        feedback.add_css_class("lh-link")
        feedback.connect("clicked", lambda *_: _open_url(self.win, ISSUES_URL))

        top.append(left_grp)
        top.append(title)
        top.append(feedback)
        self.append(top)

        # Profile tabs (no boxes, soft vertical gradient, 4px underline, active icon higher)
        tabs_row = _box(vertical=False, spacing=2, homogeneous=True)
        tabs_row.add_css_class("lh-tabs-row")
        self.tab_buttons = {}
        self.tab_icons = {}
        for name in PROFILES:
            btn = Gtk.Button()
            btn.add_css_class("lh-profile-tab")
            widgets.named(btn, f"{name} profile")
            inner = _box(spacing=3, halign=Gtk.Align.FILL, valign=Gtk.Align.CENTER, hexpand=True)
            ico = Gtk.DrawingArea(content_width=30, content_height=30, halign=Gtk.Align.CENTER)
            ico.set_draw_func(lambda _a, cr, w, h, n=name: art.draw_profile_icon(
                cr, w, h, n, self.win.state["profile"] == n, self.win.is_light
            ))
            lbl = widgets.make_label(name.upper(), xalign=0.5)
            inner.append(ico)
            inner.append(lbl)
            btn.set_child(inner)
            btn.connect("clicked", lambda _b, n=name: self._pick_profile(n))
            self.tab_buttons[name] = btn
            self.tab_icons[name] = ico
            tabs_row.append(btn)
        self.append(tabs_row)

        # Action bar (Equalizer / Try 44x50 / Reset)
        self.action_bar = Gtk.CenterBox(margin_start=20, margin_end=20, margin_top=10, margin_bottom=10)
        self.eq_btn, self.eq_ico, _ = _icon_button(
            lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "equalizer", True, self.win.is_light),
            "Equalizer",
            self.win.open_equalizer,
        )
        try_wrap = _box(spacing=4, halign=Gtk.Align.CENTER)
        self.try_btn = widgets.HexTryButton("Try audio profile", self._toggle_try, "play", 44, 50)
        try_wrap.append(self.try_btn)
        try_wrap.append(widgets.make_label("Try", "lh-small", xalign=0.5))

        self.reset_btn, self.reset_ico, _ = _icon_button(
            lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "reset", False, self.win.is_light),
            "Reset",
            self._reset_profile,
        )
        self.action_bar.set_start_widget(self.eq_btn)
        self.action_bar.set_center_widget(try_wrap)
        self.action_bar.set_end_widget(self.reset_btn)
        self.append(self.action_bar)
        self.append(_h_div())

        # Scrollable tile grid / Smart panel
        self.body_stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False, vexpand=True, hexpand=True)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        self.scroll.set_child(self._build_tiles())
        self.body_stack.add_named(self.scroll, "tiles")
        self.body_stack.add_named(self._build_smart_panel(), "smart")
        self.append(self.body_stack)

    def _build_tiles(self):
        grid = Gtk.Grid(column_homogeneous=True, hexpand=True)

        # Row 1 Left (2/3 = 602x280): Surround Sound
        sur = Gtk.Grid(column_homogeneous=True, hexpand=True, margin_start=8, margin_end=16, margin_top=8, margin_bottom=8)
        self.sur_art = Gtk.DrawingArea(hexpand=True, vexpand=True, valign=Gtk.Align.CENTER)
        self.sur_art.set_size_request(140, 264)
        self.sur_art.set_draw_func(lambda _a, cr, w, h: art.draw_surround_art(
            cr, w, h, self._kind, self.win.profile["surround"]["on"], self.win.is_light
        ))

        sur_right = _box(spacing=10, hexpand=True, valign=Gtk.Align.CENTER, margin_start=8)
        sur_title = widgets.make_label("SURROUND SOUND", "lh-tile-heading", margin_top=8, margin_end=44, wrap=True)
        sur_right.append(sur_title)
        self.sur_desc = widgets.make_label(
            "Make the sound come from all around you for a better immersion. "
            "No matter the quality of your audio device, our technology is made to provide you an amazing immersive audio experience.",
            "lh-muted",
            wrap=True,
        )
        pers_btn = Gtk.Button(halign=Gtk.Align.START, margin_top=2)
        pers_btn.add_css_class("lh-btn-outline")
        widgets.named(pers_btn, "Personalize Surround Sound")
        pbox = _box(vertical=False, spacing=8, valign=Gtk.Align.CENTER)
        self.pers_ico = Gtk.DrawingArea(content_width=18, content_height=18)
        self.pers_ico.set_draw_func(lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "headphones_sm", False, self.win.is_light))
        pbox.append(self.pers_ico)
        pbox.append(widgets.make_label("PERSONALIZE"))
        pers_btn.set_child(pbox)
        pers_btn.connect("clicked", lambda *_: self.win.open_personalize())
        self.pers_btn = pers_btn

        sur_sub = widgets.make_label("Customize Surround effect to your unique hearing.", "lh-muted", wrap=True)
        for w in (self.sur_desc, pers_btn, sur_sub):
            sur_right.append(w)
        sur.attach(self.sur_art, 0, 0, 1, 1)
        sur.attach(sur_right, 1, 0, 1, 1)

        self.sur_toggle = widgets.HexToggle("Surround Sound", self._toggle_surround, 34, 38)
        sur_tile = _tile_with_hex(sur, self.sur_toggle, sep_right=True, sep_bottom=True)
        sur_tile.set_size_request(-1, 280)
        grid.attach(sur_tile, 0, 0, 2, 1)

        # Row 1 Right (1/3 = 302x280): Volume Stabilizer
        vs = _box(spacing=10, margin_start=18, margin_end=18, margin_top=24, margin_bottom=16)
        vs_title = widgets.make_label("VOLUME\nSTABILIZER", "lh-tile-heading", xalign=0.5)
        vs_title.set_justify(Gtk.Justification.CENTER)
        self.vs_wave = Gtk.DrawingArea(content_width=80, content_height=60, halign=Gtk.Align.CENTER)
        self.vs_wave.set_draw_func(lambda _a, cr, w, h: art.draw_stabilizer_wave(
            cr, w, h, self.win.profile["loudness"]["on"], self.win.is_light
        ))
        self.night_btn = Gtk.Button(label="NIGHT OFF", halign=Gtk.Align.CENTER)
        self.night_btn.add_css_class("lh-btn-outline")
        widgets.named(self.night_btn, "Night Mode", Gtk.AccessibleRole.TOGGLE_BUTTON)
        self.night_btn.connect("clicked", self._toggle_night)
        self.vs_desc = widgets.make_label(
            "Volume is never inaudible or too loud. Night mode won't disturb people around you.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        )
        self.vs_desc.set_justify(Gtk.Justification.CENTER)
        for w in (vs_title, self.vs_wave, self.night_btn, self.vs_desc):
            vs.append(w)

        self.vs_toggle = widgets.HexToggle("Volume Stabilizer", self._toggle_vs, 34, 38)
        vs_tile = _tile_with_hex(vs, self.vs_toggle, sep_right=False, sep_bottom=True)
        vs_tile.set_size_request(-1, 280)
        grid.attach(vs_tile, 2, 0, 1, 1)

        # Row 2 (1/3 each = 302 px): VOICES / BASS / TREBLE
        self.fx_tiles = {}
        defs = [
            ("voice", "VOICES", "Make them faraway or present (dialogs, choirs, chat, etc.)"),
            ("bass", "BASS", "Make them punchy or lighter (explosions, engines, beats, bass guitars, etc.)"),
            ("treble", "TREBLE", "Make them faded or clearer (footsteps, whistles, cymbals, etc.)"),
        ]
        for idx, (key, heading, desc_txt) in enumerate(defs):
            tile = _box(spacing=10, margin_start=16, margin_end=16, margin_top=26, margin_bottom=24)
            tile.append(widgets.make_label(heading, "lh-tile-heading", xalign=0.5))

            num_row = _box(vertical=False, spacing=4, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, margin_top=8)
            num_lbl = widgets.make_label("0", "lh-big-db", xalign=0.5)
            unit_lbl = widgets.make_label("DB", "lh-db-unit", valign=Gtk.Align.END, margin_bottom=6)
            num_row.append(num_lbl)
            num_row.append(unit_lbl)

            slider = widgets.BarSlider(
                -12, 12, 1, 0, lambda v, k=key: self._slide_fx(k, v), f"{heading} dB", width=155, height=26
            )
            slider.set_halign(Gtk.Align.CENTER)
            desc = widgets.make_label(desc_txt, "lh-muted", xalign=0.5, wrap=True, margin_top=2)
            desc.set_justify(Gtk.Justification.CENTER)

            for w in (num_row, slider, desc):
                tile.append(w)

            tog = widgets.HexToggle(heading, lambda on, k=key: self._toggle_fx(k, on), 34, 38)
            wrapped = _tile_with_hex(tile, tog, sep_right=(idx < len(defs) - 1), sep_bottom=False)
            grid.attach(wrapped, idx, 1, 1, 1)
            self.fx_tiles[key] = (tog, num_lbl, slider, num_row, desc)

        return grid

    def _build_smart_panel(self):
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        wrap = _box(spacing=16, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, margin_top=16, margin_bottom=20)
        self.smart_icon = Gtk.DrawingArea(content_width=220, content_height=220, halign=Gtk.Align.CENTER)
        self.smart_icon.set_draw_func(lambda _a, cr, w, h: art.draw_smart_atom(cr, w, h, True, self.win.is_light))
        heading = widgets.make_label("SMART PROFILE", "lh-heading", xalign=0.5)
        desc = widgets.make_label(
            "Automatically analyzes your audio stream and chooses the best profile for Music, Movies, Communication, or Gaming.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        )
        desc.set_max_width_chars(56)
        desc.set_justify(Gtk.Justification.CENTER)
        self.smart_badge = widgets.make_label("Active profile: Detecting…", xalign=0.5, halign=Gtk.Align.CENTER)
        self.smart_badge.add_css_class("lh-smart-badge")
        for w in (self.smart_icon, heading, desc, self.smart_badge):
            wrap.append(w)
        scroll.set_child(wrap)
        return scroll

    def _on_power(self, on):
        self.win.change(lambda s: s.update(power=on))
        self.sync()

    def _pick_profile(self, name):
        self.win.stop_try()
        self.win.change(lambda s: s.update(profile=name))
        self.win.sync_all()

    def _reset_profile(self):
        self.win.stop_try()
        self.win.backend.reset_profile()
        self.win.sync_all()

    def _toggle_try(self):
        if self.win.try_playing:
            self.win.stop_try()
        else:
            self.win.start_try()

    def _toggle_surround(self, on):
        self.win.change(lambda s: self.win.profile["surround"].update(on=on))
        self.sur_art.queue_draw()

    def _toggle_vs(self, on):
        self.win.change(lambda s: self.win.profile["loudness"].update(on=on))
        self.vs_wave.queue_draw()
        self._apply_dimming()

    def _toggle_night(self, *_):
        night = not bool(self.win.profile["loudness"].get("night", False))
        self.win.change(lambda s: self.win.profile["loudness"].update(night=night))
        self.sync()

    def _toggle_fx(self, key, on):
        self.win.change(lambda s: self.win.profile[key].update(on=on))
        self._apply_dimming()

    def _slide_fx(self, key, val):
        self.win.change(lambda s: self.win.profile[key].update(db=float(round(val))))
        _, num_lbl, _, _, _ = self.fx_tiles[key]
        num_lbl.set_text(f"{int(round(val))}")

    def _apply_dimming(self):
        p = self.win.profile
        vs_on = p["loudness"]["on"]
        self.night_btn.set_sensitive(vs_on)
        for key, (tog, num_lbl, slider, num_row, desc) in self.fx_tiles.items():
            on = p[key]["on"]
            slider.set_sensitive(on)
            for w in (num_row, desc):
                (w.remove_css_class if on else w.add_css_class)("lh-dimmed")

    def update_status(self, st):
        self._kind = (st or {}).get("kind") or "headphones"
        smart_name = (st or {}).get("smart") or ""
        if smart_name:
            self.smart_badge.set_text(f"Currently picked: {smart_name}")
        elif st is None:
            self.smart_badge.set_text("Audio engine not running")
        else:
            self.smart_badge.set_text("Analyzing audio…")
        self.sur_art.queue_draw()

    def sync(self):
        s = self.win.state
        p = self.win.profile
        is_smart = s["profile"] == "Smart"

        self.power.set_active(s["power"], emit=False)
        self.power_lbl.set_text("Effects ON" if s["power"] else "Effects OFF")

        for name, btn in self.tab_buttons.items():
            active = s["profile"] == name
            (btn.add_css_class if active else btn.remove_css_class)("active")
            ico = self.tab_icons[name]
            ico.set_margin_top(0 if active else 5)
            ico.set_margin_bottom(5 if active else 0)
            ico.queue_draw()

        self.eq_btn.set_sensitive(not is_smart)
        self.reset_btn.set_sensitive(not is_smart)
        self.body_stack.set_visible_child_name("smart" if is_smart else "tiles")

        if not is_smart:
            self.sur_toggle.set_active(p["surround"]["on"], emit=False)
            self.sur_art.queue_draw()
            self.vs_toggle.set_active(p["loudness"]["on"], emit=False)
            night = bool(p["loudness"].get("night", False))
            self.night_btn.set_label("NIGHT ON" if night else "NIGHT OFF")
            (self.night_btn.add_css_class if night else self.night_btn.remove_css_class)("active")
            self.vs_wave.queue_draw()

            for key, (tog, num_lbl, slider, _, _) in self.fx_tiles.items():
                tog.set_active(p[key]["on"], emit=False)
                db = int(round(p[key]["db"]))
                num_lbl.set_text(f"{db}")
                if not slider.dragging:
                    slider.set_value(db, emit=False)
            self._apply_dimming()

    def set_light(self, light):
        self.power.set_light(light)
        self.try_btn.set_light(light)
        self.sur_toggle.set_light(light)
        self.vs_toggle.set_light(light)
        for ico in self.tab_icons.values():
            ico.queue_draw()
        for tog, _, slider, _, _ in self.fx_tiles.values():
            tog.set_light(light)
            slider.set_light(light)
        for area in (self.eq_ico, self.reset_ico, self.sur_art, self.pers_ico, self.vs_wave, self.smart_icon):
            area.queue_draw()


class MicrophonePage(Gtk.Box):
    """Microphone page: 2/3+1/3 Row 1 (280px), 1/3+2/3 Row 2."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = app_win
        self._mic_level = 0.0

        top = _box(vertical=False, spacing=12, margin_start=16, margin_end=16, margin_top=10, margin_bottom=10)
        self.power = widgets.HexToggle("Microphone effects", self._on_power, 34, 38)
        self.power_lbl = widgets.make_label("Effects ON", "lh-small", valign=Gtk.Align.CENTER)
        left_grp = _box(vertical=False, spacing=10, valign=Gtk.Align.CENTER)
        left_grp.append(self.power)
        left_grp.append(self.power_lbl)
        title = widgets.make_label("MICROPHONE", "lh-heading", xalign=0.5, hexpand=True, valign=Gtk.Align.CENTER)
        spacer = _box()
        spacer.set_size_request(100, -1)
        top.append(left_grp)
        top.append(title)
        top.append(spacer)
        self.append(top)

        tabs_row = _box(vertical=False, spacing=4, homogeneous=True)
        tabs_row.add_css_class("lh-tabs-row")
        self.tab_buttons = {}
        self.tab_icons = {}
        for name in MIC_PROFILES:
            btn = Gtk.Button()
            btn.add_css_class("lh-profile-tab")
            widgets.named(btn, f"{name} microphone profile")
            inner = _box(spacing=3, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            ico = Gtk.DrawingArea(content_width=30, content_height=30, halign=Gtk.Align.CENTER)
            ico.set_draw_func(lambda _a, cr, w, h, n=name: art.draw_profile_icon(
                cr, w, h, n, self.win.state["mic"]["profile"] == n, self.win.is_light
            ))
            inner.append(ico)
            inner.append(widgets.make_label(name.upper(), xalign=0.5))
            btn.set_child(inner)
            btn.connect("clicked", lambda _b, n=name: self._pick_profile(n))
            self.tab_buttons[name] = btn
            self.tab_icons[name] = ico
            tabs_row.append(btn)
        self.append(tabs_row)

        action = Gtk.CenterBox(margin_start=20, margin_end=20, margin_top=10, margin_bottom=6)
        try_box = _box(spacing=4, halign=Gtk.Align.CENTER)
        try_row = _box(vertical=False, spacing=10, halign=Gtk.Align.CENTER)
        self.try_btn = widgets.HexTryButton("Try microphone", self._toggle_try, "mic", 44, 50)
        try_row.append(self.try_btn)
        try_row.append(widgets.make_label("Try", "lh-small", valign=Gtk.Align.CENTER))
        self.level_line = Gtk.DrawingArea(content_width=245, content_height=34, halign=Gtk.Align.CENTER)
        self.level_line.set_draw_func(lambda _a, cr, w, h: art.draw_mic_level_line(
            cr, w, h, self._mic_level, self.win.mic_testing, self.win.is_light
        ))
        try_box.append(try_row)
        try_box.append(self.level_line)

        reset_btn, self.reset_ico, _ = _icon_button(
            lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "reset", False, self.win.is_light),
            "Reset",
            self._reset_mic,
        )
        action.set_center_widget(try_box)
        action.set_end_widget(reset_btn)
        self.append(action)
        self.append(_h_div())

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        grid = Gtk.Grid(column_homogeneous=True, hexpand=True)

        # Row 1 Left (2/3 = 602x280): Static Noise Suppression
        sns = _box(spacing=8, margin_start=28, margin_end=28, margin_top=24, margin_bottom=14)
        sns_title = widgets.make_label("STATIC NOISE\nSUPPRESSION", "lh-tile-heading", xalign=0.5)
        sns_title.set_justify(Gtk.Justification.CENTER)
        self.sns_art = Gtk.DrawingArea(content_width=80, content_height=60, halign=Gtk.Align.CENTER)
        self.sns_art.set_draw_func(lambda _a, cr, w, h: art.draw_sns_art(
            cr, w, h, self.win.mic_profile["ns"], self.win.is_light
        ))
        env_lbl = widgets.make_label("Your current environment is:", "lh-small", xalign=0.5)
        sld_row = _box(vertical=False, spacing=8, halign=Gtk.Align.CENTER)
        sld_row.append(widgets.make_label("Quiet", "lh-muted", valign=Gtk.Align.CENTER))
        self.floor_slider = widgets.BarSlider(0, 40, 1, 30, lambda v: self._edit_mic("floor", -float(v)),
                                              "Noise suppression strength", center_fill=True, width=155, height=26)
        sld_row.append(self.floor_slider)
        sld_row.append(widgets.make_label("Noisy", "lh-muted", valign=Gtk.Align.CENTER))
        sns_desc = widgets.make_label(
            "Improve communication clarity and quality by removing static noises like the ones coming from your computer's fans.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        )
        sns_desc.set_max_width_chars(38)
        sns_desc.set_justify(Gtk.Justification.CENTER)
        for w in (sns_title, self.sns_art, env_lbl, sld_row, sns_desc):
            sns.append(w)
        self.sns_toggle = widgets.HexToggle("Static Noise Suppression", lambda on: self._edit_mic("ns", on), 34, 38)
        sns_tile = _tile_with_hex(sns, self.sns_toggle, sep_right=True, sep_bottom=True)
        sns_tile.set_size_request(-1, 280)
        grid.attach(sns_tile, 0, 0, 2, 1)

        # Row 1 Right (1/3 = 302x280): Echo Cancellation
        echo = _box(spacing=12, margin_start=20, margin_end=20, margin_top=24, margin_bottom=14)
        echo_title = widgets.make_label("ECHO\nCANCELLATION", "lh-tile-heading", xalign=0.5)
        echo_title.set_justify(Gtk.Justification.CENTER)
        self.echo_art = Gtk.DrawingArea(content_width=80, content_height=60, halign=Gtk.Align.CENTER, margin_top=14)
        self.echo_art.set_draw_func(lambda _a, cr, w, h: art.draw_echo_art(
            cr, w, h, self.win.mic_profile["echo"], self.win.is_light
        ))
        echo_desc = widgets.make_label(
            "Prevent recording sounds coming from the speakers (AEC). For built-in and analog microphones only.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
            margin_top=8,
        )
        echo_desc.set_justify(Gtk.Justification.CENTER)
        for w in (echo_title, self.echo_art, echo_desc):
            echo.append(w)
        self.echo_toggle = widgets.HexToggle("Echo Cancellation", lambda on: self._edit_mic("echo", on), 34, 38)
        echo_tile = _tile_with_hex(echo, self.echo_toggle, sep_right=False, sep_bottom=True)
        echo_tile.set_size_request(-1, 280)
        grid.attach(echo_tile, 2, 0, 1, 1)

        # Row 2 Left (1/3 = 302): Lateral Sound Cancellation
        lat = _box(spacing=12, margin_start=20, margin_end=20, margin_top=24, margin_bottom=20)
        lat_title = widgets.make_label("LATERAL SOUND\nCANCELLATION", "lh-tile-heading", xalign=0.5)
        lat_title.set_justify(Gtk.Justification.CENTER)
        lat_title.add_css_class("lh-dimmed")
        self.lat_art = Gtk.DrawingArea(content_width=80, content_height=60, halign=Gtk.Align.CENTER, margin_top=12)
        self.lat_art.set_draw_func(lambda _a, cr, w, h: art.draw_lateral_art(cr, w, h, self.win.is_light))
        lat_note = widgets.make_label("Not available on Linux yet", "lh-muted", xalign=0.5, wrap=True)
        lat_note.add_css_class("lh-dimmed")
        for w in (lat_title, self.lat_art, lat_note):
            lat.append(w)
        self.lat_toggle = widgets.HexToggle("Lateral Sound Cancellation", lambda *_: None, 34, 38)
        self.lat_toggle.set_sensitive(False)
        lat_tile = _tile_with_hex(lat, self.lat_toggle, sep_right=True, sep_bottom=False)
        grid.attach(lat_tile, 0, 1, 1, 1)

        # Row 2 Right (2/3 = 602): Voice Stabilizer
        vs = _box(spacing=14, margin_start=28, margin_end=28, margin_top=24, margin_bottom=20)
        vs.append(widgets.make_label("VOICE STABILIZER", "lh-tile-heading", xalign=0.5))
        self.vs_art = Gtk.DrawingArea(content_width=80, content_height=60, halign=Gtk.Align.CENTER, margin_top=18)
        self.vs_art.set_draw_func(lambda _a, cr, w, h: art.draw_stabilizer_wave(
            cr, w, h, self.win.mic_profile["stabilizer"], self.win.is_light
        ))
        vs_desc = widgets.make_label("Evens out loud and quiet speech.", "lh-muted", xalign=0.5, wrap=True)
        for w in (self.vs_art, vs_desc):
            vs.append(w)
        self.vs_toggle = widgets.HexToggle("Voice Stabilizer", lambda on: self._edit_mic("stabilizer", on), 34, 38)
        vs_tile = _tile_with_hex(vs, self.vs_toggle, sep_right=False, sep_bottom=False)
        grid.attach(vs_tile, 1, 1, 2, 1)

        scroll.set_child(grid)
        self.append(scroll)

    def _on_power(self, on):
        self.win.change(lambda s: s["mic"].update(enabled=on))
        self.sync()

    def _pick_profile(self, name):
        self.win.stop_mic_test()
        self.win.change(lambda s: s["mic"].update(profile=name))
        self.win.sync_all()

    def _edit_mic(self, key, val):
        self.win.change(lambda s: self.win.mic_profile.update({key: val}))
        self.sns_art.queue_draw()
        self.echo_art.queue_draw()
        self.vs_art.queue_draw()
        self.floor_slider.set_sensitive(self.win.mic_profile["ns"])

    def _toggle_try(self):
        if self.win.mic_testing:
            self.win.stop_mic_test()
        else:
            self.win.start_mic_test()

    def _reset_mic(self):
        self.win.stop_mic_test()
        self.win.backend.reset_mic()
        self.win.sync_all()

    def set_level(self, level):
        self._mic_level = float(level)
        self.level_line.queue_draw()

    def sync(self):
        m = self.win.state["mic"]
        mp = self.win.mic_profile
        self.power.set_active(m["enabled"], emit=False)
        self.power_lbl.set_text("Effects ON" if m["enabled"] else "Effects OFF")
        for name, btn in self.tab_buttons.items():
            active = m["profile"] == name
            (btn.add_css_class if active else btn.remove_css_class)("active")
            ico = self.tab_icons[name]
            ico.set_margin_top(0 if active else 5)
            ico.set_margin_bottom(5 if active else 0)
            ico.queue_draw()
        self.sns_toggle.set_active(mp["ns"], emit=False)
        if not self.floor_slider.dragging:
            self.floor_slider.set_value(-mp["floor"], emit=False)
        self.floor_slider.set_sensitive(mp["ns"])
        self.echo_toggle.set_active(mp["echo"], emit=False)
        self.vs_toggle.set_active(mp["stabilizer"], emit=False)
        for a in (self.sns_art, self.echo_art, self.vs_art, self.level_line):
            a.queue_draw()

    def set_light(self, light):
        for w in (self.power, self.try_btn, self.sns_toggle, self.echo_toggle, self.lat_toggle, self.vs_toggle, self.floor_slider):
            w.set_light(light)
        for ico in self.tab_icons.values():
            ico.queue_draw()
        for a in (self.reset_ico, self.level_line, self.sns_art, self.echo_art, self.lat_art, self.vs_art):
            a.queue_draw()


class EasySurroundPage(Gtk.Box):
    """Easy Surround page: 340px left column at 1200w, room diagram, Adjust button, dimming when off."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = app_win
        self._devices = []

        top = _box(vertical=False, spacing=12, margin_start=16, margin_end=16, margin_top=10, margin_bottom=10)
        self.power = widgets.HexToggle("Easy Surround", self._on_power, 34, 38)
        self.power_lbl = widgets.make_label("OFF", "lh-small", valign=Gtk.Align.CENTER)
        left_grp = _box(vertical=False, spacing=10, valign=Gtk.Align.CENTER)
        left_grp.append(self.power)
        left_grp.append(self.power_lbl)
        title = widgets.make_label("EASY SURROUND", "lh-heading", xalign=0.5, hexpand=True, valign=Gtk.Align.CENTER)
        spacer = _box()
        spacer.set_size_request(100, -1)
        top.append(left_grp)
        top.append(title)
        top.append(spacer)
        self.append(top)
        self.append(_h_div())

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        # 8-column homogeneous grid: 3/8 (~339px at 1200w) left, 5/8 (~565px) right; shrinks cleanly at 900w!
        self.body_grid = Gtk.Grid(column_homogeneous=True, hexpand=True)

        # Left column
        left = _box(spacing=16, margin_start=16, margin_end=24, margin_top=22, margin_bottom=20)
        left.add_css_class("lh-tile-sep-r")
        for txt in (
            "Easy Surround creates a realistic immersive audio experience with multiple speakers placed around you.",
            "It works best with 5.1 and 7.1 audio formats and with Bluetooth 5.0.",
            "Easy Surround provides you an incredible audio experience when playing Games or watching Movies.",
        ):
            lbl = widgets.make_label(txt, "lh-muted", wrap=True)
            lbl.set_max_width_chars(34)
            left.append(lbl)

        read_more = Gtk.Button(label="Read More", halign=Gtk.Align.START)
        read_more.add_css_class("lh-btn-outline")
        read_more.connect("clicked", lambda *_: self.win.open_easy_info())
        setup_btn = Gtk.Button(label="Setup", halign=Gtk.Align.START)
        setup_btn.add_css_class("lh-btn-outline")
        setup_btn.connect("clicked", lambda *_: self.rear_dd.grab_focus())
        left.append(read_more)
        left.append(setup_btn)

        # Right column
        right = _box(spacing=10, hexpand=True, margin_start=16, margin_end=16, margin_top=14, margin_bottom=18)
        self.try_btn = widgets.HexTryButton("Try surround", self._toggle_try, "play", 44, 50)
        self.try_btn.set_halign(Gtk.Align.CENTER)
        right.append(self.try_btn)

        ctrl_row = _box(vertical=False, spacing=20, halign=Gtk.Align.CENTER)
        fv_box = _box(spacing=4, halign=Gtk.Align.CENTER)
        fv_box.append(widgets.make_label("FRONT VOLUME", "lh-tile-heading", xalign=0.5))
        self.front_slider = widgets.BarSlider(
            -12, 0, 1, 0, lambda v: self.win.change(lambda s: s["easy_surround"].update(front_db=float(v))),
            "Front volume dB", center_fill=False, width=155, height=26
        )
        fv_box.append(self.front_slider)

        dl_box = _box(spacing=4, halign=Gtk.Align.CENTER)
        dl_box.append(widgets.make_label("DELAY", "lh-tile-heading", xalign=0.5))
        self.delay_slider = widgets.BarSlider(
            0, 300, 5, 0, self._on_delay, "Rear delay ms", center_fill=False, width=155, height=26
        )
        adj_row = _box(vertical=False, spacing=8, halign=Gtk.Align.CENTER, margin_top=2)
        self.adjust_btn = Gtk.Button(label="Adjust", halign=Gtk.Align.CENTER)
        self.adjust_btn.add_css_class("lh-btn-outline")
        self.adjust_btn.connect("clicked", self._on_adjust)
        self.delay_val_lbl = widgets.make_label("0 ms", "lh-small", valign=Gtk.Align.CENTER)
        adj_row.append(self.adjust_btn)
        adj_row.append(self.delay_val_lbl)
        dl_box.append(self.delay_slider)
        dl_box.append(adj_row)

        ctrl_row.append(fv_box)
        ctrl_row.append(dl_box)
        right.append(ctrl_row)

        # Front device (follows system)
        self.front_dev_lbl = widgets.make_label("Select Front Speaker", "lh-info-pill", xalign=0.5, halign=Gtk.Align.CENTER, ellipsize=True)
        self.front_dev_lbl.set_size_request(203, 36)
        right.append(self.front_dev_lbl)

        self.room_art = Gtk.DrawingArea(content_width=340, content_height=250, halign=Gtk.Align.CENTER)
        self.room_art.set_draw_func(lambda _a, cr, w, h: art.draw_room_diagram(
            cr, w, h, self.win.state["easy_surround"]["on"], self.win.is_light
        ))
        right.append(self.room_art)

        self.rear_model = Gtk.StringList.new(["Select Rear Speaker"])
        self.rear_dd = widgets.named(Gtk.DropDown(model=self.rear_model, halign=Gtk.Align.CENTER), "Rear speaker device")
        self.rear_dd.set_size_request(203, 36)
        self.rear_dd.connect("notify::selected", self._on_rear_selected)
        right.append(self.rear_dd)

        self.body_grid.attach(left, 0, 0, 3, 1)
        self.body_grid.attach(right, 3, 0, 5, 1)
        scroll.set_child(self.body_grid)
        self.append(scroll)

    def _on_power(self, on):
        self.win.change(lambda s: s["easy_surround"].update(on=on))
        self.sync()

    def _toggle_try(self):
        if self.win.try_playing:
            self.win.stop_try()
        else:
            self.win.start_surround_try()

    def _on_delay(self, v):
        ms = int(round(v))
        self.delay_val_lbl.set_text(f"{ms} ms")
        self.win.change(lambda s: s["easy_surround"].update(delay_ms=float(ms)))

    def _on_adjust(self, *_):
        self.delay_slider.grab_focus()
        self.delay_val_lbl.set_text(f"{int(round(self.delay_slider.get_value()))} ms")

    def _on_rear_selected(self, dd, _pspec):
        if self.win.syncing:
            return
        idx = dd.get_selected()
        name = "" if idx == 0 or idx - 1 >= len(self._devices) else self._devices[idx - 1]["name"]
        self.win.change(lambda s: s["easy_surround"].update(rear=name))

    def refresh_devices(self):
        def _cb(devs):
            self._devices = list(devs or [])
            was = self.win.syncing
            self.win.syncing = True
            items = ["Select Rear Speaker"] + [d.get("description") or d.get("name") or "Output" for d in self._devices]
            if items != [self.rear_model.get_string(i) for i in range(self.rear_model.get_n_items())]:   # keep an open menu open
                self.rear_model.splice(0, self.rear_model.get_n_items(), items)
            rear = self.win.state["easy_surround"]["rear"]
            idx = next((i + 1 for i, d in enumerate(self._devices) if d["name"] == rear), 0)
            self.rear_dd.set_selected(idx)
            self.win.syncing = was

        self.win.backend.devices(_cb)

    def update_status(self, st):
        dev = (st or {}).get("device_name") or "No output device"
        self.front_dev_lbl.set_text(f"Front: {dev}")
        self.front_dev_lbl.set_tooltip_text(dev)

    def sync(self):
        es = self.win.state["easy_surround"]
        on = es["on"]
        self.power.set_active(on, emit=False)
        self.power_lbl.set_text("ON" if on else "OFF")
        if not self.front_slider.dragging:
            self.front_slider.set_value(es["front_db"], emit=False)
        if not self.delay_slider.dragging:
            self.delay_slider.set_value(es["delay_ms"], emit=False)
        self.delay_val_lbl.set_text(f"{int(round(es['delay_ms']))} ms")
        for w in (self.front_slider, self.delay_slider, self.adjust_btn, self.rear_dd, self.try_btn):
            w.set_sensitive(on)
        (self.body_grid.remove_css_class if on else self.body_grid.add_css_class)("lh-dimmed")
        self.room_art.queue_draw()

    def set_light(self, light):
        for w in (self.power, self.try_btn, self.front_slider, self.delay_slider):
            w.set_light(light)
        self.room_art.queue_draw()


class SoundTrackerPage(Gtk.Box):
    """Sound Tracker: Engine OFF prompt or live directional radar."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = app_win
        self._sources = []
        self.stack = Gtk.Stack(vexpand=True, hexpand=True)

        off_box = _box(spacing=18, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        off_title = widgets.make_label("SOUND TRACKER ENGINE IS OFF", "lh-heading", xalign=0.5)
        off_body = widgets.make_label("Turn it on in the settings to enjoy the Sound Tracker", xalign=0.5, wrap=True)
        off_body.set_opacity(0.88)
        go_btn = Gtk.Button(label="Go to settings", halign=Gtk.Align.CENTER, margin_top=14)
        go_btn.add_css_class("lh-btn-outline")
        go_btn.connect("clicked", lambda *_: self.win.go_to("settings"))
        for w in (off_title, off_body, go_btn):
            off_box.append(w)

        on_box = _box(spacing=16, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        on_box.append(widgets.make_label("SOUND TRACKER", "lh-heading", xalign=0.5))
        self.radar = Gtk.DrawingArea(content_width=340, content_height=340, halign=Gtk.Align.CENTER)
        self.radar.set_draw_func(lambda _a, cr, w, h: art.draw_radar(cr, w, h, self._sources, self.win.is_light))
        on_box.append(self.radar)
        on_box.append(widgets.make_label("0° Front  •  Live directional audio radar", "lh-muted", xalign=0.5))

        self.stack.add_named(off_box, "off")
        self.stack.add_named(on_box, "on")
        self.append(self.stack)

    def set_sources(self, sources):
        self._sources = list(sources or [])
        self.radar.queue_draw()

    def sync(self):
        self.stack.set_visible_child_name("on" if self.win.state["tracker"] else "off")
        self.radar.queue_draw()

    def set_light(self, _light):
        self.radar.queue_draw()


class SoundSharingPage(Gtk.Box):
    """Sound Sharing Plus: 130px header, 105px hero w/ elliptical glow, darker lower page + hills, 840x283 panel."""

    def __init__(self, app_win):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.win = app_win
        self._devices = []
        self._vol1_muted = False
        self._vol2_muted = False

        # Upper header (95-110px) + divider
        top_wrap = _box(spacing=0)
        top_wrap.set_size_request(-1, 105)
        top = _box(vertical=False, spacing=12, margin_start=22, margin_end=22, margin_top=36, margin_bottom=16)
        self.power = widgets.HexToggle("Sound Sharing", self._on_power, 34, 38)
        self.power_lbl = widgets.make_label("OFF", "lh-small", valign=Gtk.Align.CENTER)
        lg = _box(vertical=False, spacing=10, valign=Gtk.Align.CENTER)
        lg.append(self.power)
        lg.append(self.power_lbl)
        title = widgets.make_label("SOUND SHARING PLUS", "lh-heading", xalign=0.5, hexpand=True, valign=Gtk.Align.CENTER)
        sp = _box()
        sp.set_size_request(100, -1)
        top.append(lg)
        top.append(title)
        top.append(sp)
        top_wrap.append(top)
        self.append(top_wrap)
        self.append(_h_div())

        # Hero band (~105px high, full-width elliptical glow)
        self.hero = Gtk.DrawingArea(hexpand=True, content_height=105)
        self.hero.set_size_request(-1, 105)
        self.hero.set_draw_func(lambda _a, cr, w, h: art.draw_sharing_hero(
            cr, w, h, self.win.state["sharing"]["on"], self.win.is_light
        ))
        self.append(self.hero)

        # Darker lower section with hills + scroll + centered 840x283 device panel
        lower_ov = Gtk.Overlay(vexpand=True, hexpand=True)
        lower_ov.add_css_class("lh-sharing-lower")

        self.hills = Gtk.DrawingArea(valign=Gtk.Align.END, hexpand=True, content_height=175)
        self.hills.set_can_target(False)
        self.hills.set_draw_func(lambda _a, cr, w, h: art.draw_sharing_hills(cr, w, h, self.win.is_light))
        lower_ov.set_child(self.hills)

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        lower = _box(spacing=14, margin_start=20, margin_end=20, margin_top=18, margin_bottom=16)

        lower.append(widgets.make_label(
            "Connect two headphones (Bluetooth, jack, USB) and listen to the same audio content.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        ))

        self.card = _box(spacing=12, halign=Gtk.Align.FILL, hexpand=True, margin_start=60, margin_end=60)
        self.card.add_css_class("lh-sharing-card")
        self.card.set_size_request(560, 276)
        self.card.append(widgets.make_label("CONNECT AND SELECT TWO HEADPHONES", "lh-tile-heading", xalign=0.5))

        row = _box(vertical=False, spacing=12, halign=Gtk.Align.CENTER)

        self.mute1_btn, self.mute1_ico, self.vol1 = self._make_vol_col("Device 1", 1)
        dev1_box = _box(spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.ico1 = Gtk.DrawingArea(content_width=116, content_height=112, halign=Gtk.Align.CENTER)
        self.ico1.set_draw_func(lambda _a, cr, w, h: art.draw_device_icon(cr, w, h, "headphones", False, self.win.is_light, thin=True))
        self.name1 = widgets.make_label("Device 1", "lh-tile-heading", xalign=0.5, wrap=True, ellipsize=True, lines=2)
        self.name1.set_justify(Gtk.Justification.CENTER)
        self.name1.set_max_width_chars(18)
        self.sel1_lbl = widgets.make_label("Current output", "lh-info-pill", "select-style", xalign=0.5, halign=Gtk.Align.CENTER)
        self.sel1_lbl.set_size_request(150, 34)
        for w in (self.ico1, self.name1, self.sel1_lbl):
            dev1_box.append(w)

        self.link_art = Gtk.DrawingArea(content_width=150, content_height=140, valign=Gtk.Align.END, hexpand=True)
        self.link_art.set_size_request(80, 140)
        self.link_art.set_draw_func(self._draw_link)

        dev2_box = _box(spacing=6, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.ico2 = Gtk.DrawingArea(content_width=116, content_height=112, halign=Gtk.Align.CENTER)
        self.ico2.set_draw_func(lambda _a, cr, w, h: art.draw_device_icon(cr, w, h, "headphones", False, self.win.is_light, thin=True))
        self.name2 = widgets.make_label("Device 2", "lh-tile-heading", xalign=0.5, wrap=True, ellipsize=True, lines=2)
        self.name2.set_justify(Gtk.Justification.CENTER)
        self.name2.set_max_width_chars(18)
        self.dev2_model = Gtk.StringList.new(["Select"])
        self.dev2_dd = _centered_dropdown(self.dev2_model, "Second headphone device")
        self.dev2_dd.add_css_class("lh-sharing-dd")
        self.dev2_dd.set_halign(Gtk.Align.CENTER)
        self.dev2_dd.set_size_request(150, 34)
        self.dev2_dd.connect("notify::selected", self._on_dev2_selected)
        for w in (self.ico2, self.name2, self.dev2_dd):
            dev2_box.append(w)

        self.mute2_btn, self.mute2_ico, self.vol2 = self._make_vol_col("Device 2", 2)

        lv = _box(spacing=6, halign=Gtk.Align.CENTER)
        lv.append(self.mute1_btn)
        lv.append(self.vol1)
        rv = _box(spacing=6, halign=Gtk.Align.CENTER)
        rv.append(self.mute2_btn)
        rv.append(self.vol2)

        for w in (lv, dev1_box, self.link_art, dev2_box, rv):
            row.append(w)
        self.card.append(row)
        lower.append(self.card)
        lower.append(widgets.make_label(
            "Please note that this feature is optimized for headphones only",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        ))
        scroll.set_child(lower)
        lower_ov.add_overlay(scroll)
        self.append(lower_ov)

    def _make_vol_col(self, label, idx):
        btn = Gtk.Button(halign=Gtk.Align.CENTER)
        btn.add_css_class("lh-mute-btn")
        widgets.named(btn, f"{label} mute", Gtk.AccessibleRole.TOGGLE_BUTTON)
        mb = _box(spacing=2, halign=Gtk.Align.CENTER)
        ico = Gtk.DrawingArea(content_width=24, content_height=20, halign=Gtk.Align.CENTER)
        ico.set_draw_func(lambda _a, cr, w, h, i=idx: art.draw_mute_icon(
            cr, w, h, self._vol1_muted if i == 1 else self._vol2_muted, self.win.is_light
        ))
        mb.append(ico)
        mb.append(widgets.make_label("Mute", xalign=0.5))
        btn.set_child(mb)
        btn.connect("clicked", lambda *_: self._toggle_mute(idx))
        sld = widgets.VolumeSlider(f"{label} volume", lambda v, i=idx: self._slide_vol(i, v), width=40, height=165)
        sld.set_vexpand(False)
        return btn, ico, sld

    def _draw_link(self, _a, cr, w, h):
        p = art.palette(self.win.is_light)
        on = self.win.state["sharing"]["on"]
        col = p["cyan"] if on else p["muted"]
        cr.save()
        cr.set_dash([5, 5])
        cr.set_line_width(1.6)
        cr.set_source_rgba(*art._rgba(col, 0.75 if on else 0.35))
        cx = w / 2.0
        cr.move_to(cx, h - 18)
        cr.line_to(cx, h - 55)
        cr.line_to(8, h - 92)
        cr.move_to(cx, h - 55)
        cr.line_to(w - 8, h - 92)
        cr.stroke()
        cr.set_dash([])
        cr.set_source_rgba(*art._rgba(col, 0.5))
        cr.set_line_width(1.5)
        cr.rectangle(cx - 24, h - 18, 48, 18)
        cr.stroke()
        cr.restore()

    def _which_for(self, idx):
        return "output" if idx == 1 else self.win.state["sharing"]["device"]

    def _toggle_mute(self, idx):
        which = self._which_for(idx)
        if not which:
            return
        if idx == 1:
            self._vol1_muted = not self._vol1_muted
            muted = self._vol1_muted
            self.vol1.set_muted(muted)
            self.mute1_ico.queue_draw()
        else:
            self._vol2_muted = not self._vol2_muted
            muted = self._vol2_muted
            self.vol2.set_muted(muted)
            self.mute2_ico.queue_draw()
        self.win.backend.set_mute(which, muted)

    def _slide_vol(self, idx, v):
        which = self._which_for(idx)
        if which:
            self.win.backend.set_volume(which, v)

    def _on_power(self, on):
        self.win.change(lambda s: s["sharing"].update(on=on))
        self.sync()

    def _on_dev2_selected(self, dd, _pspec):
        if self.win.syncing:
            return
        idx = dd.get_selected()
        name = "" if idx == 0 or idx - 1 >= len(self._devices) else self._devices[idx - 1]["name"]
        self.win.change(lambda s: s["sharing"].update(device=name))
        self.sync()
        self.refresh_volumes()

    def refresh_devices(self):
        def _cb(devs):
            changed = self._devices != list(devs or [])
            self._devices = list(devs or [])
            was = self.win.syncing
            self.win.syncing = True
            items = ["Select"] + [d.get("description") or d.get("name") or "Device" for d in self._devices]
            if items != [self.dev2_model.get_string(i) for i in range(self.dev2_model.get_n_items())]:   # keep an open menu open
                self.dev2_model.splice(0, self.dev2_model.get_n_items(), items)
            dev2 = self.win.state["sharing"]["device"]
            idx = next((i + 1 for i, d in enumerate(self._devices) if d["name"] == dev2), 0)
            self.dev2_dd.set_selected(idx)
            self.win.syncing = was
            self.sync()
            if changed:
                self.refresh_volumes()

        self.win.backend.devices(_cb)

    def refresh_volumes(self):
        def _cb1(v, m):
            if self.vol1.dragging:
                return
            self._vol1_muted = bool(m)
            self.vol1.set_muted(self._vol1_muted)
            self.vol1.set_value(v, emit=False)
            self.mute1_ico.queue_draw()

        self.win.backend.get_volume("output", _cb1)
        dev2 = self.win.state["sharing"]["device"]
        if dev2:
            def _cb2(v, m):
                if self.vol2.dragging:
                    return
                self._vol2_muted = bool(m)
                self.vol2.set_muted(self._vol2_muted)
                self.vol2.set_value(v, emit=False)
                self.mute2_ico.queue_draw()

            self.win.backend.get_volume(dev2, _cb2)

    def update_status(self, st):
        name = (st or {}).get("device_name") or "No device"
        self.name1.set_text(name)
        self.name1.set_tooltip_text(name)

    def sync(self):
        sh = self.win.state["sharing"]
        on = sh["on"]
        self.power.set_active(on, emit=False)
        self.power_lbl.set_text("ON" if on else "OFF")
        dev2 = sh["device"]
        desc2 = next((d.get("description") or d["name"] for d in self._devices if d["name"] == dev2),
                     "Not connected" if dev2 else "Device 2")
        self.name2.set_text(desc2)
        self.name2.set_tooltip_text(desc2)
        has2 = any(d["name"] == dev2 for d in self._devices)
        self.vol2.set_sensitive(has2)
        self.mute2_btn.set_sensitive(has2)
        (self.card.remove_css_class if on else self.card.add_css_class)("lh-dimmed")
        self.hero.queue_draw()
        self.link_art.queue_draw()

    def set_light(self, light):
        self.power.set_light(light)
        self.vol1.set_light(light)
        self.vol2.set_light(light)
        for a in (self.hills, self.hero, self.ico1, self.ico2, self.link_art, self.mute1_ico, self.mute2_ico):
            a.queue_draw()


class SettingsPage(Gtk.Overlay):
    """Two-column Settings page with HexToggles and bottom-right 77px wireframe mountain mesh."""

    def __init__(self, app_win):
        super().__init__()
        self.win = app_win

        self.terrain = Gtk.DrawingArea(valign=Gtk.Align.END, hexpand=True, content_height=77)
        self.terrain.set_can_target(False)
        self.terrain.set_draw_func(lambda _a, cr, w, h: art.draw_mountain_mesh(cr, w, h, self.win.is_light))

        outer = _box(spacing=0)
        head = _box(vertical=False, margin_top=14, margin_bottom=14)
        head.append(widgets.make_label("SETTINGS", "lh-heading", xalign=0.5, hexpand=True))
        outer.append(head)
        outer.append(_h_div())

        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vscrollbar_policy=Gtk.PolicyType.AUTOMATIC, vexpand=True)
        cols = _box(vertical=False, spacing=36, margin_start=32, margin_end=32, margin_top=8, margin_bottom=12, homogeneous=True)

        # LEFT COLUMN
        left = _box(spacing=10)

        sp_sec = _box(spacing=8)
        sp_head = _box(vertical=False, spacing=12)
        sp_head.append(widgets.make_label("SPEAKER PROFILE", "lh-tile-heading", hexpand=True, valign=Gtk.Align.CENTER))
        self.corr_sw = widgets.HexToggle("Speaker profile correction", self._on_corr_sw, 34, 38)
        sp_head.append(self.corr_sw)
        sp_sec.append(sp_head)
        sp_sec.append(widgets.make_label(
            "Applies a room/speaker correction filter (WAV) to fix built-in or output speaker tone.",
            "lh-muted",
            wrap=True,
        ))
        self.scope_dd = widgets.named(
            Gtk.DropDown.new_from_strings(["Laptop speakers only", "All outputs"]),
            "Speaker profile scope",
        )
        self.scope_dd.set_halign(Gtk.Align.START)
        self.scope_dd.connect("notify::selected", self._on_scope)
        sp_sec.append(self.scope_dd)
        sp_btns = _box(vertical=False, spacing=10)
        ch_wav = Gtk.Button(label="Choose a WAV")
        ch_wav.add_css_class("lh-btn-outline")
        ch_wav.connect("clicked", self._choose_corr)
        rm_wav = Gtk.Button(label="Remove")
        rm_wav.add_css_class("lh-btn-outline")
        rm_wav.connect("clicked", self._remove_corr)
        sp_btns.append(ch_wav)
        sp_btns.append(rm_wav)
        sp_sec.append(sp_btns)
        self.corr_info = widgets.make_label("", "lh-small", wrap=True)
        sp_sec.append(self.corr_info)
        left.append(sp_sec)

        st_sec = _box(spacing=8)
        st_sec.append(widgets.make_label("SOUND TRACKER ENGINE", "lh-tile-heading"))
        st_sec.append(widgets.make_label(
            "The Sound Tracker Engine is required to use the Sound Tracker feature. "
            "If you experience any incompatibility issue, please disable the engine.",
            "lh-muted",
            wrap=True,
        ))
        self.tracker_btn = Gtk.Button(label="Disabled", halign=Gtk.Align.START)
        self.tracker_btn.add_css_class("lh-btn-outline")
        self.tracker_btn.connect("clicked", self._toggle_tracker)
        st_sec.append(self.tracker_btn)
        left.append(st_sec)

        try_sec = _box(spacing=8)
        try_sec.append(widgets.make_label("TRY SOUND", "lh-tile-heading"))
        try_btns = _box(vertical=False, spacing=10)
        ch_try = Gtk.Button(label="Choose a WAV")
        ch_try.add_css_class("lh-btn-outline")
        ch_try.connect("clicked", self._choose_try)
        def_try = Gtk.Button(label="Use the default")
        def_try.add_css_class("lh-btn-outline")
        def_try.connect("clicked", self._remove_try)
        try_btns.append(ch_try)
        try_btns.append(def_try)
        try_sec.append(try_btns)
        self.try_info = widgets.make_label("", "lh-small", wrap=True)
        try_sec.append(self.try_info)
        left.append(try_sec)

        lic_sec = _box(spacing=6)
        lic_sec.append(widgets.make_label("LICENCE", "lh-tile-heading"))
        lic_sec.append(widgets.make_label("Released under the MIT Licence.", "lh-muted", wrap=True))
        repo_link = Gtk.Button(label=REPO_URL, halign=Gtk.Align.START)
        repo_link.add_css_class("lh-link")
        repo_link.connect("clicked", lambda *_: _open_url(self.win, REPO_URL))
        lic_sec.append(repo_link)
        left.append(lic_sec)

        # RIGHT COLUMN
        right = _box(spacing=5)

        out_sec = _box(spacing=6)
        out_sec.append(widgets.make_label("LISTENING ON", "lh-tile-heading"))
        self.out_dd = widgets.named(Gtk.DropDown.new_from_strings(OUTPUT_LABELS), "Listening on output type")
        self.out_dd.set_size_request(210, 32)
        self.out_dd.set_halign(Gtk.Align.START)
        self.out_dd.connect("notify::selected", self._on_output)
        out_sec.append(self.out_dd)
        right.append(out_sec)

        s71_sec = _box(spacing=4)
        s71_row = _box(vertical=False, spacing=12)
        s71_row.append(widgets.make_label("7.1 FOR GAMES AND FILMS", "lh-tile-heading", hexpand=True, valign=Gtk.Align.CENTER))
        self.s71_sw = widgets.HexToggle("7.1 for games and films", self._on_71, 34, 38)
        s71_row.append(self.s71_sw)
        s71_sec.append(s71_row)
        s71_sec.append(widgets.make_label("Offers apps eight channels. Turn it on, then restart the game.", "lh-muted", wrap=True))
        right.append(s71_sec)

        rev_sec = _box(spacing=6)
        rev_row = _box(vertical=False, spacing=12)
        rev_row.append(widgets.make_label("ROOM REVERB & SURROUND", "lh-tile-heading", hexpand=True, valign=Gtk.Align.CENTER))
        self.rev_sw = widgets.HexToggle("Room reverb", self._on_reverb, 34, 38)
        rev_row.append(self.rev_sw)
        rev_sec.append(rev_row)
        amt_row = _box(vertical=False, spacing=10)
        amt_row.append(widgets.make_label("Surround amount", "lh-muted", valign=Gtk.Align.CENTER))
        self.sur_amt = widgets.BarSlider(
            0, 100, 5, 100,
            lambda v: self.win.change(lambda s: self.win.profile["surround"].update(amount=round(v / 100.0, 2))),
            "Surround amount percent", center_fill=False, width=155, height=26,
        )
        amt_row.append(self.sur_amt)
        rev_sec.append(amt_row)
        right.append(rev_sec)

        bst_sec = _box(spacing=4)
        bst_row = _box(vertical=False, spacing=10)
        bst_row.append(widgets.make_label("VOLUME BOOST", "lh-tile-heading", hexpand=True))
        self.boost_lbl = widgets.make_label("+0 dB", "lh-small", valign=Gtk.Align.CENTER)
        bst_row.append(self.boost_lbl)
        self.boost_slider = widgets.BarSlider(
            0, 6, 1, 0, self._on_boost, "Volume boost dB", center_fill=False, width=155, height=26
        )
        self.boost_slider.set_halign(Gtk.Align.START)
        bst_sec.append(bst_row)
        bst_sec.append(self.boost_slider)
        right.append(bst_sec)

        mic_sec = _box(spacing=6)
        gate_row = _box(vertical=False, spacing=12)
        gate_row.append(widgets.make_label("MICROPHONE EXTRAS", "lh-tile-heading", hexpand=True, valign=Gtk.Align.CENTER))
        self.gate_sw = widgets.HexToggle("Noise gate", self._on_gate, 34, 38)
        gate_row.append(self.gate_sw)
        mic_sec.append(gate_row)

        g_row = _box(vertical=False, spacing=10)
        g_row.append(widgets.make_label("Gate threshold", "lh-muted", valign=Gtk.Align.CENTER))
        self.gate_slider = widgets.BarSlider(
            -60, -10, 1, -45, lambda v: self.win.change(lambda s: self.win.mic_profile.update(gate_db=float(v))),
            "Noise gate threshold dB", center_fill=False, width=155, height=26,
        )
        g_row.append(self.gate_slider)
        mic_sec.append(g_row)

        mg_row = _box(vertical=False, spacing=10)
        mg_row.append(widgets.make_label("Microphone gain", "lh-muted", valign=Gtk.Align.CENTER))
        self.mgain_slider = widgets.BarSlider(
            -12, 24, 1, 0, self._on_mic_gain, "Microphone gain dB", center_fill=True, width=155, height=26
        )
        self.mgain_lbl = widgets.make_label("+0 dB", "lh-small", valign=Gtk.Align.CENTER)
        mg_row.append(self.mgain_slider)
        mg_row.append(self.mgain_lbl)
        mic_sec.append(mg_row)
        right.append(mic_sec)

        ver_sec = _box(spacing=3)
        ver_sec.append(widgets.make_label("CURRENT VERSION", "lh-tile-heading"))
        ver_sec.append(widgets.make_label(f"Linhimic App: {__version__}", "lh-small"))
        self.engine_lbl = widgets.make_label("Audio Engine: Checking…", "lh-muted")
        ver_sec.append(self.engine_lbl)
        right.append(ver_sec)

        thm_sec = _box(spacing=6)
        thm_sec.append(widgets.make_label("THEME", "lh-tile-heading"))
        thm_row = _box(vertical=False, spacing=18)
        self.theme_radios = {}
        for key, title in (("dark", "Dark"), ("light", "Light"), ("system", "System")):
            rbox = _box(vertical=False, spacing=6, valign=Gtk.Align.CENTER)
            radio = widgets.HexRadio(f"{title} theme", lambda k=key: self._set_theme(k))
            lbl = Gtk.Button(label=title)
            lbl.add_css_class("lh-btn-flat")
            lbl.connect("clicked", lambda _b, k=key: self._set_theme(k))
            rbox.append(radio)
            rbox.append(lbl)
            self.theme_radios[key] = radio
            thm_row.append(rbox)
        thm_sec.append(thm_row)
        right.append(thm_sec)

        sup_sec = _box(spacing=4)
        sup_sec.append(widgets.make_label("SUPPORT", "lh-tile-heading"))
        sup_link = Gtk.Button(label=ISSUES_URL, halign=Gtk.Align.START)
        sup_link.add_css_class("lh-link")
        sup_link.connect("clicked", lambda *_: _open_url(self.win, ISSUES_URL))
        sup_sec.append(sup_link)
        right.append(sup_sec)

        cols.append(left)
        cols.append(right)
        scroll.set_child(cols)
        outer.append(scroll)
        self.set_child(outer)
        self.add_overlay(self.terrain)

    def _on_corr_sw(self, on):
        self.win.change(lambda s: s.update(correction=on))

    def _on_scope(self, dd, _):
        if not self.win.syncing:
            scope = "internal" if dd.get_selected() == 0 else "all"
            self.win.change(lambda s: s.update(correction_scope=scope))

    def _choose_corr(self, *_):
        def _got(path):
            try:
                self.win.backend.import_correction(path)
                self.win.change(lambda s: s.update(correction=True))
                self.sync()
            except ValueError as e:
                self.corr_info.set_text(str(e))

        _pick_wav(self.win, "Choose speaker correction WAV", _got)

    def _remove_corr(self, *_):
        self.win.backend.remove_correction()
        self.sync()

    def _toggle_tracker(self, *_):
        on = not self.win.state["tracker"]
        self.win.change(lambda s: s.update(tracker=on))
        self.win.sync_all()

    def _choose_try(self, *_):
        def _got(path):
            try:
                self.win.backend.import_try_sound(path)
                self.sync()
            except ValueError as e:
                self.try_info.set_text(str(e))

        _pick_wav(self.win, "Choose Try sound WAV", _got)

    def _remove_try(self, *_):
        self.win.backend.remove_try_sound()
        self.sync()

    def _on_output(self, dd, _):
        if not self.win.syncing:
            self.win.change(lambda s: s.update(output=OUTPUT_KEYS[dd.get_selected()]))

    def _on_71(self, on):
        self.win.change(lambda s: s.update(surround71=on))

    def _on_reverb(self, on):
        self.win.change(lambda s: self.win.profile["surround"].update(reverb=on))

    def _on_boost(self, v):
        self.boost_lbl.set_text(f"+{int(round(v))} dB")
        self.win.change(lambda s: self.win.profile.update(boost_db=float(round(v))))

    def _on_gate(self, on):
        self.win.change(lambda s: self.win.mic_profile.update(gate=on))
        self.gate_slider.set_sensitive(on)

    def _on_mic_gain(self, v):
        iv = int(round(v))
        self.mgain_lbl.set_text(f"{iv:+d} dB")
        self.win.change(lambda s: self.win.mic_profile.update(gain=float(iv)))

    def _set_theme(self, key):
        self.win.change(lambda s: s.update(theme=key))
        self.win.apply_theme()
        self.sync()

    def update_status(self, st):
        self.engine_lbl.set_text("Audio Engine: Running" if st else "Audio Engine: Not running")

    def sync(self):
        s = self.win.state
        p = self.win.profile
        mp = self.win.mic_profile

        self.corr_sw.set_active(s["correction"], emit=False)
        self.scope_dd.set_selected(0 if s.get("correction_scope", "internal") == "internal" else 1)
        self.corr_info.set_text(self.win.backend.correction_info() or "")

        trk = s["tracker"]
        self.tracker_btn.set_label("Enabled" if trk else "Disabled")
        (self.tracker_btn.add_css_class if trk else self.tracker_btn.remove_css_class)("active")

        self.try_info.set_text(self.win.backend.try_sound_info() or "")

        out_idx = OUTPUT_KEYS.index(s["output"]) if s["output"] in OUTPUT_KEYS else 0
        self.out_dd.set_selected(out_idx)
        self.s71_sw.set_active(s["surround71"], emit=False)

        self.rev_sw.set_active(p["surround"]["reverb"], emit=False)
        if not self.sur_amt.dragging:
            self.sur_amt.set_value(round(p["surround"]["amount"] * 100), emit=False)
        bst = int(round(p["boost_db"]))
        if not self.boost_slider.dragging:
            self.boost_slider.set_value(bst, emit=False)
        self.boost_lbl.set_text(f"+{bst} dB")

        self.gate_sw.set_active(mp["gate"], emit=False)
        if not self.gate_slider.dragging:
            self.gate_slider.set_value(mp["gate_db"], emit=False)
        self.gate_slider.set_sensitive(mp["gate"])
        mg = int(round(mp["gain"]))
        if not self.mgain_slider.dragging:
            self.mgain_slider.set_value(mg, emit=False)
        self.mgain_lbl.set_text(f"{mg:+d} dB")

        for k, rad in self.theme_radios.items():
            rad.set_selected(s.get("theme", "system") == k)

    def set_light(self, light):
        for w in (self.corr_sw, self.s71_sw, self.rev_sw, self.gate_sw,
                  self.sur_amt, self.boost_slider, self.gate_slider, self.mgain_slider):
            w.set_light(light)
        for rad in self.theme_radios.values():
            rad.set_light(light)
        self.terrain.queue_draw()


class PopupBase(Gtk.Box):
    """664x489 centered popup with 8px rounded corners, soft radial glow, and lower-right mesh."""

    def __init__(self, app_win, title_text, on_close):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.win = app_win
        self.on_close = on_close
        self.add_css_class("lh-popup-panel")
        self.set_overflow(Gtk.Overflow.HIDDEN)
        self.set_size_request(664, 489)

        tbar = Gtk.CenterBox()
        tbar.add_css_class("lh-popup-titlebar")
        tbar.set_start_widget(widgets.make_label(title_text, "lh-small", valign=Gtk.Align.CENTER))
        self.mark = Gtk.DrawingArea(content_width=24, content_height=24, valign=Gtk.Align.CENTER)
        self.mark.set_draw_func(lambda _a, cr, w, h: art.draw_linhimic_mark(cr, w, h, self.win.is_light))
        tbar.set_center_widget(self.mark)
        close_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        close_btn.add_css_class("lh-popup-close")
        widgets.named(close_btn, "Close popup")
        self.close_ico = Gtk.DrawingArea(content_width=16, content_height=16)
        self.close_ico.set_draw_func(lambda _a, cr, w, h: art.draw_chrome_icon(cr, w, h, "close", self.win.is_light))
        close_btn.set_child(self.close_ico)
        close_btn.connect("clicked", lambda *_: self.on_close())
        tbar.set_end_widget(close_btn)
        self.append(tbar)

        self.overlay = Gtk.Overlay(vexpand=True, hexpand=True)
        self.bg_mesh = Gtk.DrawingArea(vexpand=True, hexpand=True)
        self.bg_mesh.set_can_target(False)
        self.bg_mesh.set_draw_func(lambda _a, cr, w, h: art.draw_popup_bg(cr, w, h, self.win.is_light))
        self.body = _box(spacing=10, margin_start=26, margin_end=26, margin_top=14, margin_bottom=16)
        self.overlay.set_child(self.bg_mesh)
        self.overlay.add_overlay(self.body)
        self.append(self.overlay)

    def set_light(self, _light):
        self.mark.queue_draw()
        self.close_ico.queue_draw()
        self.bg_mesh.queue_draw()


class EqualizerPopup(PopupBase):
    """10-band Equalizer popup (664x489): 14x155 darker tracks, centered preset text."""

    def __init__(self, app_win, on_close):
        super().__init__(app_win, "Linhimic", on_close)
        self._preset_map = {}
        self._preset_names = []

        head = Gtk.CenterBox(margin_top=6)
        head.set_center_widget(widgets.make_label("EQUALIZER", "lh-heading", xalign=0.5))
        self.eq_toggle = widgets.HexToggle("Equalizer enabled", self._on_eq_toggle, 34, 38)
        head.set_end_widget(self.eq_toggle)
        self.body.append(head)

        self.prof_lbl = widgets.make_label("Music", xalign=0.5)
        self.body.append(self.prof_lbl)

        self.preset_model = Gtk.StringList.new(["Flat"])
        self.preset_dd = _centered_dropdown(self.preset_model, "Equalizer preset")
        self.preset_dd.set_halign(Gtk.Align.CENTER)
        self.preset_dd.set_size_request(225, 28)
        self.preset_dd.connect("notify::selected", self._on_preset)
        self.body.append(self.preset_dd)

        bands_row = _box(vertical=False, spacing=0, homogeneous=True, margin_top=12, vexpand=True)
        self.sliders = []
        for idx, lbl_txt in enumerate(BAND_LABELS):
            col = _box(spacing=6, halign=Gtk.Align.CENTER)
            col.append(widgets.make_label(lbl_txt, "lh-muted", xalign=0.5))
            sld = widgets.BarSlider(
                -12, 12, 1, 0, lambda v, i=idx: self._on_band(i, v),
                f"{lbl_txt} band", vertical=True, center_fill=True, width=26, height=161, eq_style=True,
            )
            sld.set_halign(Gtk.Align.CENTER)
            col.append(sld)
            bands_row.append(col)
            self.sliders.append(sld)
        self.body.append(bands_row)

        hints = Gtk.CenterBox()
        hints.set_start_widget(widgets.make_label("From lowest notes (basses)", "lh-muted"))
        hints.set_end_widget(widgets.make_label("To highest notes (trebles)", "lh-muted"))
        self.body.append(hints)

        foot = Gtk.CenterBox(margin_top=4)
        foot.set_start_widget(widgets.make_label("Custom curve saves automatically", "lh-muted", valign=Gtk.Align.CENTER))
        self.try_btn = widgets.HexTryButton("Try equalizer", self._toggle_try, "play", 44, 50)
        foot.set_center_widget(self.try_btn)
        reset_btn, self.reset_ico, _ = _icon_button(
            lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "reset", False, self.win.is_light),
            "Reset",
            self._reset_eq,
        )
        foot.set_end_widget(reset_btn)
        self.body.append(foot)

    def _on_eq_toggle(self, on):
        self.win.change(lambda s: self.win.profile["eq"].update(on=on))
        self.sync()

    def _on_preset(self, dd, _pspec):
        if self.win.syncing:
            return
        idx = dd.get_selected()
        if 0 <= idx < len(self._preset_names):
            name = self._preset_names[idx]
            if name in self._preset_map:
                bands = [float(x) for x in self._preset_map[name]]
                self.win.change(lambda s: self.win.profile["eq"].update(on=True, bands=bands))
                self.sync()

    def _on_band(self, idx, val):
        self.win.change(lambda s: self.win.profile["eq"]["bands"].__setitem__(idx, float(round(val))))
        self._sync_preset_selection()

    def _toggle_try(self):
        if self.win.try_playing:
            self.win.stop_try()
        else:
            self.win.start_try()

    def _reset_eq(self):
        self.win.backend.reset_eq()
        self.sync()

    def _sync_preset_selection(self):
        bands = [float(x) for x in self.win.profile["eq"]["bands"]]
        matched = next((n for n, vals in self._preset_map.items() if [float(v) for v in vals] == bands), None)
        was = self.win.syncing
        self.win.syncing = True
        if matched is None:
            if "Custom" not in self._preset_names:
                self._preset_names = ["Custom"] + list(self._preset_map.keys())
                self.preset_model.splice(0, self.preset_model.get_n_items(), self._preset_names)
            self.preset_dd.set_selected(0)
        else:
            self._preset_names = list(self._preset_map.keys())
            self.preset_model.splice(0, self.preset_model.get_n_items(), self._preset_names)
            self.preset_dd.set_selected(self._preset_names.index(matched))
        self.win.syncing = was

    def sync(self):
        prof_name = self.win.state["profile"]
        eq = self.win.profile["eq"]
        self.prof_lbl.set_text(prof_name)
        self.eq_toggle.set_active(eq["on"], emit=False)

        self._preset_map = self.win.backend.eq_presets(prof_name) or {"Flat": [0.0] * 10}
        for sld, val in zip(self.sliders, eq["bands"]):
            if not sld.dragging:
                sld.set_value(val, emit=False)
            sld.set_sensitive(eq["on"])
        self._sync_preset_selection()

    def set_light(self, light):
        super().set_light(light)
        self.eq_toggle.set_light(light)
        self.try_btn.set_light(light)
        self.reset_ico.queue_draw()
        for s in self.sliders:
            s.set_light(light)


class PersonalizePopup(PopupBase):
    """Surround Personalization popup (664x489): 68x81 selected head, 59x69 others, larger selected label."""

    def __init__(self, app_win, on_close):
        super().__init__(app_win, "Surround Personalization", on_close)
        self._initial_type = 1
        self._current_type = 1

        head = Gtk.CenterBox(margin_top=6)
        head.set_center_widget(widgets.make_label("SURROUND PERSONALIZATION", "lh-heading", xalign=0.5))
        info_btn = Gtk.Button(valign=Gtk.Align.CENTER)
        info_btn.add_css_class("lh-btn-flat")
        widgets.named(info_btn, "About Surround Personalization")
        self.info_ico = Gtk.DrawingArea(content_width=22, content_height=22)
        self.info_ico.set_draw_func(lambda _a, cr, w, h: art.draw_action_icon(cr, w, h, "info", False, self.win.is_light))
        info_btn.set_child(self.info_ico)
        info_btn.connect("clicked", lambda *_: self.info_lbl.set_visible(not self.info_lbl.get_visible()))
        head.set_end_widget(info_btn)
        self.body.append(head)

        self.body.append(widgets.make_label("Customize your audio experience for a perfect immersion.", "lh-muted", xalign=0.5))
        self.body.append(widgets.make_label("Listen and select the best match for your ears.", xalign=0.5))

        self.info_lbl = widgets.make_label(
            "Each type adjusts HRTF pinna cues so virtual surround cues match your ear shape.",
            "lh-small",
            xalign=0.5,
            wrap=True,
        )
        self.info_lbl.set_visible(False)
        self.body.append(self.info_lbl)

        types_row = _box(vertical=False, spacing=4, halign=Gtk.Align.CENTER, margin_top=14)
        self.type_btns = {}
        self.type_arts = {}
        self.type_lbls = {}
        for t in range(1, 6):
            btn = Gtk.Button(valign=Gtk.Align.START)
            btn.add_css_class("lh-type-card")
            btn.set_size_request(112, 114)
            widgets.named(btn, f"Type {t}", Gtk.AccessibleRole.RADIO)
            box = _box(spacing=4, halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
            da = Gtk.DrawingArea(content_width=59, content_height=69, halign=Gtk.Align.CENTER)
            da.set_draw_func(lambda _a, cr, w, h, n=t: art.draw_personalize_head(
                cr, w, h, n, self._current_type == n, self.win.is_light
            ))
            lbl = widgets.make_label(f"TYPE {t}", xalign=0.5)
            box.append(da)
            box.append(lbl)
            btn.set_child(box)
            btn.connect("clicked", lambda _b, n=t: self._select_type(n))
            self.type_btns[t] = btn
            self.type_arts[t] = da
            self.type_lbls[t] = lbl
            types_row.append(btn)
        self.body.append(types_row)

        self.try_btn = widgets.HexTryButton("Try surround personalization", self._toggle_try, "play", 44, 50)
        self.try_btn.set_halign(Gtk.Align.CENTER)
        self.try_btn.set_margin_top(6)
        self.body.append(self.try_btn)

        self.body.append(widgets.make_label(
            "Tip: you should hear a sound going all around you from left, front, right, back and left again.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        ))

        apply_btn = Gtk.Button(label="Apply  ✓", halign=Gtk.Align.CENTER, margin_top=8)
        apply_btn.add_css_class("lh-btn-outline")
        apply_btn.add_css_class("btn-apply")
        apply_btn.connect("clicked", self._apply)
        self.body.append(apply_btn)

    def open_sync(self):
        self._initial_type = int(self.win.profile["surround"].get("type", 1))
        self._current_type = self._initial_type
        self._refresh_cards()

    def cancel(self):
        if self._current_type != self._initial_type:
            self.win.change(lambda s: self.win.profile["surround"].update(type=self._initial_type))

    def _select_type(self, n):
        self._current_type = n
        self.win.change(lambda s: self.win.profile["surround"].update(type=n))
        self._refresh_cards()

    def _refresh_cards(self):
        for t, btn in self.type_btns.items():
            sel = t == self._current_type
            (btn.add_css_class if sel else btn.remove_css_class)("active")
            da = self.type_arts[t]
            da.set_content_width(68 if sel else 59)
            da.set_content_height(81 if sel else 69)
            da.queue_draw()
            lbl = self.type_lbls[t]
            (lbl.add_css_class if sel else lbl.remove_css_class)("lh-type-label-big")

    def _toggle_try(self):
        if self.win.try_playing:
            self.win.stop_try()
        else:
            self.win.start_surround_try()

    def _apply(self, *_):
        self._initial_type = self._current_type
        self.on_close()

    def set_light(self, light):
        super().set_light(light)
        self.info_ico.queue_draw()
        self.try_btn.set_light(light)
        for da in self.type_arts.values():
            da.queue_draw()


class EasyInfoPopup(PopupBase):
    """Easy Surround 'Read More' popup (664x489)."""

    def __init__(self, app_win, on_close):
        super().__init__(app_win, "Easy Surround Configuration", on_close)
        self.body.append(widgets.make_label("WHAT IS EASY SURROUND?", "lh-heading", xalign=0.5, margin_top=8))
        desc = widgets.make_label(
            "Easy Surround is perfect when you play games or watch movies. "
            "It creates a realistic immersive audio experience with multiple speakers placed around you.",
            "lh-muted",
            xalign=0.5,
            wrap=True,
        )
        desc.set_justify(Gtk.Justification.CENTER)
        self.body.append(desc)

        self.diagram = Gtk.DrawingArea(content_width=340, content_height=240, halign=Gtk.Align.CENTER, vexpand=True)
        self.diagram.set_draw_func(lambda _a, cr, w, h: art.draw_room_diagram(cr, w, h, True, self.win.is_light))
        self.body.append(self.diagram)

        notes = _box(vertical=False, spacing=24, halign=Gtk.Align.CENTER)
        notes.append(widgets.make_label("Optimal formats: 5.1 / 7.1", "lh-small"))
        notes.append(widgets.make_label("Front: system speakers  •  Rear: Bluetooth speaker", "lh-small"))
        self.body.append(notes)

        ok_btn = Gtk.Button(label="Got it", halign=Gtk.Align.CENTER, margin_top=6)
        ok_btn.add_css_class("lh-btn-outline")
        ok_btn.connect("clicked", lambda *_: on_close())
        self.body.append(ok_btn)

    def set_light(self, light):
        super().set_light(light)
        self.diagram.queue_draw()


class MainWindow(Gtk.ApplicationWindow):
    """Main Linhimic application window: 1200x705 content + 32px flat title strip."""

    def __init__(self, app, backend):
        super().__init__(application=app, title="Linhimic", default_width=1200, default_height=737)
        self.set_size_request(900, 600)
        self.backend = backend
        self.syncing = False
        self.is_light = False
        self.nav_collapsed = False
        self.active_page = "audio"
        self.try_playing = False
        self.mic_testing = False
        self._tracker_running = False
        self._active_popup = None
        self._last_device_key = None

        self.add_css_class("lh-window")
        outer = _box(spacing=0)
        outer.append(self._build_shell())
        self.set_titlebar(self._build_titlebar())   # keeps the desktop's resize edges and shadow
        self.set_child(outer)

        self.apply_theme()
        self.sync_all()

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key)
        self.add_controller(key_ctrl)

        self.connect("close-request", self._on_close)
        self._poll_status()
        self._poll_id = GLib.timeout_add(1000, self._poll_status)

    @property
    def state(self):
        return self.backend.state

    @property
    def profile(self):
        return self.backend.profile

    @property
    def mic_profile(self):
        return self.backend.mic_profile

    def change(self, edit):
        if self.syncing:
            return
        self.backend.change(edit)

    def _build_titlebar(self):
        handle = Gtk.WindowHandle()
        bar = Gtk.CenterBox()
        bar.add_css_class("lh-titlebar")
        bar.set_size_request(-1, 32)
        bar.set_start_widget(widgets.make_label("Linhimic", "lh-title-text", valign=Gtk.Align.CENTER))

        btns = _box(vertical=False, spacing=0, valign=Gtk.Align.FILL)
        self._chrome_icons = []
        for kind, tip, cb, extra in (
            ("minimize", "Minimize", lambda *_: self.minimize(), None),
            ("maximize", "Maximize", lambda *_: self.unmaximize() if self.is_maximized() else self.maximize(), None),
            ("close", "Close", lambda *_: self.close(), "close"),
        ):
            b = Gtk.Button()
            b.add_css_class("lh-chrome-btn")
            if extra:
                b.add_css_class(extra)
            widgets.named(b, tip)
            da = Gtk.DrawingArea(content_width=14, content_height=14, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
            da.set_draw_func(lambda _a, cr, w, h, k=kind: art.draw_chrome_icon(
                cr, w, h, "restore" if (k == "maximize" and self.is_maximized()) else k, self.is_light
            ))
            b.set_child(da)
            b.connect("clicked", cb)
            btns.append(b)
            self._chrome_icons.append(da)
        bar.set_end_widget(btns)
        handle.set_child(bar)
        return handle

    def _build_shell(self):
        self.root_overlay = Gtk.Overlay(vexpand=True, hexpand=True)
        main_hbox = _box(vertical=False, spacing=0)

        # Left Navigation Sidebar (200px or 50px)
        self.sidebar = _box(spacing=0, hexpand=False)
        self.sidebar.add_css_class("lh-sidebar")
        self.sidebar.set_size_request(200, -1)

        self.toggle_nav_btn = Gtk.Button(halign=Gtk.Align.START)
        self.toggle_nav_btn.add_css_class("lh-toggle-nav")
        widgets.named(self.toggle_nav_btn, "Toggle navigation")
        self.ham_ico = Gtk.DrawingArea(content_width=20, content_height=20, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self.ham_ico.set_draw_func(lambda _a, cr, w, h: art.draw_hamburger(cr, w, h, self.is_light))
        self.toggle_nav_btn.set_child(self.ham_ico)
        self.toggle_nav_btn.connect("clicked", lambda *_: self.set_nav_collapsed(not self.nav_collapsed))
        self.sidebar.append(self.toggle_nav_btn)

        nav_list = _box(spacing=0, margin_top=6, vexpand=True)
        self.nav_buttons = {}
        self.nav_icons = {}
        self.nav_labels = []
        for key, label_txt in NAV_ITEMS:
            btn = Gtk.Button()
            btn.add_css_class("lh-nav-item")
            widgets.named(btn, label_txt)
            row = _box(vertical=False, spacing=0)
            bar = _box(valign=Gtk.Align.CENTER)
            bar.add_css_class("lh-nav-bar")
            ico = Gtk.DrawingArea(content_width=46, content_height=40, valign=Gtk.Align.CENTER)
            ico.set_draw_func(lambda _a, cr, w, h, k=key: art.draw_nav_icon(
                cr, w, h, k, self.active_page == k, self.is_light
            ))
            lbl = widgets.make_label(label_txt, valign=Gtk.Align.CENTER, margin_start=4)
            row.append(bar)
            row.append(ico)
            row.append(lbl)
            btn.set_child(row)
            btn.connect("clicked", lambda _b, k=key: self.go_to(k))
            self.nav_buttons[key] = btn
            self.nav_icons[key] = ico
            self.nav_labels.append(lbl)
            nav_list.append(btn)
        self.sidebar.append(nav_list)

        self.wordmark = Gtk.DrawingArea(content_width=140, content_height=68, halign=Gtk.Align.CENTER, margin_bottom=18)
        self.wordmark.set_draw_func(lambda _a, cr, w, h: art.draw_wordmark(cr, w, h, self.is_light))
        self.sidebar.append(self.wordmark)

        self.volume_panel = VolumePanel(self)

        # Non-homogeneous stack so oversized pages don't block 900x600 shrinking
        self.page_stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False, hexpand=True, vexpand=True)
        self.audio_page = AudioPage(self)
        self.mic_page = MicrophonePage(self)
        self.surround_page = EasySurroundPage(self)
        self.tracker_page = SoundTrackerPage(self)
        self.sharing_page = SoundSharingPage(self)
        self.settings_page = SettingsPage(self)

        self.pages = {
            "audio": self.audio_page,
            "microphone": self.mic_page,
            "easy_surround": self.surround_page,
            "sound_tracker": self.tracker_page,
            "sound_sharing": self.sharing_page,
            "settings": self.settings_page,
        }
        for k, page in self.pages.items():
            self.page_stack.add_named(page, k)

        main_hbox.append(self.sidebar)
        main_hbox.append(self.volume_panel)
        main_hbox.append(self.page_stack)
        self.root_overlay.set_child(main_hbox)

        # Dimmed popup overlay
        self.popup_backdrop = _box(halign=Gtk.Align.FILL, valign=Gtk.Align.FILL)
        self.popup_backdrop.add_css_class("lh-popup-backdrop")
        self.popup_backdrop.set_visible(False)
        bd_click = Gtk.GestureClick()
        bd_click.connect("released", self._on_backdrop_click)
        self.popup_backdrop.add_controller(bd_click)

        self.eq_popup = EqualizerPopup(self, self.close_popup)
        self.pers_popup = PersonalizePopup(self, self.close_popup)
        self.easy_info_popup = EasyInfoPopup(self, self.close_popup)
        self.popup_host = Gtk.Stack(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, hexpand=True, vexpand=True)
        self.popup_host.add_named(self.eq_popup, "eq")
        self.popup_host.add_named(self.pers_popup, "personalize")
        self.popup_host.add_named(self.easy_info_popup, "easy_info")
        self.popup_backdrop.append(self.popup_host)
        self.root_overlay.add_overlay(self.popup_backdrop)

        self._update_nav_visuals()
        return self.root_overlay

    def set_nav_collapsed(self, collapsed):
        self.nav_collapsed = bool(collapsed)
        self.sidebar.set_size_request(50 if self.nav_collapsed else 200, -1)
        for lbl in self.nav_labels:
            lbl.set_visible(not self.nav_collapsed)
        self.wordmark.set_visible(not self.nav_collapsed)

    def go_to(self, key):
        if key == self.active_page:
            return
        self.close_popup()
        self.stop_try()
        self.stop_mic_test()
        self._stop_tracker_if_running()
        self.active_page = key
        self.page_stack.set_visible_child_name(key)
        self._update_nav_visuals()

        show_vol = key in ("audio", "microphone", "easy_surround")
        self.volume_panel.set_visible(show_vol)
        if show_vol:
            self.volume_panel.set_mode("input" if key == "microphone" else "output")
            self.volume_panel.update_status(self.backend.status())
        if key in ("easy_surround", "sound_sharing"):
            self.pages[key].refresh_devices()
        if key == "sound_sharing":
            self.sharing_page.refresh_volumes()
        if key == "sound_tracker" and self.state["tracker"]:
            self._start_tracker()
        self.sync_all()

    def _update_nav_visuals(self):
        for k, btn in self.nav_buttons.items():
            (btn.add_css_class if k == self.active_page else btn.remove_css_class)("active")
            self.nav_icons[k].queue_draw()

    def open_equalizer(self):
        self.eq_popup.sync()
        self._open_popup("eq")

    def open_personalize(self):
        self.pers_popup.open_sync()
        self._open_popup("personalize")

    def open_easy_info(self):
        self._open_popup("easy_info")

    def _open_popup(self, name):
        self._active_popup = name
        self.popup_host.set_visible_child_name(name)
        self.popup_backdrop.set_visible(True)

    def close_popup(self):
        if not self._active_popup:
            return
        if self._active_popup == "personalize":
            self.pers_popup.cancel()
        self.stop_try()
        self._active_popup = None
        self.popup_backdrop.set_visible(False)
        self.sync_all()

    def _on_backdrop_click(self, _g, _n, x, y):
        picked = self.popup_backdrop.pick(x, y, Gtk.PickFlags.DEFAULT)
        if picked is self.popup_backdrop or picked is self.popup_host:
            self.close_popup()

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if keyval == Gdk.KEY_Escape and self._active_popup:
            self.close_popup()
            return True
        return False

    def start_try(self):
        self.stop_try()
        self.try_playing = True
        self._sync_try_buttons()
        self.backend.start_try(self._on_try_end)

    def start_surround_try(self):
        self.stop_try()
        self.try_playing = True
        self._sync_try_buttons()
        self.backend.start_surround_try(self._on_try_end)

    def stop_try(self):
        if self.try_playing:
            self.try_playing = False
            self.backend.stop_try()
            self._sync_try_buttons()

    def _on_try_end(self):
        self.try_playing = False
        self._sync_try_buttons()

    def _sync_try_buttons(self):
        for b in (self.audio_page.try_btn, self.surround_page.try_btn, self.eq_popup.try_btn, self.pers_popup.try_btn):
            b.set_playing(self.try_playing)

    def start_mic_test(self):
        self.stop_mic_test()
        self.mic_testing = True
        self.mic_page.try_btn.set_playing(True)
        self.backend.start_mic_test(self._on_mic_level, self._on_mic_end)

    def stop_mic_test(self):
        if self.mic_testing:
            self.mic_testing = False
            self.backend.stop_mic_test()
            self.mic_page.try_btn.set_playing(False)
            self.mic_page.set_level(0.0)

    def _on_mic_level(self, lvl):
        if self.mic_testing:
            self.mic_page.set_level(lvl)

    def _on_mic_end(self):
        self.mic_testing = False
        self.mic_page.try_btn.set_playing(False)
        self.mic_page.set_level(0.0)

    def _start_tracker(self):
        if not self._tracker_running and self.state["tracker"] and self.active_page == "sound_tracker":
            self._tracker_running = True
            self.backend.start_tracker(self._on_tracker_data)

    def _stop_tracker_if_running(self):
        if self._tracker_running:
            self._tracker_running = False
            self.backend.stop_tracker()
            self.tracker_page.set_sources([])

    def _on_tracker_data(self, sources):
        if self._tracker_running:
            self.tracker_page.set_sources(sources)

    def apply_theme(self):
        pref = self.state.get("theme", "system")
        light = (pref == "light") or (pref == "system" and widgets.detect_system_light())
        self.is_light = light
        (self.add_css_class if light else self.remove_css_class)("light")

        gset = Gtk.Settings.get_default()
        if gset is not None:
            if hasattr(Gtk, "InterfaceColorScheme") and hasattr(gset.props, "gtk_interface_color_scheme"):
                scheme = Gtk.InterfaceColorScheme.LIGHT if light else Gtk.InterfaceColorScheme.DARK
                gset.set_property("gtk-interface-color-scheme", scheme)
            else:
                gset.set_property("gtk-application-prefer-dark-theme", not light)

        self.ham_ico.queue_draw()
        self.wordmark.queue_draw()
        for da in self._chrome_icons:
            da.queue_draw()
        for ico in self.nav_icons.values():
            ico.queue_draw()
        self.volume_panel.set_light(light)
        for p in self.pages.values():
            p.set_light(light)
        for pop in (self.eq_popup, self.pers_popup, self.easy_info_popup):
            pop.set_light(light)

    def sync_all(self):
        self.syncing = True
        try:
            for p in self.pages.values():
                p.sync()
            if self._active_popup == "eq":
                self.eq_popup.sync()
            if self.active_page == "sound_tracker":
                if self.state["tracker"]:
                    self._start_tracker()
                else:
                    self._stop_tracker_if_running()
        finally:
            self.syncing = False

    def _poll_status(self):
        st = self.backend.status()
        self.volume_panel.update_status(st)
        self.audio_page.update_status(st)
        self.surround_page.update_status(st)
        self.sharing_page.update_status(st)
        self.settings_page.update_status(st)

        dev_key = (st.get("device"), st.get("mic")) if st else None
        self._polls = getattr(self, "_polls", 0) + 1
        if dev_key == self._last_device_key and self._polls % 3 == 0 and self.active_page in ("easy_surround", "sound_sharing"):
            self.pages[self.active_page].refresh_devices()      # something may have been plugged in or out
        if dev_key != self._last_device_key:
            self._last_device_key = dev_key
            if self.active_page in ("audio", "microphone", "easy_surround"):
                self.volume_panel.refresh_volume()
            if self.active_page in ("easy_surround", "sound_sharing"):
                self.pages[self.active_page].refresh_devices()
            if self.active_page == "sound_sharing":
                self.sharing_page.refresh_volumes()
        return GLib.SOURCE_CONTINUE

    def _on_close(self, *_):
        if getattr(self, "_poll_id", 0):
            GLib.source_remove(self._poll_id)
            self._poll_id = 0
        self.stop_try()
        self.stop_mic_test()
        self._stop_tracker_if_running()
        self.backend.flush()
        return False
