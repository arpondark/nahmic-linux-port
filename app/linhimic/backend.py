"""Everything the control panel does, without any Gtk in it. All calls return at
once; slow work runs in threads and answers arrive on the GLib main loop."""
import array
import atexit
import math
import os
import subprocess
import sys
import threading
import time

from gi.repository import GLib

from . import audio, cli, core
from .engine import pactl, run, with_parent

CHANNEL_MAP = "front-left,front-right,front-center,lfe,rear-left,rear-right,side-left,side-right"
ANGLES = [-30, 30, 0, None, -150, 150, -90, 90]     # of the 8 channels; the subwoofer has no direction
CLIENT = "--client-name=Linhimic"
MIC_SECONDS = 4


def _post(cb, *args):
    GLib.idle_add(lambda: (cb(*args), False)[1])


def _level(rms):
    """0..1 from -60 dB to -6 dB."""
    return max(0.0, min(1.0, (20 * math.log10(rms + 1e-9) + 60) / 54))


def directions(rms):
    """[(angle, level)] of what is sounding, from one loudness per channel.
    0 degrees is in front, positive to the right."""
    if len(rms) >= 8:
        return [(a, _level(v)) for a, v in zip(ANGLES, rms) if a is not None and _level(v) > 0]
    left, right = rms[0], rms[-1]
    level = _level(max(left, right))
    return [((math.degrees(math.atan2(right, left)) - 45) * 2, level)] if level > 0 else []


