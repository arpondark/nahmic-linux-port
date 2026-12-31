"""Opens the real control panel on a virtual screen, with the real engine, and takes screenshots."""
import json, os, subprocess as sp, sys, time
OUT = os.environ.get('SHOTS', '/tmp/shots'); os.makedirs(OUT, exist_ok=True)
os.environ.update(DISPLAY=':9', GDK_BACKEND='x11', GSK_RENDERER='cairo', GTK_A11Y='none')
x = sp.Popen(['Xvfb', ':9', '-screen', '0', '1200x737x24'], stderr=sp.DEVNULL); time.sleep(2)
sp.run("pactl load-module module-null-sink sink_name=card sink_properties='device.description=Headphones device.form_factor=headphone'", shell=True, stdout=sp.DEVNULL)
sp.run("pactl load-module module-null-sink sink_name=feed sink_properties='device.description=Feed'; "
       "pactl load-module module-remap-source master=feed.monitor source_name=mic source_properties='device.description=Microphone'; "
       "pactl set-default-source mic; pactl set-default-sink card", shell=True, stdout=sp.DEVNULL)
g = sp.Popen(['linhimic', 'gui'], stderr=open('/tmp/gui.log', 'w'))
def xd(*a): return sp.run(['xdotool', *map(str, a)], capture_output=True, text=True).stdout.strip()
def shot(n): time.sleep(.8); sp.run(['import', '-window', 'root', f'{OUT}/{n}.png'])
def state():
    try: return json.load(open(os.path.expanduser('~/.config/linhimic/state.json')))
    except OSError: return {}
def live(name, node='linhimic'):
    d = json.loads(sp.run(['pw-dump', node], capture_output=True, text=True).stdout or '[]')
    for o in d:
        for p in ((o.get('info') or {}).get('params') or {}).get('Props', []):
            v = p.get('params') or []
            if 'fx:' + name in v: return float(v[v.index('fx:' + name) + 1])
fails = 0
def check(n, ok, info=''):
    global fails; fails += not ok; print('PASS' if ok else 'FAIL', n, info, flush=True)
def click(px, py): xd('mousemove', px, py); xd('click', 1); time.sleep(1)

time.sleep(8); win = xd('search', '--name', '^Linhimic$').split()
check('the window opens', bool(win))
xd('windowmove', win[-1], 0, 0); xd('windowsize', win[-1], 1200, 737); xd('windowfocus', win[-1])
check('opening the panel starts the engine', os.path.exists(os.environ['XDG_RUNTIME_DIR'] + '/linhimic-status.json'))
NAV = {'audio': 108, 'microphone': 148, 'easy-surround': 188, 'sound-tracker': 228, 'sound-sharing': 268, 'settings': 308}
for name, y in NAV.items():
    click(90, y); shot(name)
    check(f'the {name} page opens and the panel stays alive', g.poll() is None)
click(90, NAV['audio'])

click(932, 135); check('clicking Gaming switches profile', state().get('profile') == 'Gaming'); shot('gaming')
check('the running engine got the new profile', live('Bass Gain') == 4.0 and live('Loudness On') == 0.0, (live('Bass Gain'), live('Loudness On')))
click(862, 588); check('the bass button switches bass off', state()['profiles']['Gaming']['bass']['on'] is False and live('Bass On') == 0.0)
click(1161, 307); check('the stabilizer button switches loudness on', state()['profiles']['Gaming']['loudness']['on'] is True)
click(1050, 440); check('the night button reaches the engine', state()['profiles']['Gaming']['loudness']['night'] is True and live('Night On') == 1.0)
click(337, 61); check('the Effects button bypasses processing', state()['power'] is False and live('Power') == 0.0); shot('effects-off'); click(337, 61)
click(751, 207); shot('try'); check('Try plays something', sp.run(['pgrep', '-f', 'paplay.*Linhimic'], capture_output=True).returncode == 0); click(751, 207)
click(361, 218); shot('equalizer'); xd('key', 'Escape')
click(680, 457); shot('personalize'); xd('key', 'Escape')
click(90, NAV['microphone']); click(337, 61)
check('the microphone switch adds our microphone', state()['mic']['enabled'] is True)
time.sleep(4); shot('microphone-on')
check('and it is there', 'linhimic_mic' in sp.run(['pactl', 'list', 'short', 'sources'], capture_output=True, text=True).stdout)
click(337, 61); time.sleep(3)
click(90, NAV['sound-tracker']); click(699, 436); click(275, 427); check('the tracker engine can be switched on', state()['tracker'] is True)
click(90, NAV['sound-tracker']);
open('/tmp/tone.raw', 'wb').write(bytes(x for i in range(48000 * 6) for x in (int((i % 96) * 200).to_bytes(2, 'little', signed=True) + b'\0\0')))
p = sp.Popen(['paplay', '--raw', '--format=s16le', '--rate=48000', '--channels=2', '/tmp/tone.raw']); time.sleep(2); shot('tracker-on'); p.wait()
check('the radar listens while its page is open', sp.run(['pgrep', '-f', 'parec.*linhimic.monitor'], capture_output=True).returncode == 0)
click(90, NAV['sound-sharing'])
if not state()['sharing']['on']: click(239, 87)
sp.run("pactl load-module module-null-sink sink_name=zsecond sink_properties='device.description=Zsecond'; pactl set-sink-volume zsecond 40%; pactl set-default-sink card", shell=True, stdout=sp.DEVNULL)
time.sleep(5); click(862, 535); xd('key', 'End'); xd('key', 'Return'); time.sleep(4); shot('sharing-second')
check('a device plugged in while the page is open can be chosen', state()['sharing']['device'] == 'zsecond', state()['sharing'])
check('and the engine shares the sound with it', json.load(open(os.environ['XDG_RUNTIME_DIR'] + '/linhimic-status.json'))['sharing'] is True)
click(239, 87)
click(90, NAV['audio']); check('and stops elsewhere', sp.run(['pgrep', '-f', 'parec.*linhimic.monitor'], capture_output=True).returncode != 0)
click(1177, 16); time.sleep(3)
check('closing the window ends the panel', g.poll() is not None)
left = sp.run(['pgrep', '-af', 'pa(rec|play|cat) '], capture_output=True, text=True).stdout.strip()
check('nothing it started is left running', not left, left)
g.kill(); x.terminate(); sp.run(['pkill', '-f', 'linhimic engine'])
# no GPU, portal or desktop services here
bad = [l for l in open('/tmp/gui.log') if 'Traceback' in l or 'CRITICAL' in l or (('Error' in l) and not any(w in l for w in ('portal', 'MESA', 'GDBus')))]
check('the control panel printed no errors', not bad, bad[:3])
print(fails, 'failure(s)'); sys.exit(bool(fails))
