"""Settings, and their translation into engine controls and PipeWire config."""
import copy
import json
import os
import signal
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BANDS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
OUTPUTS = ["auto", "headphones", "speakers", "internal"]
SINK, SINK_OUT = "linhimic", "linhimic.output"
MIC, MIC_IN = "linhimic_mic", "linhimic.mic.input"
EC_IN, EC_SOURCE = "linhimic.echo.input", "linhimic_echo"


def _first(paths):
    return next((p for p in paths if os.path.exists(p)), paths[0])


def plugin_path():
    prefix = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
    return os.environ.get("LINHIMIC_PLUGIN") or _first([
        os.path.join(prefix, "lib", "linhimic", "linhimic.so"),
        os.path.normpath(os.path.join(HERE, "..", "..", "build", "linhimic.so"))])


with open(_first([os.path.join(HERE, "..", "profiles.json"),
                  os.path.join(HERE, "..", "..", "data", "profiles.json")]), encoding="utf-8") as _f:
    FACTORY = json.load(_f)
PROFILES = list(FACTORY["profiles"])
EQ_PRESETS = FACTORY["eq_presets"]


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "linhimic")


def runtime_dir():
    return os.environ.get("XDG_RUNTIME_DIR") or os.path.join(tempfile.gettempdir(), f"linhimic-{os.getuid()}")


def state_file(): return os.path.join(config_dir(), "state.json")
def correction_file(): return os.path.join(config_dir(), "correction.wav")
def status_file(): return os.path.join(runtime_dir(), "linhimic-status.json")


def default_state():
    return {
        "power": True,
        "profile": "Music",
        "profiles": copy.deepcopy(FACTORY["profiles"]),
        "output": "auto",
        "surround71": False,
        "correction": True,
        "mic": {"enabled": False, "ns": True, "floor": -30.0, "gate": False, "gate_db": -45.0,
                "stabilizer": True, "level": 0.5, "gain": 0.0, "echo": False},
    }


def _merge(base, new):
    """Overlay saved values on the defaults, ignoring anything of the wrong type."""
    for k, v in new.items():
        if k not in base:
            continue
        b = base[k]
        if isinstance(b, dict):
            if isinstance(v, dict):
                _merge(b, v)
        elif isinstance(b, bool):
            if isinstance(v, bool):
                base[k] = v
        elif isinstance(b, (int, float)):
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v:
                base[k] = float(v)
        elif isinstance(b, list):
            if isinstance(v, list) and len(v) == len(b) and all(isinstance(x, (int, float)) for x in v):
                base[k] = [max(-12.0, min(12.0, float(x))) for x in v]
        elif isinstance(v, type(b)):
            base[k] = v
    return base


def load_state():
    state = default_state()
    try:
        with open(state_file(), encoding="utf-8") as f:
            _merge(state, json.load(f))
    except (OSError, ValueError, AttributeError):
        pass
    if state["profile"] not in state["profiles"]:
        state["profile"] = "Music"
    if state["output"] not in OUTPUTS:
        state["output"] = "auto"
    return state


