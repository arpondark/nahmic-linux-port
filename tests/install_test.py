"""Runs as a logged-in user on a machine where only the package was installed."""
import numpy as np, sys, os, subprocess as sp, time
src = open('/w/tests/integration.py', encoding='utf-8').read(); exec(src[:src.rindex('main()')])
check('service started by itself at login', until(lambda: sh('systemctl', '--user', 'is-active', 'linhimic', ok=False).strip() == 'active', 20))
card('laptop_speaker', **{'device.description': 'Laptop'}); sh('pactl', 'set-default-sink', 'laptop_speaker')
check('attached to the card and default', until(lambda: status().get('device') == 'laptop_speaker' and default() == 'linhimic', 20), status().get('device'))
def gain(f, sink='laptop_speaker'): return float(tone_db(record(sink, tone(f, .02)), f) - 20 * np.log10(.02))
L('profile', 'Smart'); L('output', 'internal')
check('unknown hardware: no built-in correction', not status().get('correction') and abs(gain(250)) < .3, round(gain(250), 2))
ui = '/usr/share/linhimic/linhimic/ui'
check('control panel files and font licence installed', all(os.path.exists(f'{ui}/{f}') for f in ('style.css', 'fonts/OFL.txt'))
      and os.path.exists('/usr/share/linhimic/speakers.json'), os.listdir(ui))
r = sp.run([sys.executable, '-c', 'import sys; sys.path.insert(0, "/usr/share/linhimic"); import cairo, gi; gi.require_foreign("cairo"); '
            'gi.require_version("Gtk", "4.0"); from linhimic import backend, gui'], capture_output=True, text=True)
check('control panel imports with the installed dependencies', r.returncode == 0, r.stderr[-300:])

# pretend to be the known laptop
os.makedirs('/tmp/asound/card0', exist_ok=True)
open('/tmp/asound/card0/codec#0', 'w').write('Codec: Realtek ALC256\nSubsystem Id: 0x146213e8\n')
sh('systemctl', '--user', 'set-environment', 'LINHIMIC_ASOUND=/tmp/asound'); sh('systemctl', '--user', 'restart', 'linhimic')
os.environ['LINHIMIC_ASOUND'] = '/tmp/asound'
check('built-in filter in use on the known laptop', until(lambda: status().get('correction') and default() == 'linhimic', 20), status()); time.sleep(1.5)
want = {100: -.5, 250: 7.9, 400: 4.8, 1000: -3.8, 4000: -.8, 10000: 8.3}
got = {f: round(gain(f), 1) for f in want}
check('speaker response follows the published curve', all(abs(got[f] - want[f]) < 1.5 for f in want), got)
L('output', 'headphones'); time.sleep(.8); check('built-in filter is not applied to headphones', abs(gain(250)) < .3, round(gain(250), 2))

# the user's own filter: a two-sample average, -3 dB at a quarter of the sample rate
with wave.open('/tmp/own.wav', 'wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(FS); w.writeframes(np.array([16384, 16384] + [0] * 62, '<i2').tobytes())
L('output', 'internal'); L('correction', '/tmp/own.wav'); time.sleep(2.5)
check('own filter replaces the built-in one at once', abs(gain(250)) < .3 and abs(gain(12000) + 3) < .4, (round(gain(250), 2), round(gain(12000), 2)))
L('output', 'headphones'); time.sleep(.8); check('own filter: laptop speakers only by default', abs(gain(12000)) < .3, round(gain(12000), 2))
L('scope', 'all'); time.sleep(.8); check('own filter on every output when asked', abs(gain(12000) + 3) < .4, round(gain(12000), 2))
L('correction', 'remove'); L('scope', 'internal'); time.sleep(2.5); check('removed at once', abs(gain(12000)) < .3, round(gain(12000), 2))

sh('systemctl', '--user', 'restart', 'linhimic'); check('survives a restart, settings kept', until(lambda: status().get('kind') == 'headphones' and default() == 'linhimic', 20))
sh('systemctl', '--user', 'restart', 'pipewire', 'pipewire-pulse', 'wireplumber'); time.sleep(4); card('laptop_speaker')
check('survives PipeWire itself restarting', until(lambda: default() == 'linhimic' and status().get('device') == 'laptop_speaker' and sh('systemctl', '--user', 'is-active', 'linhimic').strip() == 'active', 40), (default(), status().get('device')))
o = record('laptop_speaker', tone(1000)); check('and sound still plays', abs(tone_db(o, 1000) + 26) < .5, round(float(tone_db(o, 1000)), 1))
print(sp.run(['journalctl', '--user', '-u', 'linhimic', '--no-pager', '-n', '12', '-o', 'cat'], capture_output=True, text=True).stdout)
print(fails, 'failure(s)'); sys.exit(bool(fails))
