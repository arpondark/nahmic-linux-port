"""Standalone UI demo & screenshot runner using an in-memory fake Backend."""
import argparse
import copy
import math
import os
import subprocess as sp
import sys
import warnings

import cairo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from linhimic import core, ui  # noqa: E402
from linhimic.ui.pages import MainWindow  # noqa: E402


def _make_default_state():
    base = core.default_state()
    for _pname, prof in base["profiles"].items():
        prof["surround"].setdefault("type", 1)
        prof["loudness"].setdefault("night", False)
    base["correction_scope"] = "internal"
    base["mic"] = {"enabled": True, "profile": "Chat"}
    mic_def = {
        "ns": True,
        "floor": -22.0,
        "gate": False,
        "gate_db": -45.0,
        "stabilizer": True,
        "level": 0.5,
        "gain": 0.0,
        "echo": True,
    }
    base["mic_profiles"] = {
        "Chat": copy.deepcopy(mic_def),
        "Conference": {**copy.deepcopy(mic_def), "floor": -14.0, "echo": False},
    }
    base["easy_surround"] = {"on": False, "rear": "", "delay_ms": 0.0, "front_db": 0.0}
    base["sharing"] = {"on": False, "device": ""}
    base["tracker"] = False
    base["theme"] = "system"
    return base


