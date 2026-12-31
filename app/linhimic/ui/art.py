"""Original Cairo vector artwork, icons, and illustrations for Linhimic."""
import math
import cairo


def _rgba(hex_color, alpha=1.0):
    h = hex_color.lstrip("#")
    return int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0, alpha


def palette(light=False):
    if light:
        return {
            "cyan": "#008ca3",
            "teal": "#0d8a96",
            "teal_bright": "#00a8b8",
            "fg": "#182430",
            "muted": "#5d6b7a",
            "dim": "#9aa6b2",
            "line": "#c6d0da",
            "bg": "#f3f6f9",
            "card": "#ffffff",
            "wire": "#4f6275",
        }
    return {
        "cyan": "#00e2ff",
        "teal": "#13b0b3",
        "teal_bright": "#72f8d5",
        "fg": "#ffffff",
        "muted": "#899098",
        "dim": "#4b5866",
        "line": "#2a3a4a",
        "bg": "#132031",
        "card": "#192536",
        "wire": "#587085",
    }


def _hex_points(cx, cy, r):
    return [(cx + r * math.cos(math.radians(60 * i - 90)),
             cy + r * math.sin(math.radians(60 * i - 90))) for i in range(6)]


def draw_hexagon_path(cr, cx, cy, r):
    pts = _hex_points(cx, cy, r)
    cr.move_to(*pts[0])
    for x, y in pts[1:]:
        cr.line_to(x, y)
    cr.close_path()


def draw_power_glyph(cr, cx, cy, r, color, alpha=1.0, lw=1.5):
    cr.save()
    cr.set_source_rgba(*_rgba(color, alpha))
    cr.set_line_width(lw)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx, cy + 0.5, r, math.radians(-52), math.radians(232))
    cr.stroke()
    cr.move_to(cx, cy - r - 1.5)
    cr.line_to(cx, cy + 0.5)
    cr.stroke()
    cr.restore()


def draw_nav_icon(cr, w, h, name, active=False, light=False):
    """Thin outline navigation icon; soft round glow stays strictly inside bounds."""
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    if active:
        r_glow = min(cx, cy) - 1.5
        g = cairo.RadialGradient(cx, cy, 0.5, cx, cy, r_glow)
        g.add_color_stop_rgba(0.0, *_rgba(p["cyan"], 0.42 if not light else 0.24))
        g.add_color_stop_rgba(0.45, *_rgba(p["cyan"], 0.16 if not light else 0.08))
        g.add_color_stop_rgba(0.80, *_rgba(p["cyan"], 0.03))
        g.add_color_stop_rgba(1.0, *_rgba(p["cyan"], 0.0))
        cr.set_source(g)
        cr.arc(cx, cy, r_glow, 0, math.tau)
        cr.fill()

    col = p["cyan"] if active else p["muted"]
    cr.save()
    cr.set_source_rgba(*_rgba(col, 0.96 if active else 0.88))
    cr.set_line_width(1.15)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    if name == "audio":
        cr.move_to(cx - 5.2, cy - 2.2)
        cr.line_to(cx - 2.5, cy - 2.2)
        cr.line_to(cx + 1.2, cy - 5.2)
        cr.line_to(cx + 1.2, cy + 5.2)
        cr.line_to(cx - 2.5, cy + 2.2)
        cr.line_to(cx - 5.2, cy + 2.2)
        cr.close_path()
        cr.stroke()
        cr.arc(cx + 2.0, cy, 3.6, -0.7, 0.7)
        cr.stroke()
        cr.arc(cx + 2.0, cy, 6.2, -0.65, 0.65)
        cr.stroke()
    elif name == "microphone":
        cr.arc(cx, cy - 2.4, 2.3, math.pi, 0)
        cr.line_to(cx + 2.3, cy + 0.6)
        cr.arc(cx, cy + 0.6, 2.3, 0, math.pi)
        cr.close_path()
        cr.stroke()
        cr.arc(cx, cy + 0.6, 4.6, 0.15, math.pi - 0.15)
        cr.stroke()
        cr.move_to(cx, cy + 5.2)
        cr.line_to(cx, cy + 7.2)
        cr.move_to(cx - 2.8, cy + 7.2)
        cr.line_to(cx + 2.8, cy + 7.2)
        cr.stroke()
    elif name == "easy_surround":
        cr.arc(cx, cy, 2.0, 0, math.tau)
        cr.stroke()
        cr.arc(cx, cy, 4.8, -0.9, 0.9)
        cr.stroke()
        cr.arc(cx, cy, 4.8, math.pi - 0.9, math.pi + 0.9)
        cr.stroke()
        cr.arc(cx, cy, 7.2, -0.6, 0.6)
        cr.stroke()
        cr.arc(cx, cy, 7.2, math.pi - 0.6, math.pi + 0.6)
        cr.stroke()
    elif name == "sound_tracker":
        cr.arc(cx, cy, 6.6, 0, math.tau)
        cr.stroke()
        cr.arc(cx, cy, 2.0, 0, math.tau)
        cr.stroke()
        cr.move_to(cx, cy)
        cr.line_to(cx + 4.6, cy - 4.6)
        cr.stroke()
    elif name == "sound_sharing":
        cr.arc(cx - 2.5, cy - 2.2, 2.2, 0, math.tau)
        cr.stroke()
        cr.arc(cx - 2.5, cy + 5.2, 4.0, math.pi + 0.3, -0.3)
        cr.stroke()
        cr.arc(cx + 3.1, cy - 2.2, 1.9, 0, math.tau)
        cr.stroke()
        cr.arc(cx + 3.1, cy + 5.2, 3.6, -1.2, -0.25)
        cr.stroke()
    elif name == "settings":
        cr.arc(cx, cy, 2.6, 0, math.tau)
        cr.stroke()
        for i in range(8):
            a = i * math.tau / 8
            cr.move_to(cx + 4.5 * math.cos(a), cy + 4.5 * math.sin(a))
            cr.line_to(cx + 6.6 * math.cos(a), cy + 6.6 * math.sin(a))
        cr.stroke()
        cr.arc(cx, cy, 4.8, 0, math.tau)
        cr.stroke()
    cr.restore()


