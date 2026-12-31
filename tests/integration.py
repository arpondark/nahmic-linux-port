"""End-to-end: simulated sound cards, the installed engine, real playback."""
import json, os, signal, subprocess as sp, sys, threading, time, wave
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
STATE = os.path.expanduser('~/.config/linhimic/state.json')

def record2(a, b, x):
    """Play x on the default sink and record what two cards receive."""
    x = np.asarray(x); f = '/tmp/play.raw'; (x.T * 32767).astype('<i2').tofile(f)
    procs, outs = [], []
    for i, sink in enumerate((a, b)):
        outs.append(f'/tmp/rec{i}.raw')
        procs.append(sp.Popen(['parec', '-d', sink + '.monitor', '--format=float32le', '--rate=48000', '--channels=2', '--latency-msec=20'],
                              stdout=open(outs[i], 'wb')))
    time.sleep(.8)
    fmt = ['--raw', '--format=s16le', '--rate=48000', f'--channels={x.shape[0]}']
    if x.shape[0] == 8: fmt.append('--channel-map=' + MAP)
    sp.run(['paplay'] + fmt + [f], timeout=30); time.sleep(.5)
    res = []
    for p, f in zip(procs, outs):
        p.terminate(); p.wait(); d = np.fromfile(f, '<f4'); res.append(d[:len(d) // 2 * 2].reshape(-1, 2).T)
    return res
MAP = 'front-left,front-right,front-center,lfe,rear-left,rear-right,side-left,side-right'
def peak_db(o, f): return round(float(tone_db(o, f)), 1) if o.shape[1] else -200.0
def helpers(): return sh('pgrep', '-af', 'pipewire -c .*linhimic-(rear|share)', ok=False).split('\n')[:-1]
def links():
    """{node: names of the nodes it is linked to}"""
    sys.path.insert(0, '/usr/share/linhimic'); from linhimic.engine import graph_objects
    d = graph_objects(); names = {o['id']: o['info']['props'].get('node.name') for o in d if o.get('type', '').endswith(':Node')}
    res = {}
    for o in d:
        if o.get('type', '').endswith(':Link'):
            a, b = names.get(o['info']['output-node-id']), names.get(o['info']['input-node-id'])
            res.setdefault(a, set()).add(b); res.setdefault(b, set()).add(a)
    return res

def second_devices():
    """Easy Surround and Sound Sharing with two cards."""
    L('reset'); L('profile', 'Smart'); L('reset'); L('output', 'auto')
    rear = card('rear_speaker', **{'device.description': 'Rear'})
    sh('pactl', 'set-default-sink', 'laptop_speaker')
    until(lambda: status().get('device') == 'laptop_speaker' and default() == 'linhimic')
    L('easy', 'rear_speaker', '--delay', 20, '--front', -6)
    check('easy surround starts its helper', until(lambda: status().get('easy') and len(helpers()) == 1
          and links().get('linhimic.rear.output') == {'rear_speaker'}, 15), (status().get('easy'), helpers(), links().get('linhimic.rear.output')))
    check('the helper listens to our device only', links().get('linhimic.rear.input') == {'linhimic'}, links().get('linhimic.rear.input'))
    time.sleep(1)
    t = tone(1000)
    front, back = record2('laptop_speaker', 'rear_speaker', t)
    check('stereo: front is turned down, the rear gets a copy', abs(peak_db(front, 1000) + 32) < .5 and abs(peak_db(back, 1000) + 26) < .5,
          (peak_db(front, 1000), peak_db(back, 1000)))
    x = np.zeros((8, FS * 2)); x[0] = tone(500)[0]; x[4] = tone(1500)[0]
    front, back = record2('laptop_speaker', 'rear_speaker', x)
    front, back = (v[:, int(1.6 * FS):int(2.6 * FS)] for v in (front, back))     # once the stream has been noticed
    check('7.1: rear channels only behind, front channels only in front', peak_db(back, 1500) > -30 and peak_db(back, 500) < -60
          and peak_db(front, 500) > -36 and peak_db(front, 1500) < -60, (peak_db(front, 500), peak_db(front, 1500), peak_db(back, 500), peak_db(back, 1500)))
    sh('pactl', 'set-sink-volume', 'linhimic', '50%'); time.sleep(.5)
    front, back = record2('laptop_speaker', 'rear_speaker', t)
    check('the volume keys change front and rear together', abs(peak_db(front, 1000) + 50) < 1 and abs(peak_db(back, 1000) + 44) < 1,
          (peak_db(front, 1000), peak_db(back, 1000)))
    sh('pactl', 'set-sink-volume', 'linhimic', '100%'); sh('pactl', 'set-sink-mute', 'linhimic', '1'); time.sleep(.5)
    front, back = record2('laptop_speaker', 'rear_speaker', t)
    check('mute silences front and rear', peak_db(front, 1000) < -70 and peak_db(back, 1000) < -70, (peak_db(front, 1000), peak_db(back, 1000)))
    sh('pactl', 'set-sink-mute', 'linhimic', '0')

    sh('pactl', 'unload-module', rear)
    check('rear card unplugged: helper stops, sound stays in front', until(lambda: not status().get('easy') and not helpers()
          and status().get('device') == 'laptop_speaker', 10), (status(), helpers()))
    front = record('laptop_speaker', t); check('and at full volume again', abs(peak_db(front, 1000) + 26) < .5, peak_db(front, 1000))
    rear = card('rear_speaker', **{'device.description': 'Rear'})
    check('rear card back: it resumes, the front stays in front', until(lambda: status().get('easy') and status().get('device') == 'laptop_speaker'
          and links().get('linhimic.rear.output') == {'rear_speaker'}, 15), (status().get('easy'), status().get('device'), links().get('linhimic.rear.output')))
    sp.run(['pkill', '-KILL', '-f', 'pipewire -c .*linhimic-rear'])
    check('a killed helper comes back', until(lambda: len(helpers()) == 1 and links().get('linhimic.rear.output') == {'rear_speaker'}, 15), helpers())

    for name, why in (('laptop_speaker', 'the first device'), ('linhimic', 'our own device')):
        m = json.load(open(STATE)); m['easy_surround']['rear'] = name; json.dump(m, open(STATE, 'w'))
        os.kill(status()['pid'], signal.SIGUSR1)
        check(f'rear = {why}: nothing is started', until(lambda: not helpers() and not status().get('easy'), 8), helpers())
    L('easy', 'off')

    L('share', 'rear_speaker')
    check('sharing starts its helper', until(lambda: status().get('sharing') and links().get('linhimic.share.output') == {'rear_speaker'}, 15),
          (helpers(), links().get('linhimic.share.output')))
    check('it listens to the first device', links().get('linhimic.share.input') == {'laptop_speaker'}, links().get('linhimic.share.input'))
    time.sleep(1); L('bass', 8); time.sleep(.6)
    one, two = record2('laptop_speaker', 'rear_speaker', tone(125))
    check('both devices play the processed sound', abs(peak_db(one, 125) + 18) < .6 and abs(peak_db(two, 125) + 18) < .6, (peak_db(one, 125), peak_db(two, 125)))
    L('bass', 'off')
    sh('pactl', 'set-default-sink', 'rear_speaker')
    check('second device chosen as first: no loop, sharing stops', until(lambda: status().get('device') == 'rear_speaker' and not helpers()), (status().get('device'), helpers()))
    sh('pactl', 'set-default-sink', 'laptop_speaker'); until(lambda: status().get('device') == 'laptop_speaker' and len(helpers()) == 1)
    sh('pactl', 'unload-module', rear)
    check('second card unplugged: sharing waits', until(lambda: not helpers() and not status().get('sharing')), helpers())
    rear = card('rear_speaker', **{'device.description': 'Rear'})
    check('and resumes when it is back', until(lambda: status().get('sharing') and status().get('device') == 'laptop_speaker'
          and links().get('linhimic.share.output') == {'rear_speaker'}, 15), (status().get('device'), links().get('linhimic.share.output')))
    L('share', 'off'); check('sharing off stops the helper', until(lambda: not helpers()), helpers())
    sh('pactl', 'unload-module', rear)

def panel():
    """The control panel's back end against the real sound server."""
    sys.path.insert(0, '/usr/share/linhimic')
    from gi.repository import GLib
    from linhimic import backend
    b = backend.Backend(start_engine=False)
    def spin(cond, t=10):
        end = time.time() + t; ctx = GLib.MainContext.default()
        while time.time() < end and not cond():
            if not ctx.iteration(False): time.sleep(.01)
        return cond()
    got = []
    b.devices(got.append); spin(lambda: got)
    check('panel: real outputs only', sorted(d['name'] for d in got[0]) == ['laptop_speaker', 'mic_feed'] and got[0][0]['description'] == 'Laptop', got)
    def volume(which):
        r = []; b.get_volume(which, lambda v, m: r.append((round(v, 2), m))); spin(lambda: r); return r[0]
    b.set_volume('output', .4); b.set_mute('output', True); b._writer and b._writer.join(5)
    check('panel: output volume and mute are our device', volume('output') == (.4, True) and '40%' in sh('pactl', 'get-sink-volume', 'linhimic'), volume('output'))
    b.set_volume('output', 1); b.set_mute('output', False); b._writer and b._writer.join(5)
    b.set_volume('laptop_speaker', .7); b._writer and b._writer.join(5); check('panel: volume of a named device', volume('laptop_speaker') == (.7, False), volume('laptop_speaker'))
    b.set_volume('laptop_speaker', 1); b.set_volume('input', .6); b._writer and b._writer.join(5)
    check('panel: input is the real microphone while ours is off', volume('input') == (.6, False) and '60%' in sh('pactl', 'get-source-volume', 'fake_mic'), volume('input'))
    b.set_volume('input', 1); b._writer and b._writer.join(5)
    check('panel: the real microphone is named while ours is off', until(lambda: b.status()['mic_name'] and b.status()['mic'] is None), b.status())
    check('panel: engine status', b.status()['device'] == 'laptop_speaker' and set(b.status()) == {'device', 'device_name', 'kind', 'mic', 'mic_name', 'correction', 'smart'}, b.status())

    L('surround71', 'on'); until(lambda: '8ch' in sh('pactl', 'list', 'short', 'sinks')); time.sleep(1.5)
    seen = []; b.start_tracker(seen.append); spin(lambda: len(seen) > 5)
    x = np.zeros((8, FS * 3)); x[6] = tone(800, .2, 3)[0]
    (x.T * 32767).astype('<i2').tofile('/tmp/side.raw')
    p = sp.Popen(['paplay', '--raw', '--format=s16le', '--rate=48000', '--channels=8', '--channel-map=' + MAP, '/tmp/side.raw'])
    seen.clear(); spin(lambda: p.poll() is not None)
    angles = [tuple(a for a, _ in s) for s in seen if s]
    check('tracker: a side channel is shown on that side, about 20 times a second', angles and set(angles) == {(-90,)} and len(seen) > 30, (len(seen), set(angles)))
    ends = []; t0 = time.time(); seen.clear(); b.start_surround_try(lambda: ends.append(time.time() - t0)); spin(lambda: ends, 20)
    found = [s[int(np.argmax([l for _, l in s]))][0] for s in seen if s]
    check('surround try travels around', ends and 5 < ends[0] < 9 and {-90, 90} <= set(found) and set(found) & {-150, 150}, (ends, sorted(set(found))))
    b.stop_tracker(); spin(lambda: False, 1); n = len(seen); spin(lambda: False, 1)
    check('tracker stops', len(seen) == n and not sh('pgrep', '-f', 'linhimic.monitor', ok=False).strip())
    L('surround71', 'off'); time.sleep(2)

    for profile in ('Music', 'Gaming'):
        b.change(lambda s: s.update(profile=profile)); b.flush(); time.sleep(1)
        ends = []; t0 = time.time(); b.start_try(lambda: ends.append(time.time() - t0)); spin(lambda: ends, 20)
        check(f'try plays the {profile} sample', ends and 2 < ends[0] < 6, ends)
    ends = []; t0 = time.time(); b.start_try(lambda: ends.append(1)); spin(lambda: False, .7); b.stop_try(); spin(lambda: ends, 5)
    check('try can be stopped', ends and time.time() - t0 < 2.5)
    b.import_try_sound('/tmp/n.wav'); ends = []; t0 = time.time(); b.start_try(lambda: ends.append(time.time() - t0)); spin(lambda: ends, 20)
    check('try plays the user\'s own sound', ends and 5 < ends[0] < 8, ends); b.remove_try_sound()

    p = sp.Popen(['paplay', '-d', 'mic_feed', '/tmp/n.wav']); levels, ends = [], []; t0 = time.time()
    b.start_mic_test(levels.append, lambda: ends.append(time.time() - t0)); spin(lambda: ends, 20); p.wait()
    check('mic test: live level, then playback', ends and 7 < ends[0] < 11 and len(levels) > 60 and .2 < np.median(levels) < 1, (ends, len(levels), np.median(levels or [0])))
    ends = []; b.start_mic_test(levels.append, lambda: ends.append(1)); spin(lambda: False, 1); b.stop_mic_test(); spin(lambda: ends, 5)
    check('mic test can be stopped', ends)
    b.start_try(lambda: None); b.start_tracker(lambda x: None); spin(lambda: False, 1); b.close()
    left = sh('pgrep', '-af', 'pa(rec|play|cat) ', ok=False)
    check('closing the panel leaves no thread or program behind', not left.strip() and threading.active_count() == 1, (left, threading.enumerate()))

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
    check('echo cancellation loads', until(lambda: 'linhimic_echo' in sh('pactl', 'list', 'short', 'sources'), 8))
    m = json.load(open(STATE)); m['mic_profiles']['Chat']['echo'] = False
    json.dump(m, open(STATE, 'w')); eng_pid = status()['pid']; os.kill(eng_pid, signal.SIGUSR1); time.sleep(4)
    src = [s['name'] for s in js('list', 'sources')]
    check('echo cancellation can be switched off', 'linhimic_echo' not in src and 'linhimic_mic' in src and default() == 'linhimic', src)
    L('mic', 'off'); check('turning the mic off restores the real one', until(lambda: js('info')['default_source_name'] == 'fake_mic', 12), js('info')['default_source_name'])

    second_devices(); panel()

    kids = sh('pgrep', '-P', str(status()['pid']), '-x', 'pipewire').split(); [os.kill(int(k), signal.SIGKILL) for k in kids]
    check('recovers when the audio graph is killed', until(lambda: default() == 'linhimic' and sh('pgrep', '-P', str(status()['pid']), '-x', 'pipewire', ok=False).split() not in ([], kids), 15))
    r = sp.run(['linhimic', 'engine'], capture_output=True, text=True, timeout=10); check('a second engine refuses to start', 'already running' in r.stderr)
    print(sh('linhimic', 'status')); print(sh('linhimic', 'doctor', ok=False))
    extra = card('rear_speaker'); L('share', 'rear_speaker'); until(lambda: len(helpers()) == 1, 15)
    eng.kill(); eng.wait(10)
    check('a killed engine takes its programs with it', until(lambda: not sh('pgrep', '-af', 'pipewire -c .*linhimic', ok=False).strip()), helpers())
    sh('pactl', 'set-default-sink', 'laptop_speaker')
    eng = sp.Popen(['linhimic', 'engine'], stderr=log, stdout=log)
    check('and starts again', until(lambda: len(helpers()) == 1 and status().get('device') == 'laptop_speaker', 20), status())
    eng.terminate(); eng.wait(10)
    def left():
        return (sh('pgrep', '-af', 'pipewire -c .*linhimic|pa(rec|play|cat) |pactl subscribe', ok=False).strip(),
                [s['name'] for s in js('list', 'sinks') + js('list', 'sources') if s['name'].startswith('linhimic')])
    check('stopping leaves no program or device behind', until(lambda: left() == ('', [])), left())
    check('stopping gives the output back to the card', until(lambda: default() == 'laptop_speaker') and not any(s['name'] == 'linhimic' for s in js('list', 'sinks')), default())
    print(open('/tmp/engine.log').read()[-1500:]); print(f'{fails} failure(s)'); sys.exit(bool(fails))
main()
