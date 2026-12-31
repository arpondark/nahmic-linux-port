"""Command line interface."""
import argparse
import os
import shutil
import subprocess
import sys

from . import __version__, core
from .audio import import_correction

EFFECTS = {"surround": "amount", "loudness": "level", "voice": "db", "bass": "db", "treble": "db"}
ON = {"on": True, "off": False}


def start_engine():
    """Start the background engine if it is not running yet."""
    if core.read_status():
        return
    if shutil.which("systemctl") and subprocess.run(
            ["systemctl", "--user", "start", "linhimic.service"], capture_output=True).returncode == 0:
        return
    subprocess.Popen([sys.executable, sys.argv[0], "engine"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def show_status(state):
    st = core.read_status()
    p = state["profiles"][core.profile_name(state, st and st.get("smart"))]
    print("Engine:   ", "running" if st else "not running (start it with: systemctl --user start linhimic)")
    if st:
        print("Output:   ", st["device_name"], f"({st['kind']})")
        if st["mic"]:
            print("Microphone:", st["mic"])
        print("Speaker correction:", "active" if st["correction"] else "not active")
    print("Effects:  ", "on" if state["power"] else "off (bypassed)")
    print("Profile:  ", state["profile"] + (f" (now: {st['smart']})" if st and st.get("smart") else ""))
    for n, k in EFFECTS.items():
        v = p[n][k]
        print(f"  {n:9}", "on " if p[n]["on"] else "off", f"{v:+.0f} dB" if k == "db" else f"{v:.0%}")
    print("  eq       ", "on " if p["eq"]["on"] else "off", " ".join(f"{b}:{g:+.0f}" for b, g in zip(core.BANDS, p["eq"]["bands"])))
    print("  surround type", p["surround"]["type"], "| night", "on" if p["loudness"]["night"] else "off")
    e, sh = state["easy_surround"], state["sharing"]
    print("Easy Surround:", f"on, rear {e['rear'] or 'not chosen'}, {e['delay_ms']:.0f} ms, front {e['front_db']:+.0f} dB"
          if e["on"] else "off")
    print("Sharing:  ", f"on, {sh['device'] or 'no second device'}" if sh["on"] else "off")


def outputs():
    """Names of the real outputs, for `easy` and `share`."""
    from .engine import pactl
    return [(s["name"], s.get("description") or s["name"]) for s in pactl("list", "sinks") or []
            if not s["name"].startswith("linhimic") and s["name"] != "auto_null"]


def second_device(ap, part, key, value):
    """on, off, or the name of the device to use (which also switches it on)."""
    if value in ON:
        part["on"] = ON[value]
        return
    if value not in [n for n, _ in outputs()]:
        ap.error(f"no output is called {value!r}; `linhimic devices` lists them")
    part.update({key: value, "on": True})


def doctor():
    """Report what usually explains missing or poor sound."""
    from .engine import pactl
    ok = True

    def line(good, text, fix=""):
        nonlocal ok
        ok &= good
        print("[ok]  " if good else "[!!]  ", text, "" if good or not fix else "\n       " + fix)
    try:
        with open("/proc/asound/cards", encoding="utf-8") as f:
            cards = [x.strip() for x in f if "]:" in x]
    except OSError:
        cards = []
    line(bool(cards), "sound cards: " + ("; ".join(cards) or "none found by the kernel"),
         "Recent Intel laptops need firmware: alsa-sof-firmware (Fedora) or firmware-sof-signed (Ubuntu, Debian). Install it, then reboot.")
    info = pactl("info")
    line(bool(info), "sound server: " + (info or {}).get("server_name", "no answer"))
    if info:
        line("PipeWire" in info.get("server_name", ""), "PipeWire is the sound server",
             "Linhimic needs PipeWire (default on Ubuntu 22.10+, Mint 22+, Debian 12+, Fedora).")
        real = [s for s in pactl("list", "sinks") or [] if s["name"] not in (core.SINK, "auto_null")]
        line(bool(real), "outputs: " + (", ".join(f"{s.get('description')} [{core.classify(s)}]" for s in real) or "none"),
             "Only a dummy output exists, so the sound card driver or firmware is missing.")
    line(os.path.exists(core.plugin_path()), "engine library: " + core.plugin_path())
    line(bool(core.read_status()), "engine running", "systemctl --user enable --now linhimic")
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="linhimic", description="Audio enhancement for Linux. "
                                 "Run without arguments to open the control panel.")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")
    for n, h in (("gui", "open the control panel"), ("engine", "run the audio engine in the foreground"),
                 ("status", "show current settings"), ("on", "enable all processing"), ("off", "bypass all processing"),
                 ("toggle", "switch processing on or off"), ("doctor", "check the sound setup"),
                 ("reset", "restore factory settings for the current profile"),
                 ("devices", "list the outputs")):
        sub.add_parser(n, help=h)
    s = sub.add_parser("profile", help="switch profile"); s.add_argument("name", nargs="?", choices=core.PROFILES)
    for n, k in EFFECTS.items():
        s = sub.add_parser(n, help=f"{n}: on, off or a value")
        s.add_argument("value", help="on, off, or " + ("-12..12 dB" if k == "db" else "0..100 percent"))
    s = sub.add_parser("reverb", help="room reverb for surround"); s.add_argument("value", choices=ON)
    s = sub.add_parser("boost", help="volume boost"); s.add_argument("db", type=float, help="0..6 dB")
    s = sub.add_parser("eq", help="on, off, list, a preset name, or ten gains")
    s.add_argument("value", nargs="+")
    s = sub.add_parser("output", help="what you listen on"); s.add_argument("kind", choices=core.OUTPUTS)
    s = sub.add_parser("surround71", help="offer games and films a 7.1 device"); s.add_argument("value", choices=ON)
    s = sub.add_parser("mic", help="microphone processing"); s.add_argument("value", choices=[*ON, "chat", "conference"])
    s = sub.add_parser("type", help="surround type"); s.add_argument("number", type=int, choices=range(1, 6))
    s = sub.add_parser("night", help="night mode of smart loudness"); s.add_argument("value", choices=ON)
    s = sub.add_parser("scope", help="where your own correction filter is used"); s.add_argument("value", choices=core.SCOPES)
    s = sub.add_parser("easy", help="rear speakers on a second device: on, off or its name")
    s.add_argument("value"); s.add_argument("--delay", type=float, help="0..300 ms")
    s.add_argument("--front", type=float, help="front volume, -12..0 dB")
    s = sub.add_parser("share", help="play on a second device too: on, off or its name"); s.add_argument("value")
    s = sub.add_parser("correction", help="speaker correction: on, off, remove, or a WAV file"); s.add_argument("value")
    # let negative numbers through as values
    argv = sys.argv[1:] if argv is None else argv
    a = ap.parse_args([x if not (x[:1] == "-" and x[1:2].isdigit()) else " " + x for x in argv])

    if a.cmd in (None, "gui"):
        from .gui import main as gui
        return gui()
    if a.cmd == "engine":
        from .engine import main as engine
        return engine()
    if a.cmd == "doctor":
        return doctor()
    if a.cmd == "devices":
        print("\n".join(f"{n}  ({d})" for n, d in outputs()))
        return 0
    state = core.load_state()
    p = state["profiles"][state["profile"]]
    if a.cmd == "status":
        show_status(state)
        return 0
    if a.cmd in ON:
        state["power"] = ON[a.cmd]
    elif a.cmd == "toggle":
        state["power"] = not state["power"]
    elif a.cmd == "reset":
        state["profiles"][state["profile"]] = core.default_state()["profiles"][state["profile"]]
    elif a.cmd == "profile":
        if not a.name:
            print("\n".join(("* " if n == state["profile"] else "  ") + n for n in core.PROFILES))
            return 0
        state["profile"] = a.name
    elif a.cmd in EFFECTS:
        key = EFFECTS[a.cmd]
        if a.value in ON:
            p[a.cmd]["on"] = ON[a.value]
        else:
            try:
                v = float(a.value.strip().rstrip("%"))
            except ValueError:
                ap.error(f"{a.cmd}: expected on, off or a number")
            p[a.cmd][key] = max(-12.0, min(12.0, v)) if key == "db" else max(0.0, min(1.0, v / 100))
            p[a.cmd]["on"] = True
    elif a.cmd == "reverb":
        p["surround"]["reverb"] = ON[a.value]
    elif a.cmd == "boost":
        p["boost_db"] = max(0.0, min(6.0, a.db))
    elif a.cmd == "eq":
        text = " ".join(a.value).strip()
        names = {n.lower(): n for n in core.EQ_PRESETS} | {n.split(": ")[-1].lower(): n for n in core.EQ_PRESETS}
        if text == "list":
            print("\n".join(core.EQ_PRESETS))
            return 0
        if text in ON:
            p["eq"]["on"] = ON[text]
        elif text.lower() in names:
            p["eq"] = {"on": True, "bands": [float(x) for x in core.EQ_PRESETS[names[text.lower()]]]}
        else:
            try:
                g = [float(x) for x in text.replace(",", " ").split()]
            except ValueError:
                g = []
            if len(g) != 10:
                ap.error("eq: use on, off, list, a preset name, or ten gains in dB")
            p["eq"] = {"on": True, "bands": [max(-12.0, min(12.0, x)) for x in g]}
    elif a.cmd == "output":
        state["output"] = a.kind
    elif a.cmd == "surround71":
        state["surround71"] = ON[a.value]
    elif a.cmd == "mic":
        if a.value in ON:
            state["mic"]["enabled"] = ON[a.value]
        else:
            state["mic"]["profile"] = a.value.capitalize()
    elif a.cmd == "type":
        p["surround"].update(type=a.number, on=True)
    elif a.cmd == "night":
        p["loudness"]["night"] = ON[a.value]
        p["loudness"]["on"] |= ON[a.value]
    elif a.cmd == "scope":
        state["correction_scope"] = a.value
    elif a.cmd == "easy":
        e = state["easy_surround"]
        second_device(ap, e, "rear", a.value)
        if a.delay is not None:
            e["delay_ms"] = max(0.0, min(300.0, a.delay))
        if a.front is not None:
            e["front_db"] = max(-12.0, min(0.0, a.front))
    elif a.cmd == "share":
        second_device(ap, state["sharing"], "device", a.value)
    elif a.cmd == "correction":
        if a.value in ON:
            state["correction"] = ON[a.value]
        elif a.value == "remove":
            if os.path.exists(core.correction_file()):
                os.unlink(core.correction_file())
        else:
            try:
                import_correction(a.value)
            except (OSError, ValueError) as e:
                print("linhimic:", e, file=sys.stderr)
                return 1
            state["correction"] = True
    core.save_state(state)
    return 0