def draw_hamburger(cr, w, h, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    cr.save()
    cr.set_source_rgba(*_rgba(p["fg"], 0.88))
    cr.set_line_width(1.3)
    for dy in (-4.5, 0.0, 4.5):
        cr.move_to(cx - 7.5, cy + dy)
        cr.line_to(cx + 7.5, cy + dy)
    cr.stroke()
    cr.restore()


def draw_chrome_icon(cr, w, h, kind, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    cr.save()
    cr.set_source_rgba(*_rgba(p["fg"], 0.88))
    cr.set_line_width(1.1)
    if kind == "minimize":
        cr.move_to(cx - 5, cy + 0.5)
        cr.line_to(cx + 5, cy + 0.5)
        cr.stroke()
    elif kind == "maximize":
        cr.rectangle(cx - 4.5, cy - 4.5, 9, 9)
        cr.stroke()
    elif kind == "restore":
        cr.rectangle(cx - 5, cy - 2.5, 7.5, 7.5)
        cr.stroke()
        cr.move_to(cx - 2.5, cy - 2.5)
        cr.line_to(cx - 2.5, cy - 5)
        cr.line_to(cx + 5, cy - 5)
        cr.line_to(cx + 5, cy + 2.5)
        cr.line_to(cx + 2.5, cy + 2.5)
        cr.stroke()
    elif kind == "close":
        cr.move_to(cx - 4.5, cy - 4.5)
        cr.line_to(cx + 4.5, cy + 4.5)
        cr.move_to(cx + 4.5, cy - 4.5)
        cr.line_to(cx - 4.5, cy + 4.5)
        cr.stroke()
    cr.restore()


def draw_linhimic_mark(cr, w, h, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    cr.save()
    cr.set_line_width(1.9)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.set_source_rgba(*_rgba(p["fg"], 0.95))
    cr.move_to(cx - 5.5, cy - 5.5)
    cr.line_to(cx - 5.5, cy + 5.0)
    cr.line_to(cx + 4.5, cy + 5.0)
    cr.stroke()
    cr.set_source_rgba(*_rgba(p["cyan"], 0.95))
    cr.set_line_width(1.6)
    cr.move_to(cx - 1.0, cy + 1.5)
    cr.line_to(cx - 1.0, cy - 3.0)
    cr.move_to(cx + 3.0, cy + 1.5)
    cr.line_to(cx + 3.0, cy - 5.0)
    cr.stroke()
    cr.restore()


def draw_wordmark(cr, w, h, light=False):
    """Original 'Linhimic' sidebar wordmark filling ~130x60."""
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    cr.save()

    # Crisp acoustic arcs + bold 'Linhimic' wordmark
    cr.set_source_rgba(*_rgba(p["cyan"], 0.95))
    cr.set_line_width(1.8)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    wx = cx - 54
    wy = cy - 9
    cr.arc(wx, wy, 4.5, math.radians(125), math.radians(235))
    cr.stroke()
    cr.arc(wx, wy, 8.5, math.radians(128), math.radians(232))
    cr.stroke()

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(24.0)
    ext = cr.text_extents("Linhimic")
    tx = cx - ext.width / 2.0 + 6.0
    ty = cy - 2.0
    cr.set_source_rgba(*_rgba(p["fg"], 0.96))
    cr.move_to(tx, ty)
    cr.show_text("Linhimic")

    # Divider line + LINUX sublabel (~126 px span)
    cr.set_source_rgba(*_rgba(p["muted"], 0.65))
    cr.set_line_width(1.1)
    cr.move_to(cx - 63, cy + 10)
    cr.line_to(cx - 24, cy + 10)
    cr.move_to(cx + 24, cy + 10)
    cr.line_to(cx + 63, cy + 10)
    cr.stroke()

    cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(9.5)
    cr.set_source_rgba(*_rgba(p["muted"], 0.9))
    ext2 = cr.text_extents("LINUX")
    cr.move_to(cx - ext2.width / 2.0, cy + 13.5)
    cr.show_text("LINUX")
    cr.restore()


def draw_profile_icon(cr, w, h, name, active=False, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    col = p["fg"] if active else "#cfd6de"
    if light:
        col = p["fg"] if active else p["muted"]
    cr.save()
    cr.set_source_rgba(*_rgba(col, 0.96))
    cr.set_line_width(1.35)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    if name == "Music":
        cr.arc(cx - 3.5, cy + 6.5, 3.0, 0, math.tau)
        cr.stroke()
        cr.move_to(cx - 0.5, cy + 6.5)
        cr.line_to(cx - 0.5, cy - 8.5)
        cr.curve_to(cx + 4.5, cy - 6.5, cx + 6.5, cy - 3.0, cx + 4.5, cy + 0.5)
        cr.stroke()
    elif name == "Movie":
        cr.rectangle(cx - 9, cy - 3.5, 18, 12)
        cr.stroke()
        cr.move_to(cx - 9, cy - 3.5)
        cr.line_to(cx + 8, cy - 8.5)
        cr.line_to(cx + 9.2, cy - 5.2)
        cr.line_to(cx - 7.8, cy - 0.2)
        cr.stroke()
        for dx in (-4, 1, 6):
            cr.move_to(cx + dx, cy - 3.5)
            cr.line_to(cx + dx - 2.5, cy)
        cr.stroke()
    elif name == "Communication":
        cr.arc(cx - 1.5, cy - 1.0, 7.2, math.radians(-150), math.radians(140))
        cr.line_to(cx - 7.0, cy + 7.5)
        cr.close_path()
        cr.stroke()
        cr.arc(cx + 3.0, cy + 1.5, 5.5, math.radians(-40), math.radians(95))
        cr.stroke()
    elif name == "Gaming":
        cr.move_to(cx - 7, cy - 3)
        cr.line_to(cx + 7, cy - 3)
        cr.curve_to(cx + 11, cy - 3, cx + 11.5, cy + 6, cx + 8, cy + 8)
        cr.line_to(cx + 4.5, cy + 3.5)
        cr.line_to(cx - 4.5, cy + 3.5)
        cr.line_to(cx - 8, cy + 8)
        cr.curve_to(cx - 11.5, cy + 6, cx - 11, cy - 3, cx - 7, cy - 3)
        cr.stroke()
        cr.move_to(cx - 6, cy + 0.5)
        cr.line_to(cx - 2.5, cy + 0.5)
        cr.move_to(cx - 4.25, cy - 1.2)
        cr.line_to(cx - 4.25, cy + 2.2)
        cr.stroke()
        cr.arc(cx + 4.5, cy - 0.5, 1.0, 0, math.tau)
        cr.fill()
        cr.arc(cx + 6.5, cy + 1.5, 1.0, 0, math.tau)
        cr.fill()
    elif name == "Smart":
        for ang in (0, 60, 120):
            cr.save()
            cr.translate(cx, cy)
            cr.rotate(math.radians(ang))
            cr.scale(1.0, 0.42)
            cr.arc(0, 0, 10.5, 0, math.tau)
            cr.restore()
            cr.stroke()
        cr.arc(cx, cy, 2.2, 0, math.tau)
        cr.fill()
    elif name == "Chat":
        for ox, oy, sc in ((-3.5, 0.0, 1.0), (4.0, -1.0, 0.85)):
            cr.arc(cx + ox, cy + oy - 4 * sc, 3.2 * sc, 0, math.tau)
            cr.stroke()
            cr.arc(cx + ox, cy + oy + 7.5 * sc, 5.5 * sc, math.pi + 0.35, -0.35)
            cr.stroke()
    elif name == "Conference":
        for ox, oy, sc in ((-6.5, 0.5, 0.78), (6.5, 0.5, 0.78), (0.0, -0.5, 1.0)):
            cr.arc(cx + ox, cy + oy - 4.2 * sc, 2.9 * sc, 0, math.tau)
            cr.stroke()
            cr.arc(cx + ox, cy + oy + 7.0 * sc, 4.8 * sc, math.pi + 0.4, -0.4)
            cr.stroke()
    cr.restore()


def draw_action_icon(cr, w, h, name, active=False, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    cr.save()
    cr.set_line_width(1.4)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if name == "equalizer":
        for bx, ty in ((-6, -2), (0, 3), (6, -3)):
            cr.set_source_rgba(*_rgba(p["muted"], 0.8))
            cr.move_to(cx + bx, cy - 8)
            cr.line_to(cx + bx, cy + 8)
            cr.stroke()
            cr.set_source_rgba(*_rgba(p["cyan"], 0.95))
            cr.move_to(cx + bx - 2.2, cy + ty)
            cr.line_to(cx + bx + 2.2, cy + ty)
            cr.stroke()
    elif name == "reset":
        cr.set_source_rgba(*_rgba(p["muted"], 0.95))
        cr.arc(cx, cy + 1, 7.5, math.radians(-165), math.radians(15))
        cr.stroke()
        cr.move_to(cx - 7.5, cy - 1.5)
        cr.line_to(cx - 9.5, cy - 6.0)
        cr.move_to(cx - 7.5, cy - 1.5)
        cr.line_to(cx - 3.0, cy - 2.8)
        cr.stroke()
    elif name == "headphones_sm":
        cr.set_source_rgba(*_rgba(p["fg"], 0.9))
        cr.arc(cx, cy + 1, 6.2, math.pi, 0)
        cr.stroke()
        cr.rectangle(cx - 7.8, cy + 1, 2.8, 5.5)
        cr.rectangle(cx + 5.0, cy + 1, 2.8, 5.5)
        cr.stroke()
    elif name == "info":
        cr.set_source_rgba(*_rgba(p["fg"], 0.85))
        cr.arc(cx, cy, 9.5, 0, math.tau)
        cr.stroke()
        cr.arc(cx, cy - 4.2, 1.0, 0, math.tau)
        cr.fill()
        cr.move_to(cx, cy - 1.0)
        cr.line_to(cx, cy + 5.0)
        cr.stroke()
    cr.restore()


def draw_device_icon(cr, w, h, kind, muted=False, light=False, thin=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    col = p["muted"] if muted or kind == "none" else p["fg"]
    cr.save()
    cr.set_source_rgba(*_rgba(col, 0.85))
    cr.set_line_width(1.0 if thin else 1.4)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    s = min(w, h) / 36.0
    cr.translate(cx, cy)
    cr.scale(s, s)

    if kind in ("headphones", "none"):
        cr.arc(0, 1, 11.5, math.pi, 0)
        cr.stroke()
        cr.arc(0, 1, 9.2, math.pi + 0.15, -0.15)
        cr.stroke()
        for sx in (-1, 1):
            cr.rectangle(sx * 9.5 - 2.2, 1.0, 4.4, 9.5)
            cr.stroke()
        if kind == "none":
            cr.set_source_rgba(*_rgba(p["dim"], 0.9))
            cr.move_to(-12, 12)
            cr.line_to(12, -12)
            cr.stroke()
    elif kind == "speakers":
        for sx in (-7.5, 7.5):
            cr.rectangle(sx - 5, -10, 10, 20)
            cr.stroke()
            cr.arc(sx, -4, 2.0, 0, math.tau)
            cr.stroke()
            cr.arc(sx, 4, 3.2, 0, math.tau)
            cr.stroke()
    elif kind == "internal":
        cr.rectangle(-10, -8, 20, 13)
        cr.stroke()
        cr.move_to(-13, 5)
        cr.line_to(13, 5)
        cr.line_to(11, 8.5)
        cr.line_to(-11, 8.5)
        cr.close_path()
        cr.stroke()
        cr.arc(0, -1.5, 3.2, -0.8, 0.8)
        cr.stroke()
    elif kind == "mic":
        cr.arc(0, -4, 4.2, math.pi, 0)
        cr.line_to(4.2, 2.5)
        cr.arc(0, 2.5, 4.2, 0, math.pi)
        cr.close_path()
        cr.stroke()
        cr.arc(0, 2.5, 7.4, 0.15, math.pi - 0.15)
        cr.stroke()
        cr.move_to(0, 9.9)
        cr.line_to(0, 13.5)
        cr.move_to(-5, 13.5)
        cr.line_to(5, 13.5)
        cr.stroke()
    cr.restore()


def draw_mute_icon(cr, w, h, muted=False, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    col = p["cyan"] if muted else p["muted"]
    cr.save()
    cr.set_source_rgba(*_rgba(col, 0.95))
    cr.set_line_width(1.3)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx - 4, cy, 3.8, -0.75, 0.75)
    cr.stroke()
    cr.arc(cx - 4, cy, 6.8, -0.7, 0.7)
    cr.stroke()
    cr.arc(cx - 4, cy, 9.8, -0.65, 0.65)
    cr.stroke()
    if muted:
        cr.move_to(cx - 6, cy + 7)
        cr.line_to(cx + 7, cy - 6)
        cr.stroke()
    cr.restore()


_SURROUND_CACHE = {}


def _render_surround_surface(w, h, variant, active, light):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    cr = cairo.Context(surf)
    p = palette(light)
    cx, cy = w * 0.50, h * 0.52
    sc = min(w / 232.0, h / 232.0)

    # Outer soft radial glow fading completely to 0 before bounds
    max_r = min(cx, cy, w - cx, h - cy) - 2.0
    if active and max_r > 10:
        gx, gy = cx + 10 * sc, cy - 4 * sc
        rg_r = min(gx, gy, w - gx, h - gy) - 1.0
        g = cairo.RadialGradient(gx, gy, 4 * sc, gx, gy, rg_r)
        g.add_color_stop_rgba(0.0, *_rgba(p["teal_bright"], 0.42 if not light else 0.24))
        g.add_color_stop_rgba(0.32, *_rgba(p["teal"], 0.34 if not light else 0.18))
        g.add_color_stop_rgba(0.66, *_rgba("#13373e" if not light else p["teal"], 0.16))
        g.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.0))
        cr.set_source(g)
        cr.arc(gx, gy, rg_r, 0, math.tau)
        cr.fill()

    cr.save()
    cr.translate(cx, cy)
    cr.scale(sc, sc)

    wire = p["teal"] if active else p["wire"]
    rim = p["teal_bright"] if active else p["muted"]

    if variant in ("speakers", "internal"):
        # Original 3D wireframe speaker / desktop surround illustration
        for r in (48, 74, 102, 126):
            cr.set_source_rgba(*_rgba(wire, 0.34 if active else 0.18))
            cr.set_line_width(1.2)
            cr.arc(0, 12, r, math.radians(-168), math.radians(-12))
            cr.stroke()
        # Listener silhouette
        cr.set_source_rgba(*_rgba(rim, 0.85 if active else 0.45))
        cr.set_line_width(1.8)
        cr.arc(0, 14, 18, 0, math.tau)
        cr.stroke()
        cr.move_to(-32, 48)
        cr.curve_to(-26, 28, 26, 28, 32, 48)
        cr.stroke()
        # Left & right angled speakers
        for sx in (-78, 78):
            cr.save()
            cr.translate(sx, -24)
            cr.rotate(math.radians(24 if sx < 0 else -24))
            cr.set_source_rgba(*_rgba(p["bg"], 0.88))
            cr.rectangle(-18, -28, 36, 56)
            cr.fill_preserve()
            cr.set_source_rgba(*_rgba(rim, 0.88 if active else 0.45))
            cr.set_line_width(1.7)
            cr.stroke()
            cr.arc(0, -10, 7, 0, math.tau)
            cr.stroke()
            cr.arc(0, 11, 11, 0, math.tau)
            cr.stroke()
            cr.restore()
        # Wide monitor / laptop
        cr.set_source_rgba(*_rgba(rim, 0.82 if active else 0.45))
        cr.rectangle(-46, -82, 92, 26)
        cr.stroke()
        cr.restore()
        return surf

    # Anatomical human profile facing left, tilted slightly down (~7 deg)
    cr.rotate(math.radians(-6))

    if active:
        # Radial light rays & particles toward upper-right
        for ang, length, al in ((-38, 134, 0.22), (-24, 142, 0.30), (-10, 136, 0.18), (6, 128, 0.14), (-52, 122, 0.16)):
            a = math.radians(ang)
            lg = cairo.LinearGradient(22, -8, 22 + length * math.cos(a), -8 + length * math.sin(a))
            lg.add_color_stop_rgba(0.0, *_rgba(p["teal_bright"], al))
            lg.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.0))
            cr.set_source(lg)
            cr.set_line_width(2.0)
            cr.move_to(22, -8)
            cr.line_to(22 + length * math.cos(a), -8 + length * math.sin(a))
            cr.stroke()

    def build_head_path():
        # Neck front -> chin -> lips -> philtrum -> nose -> brow -> forehead -> crown -> occiput -> nape
        cr.move_to(-32, 116)
        cr.curve_to(-34, 92, -38, 76, -44, 62)     # front throat
        cr.curve_to(-54, 58, -58, 52, -55, 44)     # chin
        cr.curve_to(-54, 39, -52, 36, -55, 32)     # chin cleft
        cr.curve_to(-60, 29, -58, 24, -55, 22)     # lower lip
        cr.curve_to(-61, 19, -60, 14, -55, 11)     # upper lip / philtrum
        cr.curve_to(-60, 7, -71, 2, -68, -6)       # nose tip
        cr.curve_to(-65, -14, -58, -22, -55, -30)  # nose bridge
        cr.curve_to(-57, -36, -56, -44, -54, -52)  # brow
        cr.curve_to(-48, -82, -16, -104, 20, -98)  # forehead & crown
        cr.curve_to(66, -90, 84, -46, 78, 4)       # back of cranium
        cr.curve_to(72, 42, 54, 64, 52, 116)       # nape / neck back
        cr.close_path()

    # Interior shaded silhouette
    cr.save()
    build_head_path()
    ig = cairo.RadialGradient(20, -8, 10, 0, 0, 110)
    if active and not light:
        ig.add_color_stop_rgba(0.0, *_rgba("#134249", 0.92))
        ig.add_color_stop_rgba(0.55, *_rgba("#0e2533", 0.92))
        ig.add_color_stop_rgba(1.0, *_rgba("#0a1622", 0.94))
    elif light:
        ig.add_color_stop_rgba(0.0, *_rgba("#cceef2", 0.72))
        ig.add_color_stop_rgba(1.0, *_rgba("#e5eef4", 0.80))
    else:
        ig.add_color_stop_rgba(0.0, *_rgba("#162333", 0.85))
        ig.add_color_stop_rgba(1.0, *_rgba("#0e1824", 0.88))
    cr.set_source(ig)
    cr.fill()
    cr.restore()

    # Dense 3D cranial wireframe (~28 latitude + ~28 longitude lines clipped to head)
    cr.save()
    build_head_path()
    cr.clip()
    cr.set_line_width(0.75)
    mesh_alpha = 0.44 if active else 0.20
    # Latitude contours following spherical brow/cheek/neck curvature
    for i in range(28):
        t = -0.95 + (i / 27.0) * 2.05
        y = t * 102
        bulge = -14.0 * math.cos(t * 1.15)
        cr.set_source_rgba(*_rgba(wire, mesh_alpha * (0.65 + 0.35 * (1.0 - abs(t) * 0.4))))
        cr.move_to(-80, y + 6)
        cr.curve_to(-22, y + bulge, 30, y + bulge * 0.8, 92, y + 10)
        cr.stroke()
    # Longitude meridians wrapping around skull & neck
    for i in range(28):
        t = -0.95 + (i / 27.0) * 1.95
        x = t * 76
        bow = 16.0 * (0.4 + t * 0.7)
        cr.set_source_rgba(*_rgba(wire, mesh_alpha * (0.55 + 0.45 * math.exp(-t * t))))
        cr.move_to(x - 6, -110)
        cr.curve_to(x + bow, -35, x + bow * 0.9, 45, x - 10, 125)
        cr.stroke()
    cr.restore()

    # Profile rim highlight (bright teal-green along facial profile when active)
    cr.save()
    build_head_path()
    lg_rim = cairo.LinearGradient(-68, -20, 78, 10)
    lg_rim.add_color_stop_rgba(0.0, *_rgba(rim, 0.95 if active else 0.55))
    lg_rim.add_color_stop_rgba(0.45, *_rgba(wire, 0.70 if active else 0.40))
    lg_rim.add_color_stop_rgba(1.0, *_rgba(wire, 0.35 if active else 0.22))
    cr.set_source(lg_rim)
    cr.set_line_width(2.0 if active else 1.4)
    cr.stroke()
    cr.restore()

    # Headband wrapping over crown down to earcup
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_width(9.0)
    cr.set_source_rgba(*_rgba("#0c1824" if not light else "#d8e3ec", 0.95))
    cr.arc(16, -14, 78, math.radians(-105), math.radians(-10))
    cr.stroke_preserve()
    cr.set_line_width(2.0)
    cr.set_source_rgba(*_rgba(rim, 0.9 if active else 0.5))
    cr.stroke()
    cr.restore()

    # Over-ear headphone cup + multi-layered glowing ring
    ex, ey = 26, -2
    if active:
        for r, a, lw in ((44, 0.16, 6.0), (38, 0.36, 4.0), (32, 0.78, 2.5)):
            cr.set_source_rgba(*_rgba(p["teal_bright"] if r <= 34 else p["teal"], a))
            cr.set_line_width(lw)
            cr.arc(ex, ey, r, 0, math.tau)
            cr.stroke()

    cr.set_source_rgba(*_rgba("#0b1622" if not light else "#eef4f8", 0.96))
    cr.arc(ex, ey, 30, 0, math.tau)
    cr.fill_preserve()
    cr.set_source_rgba(*_rgba(rim, 0.95 if active else 0.52))
    cr.set_line_width(2.0)
    cr.stroke()
    cr.set_source_rgba(*_rgba(wire, 0.85 if active else 0.45))
    cr.set_line_width(1.5)
    cr.arc(ex, ey, 20, 0, math.tau)
    cr.stroke()
    cr.arc(ex, ey, 11, 0, math.tau)
    cr.stroke()

    # Subtle trailing cable from earcup
    cr.set_source_rgba(*_rgba(wire, 0.65 if active else 0.35))
    cr.set_line_width(1.4)
    cr.move_to(ex - 6, ey + 30)
    cr.curve_to(ex - 12, ey + 68, ex - 20, ey + 96, ex - 22, 118)
    cr.stroke()

    # Scattered glowing particles streaming upper-right
    if active:
        pts = [
            (62, -48, 2.2, 0.75), (76, -32, 1.6, 0.65), (84, -14, 2.5, 0.80),
            (74, 8, 1.8, 0.60), (92, -38, 1.4, 0.55), (96, -4, 2.0, 0.70),
            (68, 28, 1.7, 0.50), (88, 22, 1.4, 0.45), (58, -68, 1.5, 0.55),
            (102, -22, 1.3, 0.42), (78, 44, 1.8, 0.40), (64, 58, 1.5, 0.35),
        ]
        for px, py, pr, pa in pts:
            cr.set_source_rgba(*_rgba(p["teal_bright"], pa))
            cr.arc(px, py, pr, 0, math.tau)
            cr.fill()

    cr.restore()
    return surf


def draw_surround_art(cr, w, h, variant="headphones", active=True, light=False):
    """Draw cached 278x278 surround illustration."""
    if w <= 0 or h <= 0:
        return
    key = (int(w), int(h), variant, bool(active), bool(light))
    surf = _SURROUND_CACHE.get(key)
    if surf is None:
        if len(_SURROUND_CACHE) >= 16:
            _SURROUND_CACHE.clear()
        surf = _render_surround_surface(int(w), int(h), variant, active, light)
        _SURROUND_CACHE[key] = surf
    cr.set_source_surface(surf, 0, 0)
    cr.paint()


def draw_stabilizer_wave(cr, w, h, active=True, light=False):
    """80x60 angular spiky white waveform with teal band and dotted ceiling/floor."""
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    pad_x = 4.0
    uw = max(12.0, w - 2 * pad_x)
    amp = h * 0.33
    cr.save()

    # Soft teal vertical band behind wave
    if active:
        g = cairo.LinearGradient(0, cy - amp, 0, cy + amp)
        g.add_color_stop_rgba(0.0, *_rgba(p["teal"], 0.04))
        g.add_color_stop_rgba(0.5, *_rgba(p["teal"], 0.28 if not light else 0.16))
        g.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.04))
        cr.set_source(g)
        cr.rectangle(pad_x, cy - amp, uw, amp * 2)
        cr.fill()

    # Dotted threshold lines above & below
    cr.set_dash([2.0, 2.5])
    cr.set_line_width(1.0)
    cr.set_source_rgba(*_rgba(p["teal"] if active else p["muted"], 0.65 if active else 0.35))
    cr.move_to(pad_x, cy - amp)
    cr.line_to(w - pad_x, cy - amp)
    cr.move_to(pad_x, cy + amp)
    cr.line_to(w - pad_x, cy + amp)
    cr.stroke()
    cr.set_dash([])

    # Angular spiky zigzag waveform in crisp white strokes
    peaks = [0.0, -0.85, 0.92, -0.95, 0.88, -0.78, 0.95, -0.90, 0.82, -0.94, 0.86, -0.80, 0.90, 0.0]
    if active:
        cr.set_source_rgba(*_rgba(p["teal"], 0.35))
        cr.set_line_width(3.4)
        for i, pk in enumerate(peaks):
            x = pad_x + (i / (len(peaks) - 1)) * uw
            y = cy + pk * amp
            (cr.move_to if i == 0 else cr.line_to)(x, y)
        cr.stroke()

    cr.set_source_rgba(*_rgba(p["fg"] if active else p["muted"], 0.95 if active else 0.55))
    cr.set_line_width(1.35)
    cr.set_line_join(cairo.LINE_JOIN_MITER)
    for i, pk in enumerate(peaks):
        x = pad_x + (i / (len(peaks) - 1)) * uw
        y = cy + pk * amp
        (cr.move_to if i == 0 else cr.line_to)(x, y)
    cr.stroke()
    cr.restore()


