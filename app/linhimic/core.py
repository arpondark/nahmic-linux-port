"""Settings, and their translation into engine controls and PipeWire config."""
import copy
import functools
import glob
import json
import os
import re
import signal
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BANDS = ["31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
OUTPUTS = ["auto", "headphones", "speakers", "internal"]
SCOPES = ["internal", "all"]
THEMES = ["system", "dark", "light"]
MIC_PROFILES = ["Chat", "Conference"]
POSITIONS = ["FL", "FR", "FC", "LFE", "RL", "RR", "SL", "SR"]
RANGES = {"amount": (0, 1), "reverb_db": (-36, 12), "type": (1, 5), "level": (0, 1), "db": (-12, 12),
          "boost_db": (0, 6), "bands": (-12, 12), "floor": (-40, 0), "gate_db": (-60, -10),
          "gain": (-12, 24), "delay_ms": (0, 300), "front_db": (-12, 0)}
REAR_IN, SHARE_IN = "linhimic.rear.input", "linhimic.share.input"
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


def _data(name):
    with open(_first([os.path.join(HERE, "..", name), os.path.join(HERE, "..", "..", "data", name)]), encoding="utf-8") as f:
        return json.load(f)


FACTORY = _data("profiles.json")
PROFILES = list(FACTORY["profiles"])
EQ_PRESETS = FACTORY["eq_presets"]


def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "linhimic")


def runtime_dir():
    return os.environ.get("XDG_RUNTIME_DIR") or os.path.join(tempfile.gettempdir(), f"linhimic-{os.getuid()}")


def state_file(): return os.path.join(config_dir(), "state.json")
def correction_file(): return os.path.join(config_dir(), "correction.wav")
def try_file(): return os.path.join(config_dir(), "try.wav")
def status_file(): return os.path.join(runtime_dir(), "linhimic-status.json")


def subsystem_ids():
    """The subsystem ids of the sound codecs, such as "146213E8"."""
    ids = set()
    for path in glob.glob(os.path.join(os.environ.get("LINHIMIC_ASOUND", "/proc/asound"), "card*", "codec#*")):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                ids.update(x.upper() for x in re.findall(r"^Subsystem Id:\s*0x([0-9a-fA-F]{8})", f.read(), re.M))
        except OSError:
            pass
    return ids


@functools.lru_cache(maxsize=None)
def _curve(_root):
    curves = _data("speakers.json")
    return next((curves[i] for i in sorted(subsystem_ids()) if i in curves), None)


def builtin_curve():
    """[Hz, dB] points of the correction for this laptop, or None."""
    return _curve(os.environ.get("LINHIMIC_ASOUND"))


OLD_MIC = {"ns": True, "floor": -30.0, "gate": False, "gate_db": -45.0,
           "stabilizer": True, "level": 0.5, "gain": 0.0, "echo": False}


def default_state():
    mic = dict(OLD_MIC, echo=True)
    return {
        "power": True,
        "profile": "Music",
        "profiles": copy.deepcopy(FACTORY["profiles"]),
        "output": "auto",
        "surround71": False,
        "correction": True,
        "correction_scope": "internal",
        "mic": {"enabled": False, "profile": "Chat"},
        "mic_profiles": {n: dict(mic) for n in MIC_PROFILES},
        "easy_surround": {"on": False, "rear": "", "delay_ms": 0.0, "front_db": 0.0},
        "sharing": {"on": False, "device": ""},
        "tracker": False,
        "theme": "system",
    }


def _number(value, key):
    lo, hi = RANGES[key]
    v = max(lo, min(hi, value))             # clamp first: huge integers do not fit a float
    return int(round(v)) if key == "type" else float(v)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v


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
            if _is_number(v):
                base[k] = _number(v, k)
        elif isinstance(b, list):
            if isinstance(v, list) and len(v) == len(b) and all(map(_is_number, v)):
                base[k] = [_number(x, k) for x in v]
        elif isinstance(v, type(b)):
            base[k] = v
    return base


def _migrate(saved):
    """1.0 kept one flat set of microphone settings. Carry it into both
    microphone profiles: all of it if the microphone was in use, otherwise only
    what had been changed."""
    mic = saved.get("mic")
    if isinstance(mic, dict) and "mic_profiles" not in saved:
        old = {k: v for k, v in mic.items() if k in OLD_MIC and (mic.get("enabled") is True or v != OLD_MIC[k])}
        saved["mic_profiles"] = {n: old for n in MIC_PROFILES}


def load_state():
    state = default_state()
    try:
        with open(state_file(), encoding="utf-8") as f:
            saved = json.load(f)
        _migrate(saved)
        _merge(state, saved)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError, OverflowError):
        pass
    default = default_state()
    for part, key, allowed in ((None, "profile", PROFILES), (None, "output", OUTPUTS), (None, "theme", THEMES),
                               (None, "correction_scope", SCOPES), ("mic", "profile", MIC_PROFILES)):
        now = state[part] if part else state
        if now[key] not in allowed:
            now[key] = (default[part] if part else default)[key]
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


