"""Custom accessible GTK 4 + Cairo widgets for Linhimic."""
import math
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, Gtk, Pango  # noqa: E402

from . import art  # noqa: E402


def named(widget, text, role=None):
    """Assign an accessible label (and optional role) to a widget."""
    if role is not None and hasattr(widget, "set_accessible_role"):
        widget.set_accessible_role(role)
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    return widget


def detect_system_light():
    """Return True only if the desktop explicitly prefers a light color scheme."""
    try:
        src = Gio.SettingsSchemaSource.get_default()
        if src and src.lookup("org.gnome.desktop.interface", True):
            gs = Gio.Settings.new("org.gnome.desktop.interface")
            if "color-scheme" in gs.list_keys():
                return gs.get_string("color-scheme") == "prefer-light"
    except Exception:
        pass
    return False


class _CairoInteractive(Gtk.DrawingArea):
    """Base for focusable, hoverable DrawingArea controls."""

    def __init__(self, width=-1, height=-1):
        super().__init__()
        if width > 0 or height > 0:
            self.set_size_request(width, height)
        self.set_focusable(True)
        self.set_can_focus(True)
        self._hover = False
        self._light = False

        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self._set_hover(True))
        motion.connect("leave", lambda *_: self._set_hover(False))
        self.add_controller(motion)

        focus = Gtk.EventControllerFocus()
        focus.connect("enter", lambda *_: self.queue_draw())
        focus.connect("leave", lambda *_: self.queue_draw())
        self.add_controller(focus)

    def _set_hover(self, h):
        if self._hover != h:
            self._hover = h
            self.queue_draw()

    def set_light(self, light):
        if self._light != light:
            self._light = light
            self.queue_draw()


class HexToggle(_CairoInteractive):
    """Hexagon power switch matching the Nahimic aesthetic."""

    def __init__(self, label_text, on_toggle, width=34, height=38):
        super().__init__(width, height)
        self._active = False
        self._on_toggle = on_toggle
        named(self, label_text, Gtk.AccessibleRole.CHECKBOX)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("released", self._on_click)
        self.add_controller(click)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def get_active(self):
        return self._active

    def set_active(self, active, emit=False):
        active = bool(active)
        changed = self._active != active
        self._active = active
        self.update_state(
            [Gtk.AccessibleState.CHECKED],
            [int(Gtk.AccessibleTristate.TRUE if active else Gtk.AccessibleTristate.FALSE)],
        )
        self.queue_draw()
        if emit and changed and self._on_toggle:
            self._on_toggle(active)

    def _activate(self):
        if not self.get_sensitive():
            return
        self.grab_focus()
        self.set_active(not self._active, emit=True)

    def _on_click(self, _gesture, _n, x, y):
        if 0 <= x <= self.get_width() and 0 <= y <= self.get_height():
            self._activate()

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if keyval in (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._activate()
            return True
        return False

    def _draw(self, _area, cr, w, h):
        p = art.palette(self._light)
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) * 0.44
        sens = self.get_sensitive()

        if self._active and sens:
            # Soft radial teal glow strictly inside bounds
            rg_r = min(cx, cy) - 1.0
            g = art.cairo.RadialGradient(cx, cy, 1, cx, cy, rg_r)
            g.add_color_stop_rgba(0.0, *art._rgba(p["cyan"], 0.34 if not self._light else 0.22))
            g.add_color_stop_rgba(0.6, *art._rgba(p["cyan"], 0.12))
            g.add_color_stop_rgba(1.0, *art._rgba(p["cyan"], 0.0))
            cr.set_source(g)
            cr.arc(cx, cy, rg_r, 0, math.tau)
            cr.fill()

        art.draw_hexagon_path(cr, cx, cy, r)
        if not sens:
            cr.set_source_rgba(*art._rgba(p["bg"], 0.5))
            cr.fill_preserve()
            cr.set_source_rgba(*art._rgba(p["dim"], 0.55))
            cr.set_line_width(1.3)
            cr.stroke()
            art.draw_power_glyph(cr, cx, cy, r * 0.40, p["dim"], 0.55, 1.4)
        elif self._active:
            fill_col = "#166270" if not self._light else "#008ca3"
            stroke_col = "#00c8e2" if not self._light else "#006f82"
            cr.set_source_rgba(*art._rgba(fill_col, 0.92 if not self._hover else 1.0))
            cr.fill_preserve()
            cr.set_source_rgba(*art._rgba(stroke_col, 0.95))
            cr.set_line_width(1.5)
            cr.stroke()
            art.draw_power_glyph(cr, cx, cy, r * 0.40, "#ffffff", 0.96, 1.5)
        else:
            fill_col = "#182636" if not self._light else "#e3e9ef"
            stroke_col = p["muted"] if self._hover else p["dim"]
            cr.set_source_rgba(*art._rgba(fill_col, 0.85))
            cr.fill_preserve()
            cr.set_source_rgba(*art._rgba(stroke_col, 0.9))
            cr.set_line_width(1.4)
            cr.stroke()
            art.draw_power_glyph(cr, cx, cy, r * 0.40, p["fg"] if self._hover else p["muted"], 0.85, 1.5)

        if self.has_focus():
            art.draw_hexagon_path(cr, cx, cy, r + 2.5)
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.85))
            cr.set_line_width(1.2)
            cr.stroke()


