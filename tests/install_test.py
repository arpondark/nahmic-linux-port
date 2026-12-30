"""Runs as a logged-in user on a machine where only the .deb was installed."""
import numpy as np, sys, os, subprocess as sp, time
src = open('/w/tests/integration.py', encoding='utf-8').read(); exec(src[:src.rindex('main()')])
check('service started by itself at login', until(lambda: sh('systemctl', '--user', 'is-active', 'linhimic', ok=False).strip() == 'active', 20))
card('laptop_speaker', **{'device.description': 'Laptop'}); sh('pactl', 'set-default-sink', 'laptop_speaker')
check('attached to the card and default', until(lambda: status().get('device') == 'laptop_speaker' and default() == 'linhimic', 20), status().get('device'))
IR = '/w/my-laptop/correction.wav'                  # not in the repository, see tools/export_windows_tuning.py
L('profile', 'Smart'); L('output', 'internal'); L('correction', IR)
check('this laptop\'s correction filter is loaded', until(lambda: status().get('correction'), 15)); time.sleep(1.5)
want = {100: -.5, 250: 7.9, 400: 4.8, 1000: -3.8, 4000: -.8, 10000: 8.3}
got = {f: round(float(tone_db(record('laptop_speaker', tone(f, .02)), f) - 20 * np.log10(.02)), 1) for f in want}
check('speaker response matches the Windows filter', all(abs(got[f] - want[f]) < .4 for f in want), got)
L('output', 'headphones'); time.sleep(.8); g = tone_db(record('laptop_speaker', tone(250, .02)), 250) - 20 * np.log10(.02)
check('correction is not applied to headphones', abs(g) < .3, round(float(g), 2))
sh('systemctl', '--user', 'restart', 'linhimic'); check('survives a restart, settings kept', until(lambda: status().get('kind') == 'headphones' and default() == 'linhimic', 20))
sh('systemctl', '--user', 'restart', 'pipewire', 'pipewire-pulse', 'wireplumber'); time.sleep(4); card('laptop_speaker')
check('survives PipeWire itself restarting', until(lambda: default() == 'linhimic' and status().get('device') == 'laptop_speaker' and sh('systemctl', '--user', 'is-active', 'linhimic').strip() == 'active', 40), (default(), status().get('device')))
o = record('laptop_speaker', tone(1000)); check('and sound still plays', abs(tone_db(o, 1000) + 26) < .5, round(float(tone_db(o, 1000)), 1))
print(sp.run(['journalctl', '--user', '-u', 'linhimic', '--no-pager', '-n', '12', '-o', 'cat'], capture_output=True, text=True).stdout)
print(fails, 'failure(s)'); sys.exit(bool(fails))
