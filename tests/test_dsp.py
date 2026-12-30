"""Measures the real plugin binary through its LADSPA interface."""
import ctypes as C, os, sys, tempfile, struct, time
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP = C.POINTER(C.c_float)

class Hint(C.Structure):
    _fields_ = [('d', C.c_int), ('lo', C.c_float), ('hi', C.c_float)]
class Desc(C.Structure):
    _fields_ = [('id', C.c_ulong), ('label', C.c_char_p), ('props', C.c_int), ('name', C.c_char_p),
                ('maker', C.c_char_p), ('copy', C.c_char_p), ('nports', C.c_ulong), ('pd', C.POINTER(C.c_int)),
                ('pn', C.POINTER(C.c_char_p)), ('ph', C.POINTER(Hint)), ('impl', C.c_void_p),
                ('new', C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_ulong)),
                ('connect', C.CFUNCTYPE(None, C.c_void_p, C.c_ulong, FP)),
                ('activate', C.CFUNCTYPE(None, C.c_void_p)),
                ('run', C.CFUNCTYPE(None, C.c_void_p, C.c_ulong)),
                ('run_adding', C.c_void_p), ('gain', C.c_void_p), ('deactivate', C.c_void_p),
                ('cleanup', C.CFUNCTYPE(None, C.c_void_p))]

lib = C.CDLL(os.path.join(ROOT, 'build', 'linhimic.so'))
lib.ladspa_descriptor.restype = C.POINTER(Desc)
lib.ladspa_descriptor.argtypes = [C.c_ulong]
DESC = {}
for i in range(9):
    p = lib.ladspa_descriptor(i)
    if not p: break
    DESC[p.contents.label.decode()] = p

class Plugin:
    def __init__(self, label, fs=48000, **ctl):
        self.p = DESC[label]; self.d = self.p.contents; self.fs = fs
        self.h = self.d.new(C.cast(self.p, C.c_void_p), fs); assert self.h
        self.ai, self.ao, self.c = [], [], {}
        for i in range(self.d.nports):
            k, n = self.d.pd[i], self.d.pn[i].decode()
            if k & 8: (self.ai if k & 1 else self.ao).append(i)
            else:
                v = C.c_float(0); self.c[n] = v; self.d.connect(self.h, i, C.pointer(v))
        self.set(**{'Power': 1}); self.set(**ctl); self.d.activate(self.h)
    def set(self, **kw):
        for k, v in kw.items(): self.c[k.replace('_', ' ')].value = v
    def run(self, x, block=256):
        x = np.atleast_2d(np.asarray(x, np.float32)); n = x.shape[1]
        out = np.zeros((len(self.ao), n), np.float32); x = np.ascontiguousarray(x)
        for a in range(0, n, block):
            m = min(block, n - a)
            for j, i in enumerate(self.ai): self.d.connect(self.h, i, C.cast(x[j, a:].ctypes.data, FP))
            for j, i in enumerate(self.ao): self.d.connect(self.h, i, C.cast(out[j, a:].ctypes.data, FP))
            self.d.run(self.h, m)
        return out
    def close(self): self.d.cleanup(self.h)

