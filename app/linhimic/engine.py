"""Background engine: runs the audio graph and keeps it attached to whatever
sound card is in use."""
import ctypes
import fcntl
import json
import os
import signal
import subprocess
import sys
import threading
import time
from queue import Empty, SimpleQueue

from . import audio, core


def log(*a):
    print("linhimic:", *a, file=sys.stderr, flush=True)


def run(*cmd, timeout=5):
    """Run a helper; returns its stdout, or None if it failed."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ, "LC_ALL": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def pactl(*args):
    out = run("pactl", "-f", "json", *args)
    try:
        return json.loads(out) if out else None
    except ValueError:
        return None


def graph_objects():
    """Everything pw-dump lists. When something changes while it is listing,
    it prints a further array, with an "info" of null for what went away."""
    out, pos, found = (run("pw-dump") or "").strip(), 0, {}
    try:
        while pos < len(out):
            part, pos = json.JSONDecoder().raw_decode(out, pos)
            for o in part:
                if o.get("info") is None:
                    found.pop(o.get("id"), None)
                else:
                    found[o["id"]] = {**found.get(o["id"], {}), **o}
            while pos < len(out) and out[pos].isspace():
                pos += 1
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return list(found.values())


def node_id(name):
    for o in graph_objects():
        if o.get("type") == "PipeWire:Interface:Node" and \
                ((o.get("info") or {}).get("props") or {}).get("node.name") == name:
            return o["id"]
    return None


def with_parent():                               # a child must never outlive us
    ctypes.CDLL(None).prctl(1, signal.SIGTERM)


def spawn(conf, config, ir=None):
    """Run a PipeWire client with this configuration."""
    core.write_json(conf, config)
    env = {**os.environ, "LINHIMIC_IR": ir} if ir else None
    return subprocess.Popen(["pipewire", "-c", conf], preexec_fn=with_parent, env=env)


def stop(child):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(3)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


class Helper:
    """A supervised side process that feeds a second device."""

    def __init__(self, name):
        self.conf = f"linhimic-{name}.conf"
        self.child = self.key = self.sent = None
        self.started = 0.0

    def ensure(self, key, config):
        """Run config() while key is not None; restart when key changes or it died."""
        if key is None:
            self.stop()
        elif key != self.key or self.child is None or self.child.poll() is not None:
            if key == self.key and time.monotonic() - self.started < 2:
                return                                  # do not spin on a broken one
            self.stop()
            self.key, self.started = key, time.monotonic()
            self.child = spawn(os.path.join(core.runtime_dir(), self.conf), config())

    def died(self):
        return self.child is not None and self.child.poll() is not None

    def stop(self):
        stop(self.child)
        self.child = self.key = self.sent = None


def real_microphone():
    """The default input, for the panel to name while our microphone is off."""
    name = (pactl("info") or {}).get("default_source_name") or ""
    if not name or name.endswith(".monitor") or name.startswith("linhimic"):
        return None
    return next((d for d in pactl("list", "sources") or [] if d.get("name") == name), None)


def channels(stream):
    return str(stream.get("channel_map", "")).count(",") + 1


def set_controls(node, prefix, values):
    # pw-cli has a 1 kB message buffer and silently drops anything larger
    items = [f'"{prefix}:{k}" {v:.6f}' for k, v in values.items()]
    return all(run("pw-cli", "s", str(node), "Props", "{ params = [ %s ] }" % " ".join(items[i:i + 9])) is not None
               for i in range(0, len(items), 9))


class Follower:
    """Makes our virtual device the default while its other end follows the real
    device. When the user (or the desktop) picks another device, we attach to
    that one and become the default again, so any sound card just works."""

    def __init__(self, kind, ours, stream, ignore=()):
        self.kind, self.ours, self.stream = kind, ours, stream
        self.ignore = {ours, *ignore}
        self.target, self.known, self.info = None, None, None
        self.plugged, self.devs, self.previous, self.plugged_in = {}, [], None, None
        self.reserved, self.were_reserved = set(), set()    # second devices: never picked by us
        self.streams = "sink-inputs" if kind == "sink" else "source-outputs"
        self.move = "move-sink-input" if kind == "sink" else "move-source-output"

    def devices(self):
        return [d for d in pactl("list", self.kind + "s") or []
                if d.get("name") not in self.ignore and not d.get("name", "").endswith(".monitor")]

    @staticmethod
    def hotplug(d):
        p = d.get("properties") or {}
        return d["name"].startswith("bluez") or p.get("device.bus") in ("usb", "bluetooth") or ".usb-" in d["name"]

    @staticmethod
    def port(d):
        return next((p for p in d.get("ports") or [] if p.get("name") == d.get("active_port")), {})

    @classmethod
    def usable(cls, d):
        """False when the socket of this device is empty."""
        return cls.port(d).get("availability") != "not available"

    @classmethod
    def headset(cls, d):
        p = cls.port(d)
        return "head" in " ".join([str(p.get("type", "")), p.get("name", "")]).lower()

    @classmethod
    def rank(cls, d):
        return (cls.usable(d), "hdmi" not in d["name"].lower(), cls.hotplug(d) or cls.headset(d))

    def update(self):
        devs = self.devices()
        names = {d["name"] for d in devs}
        info = pactl("info") or {}
        default = info.get(f"default_{self.kind}_name")
        new = [] if self.known is None else [
            d for d in devs if d["name"] not in self.reserved and (
                (d["name"] not in self.known and self.hotplug(d)) or
                # many laptops always list the headphone socket and only mark it as occupied
                (self.headset(d) and self.usable(d) and self.plugged.get(d["name"]) is False))]
        self.known, self.plugged = names, {d["name"]: self.usable(d) for d in devs}
        self.devs, old = devs, self.target
        # a device we switched to because it was plugged in, and which is now
        # chosen as the second one, stops being the first
        taken = self.target == self.plugged_in and self.target in self.reserved - self.were_reserved
        self.were_reserved = set(self.reserved)
        free = [d for d in devs if d["name"] not in self.reserved] or devs

        if new:
            self.target = self.plugged_in = new[-1]["name"]   # just plugged in: use it
        elif default in names:
            self.target = default                  # chosen by the user or the desktop
        elif taken and free:
            back = [d for d in free if d["name"] == self.previous and self.usable(d)]
            self.target = (back[0] if back else max(free, key=self.rank))["name"]
        elif not self.plugged.get(self.target):    # gone, or its socket is now empty
            self.target = max(free, key=self.rank)["name"] if devs else None
        if old != self.target:
            self.previous = old
        self.info = next((d for d in devs if d["name"] == self.target), None)

        if default != self.ours:
            run("pactl", f"set-default-{self.kind}", self.ours)
        if self.info:
            for s in pactl("list", self.streams) or []:
                if (s.get("properties") or {}).get("node.name") == self.stream and \
                        s.get(self.kind) != self.info.get("index"):
                    if run("pactl", self.move, str(s["index"]), self.target) is not None:
                        log(self.kind, "->", self.target)
        return self.info

    def release(self):
        if self.target:
            run("pactl", f"set-default-{self.kind}", self.target)


class Engine:
    def __init__(self):
        self.q = SimpleQueue()
        self.child = self.sub = None
        self.stopping = False
        self.sink = self.mic = None
        self.key = self.sent = None
        self.kind = "speakers"
        self.smart, self.hold = None, core.Hold()
        self.rear, self.share = Helper("rear"), Helper("share")
        self.generation = 0

    # -- audio graph -----------------------------------------------------
    def start_graph(self, state):
        self.key, self.sent = core.graph_key(state), None
        self.generation += 1
        ir = core.correction_file()
        if not os.path.exists(ir):
            ir = audio.builtin_ir() or ir
        conf = os.path.join(core.runtime_dir(), "linhimic-engine.conf")
        self.child = spawn(conf, core.engine_config(state, self.kind, self.smart), ir)
        wanted = [core.SINK] + ([core.MIC] if state["mic"]["enabled"] else [])
        for _ in range(100):
            if self.child.poll() is not None:
                return False
            if all(node_id(n) is not None for n in wanted):
                break
            time.sleep(0.1)
        else:
            return False
        echo = state["mic"]["enabled"] and core.mic_settings(state)["echo"] and node_id(core.EC_SOURCE) is not None
        self.sink = self.sink or Follower("sink", core.SINK, core.SINK_OUT)
        if state["mic"]["enabled"]:
            old = self.mic
            self.mic = Follower("source", core.MIC, core.EC_IN if echo else core.MIC_IN, [core.EC_SOURCE])
            if old:
                self.mic.target = old.target
        return True

    def stop_graph(self):
        self.rear.stop()                           # they listen to what goes away now
        self.share.stop()
        stop(self.child)
        self.child = None

    # -- reacting to changes ---------------------------------------------
    def refresh(self):
        state = core.load_state()
        if core.graph_key(state) != self.key:
            if self.mic and not state["mic"]["enabled"]:
                self.mic.release()
                self.mic = None
            self.stop_graph()
            if not self.start_graph(state):
                raise RuntimeError("the audio graph did not start")
        easy, sharing = state["easy_surround"], state["sharing"]
        rear_name = easy["rear"] if core.easy_wanted(state) else None
        share_name = sharing["device"] if sharing["on"] else None
        self.sink.reserved = {rear_name, share_name} - {None, ""}
        dev = self.sink.update()
        if self.mic:
            self.mic.update()
        detected = core.classify(dev) if dev else self.kind
        self.kind = detected if state["output"] == "auto" else state["output"]

        streams = pactl("list", "sink-inputs") or []
        if state["profile"] == "Smart":
            self.smart = self.hold.update(core.smart_pick(streams), time.monotonic())
        else:
            self.smart, self.hold = None, core.Hold()
        stereo = not any(channels(s) > 2 for s in streams if not s.get("corked") and
                         not str((s.get("properties") or {}).get("node.name", "")).startswith("linhimic"))
        rear = self.second(rear_name)
        self.run_helpers(state, rear, self.second(share_name), stereo)

        want = core.controls(state, self.kind, self.smart, bool(rear)), core.mic_controls(state) if self.mic else None
        if want != self.sent:
            node = node_id(core.SINK)
            ok = node is not None and set_controls(node, "fx", want[0])
            if ok and want[1]:
                node = node_id(core.MIC_IN)
                ok = node is not None and set_controls(node, "mic", want[1])
            self.sent = want if ok else None
        mic = self.mic.info if self.mic else real_microphone()
        core.write_json(core.status_file(), {
            "pid": os.getpid(), "kind": self.kind, "detected": detected,
            "device": self.sink.target, "device_name": (dev or {}).get("description") or self.sink.target,
            "mic": self.mic.target if self.mic else None, "mic_name": (mic or {}).get("description"),
            "correction": bool(want[0]["Correction On"]) and core.has_correction(),
            "smart": self.smart, "easy": bool(rear), "sharing": self.share.child is not None})

    def second(self, name):
        """The device of that name, if it can be used beside the first one."""
        if not name or name == self.sink.target or name.startswith("linhimic") or not self.sink.info:
            return None
        return next((d for d in self.sink.devs if d["name"] == name and Follower.usable(d)), None)

    def run_helpers(self, state, rear, share, stereo):
        # the index changes when a device left and came back: then start afresh
        key = rear and (rear["name"], rear.get("index"), self.generation)
        self.rear.ensure(key, lambda: core.rear_config(state, rear["name"], stereo))
        if key:
            values = core.rear_controls(state, stereo)
            if values != self.rear.sent:
                node = node_id(core.REAR_IN)
                self.rear.sent = values if node is not None and set_controls(node, "rear", values) else None
                if not self.rear.sent and time.monotonic() - self.rear.started < 5:
                    self.q.put("device")            # not there yet: look again shortly
        first = self.sink.info
        key = share and (first["name"], first.get("index"), share["name"], share.get("index"), self.generation)
        self.share.ensure(key, lambda: core.share_config(first["name"], share["name"]))

    def watch_devices(self):
        while not self.stopping:
            try:
                self.sub = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True,
                                            env={**os.environ, "LC_ALL": "C"}, preexec_fn=with_parent)
            except OSError as e:
                log("cannot run pactl:", e)
                return
            self.q.put("device")                       # catch up after a reconnect
            for line in self.sub.stdout:
                if " on sink-input #" in line:            # a new stream: react quickly
                    self.q.put("stream")
                elif any(w in line for w in (" on server", " on sink #", " on source #", " on card")):
                    self.q.put("device")
            time.sleep(1)

    def main(self):
        os.makedirs(core.runtime_dir(), mode=0o700, exist_ok=True)
        lock = open(os.path.join(core.runtime_dir(), "linhimic.lock"), "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            log("already running")
            return 0
        if not os.path.exists(core.plugin_path()):
            log("engine library not found:", core.plugin_path())
            return 1
        signal.signal(signal.SIGUSR1, lambda *_: self.q.put("state"))
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, lambda *_: self.q.put("quit"))

        for _ in range(60):
            info = pactl("info")
            if info:
                break
            time.sleep(0.5)
        else:
            log("no sound server answered; is PipeWire running?")
            return 1
        if "PipeWire" not in str(info.get("server_name")):
            log("this system uses", info.get("server_name"), "- Linhimic needs PipeWire")
            return 1

        threading.Thread(target=self.watch_devices, daemon=True).start()
        failures = 0
        try:
            while True:
                try:
                    # rebuild after a crash, or when PipeWire restarted: our process then
                    # stays alive but its devices are gone
                    if self.child and (self.child.poll() is not None or node_id(core.SINK) is None):
                        self.key = None
                    self.refresh()
                    failures = 0
                except RuntimeError as e:
                    failures += 1
                    log(e)
                    self.key = None
                    if failures >= 5:
                        return 1
                    time.sleep(1)
                    continue
                ev = self.wait()
                if ev == "quit":
                    return 0
        finally:
            self.stopping = True
            for f in (self.sink, self.mic):
                if f:
                    f.release()
            self.stop_graph()
            if self.sub:
                self.sub.terminate()
            try:
                os.unlink(core.status_file())
            except OSError:
                pass

    def wait(self):
        """Block until something happens, then swallow the burst that follows."""
        while True:
            left = self.hold.until - time.monotonic() if self.hold.until else 5
            try:
                ev = self.q.get(timeout=max(0.05, min(5, left)))
                break
            except Empty:
                if self.hold.until and time.monotonic() >= self.hold.until:
                    return "smart"
                if (self.child and self.child.poll() is not None) or self.rear.died() or self.share.died():
                    return "child"
        end = time.monotonic() + (0.25 if ev == "device" else 0.02)
        while ev != "quit":
            left = end - time.monotonic()
            if left <= 0:
                break
            try:
                if self.q.get(timeout=left) == "quit":
                    ev = "quit"
            except Empty:
                break
        return ev


def main():
    return Engine().main()
