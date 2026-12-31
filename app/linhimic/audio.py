"""WAV files, speaker correction filters and the built-in sounds. Pure Python."""
import array
import math
import os
import random
import struct
import sys

from . import core

IR_HELP = "Expected a speaker correction filter: an impulse response WAV, up to about 1 second."
IR_MAX_SECONDS = 1.1
TAPS = 65536                                    # the most the engine plays
TRY_MAX_BYTES, TRY_MAX_SECONDS = 50 << 20, 61


# -- WAV ------------------------------------------------------------------
def wav_info(f):
    """(format, channels, rate, bits, data offset, data length) of an open WAV."""
    head = f.read(12)
    if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
        raise ValueError("that is not a WAV file")
    fmt = None
    while True:
        chunk = f.read(8)
        if len(chunk) < 8:
            raise ValueError("that WAV file is damaged")
        name, size = chunk[:4], struct.unpack("<I", chunk[4:])[0]
        if name == b"fmt " and 16 <= size <= 64:
            b = f.read(size + (size & 1))
            if len(b) < 16:
                raise ValueError("that WAV file is damaged")
            code, ch, rate, _, _, bits = struct.unpack_from("<HHIIHH", b)
            if code == 0xFFFE and len(b) >= 26:
                code = struct.unpack_from("<H", b, 24)[0]
            fmt = code, ch, rate, bits
        elif name == b"data":
            if not fmt:
                raise ValueError("that WAV file is damaged")
            start = f.tell()
            return fmt + (start, max(0, min(size, f.seek(0, 2) - start)))
        else:
            f.seek(size + (size & 1), 1)


def _check_format(code, ch, rate, bits):
    if not ((code == 1 and bits in (16, 24, 32)) or (code == 3 and bits in (32, 64))):
        raise ValueError("use a 16, 24 or 32 bit integer, or a 32 or 64 bit float WAV")
    if ch not in (1, 2):
        raise ValueError(f"that file has {ch} channels; use mono or stereo")
    if not 8000 <= rate <= 384000:
        raise ValueError(f"the sample rate {rate} Hz is outside 8 to 384 kHz")