def db(x): return 20 * np.log10(np.maximum(np.abs(x), 1e-12))
def resp(pl, freqs, amp=1e-3, stereo=(1, 1), secs=1.0):
    """Steady-state gain in dB for sines on both channels; small level avoids the limiter."""
    fs = pl.fs; n = int(fs * secs); t = np.arange(n) / fs; r = []
    for f in freqs:
        s = amp * np.sin(2 * np.pi * f * t); o = pl.run(np.array([s * stereo[0], s * stereo[1]]))
        k = np.exp(-2j * np.pi * f * t[n // 2:]) * np.hanning(n - n // 2)
        ref = abs(np.sum(s[n // 2:] * k)); r.append([db(abs(np.sum(o[c][n // 2:] * k)) / ref) for c in range(2)])
    return np.array(r)

fails = 0
def check(name, ok, info=''):
    global fails; fails += not ok
    print(('PASS ' if ok else 'FAIL ') + name + (f'   [{info}]' if str(info) else ''))

EQF = [31.25, 62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQN = ['31', '62', '125', '250', '500', '1k', '2k', '4k', '8k', '16k']
BASE = {'EQ_On': 0}

def main():
    os.environ.pop('LINHIMIC_IR', None); os.environ['XDG_CONFIG_HOME'] = '/nonexistent'
    check('three plugins exported', set(DESC) == {'linhimic_stereo', 'linhimic_71', 'linhimic_mic'}, ', '.join(DESC))

    for fs in (44100, 48000, 96000):
        r = resp(Plugin('linhimic_stereo', fs), [40, 100, 200, 250, 1000, 5000, 15000])
        check(f'all effects off is flat at {fs} Hz', np.abs(r).max() < 0.05, f'max {np.abs(r).max():.4f} dB')

    x = np.random.default_rng(1).standard_normal((2, 48000)) * 0.2
    p = Plugin('linhimic_stereo', Power=0, Bass_On=1, Bass_Gain=12); o = p.run(x); d = 120
    check('power off passes audio untouched', np.allclose(o[:, d:], x[:, :-d], atol=1e-6))

    want = [-10, -2, 6, 4, 0, -1, 2, 3, 2, 0]   # Gaming: FPS Competition
    r = resp(Plugin('linhimic_stereo', EQ_On=1, **{'EQ_' + n: g for n, g in zip(EQN, want)}), EQF)
    check('EQ hits every slider value', np.abs(r[:, 0] - want).max() < 0.35, f'max error {np.abs(r[:,0]-want).max():.2f} dB')

    r = resp(Plugin('linhimic_stereo', Bass_On=1, Bass_Gain=6, Bass_Frequency=80), [80, 1000])
    check('bass boost +6 dB at 80 Hz only', abs(r[0, 0] - 6) < .1 and abs(r[1, 0]) < .1, r[:, 0].round(2))
    r = resp(Plugin('linhimic_stereo', Treble_On=1, Treble_Gain=4), [8000, 500])
    check('treble +4 dB at 8 kHz only', abs(r[0, 0] - 4) < .1 and abs(r[1, 0]) < .1, r[:, 0].round(2))
    a = resp(Plugin('linhimic_stereo', Voice_On=1, Voice_Gain=6), [1414, 60, 14000])
    b = resp(Plugin('linhimic_stereo', Voice_On=1, Voice_Gain=6), [1414], stereo=(1, -1))
    check('voice clarity lifts centre, not sides', abs(a[0, 0] - 6) < .1 and abs(b[0, 0]) < .1 and np.abs(a[1:, 0]).max() < .6,
          f'centre {a[0,0]:.2f}, side {b[0,0]:.2f}')

    p = lambda: Plugin('linhimic_stereo', Loudness_On=1, Loudness_Level=1)
    lv = {L: resp(p(), [1000], amp=10 ** (L / 20), secs=2)[0, 0] for L in (-100, -36, -24, -12, -3)}
    check('loudness raises quiet, lowers loud, ignores silence',
          abs(lv[-36] - 12) < 1 and abs(lv[-24] - 6) < 1 and abs(lv[-12]) < 1 and lv[-3] < -3 and lv[-100] < .5,
          {k: round(float(v), 1) for k, v in lv.items()})

    hot = {'Bass_On': 1, 'Bass_Gain': 12, 'Treble_On': 1, 'Treble_Gain': 12, 'Loudness_On': 1, 'Loudness_Level': 1,
           'Surround_On': 1, 'Surround_Headphones': 1, 'Surround_Amount': 1, 'Upmix_On': 1, 'Reverb_On': 1, 'Volume_Boost': 6}
    rng = np.random.default_rng(2)
    for lab, ch in (('linhimic_stereo', 2), ('linhimic_71', 8)):
        x = np.clip(rng.standard_normal((ch, 96000)) * .5, -1, 1); x[:, 30000:30500] = 1; x[:, 40000:50000] *= .01
        o = Plugin(lab, **hot).run(x)
        check(f'{lab}: never clips when overdriven', np.isfinite(o).all() and np.abs(o).max() <= .9662, f'peak {np.abs(o).max():.4f}')

    x = rng.standard_normal((2, 24000)) * .1
    q = [Plugin('linhimic_stereo', **hot).run(x, b) for b in (64, 1024)]
    # blocks that are not multiples of 32 only shift when parameters are smoothed
    check('result does not depend on block size', np.abs(q[0] - q[1]).max() < 1e-5, f'{np.abs(q[0]-q[1]).max():.1e}')
    o = Plugin('linhimic_stereo', **hot).run(x, 37)
    check('odd block sizes are stable', np.isfinite(o).all() and np.abs(o).max() < .97)

    x[:, 5000] = np.nan; x[0, 6000] = np.inf
    o = Plugin('linhimic_stereo', **hot).run(x)
    check('bad input samples do not poison the output', np.isfinite(o).all())

    # switching everything on mid-tone must not click
    t = np.arange(48000) / 48000; s = .1 * np.sin(2 * np.pi * 200 * t); p = Plugin('linhimic_stereo')
    a = p.run(np.array([s, s])); p.set(**{**hot, 'Volume_Boost': 0, 'Loudness_On': 0}); b = p.run(np.array([s, s]))
    j = np.abs(np.diff(np.concatenate([a[0][-2000:], b[0][:9600]]), 2)).max()
    settled = np.abs(np.diff(b[0][-9600:], 2)).max()
    check('switching effects does not click', j < 3 * settled + 1e-4, f'{j:.5f} vs settled {settled:.5f}')

    sur = {'Surround_On': 1, 'Surround_Amount': 1, 'Upmix_On': 1, 'Reverb_On': 0, 'Reverb_Gain': -10}
    fr = [50, 100, 300, 700, 1500, 3000, 6000, 10000]
    for hp, nm in ((1, 'headphones'), (0, 'speakers')):
        r = resp(Plugin('linhimic_stereo', Surround_Headphones=hp, **sur), fr)
        check(f'surround ({nm}) keeps voices natural', np.abs(r).max() < 1.0, f'mono response within {np.abs(r).max():.2f} dB')
        x = rng.standard_normal((2, 96000)) * .05
        o = Plugin('linhimic_stereo', Surround_Headphones=hp, **sur).run(x)[:, 24000:]
        F = np.fft.rfftfreq(o.shape[1], 1 / 48000); P = np.mean(np.abs(np.fft.rfft(o)) ** 2, 0); X = np.mean(np.abs(np.fft.rfft(x[:, 24000:])) ** 2, 0)
        bands = [(60, 150), (300, 600), (600, 1200), (1200, 2500), (2500, 5000), (5000, 10000), (10000, 18000)]
        g = [10 * np.log10(P[(F > a) & (F < b)].mean() / X[(F > a) & (F < b)].mean()) for a, b in bands]
        check(f'surround ({nm}) tonal balance on wide stereo', max(g) - min(g) < 6, np.round(g, 1))

    # 7.1: a noise burst on one speaker must reach the nearer ear first and louder
    names = ['FL', 'FR', 'FC', 'LFE', 'RL', 'RR', 'SL', 'SR']; res = {}
    for i, n in enumerate(names):
        x = np.zeros((8, 24000)); x[i] = rng.standard_normal(24000) * .05
        o = Plugin('linhimic_71', Surround_Headphones=1, **{**sur, 'Upmix_On': 0}).run(x)[:, 4000:]
        c = np.correlate(o[1][:8000], o[0][40:7960], 'valid') if o.any() else [0]
        res[n] = (10 * np.log10((o[0] ** 2).mean() / (o[1] ** 2).mean()), (int(np.argmax(c)) - 40) / 48.0)
    check('7.1: left speakers favour left ear, right mirror them',
          all(res[a][0] > 3 and abs(res[a][0] + res[b][0]) < 1 for a, b in (('FL', 'FR'), ('SL', 'SR'), ('RL', 'RR'))) and abs(res['FC'][0]) < .1,
          {k: f'{v[0]:+.1f}dB' for k, v in res.items()})
    check('7.1: far ear hears it later by a realistic time', .2 < res['FL'][1] < .35 and .55 < res['SL'][1] < .75 and abs(res['FC'][1]) < .03,
          f"front {res['FL'][1]:.2f} ms, side {res['SL'][1]:.2f} ms")
    x = np.zeros((8, 24000)); x[3] = .1 * np.sin(2 * np.pi * 50 * np.arange(24000) / 48000)
    check('7.1: subwoofer channel is kept', np.abs(Plugin('linhimic_71', **sur).run(x)[:, 12000:]).max() > .06)

    # correction filter: compare with numpy convolution, also at another rate
    h = rng.standard_normal((2, 2048)) * np.exp(-np.arange(2048) / 200) * .1; h[:, 0] = 1; h = h.astype(np.float32)
    with tempfile.TemporaryDirectory() as td:
        f = os.path.join(td, 'ir.wav'); b = h.T.tobytes()
        open(f, 'wb').write(b'RIFF' + struct.pack('<I', 36 + len(b)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 3, 2, 48000, 384000, 8, 32) + b'data' + struct.pack('<I', len(b)) + b)
        libc = C.CDLL(None); libc.setenv(b'LINHIMIC_IR', f.encode(), 1)
        x = rng.standard_normal((2, 20000)) * .02
        base = Plugin('linhimic_stereo').run(x); o = Plugin('linhimic_stereo', Correction_On=1).run(x)
        ref = np.array([np.convolve(base[c], h[c])[:20000] for c in range(2)])
        e = np.abs(o - ref)[:, 2000:].max()
        check('speaker correction matches exact convolution, no delay', e < 2e-4, f'max error {e:.1e}')
        F = [100, 1000, 8000]; r = resp(Plugin('linhimic_stereo', 44100, Correction_On=1), F)
        k = np.exp(-2j * np.pi * np.outer(F, np.arange(2048)) / 48000); want = db(k @ h.T)
        check('correction file is resampled for 44.1 kHz', np.abs(r - want).max() < .3, f'{np.abs(r-want).max():.2f} dB')
        for bad in (b'', b'RIFF', b'junk' * 50, b'RIFF\0\0\0\0WAVEfmt \xff\xff\xff\xff', b'RIFF\0\0\0\0WAVEdata\xff\xff\xff\xff12'):
            open(f, 'wb').write(bad); Plugin('linhimic_stereo', Correction_On=1).run(x[:, :512])
        check('damaged correction files are ignored safely', True)
        libc.unsetenv(b'LINHIMIC_IR')

    # microphone
    n = 48000 * 6; t = np.arange(n) / 48000; noise = rng.standard_normal(n) * .01
    voice = np.zeros(n)
    for k in range(1, 20): voice += np.sin(2 * np.pi * 140 * k * t + k) / k
    gate = (np.sin(2 * np.pi * 1.5 * t) > 0) * (t > 1.5); voice *= .08 * gate
    p = Plugin('linhimic_mic', Noise_Suppression_On=1, Noise_Floor=-30, Stabilizer_On=0, Gate_Threshold=-45)
    o = p.run(voice + noise)[0]; lat = 1024; g2 = np.roll(gate, lat); late = t > 3
    edge = np.convolve(np.abs(np.diff(g2.astype(float), prepend=0)), np.ones(14000), 'same') > 0
    quiet = late & (g2 == 0) & ~edge; loud = late & (g2 > 0) & ~edge
    nr = db(np.std(o[quiet])) - db(np.std(noise)); keep = db(np.std(o[loud])) - db(np.std(voice[late & (gate > 0)]))
    check('mic noise suppression removes hiss and keeps the voice', nr < -15 and abs(keep) < 1.5, f'noise {nr:.1f} dB, voice {keep:+.1f} dB')
    def lvl(a):
        s = Plugin('linhimic_mic', Noise_Suppression_On=0, Stabilizer_On=1, Stabilizer_Level=1).run(a * voice / .08)[0]
        return db(np.std(s[late & (g2 > 0)]))
    sp = lvl(.3) - lvl(.05); inp = db(.3 / .05)
    check('voice stabiliser evens out loud and quiet speech', sp < inp * .75, f'{inp:.1f} dB apart becomes {sp:.1f} dB')
    o = Plugin('linhimic_mic', Mic_Gain=24, Stabilizer_On=1, Stabilizer_Level=1).run(np.clip(voice * 20, -1, 1))[0]
    check('mic output never clips', np.abs(o).max() < 1.0, f'{np.abs(o).max():.3f}')

    for lab, ch in (('linhimic_stereo', 2), ('linhimic_71', 8), ('linhimic_mic', 1)):
        x = rng.standard_normal((ch, 480000)) * .1; p = Plugin(lab, **(hot if ch > 1 else {'Noise_Suppression_On': 1}))
        t0 = time.time(); p.run(x); u = (time.time() - t0) / 10 * 100
        check(f'{lab}: CPU load', u < 25, f'{u:.1f}% of one core')
        p.close()

    print(f'\n{fails} failure(s)'); sys.exit(bool(fails))

if __name__ == '__main__': main()