def write_json(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def read_status():
    """What the running engine reports, or None when it is not running."""
    try:
        with open(status_file(), encoding="utf-8") as f:
            st = json.load(f)
        os.kill(st["pid"], 0)
        return st
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_state(state):
    write_json(state_file(), state)
    st = read_status()
    if st:
        try:
            os.kill(st["pid"], signal.SIGUSR1)
        except OSError:
            pass


def controls(state, kind):
    """Engine control values for the active profile on an output of this kind."""
    p = state["profiles"][state["profile"]]
    s, e = p["surround"], p["eq"]
    c = {
        "Power": state["power"], "Input Gain": 0,
        "EQ On": e["on"],
        "Bass On": p["bass"]["on"], "Bass Gain": p["bass"]["db"], "Bass Frequency": FACTORY["bass_hz"][kind],
        "Treble On": p["treble"]["on"], "Treble Gain": p["treble"]["db"],
        "Voice On": p["voice"]["on"], "Voice Gain": p["voice"]["db"],
        "Loudness On": p["loudness"]["on"], "Loudness Level": p["loudness"]["level"],
        "Surround On": s["on"], "Surround Headphones": kind == "headphones", "Surround Amount": s["amount"],
        "Upmix On": s["upmix"], "Reverb On": s["reverb"], "Reverb Gain": s["reverb_db"],
        "Correction On": state["correction"] and kind == "internal", "Volume Boost": p["boost_db"],
    }
    c.update({"EQ " + b: g for b, g in zip(BANDS, e["bands"])})
    return {k: float(v) for k, v in c.items()}


def mic_controls(state):
    m = state["mic"]
    return {k: float(v) for k, v in {
        "Power": state["power"], "Noise Suppression On": m["ns"], "Noise Floor": m["floor"], "Gate On": m["gate"],
        "Gate Threshold": m["gate_db"], "Stabilizer On": m["stabilizer"], "Stabilizer Level": m["level"],
        "Mic Gain": m["gain"]}.items()}


def graph_key(state):
    """The settings that need the audio graph to be rebuilt when they change."""
    m = state["mic"]
    try:
        ir = os.stat(correction_file()).st_mtime_ns
    except OSError:
        ir = 0
    return state["surround71"], m["enabled"], m["enabled"] and m["echo"], ir


def engine_config(state, kind):
    """A stand-alone PipeWire client config. JSON is valid SPA-JSON."""
    plugin = plugin_path()
    wide = state["surround71"]
    pos = ["FL", "FR", "FC", "LFE", "RL", "RR", "SL", "SR"] if wide else ["FL", "FR"]
    modules = [
        {"name": "libpipewire-module-rt", "args": {"nice.level": -11}, "flags": ["ifexists", "nofail"]},
        {"name": "libpipewire-module-protocol-native"},
        {"name": "libpipewire-module-client-node"},
        {"name": "libpipewire-module-adapter"},
        {"name": "libpipewire-module-filter-chain", "args": {
            "node.description": "Linhimic", "media.name": "Linhimic",
            "filter.graph": {
                "nodes": [{"type": "ladspa", "name": "fx", "plugin": plugin,
                           "label": "linhimic_71" if wide else "linhimic_stereo", "control": controls(state, kind)}],
                "inputs": ["fx:In " + p for p in pos], "outputs": ["fx:Out L", "fx:Out R"]},
            "capture.props": {"node.name": SINK, "node.description": "Linhimic", "media.class": "Audio/Sink",
                              "audio.channels": len(pos), "audio.position": pos},
            "playback.props": {"node.name": SINK_OUT, "node.description": "Linhimic output", "node.passive": True,
                               "audio.channels": 2, "audio.position": ["FL", "FR"]}}},
    ]
    m = state["mic"]
    if m["enabled"]:
        capture = {"node.name": MIC_IN, "node.description": "Linhimic microphone input", "node.passive": True,
                   "audio.channels": 1, "audio.position": ["MONO"]}
        if m["echo"]:
            capture["target.object"] = EC_SOURCE
            modules.append({"name": "libpipewire-module-echo-cancel", "flags": ["nofail"], "args": {
                "library.name": "aec/libspa-aec-webrtc", "monitor.mode": True, "audio.channels": 1,
                "audio.position": ["MONO"],
                "capture.props": {"node.name": EC_IN, "node.passive": True},
                "source.props": {"node.name": EC_SOURCE, "node.description": "Linhimic echo cancellation"},
                "sink.props": {"node.name": "linhimic.echo.reference"}}})
        modules.append({"name": "libpipewire-module-filter-chain", "args": {
            "node.description": "Linhimic microphone", "media.name": "Linhimic microphone",
            "filter.graph": {
                "nodes": [{"type": "ladspa", "name": "mic", "plugin": plugin, "label": "linhimic_mic",
                           "control": mic_controls(state)}],
                "inputs": ["mic:In"], "outputs": ["mic:Out"]},
            "capture.props": capture,
            "playback.props": {"node.name": MIC, "node.description": "Linhimic microphone",
                               "media.class": "Audio/Source", "audio.channels": 1, "audio.position": ["MONO"]}}})
    return {
        "context.properties": {"log.level": 2, "application.name": "Linhimic"},
        "context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert", "support.*": "support/libspa-support"},
        "context.modules": modules,
    }


def classify(sink):
    """Decide what is plugged into a `pactl -f json` sink: headphones,
    external speakers, or a laptop's built-in speakers."""
    props = sink.get("properties") or {}
    form = (props.get("device.form_factor") or props.get("device.form-factor") or "").lower()
    bus = (props.get("device.bus") or "").lower()
    api = (props.get("device.api") or "").lower()
    active = sink.get("active_port") or ""
    port = next((p for p in sink.get("ports") or [] if p.get("name") == active), {})
    text = " ".join([active, str(port.get("type", "")), str(port.get("description", ""))]).lower()
    name = (sink.get("name") or "").lower()

    if any(w in text for w in ("headphone", "headset", "earpiece", "hands-free", "handsfree")):
        return "headphones"
    if form in ("headphone", "headset", "hands-free", "handset"):
        return "headphones"
    if form in ("speaker", "hifi", "car", "portable", "tv"):
        return "speakers"
    if "hdmi" in text or "hdmi" in name or "displayport" in text:
        return "speakers"
    if api.startswith("bluez") or bus == "bluetooth" or name.startswith("bluez_"):
        return "headphones"
    if bus == "usb" or ".usb-" in name:
        return "speakers" if "speaker" in text or "line" in text else "headphones"
    if "speaker" in text:
        return "internal" if form in ("internal", "") else "speakers"
    return "speakers"
