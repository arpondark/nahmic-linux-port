"""Opens the control panel on a virtual screen, uses it, and takes screenshots."""
import json, os, subprocess as sp, sys, time
OUT = os.environ.get('SHOTS', '/tmp/shots'); os.makedirs(OUT, exist_ok=True)
os.environ.update(DISPLAY=':9', GDK_BACKEND='x11', GSK_RENDERER='cairo', GTK_A11Y='none')
x = sp.Popen(['Xvfb', ':9', '-screen', '0', '760x860x24'], stderr=sp.DEVNULL); time.sleep(2)
sp.run("pactl load-module module-null-sink sink_name=card sink_properties='device.description=Realtek-ALC256'", shell=True, stdout=sp.DEVNULL)
g = sp.Popen(['linhimic', 'gui'], stderr=open('/tmp/gui.log', 'w'))
def xd(*a): return sp.run(['xdotool', *map(str, a)], capture_output=True, text=True).stdout.strip()
def shot(n): time.sleep(.7); sp.run(['import', '-window', 'root', f'{OUT}/{n}.png'])
state = lambda: json.load(open(os.path.expanduser('~/.config/linhimic/state.json')))
time.sleep(7); win = xd('search', '--name', '^Linhimic$').split()
print('window', win); xd('windowmove', win[-1], 0, 0); xd('windowsize', win[-1], 758, 840); shot('1-audio')
fails = 0
def check(n, ok, info=''):
    global fails; fails += not ok; print('PASS' if ok else 'FAIL', n, info)
def click(x, y): xd('mousemove', x, y, 'click', 1); time.sleep(.8)
def live(name):
    d = json.loads(sp.run(['pw-dump'], capture_output=True, text=True).stdout)
    for o in d:
        if ((o.get('info') or {}).get('props') or {}).get('node.name') == 'linhimic':
            for p in o['info']['params']['Props']:
                v = p.get('params') or []
                if 'fx:' + name in v: return float(v[v.index('fx:' + name) + 1])
xd('windowfocus', win[-1])
click(508, 90); check('clicking Gaming switches profile', state()['profile'] == 'Gaming'); shot('5-gaming')
check('the running engine got the new profile', live('Bass Gain') == 4.0 and live('Loudness On') == 0.0, live('Bass Gain'))
click(674, 531); check('clicking the bass switch turns bass off', state()['profiles']['Gaming']['bass']['on'] is False and live('Bass On') == 0.0)
click(35, 27); check('the main switch bypasses processing', state()['power'] is False and live('Power') == 0.0); click(35, 27)
click(270, 27); shot('2-eq'); click(403, 27); shot('3-mic'); click(535, 27); shot('4-device')
print('engine', open(os.environ['XDG_RUNTIME_DIR'] + '/linhimic-status.json').read())
print('gui log:', open('/tmp/gui.log').read()[-1500:]); print('alive', g.poll() is None); g.terminate(); x.terminate()
sp.run(['pkill', '-f', 'linhimic engine'])
bad = [l for l in open('/tmp/gui.log') if l.strip() and not any(w in l for w in ('MESA', 'portal'))]  # no GPU or desktop here
check('control panel printed no errors', not bad, bad[:3])
print(fails, 'failure(s)'); sys.exit(bool(fails))