class HexTryButton(_CairoInteractive):
    """Hexagon Play/Stop or Mic-Test button."""

    def __init__(self, label_text, on_click, kind="play", width=44, height=50):
        super().__init__(width, height)
        self._playing = False
        self._kind = kind
        self._on_click = on_click
        named(self, label_text, Gtk.AccessibleRole.TOGGLE_BUTTON)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("released", self._released)
        self.add_controller(click)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def set_playing(self, playing):
        playing = bool(playing)
        if self._playing != playing:
            self._playing = playing
            self.update_state(
                [Gtk.AccessibleState.PRESSED],
                [int(Gtk.AccessibleTristate.TRUE if playing else Gtk.AccessibleTristate.FALSE)],
            )
            self.queue_draw()

    def _trigger(self):
        if self.get_sensitive() and self._on_click:
            self.grab_focus()
            self._on_click()

    def _released(self, _g, _n, x, y):
        if 0 <= x <= self.get_width() and 0 <= y <= self.get_height():
            self._trigger()

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if keyval in (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._trigger()
            return True
        return False

    def _draw(self, _area, cr, w, h):
        p = art.palette(self._light)
        cx, cy = w / 2.0, h / 2.0
        r = min(w, h) * 0.44
        if self._playing:
            rg_r = min(cx, cy) - 1.0
            g = art.cairo.RadialGradient(cx, cy, 1, cx, cy, rg_r)
            g.add_color_stop_rgba(0.0, *art._rgba(p["cyan"], 0.34))
            g.add_color_stop_rgba(1.0, *art._rgba(p["cyan"], 0.0))
            cr.set_source(g)
            cr.arc(cx, cy, rg_r, 0, math.tau)
            cr.fill()

        art.draw_hexagon_path(cr, cx, cy, r)
        bg = "#1b3344" if self._playing else ("#1a2736" if not self._light else "#e5ebf1")
        border = p["cyan"] if self._playing else (p["fg"] if self._hover else p["muted"])
        cr.set_source_rgba(*art._rgba(bg, 0.94))
        cr.fill_preserve()
        cr.set_source_rgba(*art._rgba(border, 0.9))
        cr.set_line_width(1.4)
        cr.stroke()

        cr.set_source_rgba(*art._rgba(p["fg"], 0.94))
        if self._playing:
            cr.rectangle(cx - 5, cy - 5, 10, 10)
            cr.fill()
        elif self._kind == "mic":
            cr.set_line_width(1.4)
            cr.arc(cx, cy - 3, 3.0, math.pi, 0)
            cr.line_to(cx + 3.0, cy + 2)
            cr.arc(cx, cy + 2, 3.0, 0, math.pi)
            cr.close_path()
            cr.stroke()
            cr.move_to(cx, cy + 5)
            cr.line_to(cx, cy + 8)
            cr.move_to(cx - 3.5, cy + 8)
            cr.line_to(cx + 3.5, cy + 8)
            cr.stroke()
        else:
            cr.move_to(cx - 4.5, cy - 6.5)
            cr.line_to(cx + 7.0, cy)
            cr.line_to(cx - 4.5, cy + 6.5)
            cr.close_path()
            cr.fill()

        if self.has_focus():
            art.draw_hexagon_path(cr, cx, cy, r + 2.5)
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.85))
            cr.set_line_width(1.2)
            cr.stroke()