def _mic_glow(cr, cx, cy, r, active, light):
    if not active:
        return
    p = palette(light)
    g = cairo.RadialGradient(cx, cy, 1, cx, cy, r)
    g.add_color_stop_rgba(0.0, *_rgba(p["teal"], 0.30 if not light else 0.18))
    g.add_color_stop_rgba(0.55, *_rgba(p["teal"], 0.10))
    g.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.0))
    cr.set_source(g)
    cr.arc(cx, cy, r, 0, math.tau)
    cr.fill()


def draw_sns_art(cr, w, h, active=True, light=False):
    """80x60 Static Noise Suppression: white thin strokes + teal glow."""
    p = palette(light)
    cx, cy = w / 2.0, h * 0.52
    _mic_glow(cr, cx + 10, cy - 2, min(w, h) * 0.45, active, light)
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    # Noisy tangled waveform left
    cr.set_source_rgba(*_rgba(p["muted"], 0.80 if active else 0.45))
    cr.set_line_width(1.1)
    pts = [(-35, 0), (-30, -16), (-26, 15), (-21, -21), (-16, 18), (-11, -14), (-7, 15), (-2, -10), (2, 4)]
    for i, (dx, dy) in enumerate(pts):
        (cr.move_to if i == 0 else cr.line_to)(cx + dx, cy + dy)
    cr.stroke()
    # Smooth clean wave right
    if active:
        cr.set_source_rgba(*_rgba(p["teal"], 0.42))
        cr.set_line_width(3.8)
        cr.move_to(cx - 2, cy)
        cr.curve_to(cx + 10, cy - 30, cx + 25, cy - 24, cx + 36, cy + 12)
        cr.stroke()
    cr.set_source_rgba(*_rgba(p["fg"] if active else p["muted"], 0.94 if active else 0.50))
    cr.set_line_width(1.35)
    cr.move_to(cx - 2, cy)
    cr.curve_to(cx + 10, cy - 30, cx + 25, cy - 24, cx + 36, cy + 12)
    cr.stroke()
    cr.restore()