class FakeBackend:
    """In-memory implementation of the SPEC.md Backend contract with call log."""

    def __init__(self):
        self._defaults = _make_default_state()
        self.state = copy.deepcopy(self._defaults)
        self._devices = [
            {"name": "alsa_output.pci-0000_00_1f.3.analog-stereo", "description": "Headphones", "kind": "headphones"},
            {"name": "bluez_output.AA_BB_CC_DD_EE_FF.a2dp-sink", "description": "WH-1000XM5 Wireless Headphones", "kind": "headphones"},
            {"name": "alsa_output.usb-Audio_Desk_Speakers-00.analog-stereo", "description": "USB Studio Monitors", "kind": "speakers"},
        ]
        self._volumes = {
            "output": (0.64, False),
            "input": (0.78, False),
            "bluez_output.AA_BB_CC_DD_EE_FF.a2dp-sink": (0.55, False),
            "alsa_output.usb-Audio_Desk_Speakers-00.analog-stereo": (0.70, False),
        }
        self.volume_calls = []
        self._correction_path = ""
        self._try_path = ""
        self._try_timer = 0
        self._mic_timer = 0
        self._tracker_timer = 0
        self._status_override = False
        self._custom_status = None

    @property
    def profile(self):
        return self.state["profiles"][self.state["profile"]]

    @property
    def mic_profile(self):
        return self.state["mic_profiles"][self.state["mic"]["profile"]]

    def change(self, edit):
        edit(self.state)

    def flush(self):
        pass

    def reset_profile(self):
        name = self.state["profile"]
        self.state["profiles"][name] = copy.deepcopy(self._defaults["profiles"][name])

    def reset_eq(self):
        self.profile["eq"] = {"on": True, "bands": [0.0] * 10}

    def reset_mic(self):
        name = self.state["mic"]["profile"]
        self.state["mic_profiles"][name] = copy.deepcopy(self._defaults["mic_profiles"][name])

    def eq_presets(self, profile):
        out = {"Flat": [float(x) for x in core.EQ_PRESETS["Flat"]]}
        prefix = f"{profile}: "
        for k, v in core.EQ_PRESETS.items():
            if k.startswith(prefix):
                out[k[len(prefix):]] = [float(x) for x in v]
        return out

    def status(self):
        if self._status_override:
            return self._custom_status
        return {
            "device": self._devices[0]["name"],
            "device_name": "Headphones",
            "kind": "headphones",
            "mic": "alsa_input.pci-0000_00_1f.3.analog-stereo",
            "mic_name": "Internal Microphone",
            "correction": False,
            "smart": "Music",
        }

    def devices(self, cb):
        GLib.idle_add(lambda: (cb(list(self._devices)), False)[1])

    def get_volume(self, which, cb):
        self.volume_calls.append(("get_volume", which))
        vol, muted = self._volumes.get(which, (0.5, False))
        GLib.idle_add(lambda: (cb(vol, muted), False)[1])

    def set_volume(self, which, v):
        self.volume_calls.append(("set_volume", which, float(v)))
        _, muted = self._volumes.get(which, (0.5, False))
        self._volumes[which] = (max(0.0, min(1.0, float(v))), muted)

    def set_mute(self, which, b):
        self.volume_calls.append(("set_mute", which, bool(b)))
        vol, _ = self._volumes.get(which, (0.5, False))
        self._volumes[which] = (vol, bool(b))

    def start_try(self, cb_end):
        self.stop_try()
        self._try_timer = GLib.timeout_add(1600, lambda: (setattr(self, "_try_timer", 0), cb_end(), False)[2])

    def stop_try(self):
        if self._try_timer:
            GLib.source_remove(self._try_timer)
            self._try_timer = 0

    def start_surround_try(self, cb_end):
        self.start_try(cb_end)

    def start_mic_test(self, cb_level, cb_end):
        self.stop_mic_test()
        ticks = [0]

        def _step():
            ticks[0] += 1
            if ticks[0] > 50:
                self._mic_timer = 0
                cb_end()
                return False
            lvl = 0.25 + 0.55 * abs(math.sin(ticks[0] * 0.35))
            cb_level(lvl)
            return True

        self._mic_timer = GLib.timeout_add(50, _step)

    def stop_mic_test(self):
        if self._mic_timer:
            GLib.source_remove(self._mic_timer)
            self._mic_timer = 0

    def start_tracker(self, cb):
        self.stop_tracker()
        phase = [0.0]

        def _step():
            phase[0] += 0.2
            cb([
                (35.0, 0.82),
                (-55.0 + 10.0 * math.sin(phase[0]), 0.55),
                (145.0, 0.35),
            ])
            return True

        cb([(35.0, 0.82), (-55.0, 0.55), (145.0, 0.35)])
        self._tracker_timer = GLib.timeout_add(120, _step)

    def stop_tracker(self):
        if self._tracker_timer:
            GLib.source_remove(self._tracker_timer)
            self._tracker_timer = 0

    def import_correction(self, path):
        if not path.lower().endswith(".wav"):
            raise ValueError("Selected file is not a WAV file.")
        self._correction_path = path

    def remove_correction(self):
        self._correction_path = ""

    def correction_info(self):
        if self._correction_path:
            return f"Installed: {os.path.basename(self._correction_path)}"
        return "No speaker correction file installed"

    def import_try_sound(self, path):
        if not path.lower().endswith(".wav"):
            raise ValueError("Selected file is not a WAV file.")
        self._try_path = path

    def remove_try_sound(self):
        self._try_path = ""

    def try_sound_info(self):
        if self._try_path:
            return f"Custom Try sound: {os.path.basename(self._try_path)}"
        return "Using built-in default sample"