def has_correction():
    return os.path.exists(correction_file()) or bool(builtin_curve())


def correction_active(state, kind):
    """The user's own filter may be used everywhere; the built-in one only ever
    on laptop speakers."""
    if not state["correction"]:
        return False
    own = os.path.exists(correction_file())
    return (kind == "internal" and has_correction()) or (own and state["correction_scope"] == "all")


def profile_name(state, smart=None):
    """The profile whose settings are in use. Smart uses the one it picked."""
    return smart if state["profile"] == "Smart" and smart else state["profile"]


def easy_wanted(state):
    e = state["easy_surround"]
    return bool(e["on"] and e["rear"] and not e["rear"].startswith("linhimic"))


def controls(state, kind, smart=None, rear=False):
    """Engine control values for the active profile on an output of this kind.
    rear: a second device is playing the channels behind the listener."""
    p = state["profiles"][profile_name(state, smart)]
    s, e = p["surround"], p["eq"]
    c = {
        "Power": state["power"], "Input Gain": 0,
        "EQ On": e["on"],
        "Bass On": p["bass"]["on"], "Bass Gain": p["bass"]["db"], "Bass Frequency": FACTORY["bass_hz"][kind],
        "Treble On": p["treble"]["on"], "Treble Gain": p["treble"]["db"],
        "Voice On": p["voice"]["on"], "Voice Gain": p["voice"]["db"],
        "Loudness On": p["loudness"]["on"], "Loudness Level": p["loudness"]["level"],
        "Night On": p["loudness"]["night"],
        "Surround On": s["on"], "Surround Headphones": kind == "headphones", "Surround Amount": s["amount"],
        "Surround Type": s["type"],
        "Upmix On": s["upmix"], "Reverb On": s["reverb"], "Reverb Gain": s["reverb_db"],
        "Correction On": correction_active(state, kind), "Volume Boost": p["boost_db"],
        "Rear Out": rear, "Front Gain": state["easy_surround"]["front_db"] if rear else 0,
    }
    c.update({"EQ " + b: g for b, g in zip(BANDS, e["bands"])})
    return {k: float(v) for k, v in c.items()}


def rear_controls(state, stereo):
    return {"Copy Front": float(stereo), "Delay": float(state["easy_surround"]["delay_ms"])}


def mic_settings(state):
    return state["mic_profiles"][state["mic"]["profile"]]


def mic_controls(state):
    m = mic_settings(state)
    return {k: float(v) for k, v in {
        "Power": state["power"], "Noise Suppression On": m["ns"], "Noise Floor": m["floor"], "Gate On": m["gate"],
        "Gate Threshold": m["gate_db"], "Stabilizer On": m["stabilizer"], "Stabilizer Level": m["level"],
        "Mic Gain": m["gain"]}.items()}


def graph_key(state):
    """The settings that need the audio graph to be rebuilt when they change."""
    on = state["mic"]["enabled"]
    try:
        st = os.stat(correction_file())
        ir = st.st_mtime_ns, st.st_size, st.st_ino
    except OSError:
        ir = 0
    return state["surround71"] or easy_wanted(state), on, on and mic_settings(state)["echo"], ir


def client_config(modules):
    """A stand-alone PipeWire client config. JSON is valid SPA-JSON."""
    base = [
        {"name": "libpipewire-module-rt", "args": {"nice.level": -11}, "flags": ["ifexists", "nofail"]},
        {"name": "libpipewire-module-protocol-native"},
        {"name": "libpipewire-module-client-node"},
        {"name": "libpipewire-module-adapter"},
    ]
    return {
        "context.properties": {"log.level": 2, "application.name": "Linhimic"},
        "context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert", "support.*": "support/libspa-support"},
        "context.modules": base + modules,
    }


def _link(name, target, pos, **props):
    """Stream properties that stay with one target and never fall back to another."""
    return {"node.name": name, "node.description": "Linhimic", "target.object": target,
            "node.dont-reconnect": True, "node.dont-fallback": True, "node.passive": True,
            "state.restore-target": False, "audio.channels": len(pos), "audio.position": pos, **props}


def rear_config(state, device, stereo):
    """Easy Surround: from our sink's monitor to the device behind the listener."""
    return client_config([{"name": "libpipewire-module-filter-chain", "args": {
        "node.description": "Linhimic rear speakers", "media.name": "Linhimic rear speakers",
        "filter.graph": {
            "nodes": [{"type": "ladspa", "name": "rear", "plugin": plugin_path(), "label": "linhimic_rear",
                       "control": rear_controls(state, stereo)}],
            "inputs": ["rear:In " + p for p in POSITIONS], "outputs": ["rear:Out L", "rear:Out R"]},
        "capture.props": _link(REAR_IN, SINK, POSITIONS, **{"stream.capture.sink": True}),
        "playback.props": _link("linhimic.rear.output", device, ["FL", "FR"])}}])