def draw_echo_art(cr, w, h, active=True, light=False):
    """80x60 Echo Cancellation: thin white strokes + teal glow."""
    p = palette(light)
    cx, cy = w / 2.0, h * 0.56
    _mic_glow(cr, cx, cy - 4, min(w, h) * 0.45, active, light)
    cr.save()
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    col = p["fg"] if active else p["muted"]
    cr.set_source_rgba(*_rgba(col, 0.92 if active else 0.50))
    cr.set_line_width(1.3)
    # Speaker
    cr.move_to(cx - 32, cy - 5)
    cr.line_to(cx - 26, cy - 5)
    cr.line_to(cx - 19, cy - 11)
    cr.line_to(cx - 19, cy + 11)
    cr.line_to(cx - 26, cy + 5)
    cr.line_to(cx - 32, cy + 5)
    cr.close_path()
    cr.stroke()
    for r in (6, 11):
        cr.arc(cx - 17, cy, r, -0.7, 0.7)
        cr.stroke()
    # Mic
    cr.arc(cx + 25, cy - 5, 3.6, math.pi, 0)
    cr.line_to(cx + 28.6, cy + 2)
    cr.arc(cx + 25, cy + 2, 3.6, 0, math.pi)
    cr.close_path()
    cr.stroke()
    cr.arc(cx + 25, cy + 2, 6.4, 0.2, math.pi - 0.2)
    cr.stroke()
    cr.move_to(cx + 25, cy + 8.4)
    cr.line_to(cx + 25, cy + 12.5)
    cr.stroke()
    # Feedback arc + X
    cr.set_source_rgba(*_rgba(p["teal"] if active else p["muted"], 0.95 if active else 0.5))
    cr.arc(cx, cy - 2, 26, math.radians(-135), math.radians(-45))
    cr.stroke()
    cr.set_source_rgba(*_rgba(col, 0.95))
    cr.move_to(cx - 4, cy - 29)
    cr.line_to(cx + 4, cy - 21)
    cr.move_to(cx + 4, cy - 29)
    cr.line_to(cx - 4, cy - 21)
    cr.stroke()
    cr.restore()


