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
from queue import SimpleQueue

from . import core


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


def node_id(name):
    out = run("pw-dump")
    try:
        for o in json.loads(out or "[]"):
            if o.get("type") == "PipeWire:Interface:Node" and \
                    ((o.get("info") or {}).get("props") or {}).get("node.name") == name:
                return o["id"]
    except ValueError:
        pass
    return None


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
        self.plugged = {}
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
            d for d in devs if (d["name"] not in self.known and self.hotplug(d)) or
            # many laptops always list the headphone socket and only mark it as occupied
            (self.headset(d) and self.usable(d) and self.plugged.get(d["name"]) is False)]
        self.known, self.plugged = names, {d["name"]: self.usable(d) for d in devs}

        if new:
            self.target = new[-1]["name"]          # just plugged in: use it
        elif default in names:
            self.target = default                  # chosen by the user or the desktop
        elif not self.plugged.get(self.target):    # gone, or its socket is now empty
            self.target = max(devs, key=self.rank)["name"] if devs else None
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

    # -- audio graph -----------------------------------------------------
    def start_graph(self, state):
        self.key, self.sent = core.graph_key(state), None
        conf = os.path.join(core.runtime_dir(), "linhimic-engine.conf")
        core.write_json(conf, core.engine_config(state, self.kind))

        def with_parent():                         # never outlive this process
            ctypes.CDLL(None).prctl(1, signal.SIGTERM)
        self.child = subprocess.Popen(["pipewire", "-c", conf], preexec_fn=with_parent)
        wanted = [core.SINK] + ([core.MIC] if state["mic"]["enabled"] else [])
        for _ in range(100):
            if self.child.poll() is not None:
                return False
            if all(node_id(n) is not None for n in wanted):
                break
            time.sleep(0.1)
        else:
            return False
        echo = state["mic"]["enabled"] and state["mic"]["echo"] and node_id(core.EC_SOURCE) is not None
        self.sink = self.sink or Follower("sink", core.SINK, core.SINK_OUT)
        if state["mic"]["enabled"]:
            old = self.mic
            self.mic = Follower("source", core.MIC, core.EC_IN if echo else core.MIC_IN, [core.EC_SOURCE])
            if old:
                self.mic.target = old.target
        return True

    def stop_graph(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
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
        dev = self.sink.update()
        if self.mic:
            self.mic.update()
        detected = core.classify(dev) if dev else self.kind
        self.kind = detected if state["output"] == "auto" else state["output"]

        want = core.controls(state, self.kind), core.mic_controls(state) if self.mic else None
        if want != self.sent:
            node = node_id(core.SINK)
            ok = node is not None and set_controls(node, "fx", want[0])
            if ok and want[1]:
                node = node_id(core.MIC_IN)
                ok = node is not None and set_controls(node, "mic", want[1])
            self.sent = want if ok else None
        core.write_json(core.status_file(), {
            "pid": os.getpid(), "kind": self.kind, "detected": detected,
            "device": self.sink.target, "device_name": (dev or {}).get("description") or self.sink.target,
            "mic": self.mic.target if self.mic else None,
            "correction": bool(want[0]["Correction On"]) and os.path.exists(core.correction_file())})

    def watch_devices(self):
        while not self.stopping:
            try:
                self.sub = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, text=True,
                                            env={**os.environ, "LC_ALL": "C"})
            except OSError as e:
                log("cannot run pactl:", e)
                return
            self.q.put("device")                       # catch up after a reconnect
            for line in self.sub.stdout:
                if any(w in line for w in (" on server", " on sink #", " on source #", " on card")):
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
        from queue import Empty
        while True:
            try:
                ev = self.q.get(timeout=5)
                break
            except Empty:
                if self.child and self.child.poll() is not None:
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
