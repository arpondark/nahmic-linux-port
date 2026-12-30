"""End-to-end: simulated sound cards, the installed engine, real playback."""
import json, os, signal, subprocess as sp, sys, time, wave
import numpy as np
FS = 48000
fails = 0
def check(n, ok, info=''):
    global fails; fails += not ok
    print(('PASS ' if ok else 'FAIL ') + n + (f'   [{info}]' if str(info) else ''), flush=True)
def sh(*c, ok=True):
    r = sp.run(c, capture_output=True, text=True, timeout=20)
    if ok and r.returncode: print('  !', c, r.stderr.strip()[:300])
    return r.stdout
def js(*c): return json.loads(sh('pactl', '-f', 'json', *c) or 'null')
def card(name, **props):
    p = ' '.join(f'{k}={v}' for k, v in props.items())
    return sh('pactl', 'load-module', 'module-null-sink', f'sink_name={name}', f"sink_properties='{p}'").strip()
def until(f, t=8):
    end = time.time() + t
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.1)
    return False
def status():
    try: return json.load(open(os.environ['XDG_RUNTIME_DIR'] + '/linhimic-status.json'))
    except (OSError, ValueError): return {}
def default(): return js('info')['default_sink_name']

def record(sink, x, ch=2, secs=None, dev=None):
    """Play x (channels, n) on the default sink, or dev, and record what the card receives."""
    x = np.asarray(x); f = '/tmp/play.wav'
    with wave.open(f, 'wb') as w:
        w.setnchannels(x.shape[0]); w.setsampwidth(2); w.setframerate(FS)
        w.writeframes((np.clip(x.T, -1, 1) * 32767).astype('<i2').tobytes())
    out = open('/tmp/rec.raw', 'wb')
    r = sp.Popen(['parec', '-d', sink + '.monitor', '--format=float32le', '--rate=48000', '--channels=2', '--latency-msec=20'], stdout=out)
    time.sleep(.6)
    if x.shape[0] == 8:                               # say which channel is which
        f = '/tmp/play.raw'; (x.T * 32767).astype('<i2').tofile(f)
        fmt = ['--raw', '--format=s16le', '--rate=48000', '--channels=8', '--channel-map=front-left,front-right,front-center,lfe,rear-left,rear-right,side-left,side-right']
    else: fmt = []
    sp.run(['paplay'] + fmt + (['-d', dev] if dev else []) + [f], timeout=30); time.sleep(.4); r.terminate(); r.wait()
    d = np.fromfile('/tmp/rec.raw', '<f4'); return d[:len(d) // 2 * 2].reshape(-1, 2).T
def tone_db(o, f):
    n = o.shape[1]; best = -200
    for a in range(0, max(1, n - 24000), 6000):       # loudest half second: steady part
        s = o[:, a:a + 24000]; t = np.arange(s.shape[1]) / FS
        best = max(best, 20 * np.log10(abs((s[0] * np.exp(-2j * np.pi * f * t) * np.hanning(len(t))).sum()) / (len(t) / 4) + 1e-9))
    return best
def tone(f, a=.05, secs=2): s = a * np.sin(2 * np.pi * f * np.arange(int(FS * secs)) / FS); return np.array([s, s])
L = lambda *a: sh('linhimic', *map(str, a))

def main():
    ver = sh('pipewire', '--version').split()[-1]; print('PipeWire', ver, '|', sh('wireplumber', '--version').strip().splitlines()[-1])
    a = card('laptop_speaker', **{'device.description': 'Laptop'}); sh('pactl', 'set-default-sink', 'laptop_speaker')
    check('test card is the default before we start', until(lambda: default() == 'laptop_speaker'))
    log = open('/tmp/engine.log', 'w'); eng = sp.Popen(['linhimic', 'engine'], stderr=log, stdout=log)
    check('engine starts and becomes the default output', until(lambda: default() == 'linhimic' and status().get('device') == 'laptop_speaker', 15), status())
    if not status(): print(open('/tmp/engine.log').read()); sys.exit(1)

    L('profile', 'Smart'); time.sleep(.6)
    o = record('laptop_speaker', tone(1000)); ref = tone_db(o, 1000)
    check('audio reaches the card, unchanged with all effects off', abs(ref - 20 * np.log10(.05)) < .3, f'{ref:.1f} dB, expected {20*np.log10(.05):.1f}')
    L('bass', 8); L('eq', *([0] * 5 + [-6] + [0] * 4)); time.sleep(.6)
    b, m = tone_db(record('laptop_speaker', tone(125)), 125), tone_db(record('laptop_speaker', tone(1000)), 1000)
    check('live changes are heard: bass +8, 1 kHz -6', abs(b + 26 - 8) < .5 and abs(m + 26 + 6) < .5, f'{b+26:+.1f}, {m+26:+.1f} dB')
    L('off'); time.sleep(.5); b = tone_db(record('laptop_speaker', tone(125)), 125)
    check('off bypasses everything', abs(b + 26) < .3, f'{b+26:+.1f} dB'); L('on')

    b_id = card('usb_headset', **{'device.bus': 'usb', 'device.form_factor': 'headset'})
    check('plugging in a USB headset switches to it', until(lambda: status().get('device') == 'usb_headset' and status()['kind'] == 'headphones' and default() == 'linhimic'), status().get('device'))
    o = record('usb_headset', tone(1000)); check('audio now plays on the headset', tone_db(o, 1000) > -40, f'{tone_db(o,1000):.1f} dB')
    c = card('hdmi_tv', **{'device.description': 'HDMI'}); sh('pactl', 'set-default-sink', 'hdmi_tv')
    check('choosing HDMI in the desktop settings is followed', until(lambda: status().get('device') == 'hdmi_tv' and status()['kind'] == 'speakers' and default() == 'linhimic'), status().get('device'))
    sh('pactl', 'unload-module', c)
    check('unplugging falls back to another card', until(lambda: status().get('device') in ('laptop_speaker', 'usb_headset') and default() == 'linhimic'), status().get('device'))
    sh('pactl', 'unload-module', b_id); until(lambda: status().get('device') == 'laptop_speaker')
    o = record('laptop_speaker', tone(1000)); check('sound survives all of that', tone_db(o, 1000) > -40, f'{tone_db(o,1000):.1f} dB')

    L('reset'); L('surround71', 'on')
    check('7.1 device appears', until(lambda: any(s['name'] == 'linhimic' and '8ch' in s['sample_specification'] for s in js('list', 'sinks')) and default() == 'linhimic', 12))
    L('surround', 'on'); L('output', 'headphones'); time.sleep(1)
    rng = np.random.default_rng(0); x = np.zeros((8, FS * 2)); x[6] = rng.standard_normal(FS * 2) * .05   # WAV order: SL is 7th
    f = record('laptop_speaker', x); e = 10 * np.log10((f ** 2).mean(1) + 1e-12)
    check('7.1 side channel is placed to one side', abs(e[0] - e[1]) > 5, f'L {e[0]:.0f} dB, R {e[1]:.0f} dB'); L('surround71', 'off'); L('output', 'auto')

    # microphone: feed noise + tone into a fake capture device
    sh('pactl', 'load-module', 'module-null-sink', 'sink_name=mic_feed'); sh('pactl', 'load-module', 'module-remap-source', 'master=mic_feed.monitor', 'source_name=fake_mic')
    sh('pactl', 'set-default-source', 'fake_mic'); time.sleep(.5); L('mic', 'on')
    check('microphone processing becomes the default input', until(lambda: js('info')['default_source_name'] == 'linhimic_mic' and status().get('mic') == 'fake_mic', 12), status().get('mic'))
    n = rng.standard_normal((2, FS * 6)) * .02
    with wave.open('/tmp/n.wav', 'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(FS); w.writeframes((n.T * 32767).astype('<i2').tobytes())
    p = sp.Popen(['paplay', '-d', 'mic_feed', '/tmp/n.wav']); time.sleep(.5)
    q = sp.run(['timeout', '5', 'parec', '-d', 'linhimic_mic', '--format=float32le', '--rate=48000', '--channels=1'], capture_output=True).stdout; p.wait()
    q = np.frombuffer(q[:len(q) // 4 * 4], '<f4')[-FS:]; nr = 20 * np.log10(q.std() / .02 + 1e-9)
    check('steady microphone noise is removed', len(q) == FS and 1e-7 < q.std() and nr < -12, f'{nr:.1f} dB')
    m = json.load(open(os.path.expanduser('~/.config/linhimic/state.json'))); m['mic']['echo'] = True
    json.dump(m, open(os.path.expanduser('~/.config/linhimic/state.json'), 'w')); eng_pid = status()['pid']; os.kill(eng_pid, signal.SIGUSR1); time.sleep(4)
    src = [s['name'] for s in js('list', 'sources')]
    check('echo cancellation loads', 'linhimic_echo' in src and 'linhimic_mic' in src and default() == 'linhimic', src)
    L('mic', 'off'); check('turning the mic off restores the real one', until(lambda: js('info')['default_source_name'] == 'fake_mic', 12), js('info')['default_source_name'])

    kids = sh('pgrep', '-P', str(status()['pid']), '-x', 'pipewire').split(); [os.kill(int(k), signal.SIGKILL) for k in kids]
    check('recovers when the audio graph is killed', until(lambda: default() == 'linhimic' and sh('pgrep', '-P', str(status()['pid']), '-x', 'pipewire', ok=False).split() not in ([], kids), 15))
    r = sp.run(['linhimic', 'engine'], capture_output=True, text=True, timeout=10); check('a second engine refuses to start', 'already running' in r.stderr)
    print(sh('linhimic', 'status')); print(sh('linhimic', 'doctor', ok=False))
    eng.terminate(); eng.wait(10)
    check('stopping gives the output back to the card', until(lambda: default() == 'laptop_speaker') and not any(s['name'] == 'linhimic' for s in js('list', 'sinks')), default())
    print(open('/tmp/engine.log').read()[-1500:]); print(f'{fails} failure(s)'); sys.exit(bool(fails))
main()