def draw_lateral_art(cr, w, h, light=False):
    """80x60 Lateral Sound Cancellation (dimmed)."""
    p = palette(light)
    cx, cy = w / 2.0, h * 0.50
    cr.save()
    cr.set_source_rgba(*_rgba(p["dim"], 0.75))
    cr.set_line_width(1.25)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.arc(cx, cy - 14, 3.0, math.pi, 0)
    cr.line_to(cx + 3.0, cy - 9)
    cr.arc(cx, cy - 9, 3.0, 0, math.pi)
    cr.close_path()
    cr.stroke()
    for r in (12, 19, 26, 33):
        cr.arc(cx, cy + 20, r, math.radians(-125), math.radians(-55))
        cr.stroke()
    cr.restore()


def draw_popup_bg(cr, w, h, light=False):
    """Large soft teal radial glow + lower-right connected-dots mesh with varied dot sizes."""
    p = palette(light)
    cr.save()
    # Large soft teal radial glow centered behind popup content
    cx, cy = w * 0.50, h * 0.48
    r = max(w, h) * 0.52
    g = cairo.RadialGradient(cx, cy, 10, cx, cy, r)
    g.add_color_stop_rgba(0.0, *_rgba("#143346" if not light else "#d8edf2", 0.95))
    g.add_color_stop_rgba(0.55, *_rgba("#132538" if not light else "#e9f2f6", 0.55))
    g.add_color_stop_rgba(1.0, *_rgba(p["bg"], 0.0))
    cr.set_source(g)
    cr.paint()

    # Connected-dots mesh fading in at lower right with varied dot sizes
    pts = [
        (0.40, 0.96, 1.4, 0.25), (0.48, 0.80, 2.0, 0.42), (0.56, 0.90, 2.8, 0.52),
        (0.62, 0.68, 1.8, 0.48), (0.70, 0.79, 3.6, 0.70), (0.75, 0.54, 2.2, 0.55),
        (0.84, 0.64, 4.0, 0.80), (0.93, 0.50, 2.4, 0.62), (0.83, 0.86, 3.2, 0.75),
        (0.92, 0.78, 2.0, 0.60), (0.67, 0.95, 2.6, 0.58), (0.54, 0.60, 1.5, 0.32),
        (0.44, 0.70, 1.3, 0.22), (0.88, 0.93, 3.4, 0.70),
    ]
    edges = [(0, 1), (1, 2), (1, 3), (2, 3), (3, 4), (3, 5), (4, 5), (4, 6), (5, 6),
             (5, 7), (6, 7), (6, 8), (8, 9), (6, 9), (2, 10), (4, 10), (1, 11), (11, 3),
             (11, 12), (1, 12), (8, 13), (9, 13), (10, 13)]
    cr.set_line_width(1.0)
    for a, b in edges:
        al = min(pts[a][3], pts[b][3]) * 0.14
        cr.set_source_rgba(*_rgba(p["fg"], al))
        cr.move_to(pts[a][0] * w, pts[a][1] * h)
        cr.line_to(pts[b][0] * w, pts[b][1] * h)
        cr.stroke()
    for px, py, rad, pa in pts:
        cr.set_source_rgba(*_rgba(p["fg"], pa * 0.22))
        cr.arc(px * w, py * h, rad, 0, math.tau)
        cr.fill()
    cr.restore()