class BarSlider(_CairoInteractive):
    """Custom center-filled or bar slider with small white triangle marker."""

    def __init__(
        self,
        lo,
        hi,
        step,
        default,
        on_change,
        label_text,
        vertical=False,
        center_fill=None,
        width=155,
        height=26,
        eq_style=False,
    ):
        super().__init__(width, height)
        self._lo = float(lo)
        self._hi = float(hi)
        self._step = float(step)
        self._default = float(default)
        self._value = float(default)
        self._on_change = on_change
        self._vertical = vertical
        self._center_fill = (lo < 0 < hi) if center_fill is None else bool(center_fill)
        self._eq_style = eq_style
        self.dragging = False
        self._drag_start_val = self._value

        named(self, label_text, Gtk.AccessibleRole.SLIDER)
        self._update_a11y()
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_press)
        click.connect("released", self._on_release)
        self.add_controller(click)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.add_controller(drag)

        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def _update_a11y(self):
        self.update_property(
            [Gtk.AccessibleProperty.VALUE_MIN, Gtk.AccessibleProperty.VALUE_MAX, Gtk.AccessibleProperty.VALUE_NOW],
            [self._lo, self._hi, self._value],
        )

    def get_value(self):
        return self._value

    def set_value(self, v, emit=False):
        v = max(self._lo, min(self._hi, float(v)))
        if self._step > 0:
            steps = round((v - self._lo) / self._step)
            v = max(self._lo, min(self._hi, self._lo + steps * self._step))
            if self._step >= 1.0:
                v = round(v, 4)
        changed = abs(v - self._value) > 1e-6
        self._value = v
        self._update_a11y()
        self.queue_draw()
        if emit and changed and self._on_change:
            self._on_change(self._value)

    def _pos_to_val(self, x, y):
        w, h = self.get_width(), self.get_height()
        pad = 3.0
        if self._vertical:
            span = max(1.0, h - 2 * pad)
            frac = 1.0 - max(0.0, min(1.0, (y - pad) / span))
        else:
            span = max(1.0, w - 2 * pad)
            frac = max(0.0, min(1.0, (x - pad) / span))
        return self._lo + frac * (self._hi - self._lo)

    def _on_press(self, _g, n_press, x, y):
        if not self.get_sensitive():
            return
        self.grab_focus()
        if n_press == 2:
            self.set_value(self._default, emit=True)
            return
        self.set_value(self._pos_to_val(x, y), emit=True)

    def _on_release(self, _g, _n, _x, _y):
        self.dragging = False

    def _drag_begin(self, _g, x, y):
        if not self.get_sensitive():
            return
        self.dragging = True
        self._drag_origin = (x, y)
        self.set_value(self._pos_to_val(x, y), emit=True)

    def _drag_update(self, _g, dx, dy):
        if not self.get_sensitive() or not self.dragging:
            return
        ox, oy = self._drag_origin
        self.set_value(self._pos_to_val(ox + dx, oy + dy), emit=True)

    def _drag_end(self, _g, _dx, _dy):
        self.dragging = False

    def _on_scroll(self, _ctrl, _dx, dy):
        if not self.get_sensitive():
            return False
        delta = -dy if dy else 0.0
        if delta:
            self.set_value(self._value + (self._step if delta > 0 else -self._step), emit=True)
        return True

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if not self.get_sensitive():
            return False
        inc = (Gdk.KEY_Right, Gdk.KEY_KP_Right, Gdk.KEY_Up, Gdk.KEY_KP_Up)
        dec = (Gdk.KEY_Left, Gdk.KEY_KP_Left, Gdk.KEY_Down, Gdk.KEY_KP_Down)
        if keyval in inc:
            self.set_value(self._value + self._step, emit=True)
            return True
        if keyval in dec:
            self.set_value(self._value - self._step, emit=True)
            return True
        if keyval == Gdk.KEY_Page_Up:
            self.set_value(self._value + 5 * self._step, emit=True)
            return True
        if keyval == Gdk.KEY_Page_Down:
            self.set_value(self._value - 5 * self._step, emit=True)
            return True
        if keyval == Gdk.KEY_Home:
            self.set_value(self._lo, emit=True)
            return True
        if keyval == Gdk.KEY_End:
            self.set_value(self._hi, emit=True)
            return True
        if keyval in (Gdk.KEY_0, Gdk.KEY_KP_0, Gdk.KEY_BackSpace, Gdk.KEY_Delete):
            self.set_value(self._default, emit=True)
            return True
        return False

    def _draw(self, _area, cr, w, h):
        p = art.palette(self._light)
        sens = self.get_sensitive()
        alpha = 1.0 if sens else 0.42
        pad = 3.0
        frac = (self._value - self._lo) / max(1e-6, self._hi - self._lo)
        mid_val = 0.0 if (self._lo < 0 < self._hi) else (self._lo + self._hi) * 0.5
        mid_frac = (mid_val - self._lo) / max(1e-6, self._hi - self._lo)

        track_col = "#2b3d4b" if not self._light else "#cfd8e0"
        if self._eq_style and not self._light:
            track_col = "#0f1a26"
        fill_col = "#00c8e2" if not self._eq_style else "#0b6c7f"
        if self._light:
            fill_col = "#0098b3" if not self._eq_style else "#008ca3"

        if self._vertical:
            bar_w = 14.0
            bx = (w - bar_w) / 2.0 + 3.0
            span = max(10.0, h - 2 * pad)
            by = pad
            # Track
            cr.set_source_rgba(*art._rgba(track_col, alpha))
            cr.rectangle(bx, by, bar_w, span)
            cr.fill()
            # Fill from center
            vy = by + (1.0 - frac) * span
            cy = by + (1.0 - mid_frac) * span
            cr.set_source_rgba(*art._rgba(fill_col, alpha))
            y0, y1 = min(vy, cy), max(vy, cy)
            if y1 - y0 < 1.5:
                y0, y1 = vy - 0.75, vy + 0.75
            cr.rectangle(bx, y0, bar_w, y1 - y0)
            cr.fill()
            # 1 px white zero line
            cr.set_source_rgba(*art._rgba(p["fg"], 0.85 * alpha))
            cr.rectangle(bx, round(cy), bar_w, 1.0)
            cr.fill()
            # Small white triangle marker on left (5x6)
            tx = bx - 1.5
            cr.set_source_rgba(*art._rgba(p["fg"], alpha))
            cr.move_to(tx, vy)
            cr.line_to(tx - 5.0, vy - 3.0)
            cr.line_to(tx - 5.0, vy + 3.0)
            cr.close_path()
            cr.fill()
        else:
            bar_h = 20.0
            by = h - bar_h
            span = max(10.0, w - 2 * pad)
            bx = pad
            # Square track
            cr.set_source_rgba(*art._rgba(track_col, alpha))
            cr.rectangle(bx, by, span, bar_h)
            cr.fill()

            vx = bx + frac * span
            if self._center_fill:
                cx = bx + mid_frac * span
                x0, x1 = min(vx, cx), max(vx, cx)
                if x1 - x0 < 1.5:
                    x0, x1 = vx - 0.75, vx + 0.75
                cr.set_source_rgba(*art._rgba(fill_col, alpha))
                cr.rectangle(x0, by, x1 - x0, bar_h)
                cr.fill()
                # 1 px white line at zero
                cr.set_source_rgba(*art._rgba(p["fg"], 0.88 * alpha))
                cr.rectangle(round(cx), by, 1.0, bar_h)
                cr.fill()
            else:
                cr.set_source_rgba(*art._rgba(fill_col, alpha))
                cr.rectangle(bx, by, max(1.0, vx - bx), bar_h)
                cr.fill()
                # 1 px white line at zero (left for 0..N, right for -N..0)
                zx = bx if self._lo >= 0 else (bx + span - 1.0)
                cr.set_source_rgba(*art._rgba(p["fg"], 0.75 * alpha))
                cr.rectangle(round(zx), by, 1.0, bar_h)
                cr.fill()

            # Hover brighten
            if self._hover and sens:
                cr.set_source_rgba(*art._rgba(p["fg"], 0.08))
                cr.rectangle(bx, by, span, bar_h)
                cr.fill()

            # Small white triangle marker above bar (5x6)
            ty = by - 1.0
            cr.set_source_rgba(*art._rgba(p["fg"], alpha))
            cr.move_to(vx, ty)
            cr.line_to(vx - 3.0, ty - 4.5)
            cr.line_to(vx + 3.0, ty - 4.5)
            cr.close_path()
            cr.fill()

        if self.has_focus():
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.85))
            cr.set_line_width(1.2)
            cr.rectangle(0.6, 0.6, w - 1.2, h - 1.2)
            cr.stroke()