def _rms(chunk, ch):
    v = array.array("f", chunk[:len(chunk) // (4 * ch) * 4 * ch])
    if sys.byteorder == "big":
        v.byteswap()
    return [math.sqrt(sum(x * x for x in v[c::ch]) / max(1, len(v) // ch)) for c in range(ch)]


def _sinks():
    return pactl("list", "sinks") or []


def _our_channels():
    """Channel count of our virtual sink, or 0 when it is not there."""
    for s in _sinks():
        if s.get("name") == core.SINK:
            return str(s.get("channel_map", "")).count(",") + 1
    return 0


class Task:
    """A thread with the programs it runs. stop() ends both."""

    def __init__(self, work, done=None):
        self.stopped = threading.Event()
        self.procs, self.lock = [], threading.Lock()
        self.done = done
        self.thread = threading.Thread(target=work, args=(self,), daemon=True)

    def spawn(self, cmd, **kw):
        """Start a program, unless we are stopping. Call from the task's thread:
        the program dies with the thread that started it."""
        with self.lock:
            if self.stopped.is_set():
                return None
            try:
                p = subprocess.Popen(cmd, preexec_fn=with_parent, stderr=subprocess.DEVNULL, **kw)
            except OSError:
                return None
            self.procs.append(p)
            return p

    def play(self, args):
        p = self.spawn(["paplay", CLIENT, *args], stdout=subprocess.DEVNULL)
        if p:
            p.wait()

    def stop(self):
        with self.lock:
            self.stopped.set()
            for p in self.procs:
                if p.poll() is None:
                    p.terminate()


class Backend:
    def __init__(self, start_engine=True):
        self.state = core.load_state()
        self._pending = 0
        self._tasks = {}
        self._writes, self._writer, self._lock = {}, None, threading.Lock()
        atexit.register(self.close)
        if start_engine:
            threading.Thread(target=cli.start_engine, daemon=True).start()

    # -- settings ----------------------------------------------------------
    @property
    def profile(self):
        return self.state["profiles"][self.state["profile"]]

    @property
    def mic_profile(self):
        return core.mic_settings(self.state)

    def change(self, edit):
        """Apply edit(state) now; save and tell the engine shortly after."""
        edit(self.state)
        if not self._pending:
            self._pending = GLib.timeout_add(60, self._save)

    def _save(self):
        self._pending = 0
        try:
            core.save_state(self.state)
        except OSError as e:
            print("linhimic: settings could not be saved:", e, file=sys.stderr)
        return False

    def flush(self):
        """Save now whatever is still waiting."""
        if self._pending:
            GLib.source_remove(self._pending)
            self._save()

    def close(self):
        """Save and end every thread and program the panel started."""
        self.flush()
        for t in list(self._tasks.values()):
            t.done = None
            t.stop()
        for t in list(self._tasks.values()):
            t.thread.join(2)
        self._tasks.clear()
        if self._writer:
            self._writer.join(2)

    def reset_profile(self):
        name = self.state["profile"]
        self.change(lambda s: s["profiles"].update({name: core.default_state()["profiles"][name]}))

    def reset_eq(self):
        name = self.state["profile"]
        self.change(lambda s: s["profiles"][name].update(eq=core.default_state()["profiles"][name]["eq"]))

    def reset_mic(self):
        name = self.state["mic"]["profile"]
        self.change(lambda s: s["mic_profiles"].update({name: core.default_state()["mic_profiles"][name]}))

    def eq_presets(self, profile):
        out = {"Flat": [float(x) for x in core.EQ_PRESETS["Flat"]]}
        for name, gains in core.EQ_PRESETS.items():
            if name.startswith(profile + ": "):
                out[name.split(": ", 1)[1]] = [float(x) for x in gains]
        return out

    # -- the engine and the devices ----------------------------------------
    def status(self):
        st = core.read_status()
        return st and {k: st.get(k) for k in ("device", "device_name", "kind", "mic", "mic_name", "correction", "smart")}

    def devices(self, cb):
        def work():
            _post(cb, [{"name": s["name"], "description": s.get("description") or s["name"], "kind": core.classify(s)}
                       for s in _sinks() if not s["name"].startswith("linhimic") and s["name"] != "auto_null"])
        threading.Thread(target=work, daemon=True).start()

    def _find(self, which):
        """(kind, device dict) behind "output", "input" or a device name."""
        if which == "input":
            sources = pactl("list", "sources") or []
            names = [core.MIC] if self.state["mic"]["enabled"] else []
            names.append((pactl("info") or {}).get("default_source_name"))
            for n in names:
                for d in sources:
                    if d.get("name") == n:
                        return "source", d
            return "source", None
        sinks = _sinks()
        names = [core.SINK, (pactl("info") or {}).get("default_sink_name")] if which == "output" else [which]
        for n in names:
            for d in sinks:
                if d.get("name") == n:
                    return "sink", d
        if which != "output":
            return "source", next((d for d in pactl("list", "sources") or [] if d.get("name") == which), None)
        return "sink", None

    def get_volume(self, which, cb):
        def work():
            _, d = self._find(which)
            levels = [int(str(c.get("value_percent", "0")).strip(" %") or 0) for c in (d or {}).get("volume", {}).values()]
            _post(cb, min(1.0, max(levels, default=0) / 100), bool((d or {}).get("mute", False)))
        threading.Thread(target=work, daemon=True).start()

    def _write(self, which, what, value):
        """One thread sends volume changes; only the latest of each is kept."""
        def work():
            while True:
                with self._lock:
                    if not self._writes:
                        self._writer = None
                        return
                    key = next(iter(self._writes))
                    val = self._writes.pop(key)
                kind, d = self._find(key[0])
                if d:
                    run("pactl", f"set-{kind}-{key[1]}", d["name"], val)
        with self._lock:
            self._writes[which, what] = value
            if not self._writer:
                self._writer = threading.Thread(target=work, daemon=True)
                self._writer.start()

    def set_volume(self, which, v):
        self._write(which, "volume", str(round(max(0.0, min(1.0, v)) * 65536)))

    def set_mute(self, which, muted):
        self._write(which, "mute", "1" if muted else "0")

    # -- sounds ------------------------------------------------------------
    def _start(self, key, work, cb_end=None):
        def body(task):
            try:
                work(task)
            finally:
                def finished():          # on the main loop: unless a newer one has started
                    if self._tasks.get(key) is task and task.done:
                        task.done()
                _post(finished)
        old = self._tasks.get(key)
        if old:
            old.done = None
            old.stop()
        task = self._tasks[key] = Task(body, cb_end)
        task.thread.start()

    def _stop(self, key):
        if key in self._tasks:
            self._tasks[key].stop()

    @staticmethod
    def _sound(name, make):
        """A generated sound as a raw file in the runtime directory."""
        path = os.path.join(core.runtime_dir(), f"linhimic-{name}.raw")
        if not os.path.exists(path):
            os.makedirs(core.runtime_dir(), mode=0o700, exist_ok=True)
            tmp = f"{path}.{os.getpid()}.{threading.get_ident()}"
            with open(tmp, "wb") as f:
                f.write(audio.pcm16(make()))
            os.replace(tmp, path)
        return path

    @staticmethod
    def _raw(path, channels, to_us=True):
        args = ["-d", core.SINK] if to_us and core.read_status() else []
        args += ["--raw", "--format=s16le", "--rate=48000", f"--channels={channels}"]
        if channels == 8:
            args.append("--channel-map=" + CHANNEL_MAP)
        return args + [path]

    def start_try(self, cb_end):
        name = self.state["profile"]

        def work(task):
            if os.path.exists(core.try_file()):
                task.play((["-d", core.SINK] if core.read_status() else []) + [core.try_file()])
            else:
                task.play(self._raw(self._sound("try-" + name.lower(), lambda: audio.sample(name)), 2))
        self._stop("surround")
        self._start("try", work, cb_end)

    def stop_try(self):
        self._stop("try")
        self._stop("surround")

    def start_surround_try(self, cb_end):
        def work(task):
            ch = 8 if _our_channels() == 8 else 2
            task.play(self._raw(self._sound(f"moving-{ch}", lambda: audio.moving(ch)), ch))
        self._stop("try")
        self._start("surround", work, cb_end)

    def start_mic_test(self, cb_level, cb_end):
        enabled = self.state["mic"]["enabled"]

        def work(task):
            path = os.path.join(core.runtime_dir(), "linhimic-mictest.raw")
            source = ["-d", core.MIC] if enabled and any(
                d.get("name") == core.MIC for d in pactl("list", "sources") or []) else []
            p = task.spawn(["parec", CLIENT, *source, "--format=s16le", "--rate=48000", "--channels=1",
                            "--latency-msec=30"], stdout=subprocess.PIPE)
            if not p:
                return
            watchdog = threading.Timer(MIC_SECONDS + 3, p.terminate)    # a silent source must not hang us
            watchdog.daemon = True
            watchdog.start()
            data = bytearray()
            while len(data) < MIC_SECONDS * 96000 and not task.stopped.is_set():
                chunk = p.stdout.read(4800)                             # 50 ms
                if not chunk:
                    break
                data += chunk
                v = array.array("h", chunk[:len(chunk) // 2 * 2])
                if sys.byteorder == "big":
                    v.byteswap()
                level = _level(math.sqrt(sum(x * x for x in v) / max(1, len(v))) / 32768)
                _post(lambda x=level: None if task.stopped.is_set() else cb_level(x))
            watchdog.cancel()
            p.terminate()
            p.wait()
            p.stdout.close()
            if data and not task.stopped.is_set():
                os.makedirs(core.runtime_dir(), mode=0o700, exist_ok=True)
                with open(path, "wb") as f:
                    f.write(data)
                try:
                    task.play(self._raw(path, 1))
                finally:
                    os.unlink(path)                                     # keep no recordings
        self._start("mic", work, cb_end)

    def stop_mic_test(self):
        self._stop("mic")

    # -- sound tracker -------------------------------------------------------
    def start_tracker(self, cb):
        def work(task):
            while not task.stopped.is_set():
                ch = _our_channels()
                p = ch and task.spawn(
                    ["parec", CLIENT, "-d", core.SINK + ".monitor", "--format=float32le", "--rate=12000",
                     f"--channels={ch}", "--latency-msec=30", "--property=node.dont-reconnect=true"]
                    + (["--channel-map=" + CHANNEL_MAP] if ch == 8 else []), stdout=subprocess.PIPE)
                if p:
                    while not task.stopped.is_set():
                        chunk = p.stdout.read(600 * 4 * ch)             # 50 ms
                        if len(chunk) < 4 * ch:
                            break
                        seen = directions(_rms(chunk, ch))
                        _post(lambda x=seen: None if task.stopped.is_set() else cb(x))
                    p.terminate()
                    p.wait()
                    p.stdout.close()
                    with task.lock:
                        task.procs.remove(p)
                if not task.stopped.is_set():
                    _post(lambda: None if task.stopped.is_set() else cb([]))
                    task.stopped.wait(0.5)                              # the graph is restarting
        self._start("tracker", work)

    def stop_tracker(self):
        self._stop("tracker")

    # -- the user's own files ------------------------------------------------
    def import_correction(self, path):
        try:
            audio.import_correction(path)
        except OSError as e:
            raise ValueError(f"that file could not be read: {e.strerror}") from e
        self.change(lambda s: s.update(correction=True))

    def remove_correction(self):
        if os.path.exists(core.correction_file()):
            os.unlink(core.correction_file())
        self.change(lambda s: None)          # tells the engine

    def correction_info(self):
        try:
            with open(core.correction_file(), "rb") as f:
                _, ch, rate, bits, _, size = audio.wav_info(f)
            ms = size / (ch * bits / 8) / rate * 1000
            return f"Your filter: {'stereo' if ch == 2 else 'mono'}, {rate / 1000:g} kHz, {ms:.0f} ms"
        except FileNotFoundError:
            return "Built-in filter for this laptop's speakers" if core.builtin_curve() else "No filter installed"
        except (OSError, ValueError, ZeroDivisionError):
            return "The installed filter cannot be read"

    def import_try_sound(self, path):
        try:
            audio.import_try_sound(path)
        except OSError as e:
            raise ValueError(f"that file could not be read: {e.strerror}") from e

    def remove_try_sound(self):
        if os.path.exists(core.try_file()):
            os.unlink(core.try_file())

    def try_sound_info(self):
        try:
            with open(core.try_file(), "rb") as f:
                _, ch, rate, bits, _, size = audio.wav_info(f)
            return f"Your own sound, {size / (ch * bits / 8) / rate:.0f} seconds"
        except FileNotFoundError:
            return "Built-in sounds, one for each profile"
        except (OSError, ValueError, ZeroDivisionError):
            return "Your sound cannot be read"