def draw_mountain_mesh(cr, w, h, light=False):
    """77px-high wireframe mountain range along bottom right of Settings."""
    p = palette(light)
    cr.save()
    rows, cols = 14, 48
    cr.set_line_width(0.85)
    # Build height grid concentrated toward right & bottom
    grid = []
    for r in range(rows):
        row_pts = []
        rt = r / (rows - 1)
        for c in range(cols):
            ct = c / (cols - 1)
            mask = max(0.0, (ct - 0.15) / 0.85) ** 1.15
            ridge = (
                math.sin(ct * 15.0 + r * 0.45) * 14.0
                + math.cos(ct * 9.0 - r * 0.35) * 10.0
                + math.sin(ct * 27.0 + r * 0.8) * 5.0
            )
            y = h * (0.28 + 0.70 * rt) - ridge * mask * (1.0 - 0.45 * rt)
            row_pts.append((ct * w, y, mask))
        grid.append(row_pts)

    for r in range(rows):
        al = 0.07 + (r / rows) * 0.18
        for c in range(cols - 1):
            x0, y0, m0 = grid[r][c]
            x1, y1, m1 = grid[r][c + 1]
            cr.set_source_rgba(*_rgba(p["muted"], al * max(m0, m1)))
            cr.move_to(x0, y0)
            cr.line_to(x1, y1)
            cr.stroke()
            if r < rows - 1:
                x2, y2, _ = grid[r + 1][c]
                cr.move_to(x0, y0)
                cr.line_to(x2, y2)
                cr.stroke()
    cr.restore()


def draw_sharing_hills(cr, w, h, light=False):
    """Faint wireframe hills on left and right edges of Sound Sharing lower area."""
    p = palette(light)
    cr.save()
    rows, cols = 8, 36
    cr.set_line_width(0.8)
    for r in range(rows):
        rt = r / (rows - 1)
        for c in range(cols - 1):
            ct0 = c / (cols - 1)
            ct1 = (c + 1) / (cols - 1)
            edge_fade = max(abs(ct0 - 0.5) * 2.0, 0.15) ** 1.4
            al = (0.04 + 0.10 * rt) * edge_fade
            y0 = h * (0.25 + 0.70 * rt) + math.sin(ct0 * 12.0 + r * 0.6) * 14.0 * edge_fade
            y1 = h * (0.25 + 0.70 * rt) + math.sin(ct1 * 12.0 + r * 0.6) * 14.0 * edge_fade
            cr.set_source_rgba(*_rgba(p["muted"], al))
            cr.move_to(ct0 * w, y0)
            cr.line_to(ct1 * w, y1)
            cr.stroke()
    cr.restore()