class DemoApp(Gtk.Application):
    def __init__(self, backend, shots_dir=None):
        flags = getattr(Gio.ApplicationFlags, "DEFAULT_FLAGS", Gio.ApplicationFlags.FLAGS_NONE)
        super().__init__(application_id="io.github.linhimic.Linhimic", flags=flags)
        self.backend = backend
        self.shots_dir = shots_dir
        self.errors = []
        self.win = None

    def do_activate(self):
        try:
            ui.register_fonts()
            css = Gtk.CssProvider()
            css.load_from_path(os.path.join(ROOT, "app", "linhimic", "ui", "style.css"))
            self.win = MainWindow(self, self.backend)
            Gtk.StyleContext.add_provider_for_display(
                self.win.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
            self.win.present()
            if self.shots_dir:
                GLib.timeout_add(450, self._run_shots)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self.errors.append(f"do_activate failed: {exc!r}")
            self.quit()

    def _xid(self):
        surf = self.win.get_surface()
        if surf is None:
            return None
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                gi.require_version("GdkX11", "4.0")
                from gi.repository import GdkX11
                if isinstance(surf, GdkX11.X11Surface):
                    return surf.get_xid()
        except Exception:
            return None
        return None

    def _capture(self, name, expected_size=(1200, 737)):
        out_path = os.path.join(self.shots_dir, f"{name}.png")
        xid = self._xid()
        if xid:
            res = sp.run(["import", "-window", str(xid), out_path], capture_output=True, text=True)
        else:
            res = sp.run(["import", "-window", "root", out_path], capture_output=True, text=True)
        if res.returncode != 0:
            self.errors.append(f"import failed for {name}: {res.stderr.strip()}")
            return
        surf = cairo.ImageSurface.create_from_png(out_path)
        actual = (surf.get_width(), surf.get_height())
        if actual != expected_size:
            self.errors.append(f"Shot {name}.png size {actual} != expected {expected_size}")

    def _resize_to(self, width, height):
        self.win.set_default_size(width, height)
        xid = self._xid()
        if xid:
            sp.run(["xdotool", "windowsize", str(xid), str(width), str(height)], check=False)
        self.win.queue_resize()

    def _assert_volume_routing(self):
        w = self.win
        b = self.backend
        # Audio drives "output"
        assert w.volume_panel.dev_name.get_text() == "Headphones", w.volume_panel.dev_name.get_text()
        b.volume_calls.clear()
        w.volume_panel.slider.set_value(0.42, emit=True)
        w.volume_panel.mute_btn.emit("clicked")
        assert ("set_volume", "output", 0.42) in b.volume_calls, b.volume_calls
        assert ("set_mute", "output", True) in b.volume_calls, b.volume_calls
        w.volume_panel.mute_btn.emit("clicked")
        w.volume_panel.slider.set_value(0.64, emit=True)

        # Microphone drives "input" and displays mic_name
        b.volume_calls.clear()
        w.go_to("microphone")
        assert w.volume_panel.dev_name.get_text() == "Internal Microphone", w.volume_panel.dev_name.get_text()
        assert ("get_volume", "input") in b.volume_calls, b.volume_calls
        w.volume_panel.slider.set_value(0.78, emit=True)
        w.volume_panel.mute_btn.emit("clicked")
        assert ("set_volume", "input", 0.78) in b.volume_calls, b.volume_calls
        assert ("set_mute", "input", True) in b.volume_calls, b.volume_calls
        w.volume_panel.mute_btn.emit("clicked")

        # Easy Surround drives "output"
        b.volume_calls.clear()
        w.go_to("easy_surround")
        assert w.volume_panel.dev_name.get_text() == "Headphones", w.volume_panel.dev_name.get_text()
        assert ("get_volume", "output") in b.volume_calls, b.volume_calls

    def _run_shots(self):
        os.makedirs(self.shots_dir, exist_ok=True)
        w = self.win
        b = self.backend

        steps = []

        def step(fn, delay=220):
            steps.append((fn, delay))

        # Verify volume routing and defensive None/long device names
        step(self._assert_volume_routing, 120)
        step(lambda: (w.go_to("audio"), setattr(b, "_status_override", True), setattr(b, "_custom_status", None), w._poll_status()), 80)
        step(lambda: (
            setattr(b, "_custom_status", {
                "device": "x", "device_name": "Very Long USB Audio Interface Name With Extra Details",
                "kind": "speakers", "mic": "m", "mic_name": "External Broadcast Microphone",
                "correction": False, "smart": "Gaming",
            }),
            w._poll_status(),
        ), 80)
        step(lambda: (setattr(b, "_status_override", False), w._poll_status()), 140)

        # audio (top)
        step(lambda: (w.go_to("audio"), w.audio_page.scroll.get_vadjustment().set_value(0)), 260)
        step(lambda: self._capture("audio"), 120)

        # audio-bottom (scrolled to bottom)
        def _scroll_bottom():
            adj = w.audio_page.scroll.get_vadjustment()
            adj.set_value(max(0.0, adj.get_upper() - adj.get_page_size()))
        step(_scroll_bottom, 220)
        step(lambda: self._capture("audio-bottom"), 120)
        step(lambda: w.audio_page.scroll.get_vadjustment().set_value(0), 140)

        # eq popup
        step(lambda: w.open_equalizer(), 250)
        step(lambda: self._capture("eq"), 120)
        step(lambda: w.close_popup(), 180)

        # personalize popup
        step(lambda: w.open_personalize(), 250)
        step(lambda: self._capture("personalize"), 120)
        step(lambda: w.close_popup(), 180)

        # smart profile
        step(lambda: (b.change(lambda s: s.update(profile="Smart")), w.sync_all()), 220)
        step(lambda: self._capture("smart"), 120)
        step(lambda: (b.change(lambda s: s.update(profile="Music")), w.sync_all()), 180)

        # mic
        step(lambda: w.go_to("microphone"), 250)
        step(lambda: self._capture("mic"), 120)

        # surround
        step(lambda: w.go_to("easy_surround"), 280)
        step(lambda: self._capture("surround"), 120)

        # tracker off
        step(lambda: (b.change(lambda s: s.update(tracker=False)), w.go_to("sound_tracker")), 220)
        step(lambda: self._capture("tracker-off"), 120)

        # tracker on
        step(lambda: (b.change(lambda s: s.update(tracker=True)), w.sync_all()), 260)
        step(lambda: self._capture("tracker-on"), 120)

        # sharing
        step(lambda: w.go_to("sound_sharing"), 280)
        step(lambda: self._capture("sharing"), 120)

        # settings
        step(lambda: w.go_to("settings"), 260)
        step(lambda: self._capture("settings"), 120)

        # light audio
        step(lambda: (
            b.change(lambda s: s.update(theme="light")),
            w.apply_theme(),
            w.go_to("audio"),
        ), 280)
        step(lambda: self._capture("light-audio"), 120)

        # collapsed navigation (dark)
        step(lambda: (
            b.change(lambda s: s.update(theme="dark")),
            w.apply_theme(),
            w.set_nav_collapsed(True),
        ), 260)
        step(lambda: self._capture("collapsed-nav"), 120)

        # 900x600
        step(lambda: (w.set_nav_collapsed(False), self._resize_to(900, 600)), 360)
        step(lambda: self._capture("900x600", expected_size=(900, 600)), 120)

        step(lambda: w.close(), 100)

        def _pump(idx=0):
            if idx >= len(steps):
                return False
            fn, delay = steps[idx]
            try:
                fn()
            except Exception as exc:
                self.errors.append(f"Step {idx} raised: {exc!r}")
                self.quit()
                return False
            GLib.timeout_add(delay, _pump, idx + 1)
            return False

        GLib.timeout_add(100, _pump, 0)
        return False


def main():
    parser = argparse.ArgumentParser(description="Linhimic UI demo and screenshot tool.")
    parser.add_argument("--shots", metavar="DIR", help="Render all pages and popups as PNGs into DIR.")
    args = parser.parse_args()

    errors = []

    def _excepthook(exc_type, exc_val, exc_tb):
        errors.append(f"{exc_type.__name__}: {exc_val}")
        sys.__excepthook__(exc_type, exc_val, exc_tb)

    sys.excepthook = _excepthook

    def _glib_log(domain, level, message):
        if level & (GLib.LogLevelFlags.LEVEL_ERROR | GLib.LogLevelFlags.LEVEL_CRITICAL | GLib.LogLevelFlags.LEVEL_WARNING):
            if "portal" in message.lower() or "accessibility" in message.lower():
                return
            errors.append(f"GLib [{domain}] ({level}): {message}")
            print(f"GLib [{domain}]: {message}", file=sys.stderr)

    for dom in ("Gtk", "Gdk", "GLib", "GLib-GObject", "Pango"):
        GLib.log_set_handler(
            dom,
            GLib.LogLevelFlags.LEVEL_ERROR | GLib.LogLevelFlags.LEVEL_CRITICAL | GLib.LogLevelFlags.LEVEL_WARNING,
            _glib_log,
        )

    backend = FakeBackend()
    app = DemoApp(backend, shots_dir=args.shots)
    rc = app.run([])
    errors.extend(app.errors)
    if errors:
        print("UI demo errors detected:", *errors, sep="\n  ", file=sys.stderr)
        return 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