class VolumeSlider(_CairoInteractive):
    """Tall thin vertical volume slider with white pill thumb."""

    def __init__(self, label_text, on_change, width=44, height=180):
        super().__init__(width, height)
        self.set_vexpand(True)
        self._value = 0.75
        self._muted = False
        self._on_change = on_change
        self.dragging = False

        named(self, label_text, Gtk.AccessibleRole.SLIDER)
        self.update_property(
            [Gtk.AccessibleProperty.VALUE_MIN, Gtk.AccessibleProperty.VALUE_MAX, Gtk.AccessibleProperty.VALUE_NOW],
            [0.0, 1.0, self._value],
        )
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("pressed", self._on_press)
        click.connect("released", lambda *_: setattr(self, "dragging", False))
        self.add_controller(click)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", lambda *_: setattr(self, "dragging", False))
        self.add_controller(drag)

        scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
        scroll.connect("scroll", self._on_scroll)
        self.add_controller(scroll)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def set_muted(self, muted):
        muted = bool(muted)
        if self._muted != muted:
            self._muted = muted
            self.queue_draw()

    def get_value(self):
        return self._value

    def set_value(self, v, emit=False):
        v = max(0.0, min(1.0, float(v)))
        changed = abs(v - self._value) > 1e-4
        self._value = v
        self.update_property([Gtk.AccessibleProperty.VALUE_NOW], [self._value])
        self.queue_draw()
        if emit and changed and self._on_change:
            self._on_change(self._value)

    def _y_to_val(self, y):
        pad = 12.0
        span = max(1.0, self.get_height() - 2 * pad)
        return 1.0 - max(0.0, min(1.0, (y - pad) / span))

    def _on_press(self, _g, n_press, _x, y):
        if not self.get_sensitive():
            return
        self.grab_focus()
        if n_press == 2:
            self.set_value(0.5, emit=True)
            return
        self.set_value(self._y_to_val(y), emit=True)

    def _drag_begin(self, _g, _x, y):
        if not self.get_sensitive():
            return
        self.dragging = True
        self._drag_y0 = y
        self.set_value(self._y_to_val(y), emit=True)

    def _drag_update(self, _g, _dx, dy):
        if self.get_sensitive() and self.dragging:
            self.set_value(self._y_to_val(self._drag_y0 + dy), emit=True)

    def _on_scroll(self, _ctrl, _dx, dy):
        if not self.get_sensitive():
            return False
        if dy:
            self.set_value(self._value + (-0.04 if dy > 0 else 0.04), emit=True)
        return True

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if not self.get_sensitive():
            return False
        if keyval in (Gdk.KEY_Up, Gdk.KEY_KP_Up, Gdk.KEY_Right):
            self.set_value(self._value + 0.05, emit=True)
            return True
        if keyval in (Gdk.KEY_Down, Gdk.KEY_KP_Down, Gdk.KEY_Left):
            self.set_value(self._value - 0.05, emit=True)
            return True
        if keyval == Gdk.KEY_Page_Up:
            self.set_value(self._value + 0.15, emit=True)
            return True
        if keyval == Gdk.KEY_Page_Down:
            self.set_value(self._value - 0.15, emit=True)
            return True
        if keyval == Gdk.KEY_Home:
            self.set_value(0.0, emit=True)
            return True
        if keyval == Gdk.KEY_End:
            self.set_value(1.0, emit=True)
            return True
        return False

    def _draw(self, _area, cr, w, h):
        p = art.palette(self._light)
        cx = w / 2.0
        pad = 12.0
        span = max(10.0, h - 2 * pad)
        ty = pad + (1.0 - self._value) * span
        sens = self.get_sensitive()
        alpha = 1.0 if sens else 0.4

        # Top unfilled track
        cr.set_source_rgba(*art._rgba("#354c5a" if not self._light else "#c5cfd9", alpha))
        cr.set_line_width(2.0)
        cr.move_to(cx, pad)
        cr.line_to(cx, ty)
        cr.stroke()

        # Bottom filled track
        fill_col = p["dim"] if self._muted else ("#20889c" if not self._light else "#008ca3")
        cr.set_source_rgba(*art._rgba(fill_col, alpha))
        cr.move_to(cx, ty)
        cr.line_to(cx, pad + span)
        cr.stroke()

        # White pill thumb (24x8)
        pw, ph = 24.0, 8.0
        r = ph / 2.0
        x0, y0 = cx - pw / 2.0, ty - ph / 2.0
        cr.new_sub_path()
        cr.arc(x0 + r, y0 + r, r, math.pi * 0.5, math.pi * 1.5)
        cr.arc(x0 + pw - r, y0 + r, r, -math.pi * 0.5, math.pi * 0.5)
        cr.close_path()
        pill_col = "#ffffff" if not self._light else "#182430"
        if self._muted:
            pill_col = p["muted"]
        cr.set_source_rgba(*art._rgba(pill_col, alpha))
        cr.fill()
        if self._hover or self.has_focus():
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.85))
            cr.set_line_width(1.4)
            cr.new_sub_path()
            cr.arc(x0 + r, y0 + r, r + 1.5, math.pi * 0.5, math.pi * 1.5)
            cr.arc(x0 + pw - r, y0 + r, r + 1.5, -math.pi * 0.5, math.pi * 0.5)
            cr.close_path()
            cr.stroke()


