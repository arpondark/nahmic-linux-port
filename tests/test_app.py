"""Unit tests for settings, device detection and device following."""
import json, os, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app')); sys.path.insert(0, os.path.join(ROOT, 'tests'))
tmp = tempfile.mkdtemp(); os.environ.update(XDG_CONFIG_HOME=tmp, XDG_RUNTIME_DIR=tmp)
from linhimic import cli, core, engine
import contextlib, io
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

s = core.default_state(); s['mic'].update(enabled=True, echo=True); s['surround71'] = True
for kind in ('headphones', 'speakers', 'internal'):
    cfg = json.loads(json.dumps(core.engine_config(s, kind)))
check('correction only runs on built-in speakers', core.controls(s, 'internal')['Correction On'] == 1 and core.controls(s, 'speakers')['Correction On'] == 0)
from test_dsp import DESC
for label, names in (('linhimic_71', core.controls(s, 'internal')), ('linhimic_stereo', core.controls(s, 'internal')), ('linhimic_mic', core.mic_controls(s))):
    d = DESC[label].contents; ports = {d.pn[i].decode() for i in range(d.nports) if d.pd[i] & 4}
    check(f'{label}: every control exists in the engine and none is forgotten', set(names) == ports, set(names) ^ ports)
print(f'\n{fails} failure(s)'); sys.exit(bool(fails))