def share_config(source, device):
    """Sound Sharing: what the first device plays, on a second one too."""
    return client_config([{"name": "libpipewire-module-loopback", "args": {
        "node.description": "Linhimic sharing", "media.name": "Linhimic sharing",
        "capture.props": _link(SHARE_IN, source, ["FL", "FR"], **{"stream.capture.sink": True}),
        "playback.props": _link("linhimic.share.output", device, ["FL", "FR"])}}])


def engine_config(state, kind, smart=None):
    plugin = plugin_path()
    wide = graph_key(state)[0]
    pos = POSITIONS if wide else ["FL", "FR"]
    modules = [
        {"name": "libpipewire-module-filter-chain", "args": {
            "node.description": "Linhimic", "media.name": "Linhimic",
            "filter.graph": {
                "nodes": [{"type": "ladspa", "name": "fx", "plugin": plugin,
                           "label": "linhimic_71" if wide else "linhimic_stereo",
                           "control": controls(state, kind, smart)}],
                "inputs": ["fx:In " + p for p in pos], "outputs": ["fx:Out L", "fx:Out R"]},
            "capture.props": {"node.name": SINK, "node.description": "Linhimic", "media.class": "Audio/Sink",
                              "monitor.channel-volumes": True,    # what listens in follows the volume
                              "audio.channels": len(pos), "audio.position": pos},
            "playback.props": {"node.name": SINK_OUT, "node.description": "Linhimic output", "node.passive": True,
                               "audio.channels": 2, "audio.position": ["FL", "FR"]}}},
    ]
    if state["mic"]["enabled"]:
        capture = {"node.name": MIC_IN, "node.description": "Linhimic microphone input", "node.passive": True,
                   "audio.channels": 1, "audio.position": ["MONO"]}
        if mic_settings(state)["echo"]:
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
    return client_config(modules)


# -- Smart profile ------------------------------------------------------------
PRIORITY = ["Communication", "Gaming", "Movie", "Music"]
ROLES = {"phone": "Communication", "communication": "Communication", "game": "Gaming",
         "movie": "Movie", "video": "Movie", "music": "Music"}
# words in an application's name, program or id; the first row that matches wins
APPS = [
    ("Communication", "discord vesktop zoom teams skype slack signal telegram element mumble teamspeak ts3client "
                      "linphone jitsi whatsapp webex webcord"),
    ("Gaming", "steam wine wine64 preloader proton lutris heroic gamescope retroarch minecraft exe"),
    ("Music", "spotify rhythmbox clementine strawberry audacious amberol lollypop elisa cmus deadbeef quodlibet "
              "tidal cider musikcube mpd ncspot g4music gapless youtubemusic"),
    ("Movie", "vlc mpv totem celluloid kodi smplayer haruna dragon jellyfin plex stremio showtime firefox "
              "chrome chromium brave msedge edge opera vivaldi librewolf epiphany zen"),
]


def stream_profile(props):
    """The profile that suits one playing stream, or None."""
    role = str(props.get("media.role", "")).lower()
    if role in ("event", "notification"):
        return None
    if role in ROLES:
        return ROLES[role]
    text = " ".join(str(props.get(k, "")) for k in ("application.name", "application.process.binary", "application.id"))
    words = set(re.split(r"[^a-z0-9]+", text.lower().replace("youtube music", "youtubemusic").replace("youtube-music", "youtubemusic")))
    return next((name for name, apps in APPS if words & set(apps.split())), None)


def own_stream(props):
    return str(props.get("node.name", "")).startswith("linhimic") or props.get("application.name") == "Linhimic"


def smart_pick(streams):
    """The best profile for the streams of `pactl -f json list sink-inputs`."""
    found = {stream_profile(p) for p in (s.get("properties") or {} for s in streams if not s.get("corked"))
             if not own_stream(p)}
    return next((n for n in PRIORITY if n in found), None)


class Hold:
    """Keeps Smart's choice for a few seconds, so that a pause between two
    tracks does not flip the sound. A more important application wins at once."""
    SECONDS = 4.0

    def __init__(self):
        self.value, self.until = None, None

    def update(self, pick, now):
        rank = lambda n: PRIORITY.index(n) if n else len(PRIORITY)
        if rank(pick) <= rank(self.value):
            self.value, self.until = pick, None
        elif self.until is None:
            self.until = now + self.SECONDS
        elif now >= self.until:
            self.value, self.until = pick, None
        return self.value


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