def draw_personalize_head(cr, w, h, type_num=1, selected=False, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h * 0.50
    sc = min(w / 66.0, h / 78.0)
    cr.save()
    cr.translate(cx, cy)
    cr.scale(sc, sc)
    head_col = p["fg"] if selected else p["muted"]
    cr.set_source_rgba(*_rgba(head_col, 0.95 if selected else 0.72))
    cr.set_line_width(1.8 if selected else 1.2)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.move_to(-12, 32)
    cr.curve_to(-14, 18, -22, 10, -24, -4)
    cr.curve_to(-26, -24, -10, -34, 6, -30)
    cr.curve_to(16, -28, 18, -16, 18, -10)
    cr.line_to(24, 0)
    cr.line_to(18, 4)
    cr.line_to(19, 10)
    cr.line_to(16, 13)
    cr.line_to(16, 20)
    cr.curve_to(16, 24, 8, 25, 4, 24)
    cr.line_to(4, 32)
    cr.stroke()

    ear_col = p["cyan"] if selected else p["muted"]
    cr.set_source_rgba(*_rgba(ear_col, 1.0 if selected else 0.7))
    cr.set_line_width(1.7 if selected else 1.1)
    cr.save()
    cr.translate(-4, 2)
    cr.rotate(math.radians(-10 + (type_num - 1) * 5))
    ew = 4.2 + (type_num % 3) * 0.6
    eh = 7.5 + ((type_num + 1) % 3) * 0.8
    cr.arc(0, 0, ew, math.pi, 0)
    cr.curve_to(ew, eh * 0.6, 1.0, eh, -1.5, eh * 0.85)
    cr.stroke()
    cr.arc(0, 0.5, ew * 0.45, -0.4, math.pi * 0.9)
    cr.stroke()
    cr.restore()
    cr.restore()


def draw_room_diagram(cr, w, h, active=True, light=False):
    """Easy Surround room diagram: 202px monitor, 114px speakers + cables, 101px head/shoulders, 103px BT speaker."""
    p = palette(light)
    col = p["teal_bright"] if active else p["muted"]
    cx, cy = w / 2.0, h * 0.48
    cr.save()

    # Large soft radial glow in the middle
    rg_r = min(cx, cy, w - cx, h - cy) - 2.0
    if rg_r > 10:
        g = cairo.RadialGradient(cx, cy, 4, cx, cy, rg_r)
        g.add_color_stop_rgba(0.0, *_rgba(p["teal"], 0.24 if active else 0.10))
        g.add_color_stop_rgba(0.6, *_rgba(p["teal"], 0.07 if active else 0.03))
        g.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.0))
        cr.set_source(g)
        cr.arc(cx, cy, rg_r, 0, math.tau)
        cr.fill()

    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)

    # Dashed lines up to Front device and down to Rear device
    cr.set_dash([4, 4])
    cr.set_source_rgba(*_rgba(col, 0.50 if active else 0.35))
    cr.set_line_width(1.2)
    cr.move_to(cx, 2)
    cr.line_to(cx - 28, cy - 84)
    cr.move_to(cx, 2)
    cr.line_to(cx + 28, cy - 84)
    cr.move_to(cx, h - 2)
    cr.line_to(cx, cy + 110)
    cr.stroke()
    cr.set_dash([])

    # Wide perspective monitor (202 px wide, ~50 px tall)
    cr.set_source_rgba(*_rgba(p["fg"] if active else p["muted"], 0.65))
    cr.set_line_width(1.4)
    cr.move_to(cx - 101, cy - 92)
    cr.line_to(cx + 101, cy - 92)
    cr.line_to(cx + 91, cy - 66)
    cr.line_to(cx - 91, cy - 66)
    cr.close_path()
    cr.stroke()
    cr.move_to(cx - 93, cy - 88)
    cr.line_to(cx + 93, cy - 88)
    cr.line_to(cx + 85, cy - 71)
    cr.line_to(cx - 85, cy - 71)
    cr.close_path()
    cr.stroke()
    # Monitor stand
    cr.arc(cx, cy - 58, 16, 0, math.pi)
    cr.stroke()

    # Tilted front speakers (each ~114x54 region) + curved cables
    for sx in (-1, 1):
        # Cable from speaker back to monitor
        cr.set_source_rgba(*_rgba(p["muted"], 0.48))
        cr.set_line_width(1.1)
        cr.move_to(cx + sx * 105, cy - 48)
        cr.curve_to(cx + sx * 80, cy - 64, cx + sx * 65, cy - 55, cx + sx * 45, cy - 66)
        cr.stroke()

        cr.save()
        cr.translate(cx + sx * 124, cy - 36)
        cr.rotate(math.radians(32 if sx < 0 else -32))
        cr.set_source_rgba(*_rgba(col if active else p["muted"], 0.80 if active else 0.50))
        cr.set_line_width(1.4)
        cr.rectangle(-16, -22, 32, 44)
        cr.stroke()
        cr.arc(0, -8, 5, 0, math.tau)
        cr.stroke()
        cr.arc(0, 8, 8, 0, math.tau)
        cr.stroke()
        cr.restore()

    # Top view of head and shoulders (~101x49): the head hides the middle of the shoulders
    cr.set_source_rgba(*_rgba(p["fg"] if active else p["muted"], 0.78))
    cr.set_line_width(1.4)
    hy = cy + 6
    for sx in (-1, 1):
        cr.move_to(cx + sx * 19, hy - 11)
        cr.curve_to(cx + sx * 38, hy - 16, cx + sx * 51, hy - 10, cx + sx * 50, hy + 2)
        cr.curve_to(cx + sx * 50, hy + 14, cx + sx * 34, hy + 18, cx + sx * 17, hy + 13)
        cr.stroke()
        cr.arc(cx + sx * 22, hy, 3.5, 0, math.tau)
        cr.stroke()
    cr.arc(cx, hy, 21, math.radians(-68), math.radians(248))
    cr.curve_to(cx - 4, hy - 26, cx + 4, hy - 26, cx + 21 * math.cos(math.radians(-68)), hy + 21 * math.sin(math.radians(-68)))
    cr.stroke()

    # Rounded Bluetooth rear speaker (~103x62)
    rx, ry = cx - 44, cy + 56
    rw, rh = 88, 48
    cr.set_source_rgba(*_rgba(col if active else p["muted"], 0.82 if active else 0.52))
    cr.set_line_width(1.4)
    rad = 14.0
    cr.new_sub_path()
    cr.arc(rx + rad, ry + rad, rad, math.pi, 1.5 * math.pi)
    cr.arc(rx + rw - rad, ry + rad, rad, 1.5 * math.pi, 2.0 * math.pi)
    cr.arc(rx + rw - rad, ry + rh - rad, rad, 0, 0.5 * math.pi)
    cr.arc(rx + rad, ry + rh - rad, rad, 0.5 * math.pi, math.pi)
    cr.close_path()
    cr.stroke()
    cr.arc(cx, ry + rh * 0.5, 13, 0, math.tau)
    cr.stroke()
    cr.arc(cx + 26, ry + rh * 0.5, 3, 0, math.tau)
    cr.stroke()
    cr.restore()


def draw_sharing_hero(cr, w, h, active=True, light=False):
    """Full-width 105px hero band with solid white people icons and wide elliptical lower glow."""
    p = palette(light)
    cx = w / 2.0
    cr.save()

    # Wide elliptical glow rising from lower edge, fading to 0 well before top/sides
    ew = min(w * 0.44, 380.0)
    eh = h * 0.88
    cr.save()
    cr.translate(cx, h)
    cr.scale(ew, eh)
    g = cairo.RadialGradient(0, 0, 0.0, 0, 0, 1.0)
    g.add_color_stop_rgba(0.0, *_rgba("#0e5469" if not light else p["teal"], 0.82 if active else 0.55))
    g.add_color_stop_rgba(0.45, *_rgba("#10374a" if not light else p["teal"], 0.45 if active else 0.30))
    g.add_color_stop_rgba(0.80, *_rgba("#102739" if not light else p["teal"], 0.12))
    g.add_color_stop_rgba(1.0, *_rgba(p["bg"], 0.0))
    cr.set_source(g)
    cr.arc(0, 0, 1.0, math.pi, 0)
    cr.fill()
    cr.restore()

    col = p["fg"] if not light else p["fg"]
    cy = h * 0.44
    cr.set_source_rgba(*_rgba(col, 0.96))
    # Solid white people silhouettes wearing headphones
    for sx in (-20, 20):
        # Head
        cr.arc(cx + sx, cy - 14, 7.2, 0, math.tau)
        cr.fill()
        # Headphone band & earcups
        cr.set_line_width(2.0)
        cr.arc(cx + sx, cy - 14, 10.2, math.pi, 0)
        cr.stroke()
        cr.rectangle(cx + sx - 12, cy - 15, 3.2, 6)
        cr.rectangle(cx + sx + 8.8, cy - 15, 3.2, 6)
        cr.fill()
        # Shoulders bust
        cr.move_to(cx + sx - 12, cy + 4)
        cr.curve_to(cx + sx - 12, cy - 5, cx + sx + 12, cy - 5, cx + sx + 12, cy + 4)
        cr.close_path()
        cr.fill()

    # Dashed lines to laptop screen below
    cr.set_dash([3, 3])
    cr.set_source_rgba(*_rgba(col, 0.85))
    cr.set_line_width(1.3)
    cr.move_to(cx - 18, cy - 2)
    cr.line_to(cx, cy + 12)
    cr.line_to(cx + 18, cy - 2)
    cr.move_to(cx, cy + 12)
    cr.line_to(cx, cy + 20)
    cr.stroke()
    cr.set_dash([])
    cr.set_line_width(1.8)
    cr.rectangle(cx - 19, cy + 20, 38, 22)
    cr.stroke()
    cr.move_to(cx - 24, cy + 42)
    cr.line_to(cx + 24, cy + 42)
    cr.stroke()
    cr.restore()


