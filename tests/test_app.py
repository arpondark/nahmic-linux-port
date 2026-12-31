"""Unit tests for settings, device detection and device following."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app')); sys.path.insert(0, os.path.join(ROOT, 'tests'))
tmp = tempfile.mkdtemp(); os.environ.update(XDG_CONFIG_HOME=tmp, XDG_RUNTIME_DIR=tmp, LINHIMIC_ASOUND=tmp + '/no-asound')
from linhimic import audio, cli, core, engine
import contextlib, io, math, random, struct, time
fails = 0
def check(n, ok, info=''):
    global fails; fails += not ok; print(('PASS ' if ok else 'FAIL ') + n, info if not ok else '')

def dev(name, port='', ptype='', avail='availability unknown', desc='', **props):
    return {'name': name, 'index': 1, 'active_port': port, 'properties': {k.replace('_', '.', 1): v for k, v in props.items()},
            'ports': [{'name': port, 'type': ptype, 'availability': avail, 'description': desc}] if port else []}
SPK = dev('alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Speaker__sink', '[Out] Speaker', 'Speaker', device_form_factor='internal')
def hp(avail): return dev('alsa_output.pci-0000_00_1f.3-platform-skl_hda_dsp_generic.HiFi__Headphones__sink', '[Out] Headphones', 'Headphones', avail)
HDMI = dev('alsa_output.pci-0000_01_00.1.hdmi-stereo', 'hdmi-output-0', 'HDMI')
USB = dev('alsa_output.usb-Generic_USB_Audio-00.analog-stereo', 'analog-output', 'Analog', device_bus='usb')
BT = dev('bluez_output.00_11_22_33_44_55.1', 'headset-output', 'Headset', device_api='bluez5')
for d, want in ((SPK, 'internal'), (hp('available'), 'headphones'), (HDMI, 'speakers'), (USB, 'headphones'), (BT, 'headphones'),
                (dev('alsa_output.pci-0000_00_1f.3.analog-stereo', 'analog-output-speaker', 'Speaker', device_form_factor='internal'), 'internal'),
                (dev('alsa_output.pci-0000_00_1f.3.analog-stereo', 'analog-output-headphones', 'Headphones', device_form_factor='internal'), 'headphones'),
                (dev('alsa_output.pci-0000_0b_00.4.analog-stereo', 'analog-output-lineout', 'Line'), 'speakers'),
                (dev('bluez_output.AA', 'speaker-output', 'Speaker', device_api='bluez5', device_form_factor='portable'), 'speakers'),
                (dev('x', device_form_factor='headset'), 'headphones'), ({'name': 'weird'}, 'speakers'), ({}, 'speakers')):
    got = core.classify(d); check(f"{d.get('name', 'empty')[:60]} {d.get('active_port', '')} is {want}", got == want, got)

# follow devices with a scripted sound server
class World: devs, default, moved = [], '', []
def fake_pactl(*a):
    if a == ('info',): return {'default_sink_name': World.default}
    if a == ('list', 'sinks'): return World.devs + [{'name': 'linhimic', 'index': 99}]
    return [{'index': 7, 'sink': 99, 'properties': {'node.name': core.SINK_OUT}}]
def fake_run(*a, **k):
    if a[1] == 'set-default-sink': World.default = a[2]
    if a[1] == 'move-sink-input': World.moved.append(a[3])
    return ''
engine.pactl, engine.run, engine.log = fake_pactl, fake_run, lambda *a: None
f = engine.Follower('sink', core.SINK, core.SINK_OUT)
def step(name, devs, want, default=None):
    World.devs = devs; World.default = default or World.default; f.update()
    check(name, f.target == want['name'] and World.default == 'linhimic' and World.moved[-1] == want['name'], f.target)
step('starts on the current default', [HDMI, SPK, hp('not available')], SPK, SPK['name'])
step('stays when nothing changed', [HDMI, SPK, hp('not available')], SPK)
step('headphones plugged into an always-listed socket', [HDMI, SPK, hp('available')], hp(''))
step('headphones pulled out again', [HDMI, SPK, hp('not available')], SPK)
step('USB card plugged in', [HDMI, SPK, hp('not available'), USB], USB)
step('Bluetooth connects', [HDMI, SPK, hp('not available'), USB, BT], BT)
step('user picks HDMI', [HDMI, SPK, hp('not available'), USB, BT], HDMI, HDMI['name'])
step('Bluetooth leaves, HDMI stays', [HDMI, SPK, hp('not available'), USB], HDMI)
step('HDMI unplugged', [SPK, hp('not available'), USB], USB)
World.devs = []; f.update(); check('survives having no sound card', f.target is None and f.info is None)
step('card comes back', [SPK], SPK)

# settings
check('defaults load', core.load_state() == core.default_state())
os.makedirs(core.config_dir(), exist_ok=True)
for bad in ('', 'null', '[]', '{"power": "yes", "profile": "Nope", "profiles": {"Music": {"eq": {"bands": [1, "x"]}, "bass": 5}}, "output": 7}', '{"mic": null, "junk": {"a": 1}}'):
    open(core.state_file(), 'w').write(bad); check(f'damaged settings fall back to defaults: {bad[:24]!r}', core.load_state() == core.default_state())
os.unlink(core.state_file())
def c(*a):
    with contextlib.redirect_stdout(io.StringIO()) as o, contextlib.redirect_stderr(io.StringIO()):
        try: rc = cli.main(list(a))
        except SystemExit as e: rc = e.code
    return rc, o.getvalue()
P = lambda: core.load_state()['profiles'][core.load_state()['profile']]
c('profile', 'Gaming'); check('cli: profile', core.load_state()['profile'] == 'Gaming')
c('bass', '-5'); check('cli: negative values', P()['bass'] == {'on': True, 'db': -5.0})
c('treble', '99'); check('cli: values are limited', P()['treble']['db'] == 12.0)
c('surround', '40%'); check('cli: percent', P()['surround']['amount'] == 0.4)
c('eq', 'heavy', 'bass'); check('cli: preset by short name', P()['eq']['bands'] == core.EQ_PRESETS['Music: Heavy Bass'])
c('eq', *'-12 -4 -2 2 0 0 4 4 5 0'.split()); check('cli: ten gains', P()['eq']['bands'][0] == -12.0)
check('cli: nonsense is refused', c('eq', 'nope')[0] == 2 and c('bass', 'loud')[0] == 2)
c('reset'); check('cli: reset', P() == core.default_state()['profiles']['Gaming'])
open(tmp + '/x.wav', 'w').write('no'); check('cli: refuses a file that is not WAV', c('correction', tmp + '/x.wav')[0] == 1 and not os.path.exists(core.correction_file()))

s = core.default_state(); s['mic']['enabled'] = True; s['surround71'] = True
def codec(folder, sid):
    os.makedirs(f'{folder}/card0', exist_ok=True)
    open(f'{folder}/card0/codec#0', 'w').write(f'Codec: Realtek ALC256\nVendor Id: 0x10ec0256\nSubsystem Id: {sid}\nRevision Id: 0x100002\n')
    return folder
os.environ['LINHIMIC_ASOUND'] = codec(tmp + '/msi', '0x146213e8')
check('codec subsystem id is read and matched', core.subsystem_ids() == {'146213E8'} and len(core.builtin_curve()) == 14)
for kind in ('headphones', 'speakers', 'internal'):
    cfg = json.loads(json.dumps(core.engine_config(s, kind)))
check('correction only runs on built-in speakers', core.controls(s, 'internal')['Correction On'] == 1 and core.controls(s, 'speakers')['Correction On'] == 0)
from test_dsp import DESC
for label, names in (('linhimic_71', core.controls(s, 'internal')), ('linhimic_stereo', core.controls(s, 'internal')), ('linhimic_mic', core.mic_controls(s)), ('linhimic_rear', core.rear_controls(s, True))):
    d = DESC[label].contents; ports = {d.pn[i].decode() for i in range(d.nports) if d.pd[i] & 4}
    check(f'{label}: every control exists in the engine and none is forgotten', set(names) == ports, set(names) ^ ports)

# ---- which filter runs where
def on(kind): return core.correction_active(s, kind)
check('built-in filter: laptop speakers only', on('internal') and not on('speakers') and not on('headphones'))
s['correction_scope'] = 'all'
check('built-in filter never follows the "all outputs" scope', on('internal') and not on('speakers') and not on('headphones'))
os.environ['LINHIMIC_ASOUND'] = codec(tmp + '/other', '0x10280a0b')
check('unknown hardware has no built-in filter', core.builtin_curve() is None and not on('internal') and audio.builtin_ir() is None)
os.makedirs(core.config_dir(), exist_ok=True); open(core.correction_file(), 'w').write('x')
check('own filter, scope all: every output', on('internal') and on('speakers') and on('headphones'))
s['correction_scope'] = 'internal'
check('own filter, scope internal: laptop speakers only', on('internal') and not on('speakers'))
s['correction'] = False; check('correction switched off', not on('internal'))
os.unlink(core.correction_file())

# ---- the built-in curve itself
os.environ['LINHIMIC_ASOUND'] = tmp + '/msi'
t0 = time.time(); path = audio.builtin_ir(); took = time.time() - t0
rate, ch = audio.read_ir(path)
def gain(h, f, rate=48000):
    return 20 * math.log10(abs(sum(v * complex(math.cos(-2 * math.pi * f * i / rate), math.sin(-2 * math.pi * f * i / rate)) for i, v in enumerate(h))))
err = max(abs(gain(ch[0], f) - d) for f, d in core.builtin_curve() if f >= 100)
check('built-in filter within 1.5 dB at the points above 100 Hz', err < 1.5, f'{err:.2f}')
check('built-in filter is minimum phase (peak at the start)', max(range(len(ch[0])), key=lambda i: abs(ch[0][i])) < 48)
check('built-in filter is made quickly', took < 5, f'{took:.1f} s')

# ---- importing a user's filter
def wav(path, channels, rate=48000, bits=32, code=3, data=None):
    ch = len(channels)
    if data is None:
        flat = [x for fr in zip(*channels) for x in fr]
        if code == 3: data = struct.pack(f'<{len(flat)}{"f" if bits == 32 else "d"}', *flat)
        else: data = b''.join(int(x * (2 ** (bits - 1) - 1)).to_bytes(bits // 8, 'little', signed=True) for x in flat)
    head = struct.pack('<IHHIIHH', 16, code, ch, rate, rate * ch * bits // 8, ch * bits // 8, bits)
    open(path, 'wb').write(b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVEfmt ' + head + b'data' + struct.pack('<I', len(data)) + data)
    return path
ir = [0.5, -0.25, 0.125] + [0.0] * 61
def refused(path, word=''):
    try: audio.import_correction(path)
    except ValueError as e: return word in str(e) or str(e)
    return 'accepted'
src = tmp + '/ir.wav'
for bits, code in ((16, 1), (24, 1), (32, 1), (32, 3), (64, 3)):
    for n in (1, 2):
        for r in (8000, 48000, 384000):
            audio.import_correction(wav(src, [ir, [-v for v in ir]][:n], r, bits, code))
            got_rate, got = audio.read_ir(core.correction_file())
            raw = open(core.correction_file(), 'rb').read(36)
            if not (got_rate == r and len(got) == n and abs(got[0][0] - .5) < 1e-3 and abs(got[-1][1] - (.25 if n == 2 else -.25)) < 1e-3
                    and struct.unpack_from('<HH', raw, 20)[0] == 3 and struct.unpack_from('<H', raw, 34)[0] == 32):
                check(f'import {bits} bit code {code} {n} ch {r} Hz', False, (got_rate, len(got), got[0][:3]))
check('every accepted format becomes 32 bit float', os.path.exists(core.correction_file()))
os.unlink(core.correction_file())
for name, args, word in (
        ('6 channels', dict(channels=[ir] * 6), 'mono or stereo'), ('4 kHz', dict(channels=[ir], rate=4000), '384'),
        ('768 kHz', dict(channels=[ir], rate=768000), '384'), ('8 bit', dict(channels=[ir], bits=8, code=1), '16, 24'),
        ('silence', dict(channels=[[0.0] * 64]), 'silent'), ('NaN', dict(channels=[[1.0, float('nan')]]), 'invalid'),
        ('infinity', dict(channels=[[1.0, float('inf')]]), 'invalid'),
        ('a long recording', dict(channels=[[0.1] * 96000]), 'up to about 1 second'),
        ('noise, under a second', dict(channels=[[random.Random(i).uniform(-.5, .5) for i in range(30000)]]), 'recording'),
        ('a tone, under a second', dict(channels=[[0.4 * math.sin(i * .05) for i in range(40000)]]), 'recording'),
        ('no samples', dict(channels=[[]]), 'no audio')):
    got = refused(wav(src, **args), word); check(f'import refuses {name}', got is True and not os.path.exists(core.correction_file()), got)
open(src, 'wb').write(b'RIFF\0\0\0\0WAVEfmt '); check('import refuses a damaged file', refused(src, 'damaged') is True)
decay = [(random.Random(i).uniform(-1, 1)) * math.exp(-i / 2000) * .2 for i in range(48000)]
audio.import_correction(wav(src, [decay])); check('a one second impulse response is accepted', os.path.exists(core.correction_file()))
def peak(h): return max(gain(h, f) for f in (0, 100, 1000, 5000, 20000))
for g, want, name in ((100.0, 0, 'absurd gain is normalised'), (0.001, 0, 'absurdly quiet is normalised'), (2.5, 20 * math.log10(2.5), 'ordinary gain is left alone')):
    audio.import_correction(wav(src, [[g] + [0.0] * 63])); h = audio.read_ir(core.correction_file())[1][0]
    check(name, abs(peak(h) - want) < .01, f'{peak(h):.2f} dB')
os.unlink(core.correction_file())

# ---- saved settings: clamping, choices, the 1.0 layout
def saved(obj):
    open(core.state_file(), 'w').write(obj if isinstance(obj, str) else json.dumps(obj)); return core.load_state()
st = saved({'profile': 'Gaming', 'theme': 'pink', 'correction_scope': 'everywhere', 'mic': {'profile': 'Loud'},
            'profiles': {'Gaming': {'boost_db': 40, 'surround': {'type': 9, 'amount': -3, 'reverb_db': 99}, 'loudness': {'night': 1, 'level': 7},
                         'eq': {'bands': [99, -99] + [0] * 8}}},
            'mic_profiles': {'Chat': {'floor': -99, 'gate_db': 0, 'gain': 100, 'level': -1}},
            'easy_surround': {'delay_ms': 5000, 'front_db': 6, 'rear': 7}, 'sharing': {'device': None, 'on': 'yes'}})
g = st['profiles']['Gaming']; m = st['mic_profiles']['Chat']
check('numbers are clamped', g['boost_db'] == 6 and g['surround']['type'] == 5 and isinstance(g['surround']['type'], int) and g['surround']['amount'] == 0
      and g['surround']['reverb_db'] == 12 and g['loudness'] == {'on': False, 'level': 1.0, 'night': False} and g['eq']['bands'][:2] == [12, -12]
      and (m['floor'], m['gate_db'], m['gain'], m['level']) == (-40, -10, 24, 0) and st['easy_surround']['delay_ms'] == 300 and st['easy_surround']['front_db'] == 0, (g, m))
check('unknown choices fall back', (st['theme'], st['correction_scope'], st['mic']['profile'], st['easy_surround']['rear'], st['sharing']) ==
      ('system', 'internal', 'Chat', '', {'on': False, 'device': ''}))
check('huge and endless numbers do not break loading', saved('{"profiles": {"Music": {"boost_db": 1' + '0' * 400 + ', "bass": {"db": Infinity}}}}')['profiles']['Music']['boost_db'] == 6)
check('a deeply nested file falls back to defaults', saved('[' * 100000) == core.default_state())
old = {'power': True, 'profile': 'Movie', 'correction': False, 'mic': {'enabled': True, 'ns': False, 'floor': -20.0, 'gate': True, 'gate_db': -30.0,
       'stabilizer': False, 'level': 0.8, 'gain': 6.0, 'echo': False}}
st = saved(old)
check('a 1.0 file loads, the microphone settings carried over', st['profile'] == 'Movie' and not st['correction'] and st['mic'] == {'enabled': True, 'profile': 'Chat'}
      and st['mic_profiles']['Chat'] == st['mic_profiles']['Conference'] == {k: v for k, v in old['mic'].items() if k != 'enabled'}, st['mic_profiles'])
st = saved({'mic': dict(core.OLD_MIC, enabled=False, gain=3.0)})
check('unused microphone: new defaults, changed values kept', st['mic_profiles']['Chat']['echo'] and st['mic_profiles']['Chat']['gain'] == 3 and st['mic_profiles']['Conference']['ns'])
d = core.default_state()
check('microphone defaults', all(p['ns'] and p['floor'] == -30 and p['stabilizer'] and p['echo'] and not p['gate'] for p in d['mic_profiles'].values()) and not d['mic']['enabled'])
check('new profile defaults', all(p['surround']['type'] == 1 and p['loudness']['night'] is False for p in d['profiles'].values()))
os.unlink(core.state_file())

# ---- Smart
def app(name='', binary='', role='', corked=False, **p):
    return {'corked': corked, 'channel_map': 'front-left,front-right', 'properties': {'application.name': name, 'application.process.binary': binary, 'media.role': role, **p}}
for stream, want in ((app('Spotify', 'spotify'), 'Music'), (app('Rhythmbox'), 'Music'), (app('Firefox', 'firefox'), 'Movie'), (app('Chromium', 'chrome'), 'Movie'),
                     (app('VLC media player (LibVLC 3.0)', 'vlc'), 'Movie'), (app('Chromium', 'Discord'), 'Communication'), (app('ZOOM VoiceEngine', 'zoom'), 'Communication'),
                     (app('', 'wine64-preloader'), 'Gaming'), (app('Witcher', 'witcher3.exe'), 'Gaming'), (app('Steam', 'steam'), 'Gaming'),
                     (app('x', 'y', **{'application.id': 'net.lutris.Lutris'}), 'Gaming'), (app('YouTube Music', 'youtube-music'), 'Music'),
                     (app('mpv', 'mpv', 'music'), 'Music'), (app('thing', 'thing', 'phone'), 'Communication'), (app('thing', 'thing', 'game'), 'Gaming'),
                     (app('Firefox', 'firefox', 'event'), None), (app('some-tool', 'some-tool'), None)):
    p = stream['properties']; got = core.smart_pick([stream])
    check(f"smart: {p['application.name'] or p['application.process.binary']} {p['media.role']} is {want}", got == want, got)
every = [app('Spotify'), app('Firefox'), app('Steam'), app('Discord')]
check('smart: communication > gaming > movie > music', [core.smart_pick(every[:i]) for i in range(1, 5)] == ['Music', 'Movie', 'Gaming', 'Communication'])
check('smart: paused and own streams do not count', core.smart_pick([app('Discord', corked=True), app('Linhimic'), app('x', **{'node.name': 'linhimic.output'})]) is None)
h = core.Hold()
seq = [(0, 'Music', 'Music'), (1, 'Gaming', 'Gaming'), (2, None, 'Gaming'), (3, 'Music', 'Gaming'), (4, 'Gaming', 'Gaming'), (5, None, 'Gaming'),
       (8, None, 'Gaming'), (9.5, None, None), (10, 'Music', 'Music')]
got = [h.update(pick, now) for now, pick, _ in seq]
check('smart: the choice is held for a few seconds', got == [w for _, _, w in seq], got)
s = core.default_state(); s['profile'] = 'Smart'; s['profiles']['Gaming']['bass']['db'] = 9
check("smart uses the picked profile's own settings", core.controls(s, 'speakers', 'Gaming')['Bass Gain'] == 9 and core.controls(s, 'speakers')['Bass On'] == 0)

# ---- pw-dump may print changes after the listing
real_run = engine.run
engine.run = lambda *a, **k: '[{"id": 1, "type": "PipeWire:Interface:Node", "info": {"props": {"node.name": "a"}}}, {"id": 2, "type": "x", "info": {}}]\n[\n{"id": 2, "info": null}]\n'
check('pw-dump with a trailing update is understood', engine.node_id('a') == 1 and [o['id'] for o in engine.graph_objects()] == [1])
engine.run = real_run

# ---- second devices, with a scripted sound server
class Proc:
    made = []
    def __init__(self, conf, config, ir=None):
        self.config, self.dead = config, False; Proc.made.append(self)
    def poll(self): return 0 if self.dead else None
    def terminate(self): self.dead = True
    def wait(self, t=None): return 0
    def kill(self): self.dead = True
sets = []
class W: devs, default, inputs = [], '', []
def pa(*a):
    if a == ('info',): return {'default_sink_name': W.default}
    if a == ('list', 'sinks'): return W.devs + [{'name': 'linhimic', 'index': 99}]
    if a == ('list', 'sink-inputs'): return W.inputs
    return []
def runner(*a, **k):
    if a[1] == 'set-default-sink': W.default = a[2]
    return ''
engine.pactl, engine.run, engine.spawn = pa, runner, Proc
engine.node_id = lambda n: 5
# the real graph start, with the microphone on
m = engine.Engine(); st = core.default_state(); st['mic']['enabled'] = True
check('the graph starts with the microphone and echo cancellation', m.start_graph(st) and m.mic.stream == core.EC_IN)
st['mic_profiles']['Chat']['echo'] = False; m.stop_graph()
check('and without echo cancellation', m.start_graph(st) and m.mic.stream == core.MIC_IN); m.stop_graph()
engine.set_controls = lambda node, prefix, values: sets.append((prefix, values)) or True
def d(dev, i): return dict(dev, index=i)
A, B, C_ = d(SPK, 1), d(BT, 2), d(USB, 3)
e = engine.Engine()
def start_graph(state): e.key = core.graph_key(state); e.sink = e.sink or engine.Follower('sink', core.SINK, core.SINK_OUT); e.sent = None; return True
e.start_graph = start_graph
def go(devs, edit=None):
    W.devs = devs; sets.clear()
    st = core.load_state()
    if edit: edit(st); core.write_json(core.state_file(), st)
    e.refresh(); return json.load(open(core.status_file()))
def target(h, side): 
    return h.child.config['context.modules'][-1]['args'][side + '.props']['target.object'] if h.child else None
def fx(): return dict(sets).get('fx', e.sent[0] if e.sent else {})
W.default = A['name']
go([A, B, C_])
W.default = A['name']; go([A, B, C_])
check('no second device unless asked', e.rear.child is None and e.share.child is None and e.sink.target == A['name'])
st = go([A, B, C_], lambda s: s['easy_surround'].update(on=True, rear=B['name'], delay_ms=40, front_db=-6))
check('easy surround: helper feeds the rear device', target(e.rear, 'playback') == B['name'] and target(e.rear, 'capture') == 'linhimic' and st['easy'])
check('easy surround: front turned down, rear channels taken out of the front', fx()['Front Gain'] == -6 and fx()['Rear Out'] == 1)
check('easy surround turns on the 8 channel device', core.graph_key(core.load_state())[0] and core.engine_config(core.load_state(), 'internal')['context.modules'][-1]['args']['capture.props']['audio.channels'] == 8)
link = e.rear.child.config['context.modules'][-1]['args']
check('helpers never fall back to another device', all(link[k]['node.dont-reconnect'] and link[k]['node.dont-fallback'] for k in ('capture.props', 'playback.props')))
check('delay reaches the helper', dict(sets)['rear'] == {'Copy Front': 1.0, 'Delay': 40.0}, dict(sets).get('rear'))
W.inputs = [dict(app('game'), channel_map='a,b,c,d,e,f,g,h')]; go([A, B, C_])
check('real surround content uses the real rear channels', dict(sets).get('rear', {}).get('Copy Front') == 0.0); W.inputs = []
child = e.rear.child; go([A, B, C_]); check('the helper is left running while nothing changes', e.rear.child is child)
st = go([A, C_])
check('rear device unplugged: helper stopped, front back to normal', e.rear.child is None and child.dead and not st['easy'] and fx()['Front Gain'] == 0 and fx()['Rear Out'] == 0)
st = go([A, d(BT, 7), C_])
check('rear device back: helper again, and it does not become the first device', e.rear.child is not None and st['device'] == A['name'] and st['easy'], st)
e.rear.child.dead = True; e.rear.started -= 5; go([A, d(BT, 7), C_]); check('a helper that dies is restarted', e.rear.child and not e.rear.child.dead)
for name in (A['name'], 'linhimic', 'linhimic_mic', 'nothing-like-this'):
    go([A, B, C_], lambda s: s['easy_surround'].update(rear=name))
    check(f'rear device {name[:30]}: nothing is routed', e.rear.child is None)
st = go([A, B, C_], lambda s: (s['easy_surround'].update(on=False, rear=B['name']), s['sharing'].update(on=True, device=C_['name'])))
check('sharing: the first device is copied to the second', target(e.share, 'capture') == A['name'] and target(e.share, 'playback') == C_['name'] and st['sharing'] and e.rear.child is None)
W.default = C_['name']; st = go([A, B, C_])
check('choosing the second device as the first stops sharing to itself', st['device'] == C_['name'] and e.share.child is None)
W.default = A['name']; go([A, B, C_])
check('and it resumes', target(e.share, 'capture') == A['name'])
go([A, B, C_], lambda s: s['sharing'].update(on=False)); check('switching off stops the helper', e.share.child is None and all(p.dead for p in Proc.made))
# a device that was just plugged in and followed, then chosen as the second one
W.default = 'linhimic'; go([A]); go([A, B]); check('a new Bluetooth device is followed', e.sink.target == B['name'])
st = go([A, B], lambda s: s['easy_surround'].update(on=True, rear=B['name']))
check('...until it is chosen as the rear speaker', st['device'] == A['name'] and target(e.rear, 'playback') == B['name'], st['device'])
e.stop_graph(); check('stopping the graph stops the helpers', e.rear.child is None and e.share.child is None and all(p.dead for p in Proc.made))
st = go([A, B], lambda s: (s.update(profile='Smart'), s['easy_surround'].update(on=False)))
W.inputs = [app('Spotify', 'spotify')]; st = go([A, B]); check('status says what Smart picked', st['smart'] == 'Music')
W.inputs = []; os.unlink(core.state_file()); os.unlink(core.status_file())

# ---- the control panel's back end
import subprocess
r = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, sys.argv[1]); from linhimic import backend; '
                    'print(sorted(m for m in sys.modules if m.startswith("gi.repository.") and m.split(".")[-1] in ("Gtk", "Gdk")))', os.path.join(ROOT, 'app')], capture_output=True, text=True)
check('importing backend does not import Gtk', r.stdout.strip() == '[]', r.stdout + r.stderr)
from gi.repository import GLib
from linhimic import backend
def spin(until, t=5):
    end = time.time() + t; ctx = GLib.MainContext.default()
    while time.time() < end and not until():
        if not ctx.iteration(False): time.sleep(.01)
    return until()
b = backend.Backend(start_engine=False)
saves = []; real = core.save_state; core.save_state = lambda st: saves.append(1) or real(st)
for v in range(6): b.change(lambda s: s['profiles']['Music']['bass'].update(db=float(v)))
check('changes are applied at once and saved once', b.profile['bass']['db'] == 5 and not saves and spin(lambda: saves) and len(saves) == 1 and core.load_state()['profiles']['Music']['bass']['db'] == 5)
b.change(lambda s: s.update(theme='dark')); b.flush(); b.flush(); check('flush saves once, at once', len(saves) == 2 and core.load_state()['theme'] == 'dark')
core.save_state = real
b.reset_profile(); b.flush(); check('reset profile', b.profile == core.default_state()['profiles']['Music'])
b.change(lambda s: s['profiles']['Music']['eq']['bands'].__setitem__(0, 7.0)); b.reset_eq(); check('reset equalizer', b.profile['eq'] == core.default_state()['profiles']['Music']['eq'])
b.change(lambda s: s['mic'].update(profile='Conference')); b.mic_profile['gain'] = 9.0; b.reset_mic(); check('reset microphone', b.mic_profile['gain'] == 0)
check('presets per profile', list(b.eq_presets('Movie')) == ['Flat', 'Dialogues', 'Immersion'] and list(b.eq_presets('Smart')) == ['Flat']
      and b.eq_presets('Music')['Heavy Bass'] == core.EQ_PRESETS['Music: Heavy Bass'])
check('no status without an engine', b.status() is None)
os.environ['LINHIMIC_ASOUND'] = tmp + '/other'
check('info: nothing installed', b.correction_info() == 'No filter installed' and 'Built-in' in b.try_sound_info())
os.environ['LINHIMIC_ASOUND'] = tmp + '/msi'; check('info: built-in filter', 'Built-in' in b.correction_info())
b.import_correction(wav(src, [ir, ir], 44100)); check('info: own filter', b.correction_info() == 'Your filter: stereo, 44.1 kHz, 1 ms', b.correction_info())
try: b.import_correction(tmp + '/nope.wav'); ok = False
except ValueError: ok = True
check('a missing file is a readable error', ok)
b.remove_correction(); check('remove filter', not os.path.exists(core.correction_file()))
b.import_try_sound(wav(src, [[0.1] * 96000], bits=16, code=1)); check('own try sound', os.path.exists(core.try_file()) and b.try_sound_info() == 'Your own sound, 2 seconds', b.try_sound_info())
for bad, args in (('too long', dict(channels=[[0.0] * (8000 * 62)], rate=8000, bits=16, code=1)), ('empty', dict(channels=[[]], bits=16, code=1))):
    try: b.import_try_sound(wav(src, **args)); ok = False
    except ValueError: ok = True
    check(f'try sound refused: {bad}', ok)
b.remove_try_sound(); check('back to the built-in sounds', not os.path.exists(core.try_file()))
check('directions in 7.1', [a for a, _ in backend.directions([0, 0, 0, .5, 0, 0, 0, .1])] == [90])
(a, l), = backend.directions([.1, .1]); check('stereo: centre', abs(a) < 1e-9 and l > 0.5)
check('stereo: hard right and silence', backend.directions([0, .1])[0][0] == 90 and backend.directions([0, 0]) == [])
for n in core.PROFILES:
    x = audio.sample(n)
    if not (len(x) == 2 and .05 < max(map(abs, x[0] + x[1])) <= 1 and len(x[0]) <= 4 * 48000): check(f'sample sound {n}', False)
check('a sample sound for every profile', len({audio.pcm16(audio.sample(n)) for n in core.PROFILES}) == 5)
for ch in (2, 8):
    x = audio.moving(ch); n = len(x[0]); e = lambda c, t: sum(v * v for v in x[c][int(t * n):int(t * n) + 4800])
    if ch == 8:
        loud = [max(range(8), key=lambda c: e(c, t)) for t in (0, .25, .5, .74, .97)]
        check('moving sound (8 ch): left, front, right, back, left', loud[0] == 6 and loud[1] in (0, 1, 2) and loud[2] == 7 and loud[3] in (4, 5) and loud[4] == 6, loud)
    else:
        bal = [10 * math.log10(e(1, t) / e(0, t)) for t in (0, .25, .5, .97)]
        check('moving sound (2 ch): left, centre, right, left', bal[0] < -6 and abs(bal[1]) < 1.5 and bal[2] > 6 and bal[3] < -6, [round(v) for v in bal])
b.close()

# ---- new commands
os.environ['LINHIMIC_ASOUND'] = tmp + '/no-asound'
cli.outputs = lambda: [('spk', 'Speakers'), ('bt', 'Bluetooth')]
c('type', '3'); check('cli: surround type', P()['surround']['type'] == 3 and c('type', '6')[0] == 2)
c('night', 'on'); check('cli: night', P()['loudness']['night'] is True)
c('scope', 'all'); check('cli: scope', core.load_state()['correction_scope'] == 'all')
c('easy', 'bt', '--delay', '50', '--front', '-3'); es = core.load_state()['easy_surround']
check('cli: easy surround', es == {'on': True, 'rear': 'bt', 'delay_ms': 50.0, 'front_db': -3.0}, es)
c('easy', 'off'); check('cli: easy off keeps the device', core.load_state()['easy_surround']['on'] is False and core.load_state()['easy_surround']['rear'] == 'bt')
c('share', 'spk'); check('cli: share', core.load_state()['sharing'] == {'on': True, 'device': 'spk'} and c('share', 'typo')[0] == 2)
c('mic', 'conference'); check('cli: microphone profile', core.load_state()['mic']['profile'] == 'Conference' and not core.load_state()['mic']['enabled'])
rc, out = c('status'); check('cli: status', rc == 0 and 'Easy Surround: off' in out and 'Sharing:   on, spk' in out, out)
print(f'\n{fails} failure(s)'); sys.exit(bool(fails))