def read_ir(path):
    """(rate, [channel samples]) of a short filter. Raises ValueError."""
    with open(path, "rb") as f:
        code, ch, rate, bits, start, size = wav_info(f)
        _check_format(code, ch, rate, bits)
        frames = size // (ch * bits // 8)
        if not frames:
            raise ValueError("that file holds no audio. " + IR_HELP)
        if frames > rate * IR_MAX_SECONDS:
            raise ValueError(f"that file is {frames / rate:.1f} seconds long, so it is a recording, not a filter. " + IR_HELP)
        f.seek(start)
        raw = f.read(frames * ch * bits // 8)
    if code == 3:
        v = array.array("f" if bits == 32 else "d", raw)
    elif bits == 24:
        wide = bytearray(len(raw) // 3 * 4)
        for i in range(3):
            wide[i + 1::4] = raw[i::3]
        v = array.array("i", bytes(wide))
    else:
        v = array.array("h" if bits == 16 else "i", raw)
    if sys.byteorder == "big":
        v.byteswap()
    scale = 1.0 if code == 3 else 1.0 / (32768 if bits == 16 else 2147483648)
    return rate, [[x * scale for x in v[c::ch]] for c in range(ch)]


def write_float_wav(path, rate, channels):
    data = array.array("f", [x for frame in zip(*channels) for x in frame])
    if sys.byteorder == "big":
        data.byteswap()
    ch, raw = len(channels), data.tobytes()
    tmp = path + ".new"
    with open(tmp, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 36 + len(raw)) + b"WAVEfmt " +
                struct.pack("<IHHIIHH", 16, 3, ch, rate, rate * ch * 4, ch * 4, 32) +
                b"data" + struct.pack("<I", len(raw)) + raw)
    os.replace(tmp, path)


# -- filters ----------------------------------------------------------------
def fft(x, inverse=False):
    """Radix-2 FFT of a list whose length is a power of two."""
    n = len(x)
    out, j = list(x), 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            out[i], out[j] = out[j], out[i]
    size = 2
    while size <= n:
        half = size // 2
        a = (2 if inverse else -2) * math.pi / size
        tw = [complex(math.cos(a * k), math.sin(a * k)) for k in range(half)]
        for s in range(0, n, size):
            for k in range(half):
                u, v = out[s + k], out[s + k + half] * tw[k]
                out[s + k], out[s + k + half] = u + v, u - v
        size *= 2
    return [v / n for v in out] if inverse else out


def check_ir(rate, channels):
    """Refuse what is not a usable filter; tame absurd gain. Returns channels."""
    if not all(math.isfinite(x) for c in channels for x in c):
        raise ValueError("that file contains invalid numbers")
    if max(abs(x) for c in channels for x in c) < 1e-6:
        raise ValueError("that file is silent")
    n = len(channels[0])
    if n > 4096:
        # a filter puts its energy in one short stretch; music and noise spread it
        e = [sum(c[i] * c[i] for c in channels) for i in range(n)]
        want, have, a, width = 0.9 * sum(e), 0.0, 0, n
        for b, v in enumerate(e):
            have += v
            while have - e[a] >= want:
                have -= e[a]
                a += 1
            if have >= want:
                width = min(width, b - a + 1)
        if width > 0.5 * n:
            raise ValueError("that sounds like a recording, not a filter. " + IR_HELP)
    used = min(n, TAPS)
    size = 4096
    while size < used:
        size *= 2
    peak = max(abs(v) for c in channels for v in fft(c[:used] + [0.0] * (size - used))[:size // 2 + 1])
    if peak < 1e-9:
        raise ValueError("that file is silent")
    db = 20 * math.log10(peak)
    if db > 18 or db < -24:
        channels = [[x / peak for x in c] for c in channels]
    return channels


def import_correction(path):
    """Check an impulse response and put it in place. Raises ValueError."""
    if os.path.getsize(path) > 8 << 20:
        raise ValueError("that file is too large. " + IR_HELP)
    rate, channels = read_ir(path)
    channels = check_ir(rate, channels)
    os.makedirs(core.config_dir(), mode=0o700, exist_ok=True)
    write_float_wav(core.correction_file(), rate, channels)


def min_phase(points, rate=48000, taps=4096, size=16384):
    """A minimum-phase filter with a smooth response through [Hz, dB] points.
    Below the first and above the last point the response stays level."""
    xs = [math.log(f) for f, _ in points]
    ys = [float(d) for _, d in points]
    h = [b - a for a, b in zip(xs, xs[1:])]
    d = [(b - a) / w for a, b, w in zip(ys, ys[1:], h)]
    m = [0.0] * len(xs)                         # monotone cubic: no overshoot between points
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            u, v = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (u + v) / (u / d[i - 1] + v / d[i])

    def curve(f):
        x = math.log(f) if f > 0 else xs[0]
        if x <= xs[0]:
            y = ys[0]
        elif x >= xs[-1]:
            y = ys[-1]
        else:
            i = next(k for k in range(len(h)) if x <= xs[k + 1])
            t = (x - xs[i]) / h[i]
            y = ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h[i] * m[i]
                 + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h[i] * m[i + 1])
        return max(-30.0, min(12.0, y))

    half = size // 2
    mag = [curve(k * rate / size) * math.log(10) / 20 for k in range(half + 1)]
    cep = [v.real for v in fft(mag + mag[-2:0:-1], True)]
    cep = [cep[0]] + [2 * v for v in cep[1:half]] + [cep[half]] + [0.0] * (half - 1)
    spec = fft(cep)
    ir = [v.real for v in fft([math.exp(v.real) * complex(math.cos(v.imag), math.sin(v.imag)) for v in spec], True)[:taps]]
    fade = taps // 4
    for i in range(fade):
        ir[taps - fade + i] *= 0.5 + 0.5 * math.cos(math.pi * (i + 1) / fade)
    return ir


def builtin_ir():
    """Write this laptop's built-in filter to the runtime directory; its path,
    or None when there is none for this hardware."""
    points = core.builtin_curve()
    if not points:
        return None
    os.makedirs(core.runtime_dir(), mode=0o700, exist_ok=True)
    path = os.path.join(core.runtime_dir(), "linhimic-builtin.wav")
    write_float_wav(path, 48000, [min_phase(points)])
    return path


# -- the user's own try sound ----------------------------------------------
def import_try_sound(path):
    if os.path.getsize(path) > TRY_MAX_BYTES:
        raise ValueError("that file is larger than 50 MB")
    with open(path, "rb") as f:
        code, ch, rate, bits, _, size = wav_info(f)
        if code not in (1, 3) or not 1 <= ch <= 8 or not 8000 <= rate <= 384000 or bits not in (8, 16, 24, 32, 64):
            raise ValueError("that kind of WAV file cannot be played; save it as 16 bit PCM")
        seconds = size / (ch * bits / 8) / rate
        if not 0 < seconds <= TRY_MAX_SECONDS:
            raise ValueError(f"use a sound of up to 60 seconds (this one is {seconds:.0f} s)")
        f.seek(0)
        os.makedirs(core.config_dir(), mode=0o700, exist_ok=True)
        tmp = core.try_file() + ".new"
        with open(tmp, "wb") as out:
            out.write(f.read(TRY_MAX_BYTES))
    os.replace(tmp, core.try_file())


# -- built-in sounds, all made here ------------------------------------------
RATE = 48000


def _note(out, at, hz, secs, left, right, amp=0.18, soft=0.01, parts=(1, 0.35, 0.12)):
    """Add a soft-edged note to two channel lists."""
    start, n = int(at * RATE), int(secs * RATE)
    for i in range(min(n, len(out[0]) - start)):
        t = i / RATE
        env = min(1.0, t / soft) * math.exp(-3.5 * t / secs) * min(1.0, (n - i) / (0.02 * RATE))
        v = amp * env * sum(a * math.sin(2 * math.pi * hz * (k + 1) * t) for k, a in enumerate(parts))
        out[0][start + i] += v * left
        out[1][start + i] += v * right


def sample(profile):
    """A short stereo tune for this profile."""
    out = [[0.0] * (3 * RATE), [0.0] * (3 * RATE)]
    if profile == "Music":                      # a rolling major chord over a bass note
        _note(out, 0, 98, 2.6, 1, 1, 0.2)
        for i, hz in enumerate((392, 494, 587, 784, 587, 740, 880, 988)):
            _note(out, 0.22 * i, hz, 1.0, 1 - 0.1 * i, 0.3 + 0.1 * i)
    elif profile == "Movie":                    # a low swell, then shimmer on both sides
        _note(out, 0, 55, 2.8, 1, 1, 0.35, 0.8)
        _note(out, 0.3, 82.4, 2.5, 1, 1, 0.2, 0.7)
        for i, hz in enumerate((659, 831, 988, 1319)):
            _note(out, 1.0 + 0.18 * i, hz, 1.4, i % 2, 1 - i % 2, 0.12, 0.08)
    elif profile == "Communication":            # two friendly tones in the speech range
        for at, hz in ((0.0, 523), (0.25, 698), (1.1, 523), (1.35, 784)):
            _note(out, at, hz, 0.7, 0.8, 0.8, 0.22, 0.02, (1, 0.5, 0.25, 0.1))
    elif profile == "Gaming":                   # quick blips that jump from side to side
        for i, hz in enumerate((330, 440, 554, 659, 880, 1109, 1319)):
            _note(out, 0.11 * i, hz, 0.18, i % 2, 1 - i % 2, 0.2, 0.003, (1, 0, 0.33, 0, 0.2))
        _note(out, 1.0, 65, 1.0, 1, 1, 0.35)
        _note(out, 1.0, 1760, 1.2, 0.5, 1, 0.08)
    else:                                       # Smart: a calm chord
        for i, hz in enumerate((262, 330, 392, 523)):
            _note(out, 0.15 * i, hz, 2.2, 0.9, 0.9, 0.13, 0.05)
    return out


_SPEAKERS = [(-30, 0), (30, 1), (0, 2), (-150, 4), (150, 5), (-90, 6), (90, 7)]   # angle, channel


def moving(channels=2, secs=6.0):
    """A sound that travels left, front, right, back, left. With 8 channels it
    moves between the speakers; with 2 it is placed with a simple head model."""
    n, rnd = int(secs * RATE), random.Random(1)
    tone = [[0.0] * n, [0.0] * n]
    for i in range(int(secs / 0.3)):
        _note(tone, 0.3 * i, (440, 554, 659)[i % 3], 0.28, 1, 0, 0.25, 0.005, (1, 0.5, 0.3, 0.2, 0.15))
    mono = [v + rnd.uniform(-0.02, 0.02) * (i % int(0.3 * RATE) < 0.1 * RATE) for i, v in enumerate(tone[0])]
    out = [[0.0] * n for _ in range(channels)]
    ring = sorted(_SPEAKERS)
    low, gains, delays, muffle = 0.0, [], [0.0, 0.0], 0.0
    for i, v in enumerate(mono):
        if i % 64 == 0:
            az = -90 + 360 * i / n              # left, front, right, back and left again
            az = (az + 180) % 360 - 180
            if channels == 8:
                gains = [0.0] * 8
                for k, (a, ch) in enumerate(ring):
                    b, ch2 = ring[(k + 1) % len(ring)]
                    span, x = (b - a) % 360, (az - a) % 360
                    if x <= span:
                        gains[ch], gains[ch2] = math.cos(x / span * math.pi / 2), math.sin(x / span * math.pi / 2)
                        break
            else:
                side = math.sin(math.radians(az))
                gains = [math.sqrt((1 - 0.85 * side) / 2), math.sqrt((1 + 0.85 * side) / 2)]
                delays = [max(0.0, side) * 0.00065 * RATE, max(0.0, -side) * 0.00065 * RATE]
                muffle = max(0.0, -math.cos(math.radians(az)))
        if channels == 8:
            if i % 64 == 0:                     # a block at a time: this is slow in Python
                part = mono[i:i + 64]
                for ch, g in enumerate(gains):
                    if g:
                        out[ch][i:i + len(part)] = [x * g for x in part]
        else:
            low += 0.25 * (v - low)
            for c in range(2):
                p = i - delays[c]
                k = int(p)
                if 0 <= k < n - 1:
                    s = mono[k] + (mono[k + 1] - mono[k]) * (p - k)
                    out[c][i] = (s + (low - s) * 0.8 * muffle) * gains[c]
    return out


def pcm16(channels):
    n = len(channels)
    data = array.array("h", bytes(2 * n * len(channels[0])))
    for c, samples in enumerate(channels):
        if any(samples):
            data[c::n] = array.array("h", [32767 if x > 1 else -32767 if x < -1 else int(x * 32767) for x in samples])
    if sys.byteorder == "big":
        data.byteswap()
    return data.tobytes()