def draw_smart_atom(cr, w, h, active=True, light=False):
    """Large ~220px glowing orbital atom illustration for Smart Profile."""
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) * 0.42
    cr.save()
    rg_r = min(cx, cy) - 2.0
    g = cairo.RadialGradient(cx, cy, 4, cx, cy, rg_r)
    g.add_color_stop_rgba(0.0, *_rgba(p["teal_bright"], 0.34 if active else 0.14))
    g.add_color_stop_rgba(0.45, *_rgba(p["teal"], 0.18 if active else 0.06))
    g.add_color_stop_rgba(1.0, *_rgba(p["teal"], 0.0))
    cr.set_source(g)
    cr.arc(cx, cy, rg_r, 0, math.tau)
    cr.fill()

    for idx, ang in enumerate((0, 60, 120)):
        cr.save()
        cr.translate(cx, cy)
        cr.rotate(math.radians(ang))
        cr.scale(1.0, 0.38)
        if active:
            cr.set_source_rgba(*_rgba(p["teal"], 0.28))
            cr.set_line_width(5.0)
            cr.arc(0, 0, r, 0, math.tau)
            cr.stroke()
        cr.set_source_rgba(*_rgba(p["teal_bright"] if active else p["muted"], 0.90))
        cr.set_line_width(1.8)
        cr.arc(0, 0, r, 0, math.tau)
        cr.stroke()
        cr.restore()
        # Electron node on orbit
        a = math.radians(ang + 35 + idx * 70)
        nx = cx + r * math.cos(a) * math.cos(math.radians(ang)) - r * 0.38 * math.sin(a) * math.sin(math.radians(ang))
        ny = cy + r * math.cos(a) * math.sin(math.radians(ang)) + r * 0.38 * math.sin(a) * math.cos(math.radians(ang))
        cr.set_source_rgba(*_rgba(p["fg"], 0.95))
        cr.arc(nx, ny, 4.0, 0, math.tau)
        cr.fill()

    # Core nucleus
    cr.set_source_rgba(*_rgba(p["teal_bright"], 0.95))
    cr.arc(cx, cy, 8.5, 0, math.tau)
    cr.fill()
    cr.set_source_rgba(*_rgba(p["fg"], 0.95))
    cr.arc(cx, cy, 4.0, 0, math.tau)
    cr.fill()
    cr.restore()


def draw_radar(cr, w, h, sources=None, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) * 0.44
    cr.save()
    cr.set_source_rgba(*_rgba("#0c1826" if not light else "#e7eef5", 0.95))
    cr.arc(cx, cy, r, 0, math.tau)
    cr.fill()
    for frac in (0.33, 0.66, 1.0):
        cr.set_source_rgba(*_rgba(p["cyan"], 0.35 if frac == 1.0 else 0.18))
        cr.set_line_width(1.5 if frac == 1.0 else 1.0)
        cr.arc(cx, cy, r * frac, 0, math.tau)
        cr.stroke()
    cr.set_source_rgba(*_rgba(p["cyan"], 0.16))
    cr.set_line_width(1.0)
    for ang in (0, 45, 90, 135):
        a = math.radians(ang)
        cr.move_to(cx - r * math.cos(a), cy - r * math.sin(a))
        cr.line_to(cx + r * math.cos(a), cy + r * math.sin(a))
    cr.stroke()
    for angle_deg, level in (sources or []):
        lvl = max(0.0, min(1.0, float(level)))
        if lvl <= 0.01:
            continue
        rad = math.radians(angle_deg - 90.0)
        dist = r * (0.25 + 0.62 * lvl)
        bx = cx + dist * math.cos(rad)
        by = cy + dist * math.sin(rad)
        cr.set_source_rgba(*_rgba(p["cyan"], 0.22 * lvl))
        cr.move_to(cx, cy)
        cr.arc(cx, cy, r * 0.96, rad - 0.26, rad + 0.26)
        cr.close_path()
        cr.fill()
        g = cairo.RadialGradient(bx, by, 1, bx, by, 22)
        g.add_color_stop_rgba(0, *_rgba(p["cyan"], 0.95))
        g.add_color_stop_rgba(1, *_rgba(p["cyan"], 0.0))
        cr.set_source(g)
        cr.arc(bx, by, 22, 0, math.tau)
        cr.fill()
        cr.set_source_rgba(*_rgba("#ffffff", 0.95))
        cr.arc(bx, by, 4.0, 0, math.tau)
        cr.fill()
    cr.set_source_rgba(*_rgba(p["cyan"], 0.85))
    cr.arc(cx, cy, 3.5, 0, math.tau)
    cr.fill()
    cr.restore()


def draw_mic_level_line(cr, w, h, level=0.0, active=False, light=False):
    p = palette(light)
    cx, cy = w / 2.0, h / 2.0
    lvl = max(0.0, min(1.0, float(level))) if active else 0.08
    cr.save()
    grad = cairo.LinearGradient(0, cy, w, cy)
    grad.add_color_stop_rgba(0.0, *_rgba(p["fg"], 0.0))
    grad.add_color_stop_rgba(0.25, *_rgba(p["cyan"], 0.35 + 0.45 * lvl))
    grad.add_color_stop_rgba(0.5, *_rgba(p["fg"], 0.95))
    grad.add_color_stop_rgba(0.75, *_rgba(p["cyan"], 0.35 + 0.45 * lvl))
    grad.add_color_stop_rgba(1.0, *_rgba(p["fg"], 0.0))

    halo_r = min(h * 0.45, 10 + 14 * lvl)
    rg = cairo.RadialGradient(cx, cy, 1, cx, cy, halo_r)
    rg.add_color_stop_rgba(0, *_rgba(p["cyan"], 0.45 + 0.4 * lvl))
    rg.add_color_stop_rgba(1, *_rgba(p["cyan"], 0.0))
    cr.set_source(rg)
    cr.save()
    cr.translate(cx, cy)
    cr.scale(3.2, 0.9)
    cr.arc(0, 0, halo_r, 0, math.tau)
    cr.restore()
    cr.fill()

    cr.set_source(grad)
    cr.set_line_width(1.6 + 1.8 * lvl)
    cr.move_to(0, cy)
    cr.line_to(w, cy)
    cr.stroke()
    cr.restore()