class HexRadio(_CairoInteractive):
    """Small hexagon radio button for Theme selection."""

    def __init__(self, label_text, on_select):
        super().__init__(16, 16)
        self._selected = False
        self._on_select = on_select
        named(self, label_text, Gtk.AccessibleRole.RADIO)
        self.set_draw_func(self._draw)

        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self._trigger())
        self.add_controller(click)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

    def set_selected(self, sel):
        sel = bool(sel)
        if self._selected != sel:
            self._selected = sel
            self.update_state(
                [Gtk.AccessibleState.CHECKED],
                [int(Gtk.AccessibleTristate.TRUE if sel else Gtk.AccessibleTristate.FALSE)],
            )
            self.queue_draw()

    def _trigger(self):
        self.grab_focus()
        if self._on_select:
            self._on_select()

    def _on_key(self, _ctrl, keyval, _keycode, _state):
        if keyval in (Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._trigger()
            return True
        return False

    def _draw(self, _area, cr, w, h):
        p = art.palette(self._light)
        cx, cy = w / 2.0, h / 2.0
        r = 6.2
        art.draw_hexagon_path(cr, cx, cy, r)
        if self._selected:
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.25))
            cr.fill_preserve()
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.95))
            cr.set_line_width(1.6)
            cr.stroke()
            cr.set_source_rgba(*art._rgba(p["cyan"], 1.0))
            cr.arc(cx, cy, 2.3, 0, math.tau)
            cr.fill()
        else:
            cr.set_source_rgba(*art._rgba(p["muted"], 0.85))
            cr.set_line_width(1.3)
            cr.stroke()
        if self.has_focus():
            art.draw_hexagon_path(cr, cx, cy, r + 2.0)
            cr.set_source_rgba(*art._rgba(p["cyan"], 0.8))
            cr.set_line_width(1.0)
            cr.stroke()


def make_label(text, *classes, xalign=0.0, wrap=False, ellipsize=False, lines=0, **kw):
    lbl = Gtk.Label(label=text, xalign=xalign, **kw)
    if wrap:
        lbl.set_wrap(True)
        lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if ellipsize:
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
    if lines > 0:
        lbl.set_lines(lines)
    for c in classes:
        lbl.add_css_class(c)
    return lbl
