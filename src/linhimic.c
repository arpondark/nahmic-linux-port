/*
 * Linhimic - audio enhancement engine for Linux.
 *
 * An independent implementation, written from scratch, of the kind of
 * processing chain Nahimic runs on Windows. It contains no Nahimic code.
 * Stage order and parameter values follow docs/FINDINGS.md:
 *
 *   input gain -> voice clarity -> upmix / virtual surround / reverb
 *   -> smart loudness -> bass -> treble -> 10-band EQ
 *   -> speaker correction (FIR) -> bass limiter -> look-ahead limiter
 *
 * The library exports four LADSPA plugins:
 *   linhimic_stereo  2 in, 2 out
 *   linhimic_71      8 in (FL FR FC LFE RL RR SL SR), 2 out
 *   linhimic_mic     1 in, 1 out
 *   linhimic_rear    8 in, 2 out: what Easy Surround plays behind you
 *
 * SPDX-License-Identifier: MIT
 */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if defined(__SSE__)
#include <xmmintrin.h>
#endif
#include "ladspa_abi.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define SUB 32 /* parameters are smoothed once per SUB samples */
#define EQ_BANDS 10

static inline double db2lin(double db) { return pow(10.0, db * 0.05); }
static inline double lin2db(double x) { return 20.0 * log10(x < 1e-9 ? 1e-9 : x); }
static inline double clampd(double x, double lo, double hi) { return x < lo ? lo : x > hi ? hi : x; }

/* Denormal numbers make decaying filters very slow, so flush them to zero
 * while we run and put the host's setting back afterwards. */
static inline unsigned long fp_enter(void)
{
#if defined(__SSE__)
    unsigned int old = _mm_getcsr();
    _mm_setcsr(old | 0x8040);
    return old;
#elif defined(__aarch64__)
    unsigned long old;
    __asm__ __volatile__("mrs %0, fpcr" : "=r"(old));
    __asm__ __volatile__("msr fpcr, %0" : : "r"(old | (1ul << 24)));
    return old;
#else
    return 0;
#endif
}
static inline void fp_leave(unsigned long old)
{
#if defined(__SSE__)
    _mm_setcsr((unsigned int)old);
#elif defined(__aarch64__)
    __asm__ __volatile__("msr fpcr, %0" : : "r"(old));
#else
    (void)old;
#endif
}

/* ------------------------------------------------------------------ */
/* Biquads                                                            */
/* ------------------------------------------------------------------ */

typedef struct { double b0, b1, b2, a1, a2; } Coef;
typedef struct { double z1, z2; } BqState;

static inline double bq(const Coef *c, BqState *s, double x)
{
    double y = c->b0 * x + s->z1;
    s->z1 = c->b1 * x - c->a1 * y + s->z2;
    s->z2 = c->b2 * x - c->a2 * y;
    return y;
}

static double safe_freq(double fs, double hz) { return clampd(hz, 5.0, fs * 0.45); }

/* Bell filter as a state-variable filter (Simper). Same response as the usual
 * peaking biquad, but its state stays valid while the gain moves, so sliders
 * and switches are silent. */
typedef struct { double a1, a2, a3, m; } Bell;

static Bell bell_q(double fs, double hz, double q, double db)
{
    double A = pow(10.0, db / 40.0), g = tan(M_PI * safe_freq(fs, hz) / fs), k = 1.0 / (q * A);
    Bell b;
    b.a1 = 1.0 / (1.0 + g * (g + k)); b.a2 = g * b.a1; b.a3 = g * b.a2;
    b.m = k * (A * A - 1.0);
    return b;
}
static Bell bell_oct(double fs, double hz, double oct, double db)
{
    double w = 2.0 * M_PI * safe_freq(fs, hz) / fs;
    double x = exp(0.5 * log(2.0) * oct * w / sin(w)); /* x - 1/x is 2 sinh; sinh() itself would need glibc 2.44 */
    return bell_q(fs, hz, 1.0 / (x - 1.0 / x), db);
}
static inline double bell(const Bell *b, BqState *s, double x)
{
    double v3 = x - s->z2, v1 = b->a1 * s->z1 + b->a2 * v3, v2 = s->z2 + b->a2 * s->z1 + b->a3 * v3;
    s->z1 = 2.0 * v1 - s->z1; s->z2 = 2.0 * v2 - s->z2;
    return x + b->m * v1;
}
/* A bell whose coefficients ramp linearly to a new target over one block. */
typedef struct { Bell c, d, t; int moving; } BellRamp;
static void ramp_to(BellRamp *r, Bell t, int n, int jump)
{
    r->t = t;
    if (jump) { r->c = t; r->moving = 0; return; }
    r->d.a1 = (t.a1 - r->c.a1) / n; r->d.a2 = (t.a2 - r->c.a2) / n;
    r->d.a3 = (t.a3 - r->c.a3) / n; r->d.m = (t.m - r->c.m) / n;
    r->moving = 1;
}
static inline void ramp_step(BellRamp *r)
{
    if (!r->moving) return;
    r->c.a1 += r->d.a1; r->c.a2 += r->d.a2; r->c.a3 += r->d.a3; r->c.m += r->d.m;
}
static inline void ramp_end(BellRamp *r) { if (r->moving) { r->c = r->t; r->moving = 0; } }
/* Gain in dB of a bell at hz. */
static double bell_db(double fs, double hz0, double q, double db, double hz)
{
    double A = pow(10.0, db / 40.0), t = tan(M_PI * safe_freq(fs, hz) / fs) / tan(M_PI * safe_freq(fs, hz0) / fs);
    double re = 1.0 - t * t, n = t * A / q, d = t / (A * q);
    return 10.0 * log10((re * re + n * n) / (re * re + d * d));
}
static Coef lowpass(double fs, double hz)
{
    double w = 2.0 * M_PI * safe_freq(fs, hz) / fs, c = cos(w), al = sin(w) / (2.0 * M_SQRT1_2), a0 = 1.0 + al;
    Coef k = { (1 - c) / 2 / a0, (1 - c) / a0, (1 - c) / 2 / a0, -2 * c / a0, (1 - al) / a0 };
    return k;
}
static Coef highpass(double fs, double hz)
{
    double w = 2.0 * M_PI * safe_freq(fs, hz) / fs, c = cos(w), al = sin(w) / (2.0 * M_SQRT1_2), a0 = 1.0 + al;
    Coef k = { (1 + c) / 2 / a0, -(1 + c) / a0, (1 + c) / 2 / a0, -2 * c / a0, (1 - al) / a0 };
    return k;
}
static Coef highshelf(double fs, double hz, double db)
{
    double A = pow(10.0, db / 40.0), w = 2.0 * M_PI * safe_freq(fs, hz) / fs, c = cos(w);
    double al = sin(w) / 2.0 * M_SQRT2, r = 2.0 * sqrt(A) * al, a0 = (A + 1) - (A - 1) * c + r;
    Coef k = { A * ((A + 1) + (A - 1) * c + r) / a0, -2 * A * ((A - 1) + (A + 1) * c) / a0,
               A * ((A + 1) + (A - 1) * c - r) / a0, 2 * ((A - 1) - (A + 1) * c) / a0,
               ((A + 1) - (A - 1) * c - r) / a0 };
    return k;
}
/* Linkwitz-Riley 4th order split: lo + hi has a flat magnitude. */
typedef struct { Coef lp, hp; } Lr4;
typedef struct { BqState l1, l2, h1, h2; } Lr4State;
static void lr4_init(Lr4 *x, double fs, double hz) { x->lp = lowpass(fs, hz); x->hp = highpass(fs, hz); }
static inline void lr4_run(const Lr4 *x, Lr4State *s, double in, double *lo, double *hi)
{
    *lo = bq(&x->lp, &s->l2, bq(&x->lp, &s->l1, in));
    *hi = bq(&x->hp, &s->h2, bq(&x->hp, &s->h1, in));
}

/* ------------------------------------------------------------------ */
/* FFT (radix-2, in place, split real/imaginary)                      */
/* ------------------------------------------------------------------ */

typedef struct { int n; float *c, *s; int *rev; } Fft;

static int fft_init(Fft *f, int n)
{
    int bits = 0;
    while ((1 << bits) < n) bits++;
    f->n = n;
    f->c = malloc(sizeof(float) * n / 2);
    f->s = malloc(sizeof(float) * n / 2);
    f->rev = malloc(sizeof(int) * n);
    if (!f->c || !f->s || !f->rev) return -1;
    for (int i = 0; i < n / 2; i++) {
        f->c[i] = (float)cos(2.0 * M_PI * i / n);
        f->s[i] = (float)sin(2.0 * M_PI * i / n);
    }
    for (int i = 0; i < n; i++) {
        int r = 0;
        for (int b = 0; b < bits; b++) if (i & (1 << b)) r |= 1 << (bits - 1 - b);
        f->rev[i] = r;
    }
    return 0;
}
static void fft_free(Fft *f) { free(f->c); free(f->s); free(f->rev); }

static void fft_run(const Fft *f, float *re, float *im, int inverse)
{
    int n = f->n;
    for (int i = 0; i < n; i++) {
        int j = f->rev[i];
        if (j > i) {
            float t = re[i]; re[i] = re[j]; re[j] = t;
            t = im[i]; im[i] = im[j]; im[j] = t;
        }
    }
    for (int len = 2; len <= n; len <<= 1) {
        int half = len >> 1, step = n / len;
        for (int i = 0; i < n; i += len)
            for (int k = 0; k < half; k++) {
                float wr = f->c[k * step], wi = inverse ? f->s[k * step] : -f->s[k * step];
                float xr = re[i + k + half], xi = im[i + k + half];
                float tr = xr * wr - xi * wi, ti = xr * wi + xi * wr;
                re[i + k + half] = re[i + k] - tr; im[i + k + half] = im[i + k] - ti;
                re[i + k] += tr; im[i + k] += ti;
            }
    }
    if (inverse) {
        float g = 1.0f / n;
        for (int i = 0; i < n; i++) { re[i] *= g; im[i] *= g; }
    }
}

/* ------------------------------------------------------------------ */
/* Speaker correction: FIR convolution with no added latency.         */
/* The first CONV_B taps run directly, the rest in FFT partitions.    */
/* ------------------------------------------------------------------ */

#define CONV_B 256
#define CONV_N (2 * CONV_B)
#define CONV_MAX_TAPS 65536 /* over a second at 48 kHz */

typedef struct {
    int parts, pos, head;             /* parts = FFT partitions after the direct one */
    float direct[CONV_B];             /* reversed first partition */
    float hist[CONV_N];               /* recent input, written twice for a linear read */
    float in[CONV_N];                 /* previous + current block */
    float out[CONV_B];                /* FFT result being played */
    float *hr, *hi, *xr, *xi;
    float wr[CONV_N], wi[CONV_N], ar[CONV_N], ai[CONV_N];
} Conv;

static int conv_init(Conv *c, const Fft *f, const float *h, int taps)
{
    memset(c, 0, sizeof *c);
    for (int i = 0; i < CONV_B; i++) c->direct[CONV_B - 1 - i] = i < taps ? h[i] : 0.0f;
    c->parts = taps > CONV_B ? (taps - 1) / CONV_B : 0;
    if (!c->parts) return 0;
    size_t sz = sizeof(float) * CONV_N * c->parts;
    c->hr = calloc(1, sz); c->hi = calloc(1, sz); c->xr = calloc(1, sz); c->xi = calloc(1, sz);
    if (!c->hr || !c->hi || !c->xr || !c->xi) return -1;
    for (int p = 0; p < c->parts; p++) {
        float *r = c->hr + p * CONV_N, *i = c->hi + p * CONV_N;
        for (int k = 0; k < CONV_B; k++) {
            int t = (p + 1) * CONV_B + k;
            r[k] = t < taps ? h[t] : 0.0f;
        }
        fft_run(f, r, i, 0);
    }
    return 0;
}
static void conv_free(Conv *c) { free(c->hr); free(c->hi); free(c->xr); free(c->xi); }

static inline float conv_run(Conv *c, const Fft *f, float x)
{
    int p = c->pos;
    c->hist[p] = c->hist[p + CONV_B] = x;
    const float *hs = c->hist + p + 1; /* oldest .. newest */
    float acc = 0.0f;
    if (p == CONV_B - 1) hs = c->hist;
    for (int i = 0; i < CONV_B; i++) acc += hs[i] * c->direct[i];
    if (c->parts) {
        acc += c->out[p];
        c->in[CONV_B + p] = x;
    }
    if (++c->pos == CONV_B) {
        c->pos = 0;
        if (c->parts) {
            float *xr = c->xr + c->head * CONV_N, *xi = c->xi + c->head * CONV_N;
            memcpy(xr, c->in, sizeof(float) * CONV_N);
            memset(xi, 0, sizeof(float) * CONV_N);
            fft_run(f, xr, xi, 0);
            memset(c->ar, 0, sizeof c->ar); memset(c->ai, 0, sizeof c->ai);
            for (int q = 0; q < c->parts; q++) {
                int s = (c->head - q + c->parts) % c->parts;
                const float *a = c->xr + s * CONV_N, *b = c->xi + s * CONV_N;
                const float *u = c->hr + q * CONV_N, *v = c->hi + q * CONV_N;
                for (int k = 0; k < CONV_N; k++) {
                    c->ar[k] += a[k] * u[k] - b[k] * v[k];
                    c->ai[k] += a[k] * v[k] + b[k] * u[k];
                }
            }
            fft_run(f, c->ar, c->ai, 1);
            memcpy(c->out, c->ar + CONV_B, sizeof(float) * CONV_B);
            memcpy(c->in, c->in + CONV_B, sizeof(float) * CONV_B);
            c->head = (c->head + 1) % c->parts;
        }
    }
    return acc;
}

/* ---- WAV impulse response loader ---- */

static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }
static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | p[1] << 8); }

/* Resample an impulse response with a windowed sinc; returns the new length. */
static int resample_ir(const float *in, int n, double from, double to, float *out, int max)
{
    double r = to / from, cut = r < 1.0 ? r : 1.0;
    int m = (int)ceil(n * r);
    if (m > max) m = max;
    for (int i = 0; i < m; i++) {
        double t = i / r, acc = 0.0, half = 32.0 / cut;
        int a = (int)ceil(t - half), b = (int)floor(t + half);
        for (int k = a < 0 ? 0 : a; k <= b && k < n; k++) {
            double d = t - k, x = M_PI * d * cut;
            double s = fabs(x) < 1e-9 ? 1.0 : sin(x) / x;
            acc += in[k] * s * (0.5 + 0.5 * cos(M_PI * d / half)) * cut;
        }
        out[i] = (float)(acc / r);
    }
    return m;
}

/* Loads a mono or stereo WAV (16/24/32-bit PCM or 32-bit float).
 * Returns the tap count, or 0 when there is no usable file. */
static int load_ir(const char *path, double fs, float *l, float *r)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    int taps = 0, ch = 0, bits = 0, fmt = 0;
    double rate = 0;
    uint8_t h[12], *data = NULL;
    uint32_t bytes = 0;
    if (fread(h, 1, 12, f) != 12 || memcmp(h, "RIFF", 4) || memcmp(h + 8, "WAVE", 4)) goto done;
    for (;;) {
        uint8_t ck[8];
        if (fread(ck, 1, 8, f) != 8) break;
        uint32_t len = rd32(ck + 4);
        if (!memcmp(ck, "fmt ", 4) && len >= 16 && len <= 64) {
            uint8_t b[64];
            if (fread(b, 1, len, f) != len) goto done;
            fmt = rd16(b); ch = rd16(b + 2); rate = rd32(b + 4); bits = rd16(b + 14);
            if (fmt == 0xFFFE && len >= 26) fmt = rd16(b + 24);
        } else if (!memcmp(ck, "data", 4)) {
            uint32_t want = len > CONV_MAX_TAPS * 8u ? CONV_MAX_TAPS * 8u : len;
            data = malloc(want ? want : 1);
            if (!data) goto done;
            bytes = (uint32_t)fread(data, 1, want, f);
            break;
        } else if (fseek(f, (long)(len + (len & 1)), SEEK_CUR)) break;
    }
    int ok = (fmt == 1 && (bits == 16 || bits == 24 || bits == 32)) || (fmt == 3 && bits == 32);
    if (!data || !ok || ch < 1 || ch > 2 || rate < 8000 || rate > 384000) goto done;
    int bps = bits / 8, n = (int)(bytes / (uint32_t)(bps * ch));
    if (n > CONV_MAX_TAPS) n = CONV_MAX_TAPS;
    float *tmp = malloc(sizeof(float) * (n + 1));
    if (!tmp) goto done;
    for (int c = 0; c < 2; c++) {
        float *dst = c ? r : l;
        for (int i = 0; i < n; i++) {
            const uint8_t *p = data + (size_t)(i * ch + (ch == 2 ? c : 0)) * bps;
            float v;
            if (fmt == 3) { uint32_t u = rd32(p); memcpy(&v, &u, 4); }
            else if (bits == 16) v = (int16_t)rd16(p) / 32768.0f;
            else if (bits == 24) v = (int32_t)((uint32_t)p[0] << 8 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 24) / 2147483648.0f;
            else v = (int32_t)rd32(p) / 2147483648.0f;
            tmp[i] = isfinite(v) ? (float)clampd(v, -16.0, 16.0) : 0.0f;
        }
        if (fabs(rate - fs) < 1.0) { memcpy(dst, tmp, sizeof(float) * n); taps = n; }
        else taps = resample_ir(tmp, n, rate, fs, dst, CONV_MAX_TAPS);
    }
    free(tmp);
done:
    free(data);
    fclose(f);
    return taps;
}

static int correction_path(char *buf, size_t n)
{
    const char *e = getenv("LINHIMIC_IR"), *x = getenv("XDG_CONFIG_HOME"), *h = getenv("HOME");
    int k;
    if (e && *e) k = snprintf(buf, n, "%s", e);
    else if (x && *x) k = snprintf(buf, n, "%s/linhimic/correction.wav", x);
    else if (h && *h) k = snprintf(buf, n, "%s/.config/linhimic/correction.wav", h);
    else return -1;
    return k > 0 && (size_t)k < n ? 0 : -1;
}

/* ------------------------------------------------------------------ */
/* Look-ahead limiter: output never exceeds the ceiling.              */
/* ------------------------------------------------------------------ */

typedef struct {
    int n, w;                        /* window length, write index */
    float *dl, *dr, *g, *box;        /* audio delay, wanted gain, smoothing window */
    int *dq, dh, dt;                 /* monotonic queue for the sliding minimum */
    long long t;
    double env, sum, rel;
    double slow, slow_att, slow_rel; /* slow gain riding, in dB */
} Limiter;

static int lim_init(Limiter *l, double fs)
{
    memset(l, 0, sizeof *l);
    l->n = (int)(0.0025 * fs) + 1;                 /* Limiter2AttackShortSec */
    l->dl = calloc(l->n, sizeof(float)); l->dr = calloc(l->n, sizeof(float));
    l->g = calloc(l->n, sizeof(float)); l->box = calloc(l->n, sizeof(float));
    l->dq = calloc(l->n + 1, sizeof(int));
    if (!l->dl || !l->dr || !l->g || !l->box || !l->dq) return -1;
    for (int i = 0; i < l->n; i++) l->g[i] = l->box[i] = 1.0f;
    l->env = 1.0; l->sum = l->n;
    l->rel = 1.0 - exp(-1.0 / (0.1 * fs));         /* Limiter2ReleaseMidSec */
    l->slow_att = 1.0 - exp(-SUB / (0.5 * fs));    /* Limiter2AttackLongSec */
    l->slow_rel = 1.0 - exp(-SUB / (2.0 * fs));    /* Limiter2ReleaseLongSec */
    return 0;
}
static void lim_free(Limiter *l) { free(l->dl); free(l->dr); free(l->g); free(l->box); free(l->dq); }

static inline void lim_run(Limiter *l, double *x, double *y, double ceil_)
{
    int n = l->n, w = l->w, q = n + 1;
    double pk = fmax(fabs(*x), fabs(*y));
    float want = pk > ceil_ ? (float)(ceil_ / pk) : 1.0f;
    int oldest = (w + 1) % n;                       /* leaves the window next sample */
    l->g[w] = want;
    while (l->dh != l->dt && l->g[l->dq[(l->dt + q - 1) % q]] >= want) l->dt = (l->dt + q - 1) % q;
    l->dq[l->dt] = w; l->dt = (l->dt + 1) % q;
    double hold = l->g[l->dq[l->dh]];
    if (l->dq[l->dh] == oldest) l->dh = (l->dh + 1) % q;
    if (hold < l->env) l->env = hold; else l->env += (hold - l->env) * l->rel;
    l->sum += l->env - l->box[w];
    l->box[w] = (float)l->env;
    double gain = l->sum / n;
    l->dl[w] = (float)*x; l->dr[w] = (float)*y;
    *x = clampd(l->dl[oldest] * gain, -ceil_, ceil_);
    *y = clampd(l->dr[oldest] * gain, -ceil_, ceil_);
    if (oldest == 0) {                              /* cancel rounding drift */
        double s = 0; for (int i = 0; i < n; i++) s += l->box[i];
        l->sum = s;
    }
    l->w = oldest;
}

/* ------------------------------------------------------------------ */
/* Virtual surround                                                   */
/* ------------------------------------------------------------------ */

#define DLY 4096 /* power of two, holds the longest delay at 96 kHz */
typedef struct { float b[DLY]; int w; } Delay;
static inline void dly_put(Delay *d, double x) { d->w = (d->w + 1) & (DLY - 1); d->b[d->w] = (float)x; }
static inline double dly_get(const Delay *d, int n) { return d->b[(d->w - n) & (DLY - 1)]; }

/* The five surround types: our spherical head model with another head size,
 * other places for the virtual speakers and another level around you. Type 1
 * is the standard one. Angles are degrees from straight ahead. */
typedef struct { double radius, front, side, rear, side_db, rear_db, around; } Head;
static const Head HEADS[5] = {
    { 0.0875, 30,  90, 150, -1.0, -5.0, 1.00 },    /* standard */
    { 0.0875, 55, 100, 135, -1.0, -4.0, 1.25 },    /* wide */
    { 0.0700, 18,  70, 165,  0.0, -2.0, 0.75 },    /* close and focused */
    { 0.1100, 42, 115, 125, -3.0, -9.0, 1.40 },    /* large room */
    { 0.0950, 75,  90, 155,  0.0, -2.0, 1.10 },    /* extra wide front */
};

/* One virtual speaker: a spherical head model gives each ear its own arrival
 * time and shadowing (Brown & Duda 1998), and a shelf darkens rear sources.
 * Two sets of filters read the same delay line, so that a change of type can
 * fade from one to the other. */
typedef struct { int itd; double b0, b1, a1, z, gain; Coef tone; BqState ts; } Ear;
typedef struct { Delay d; Ear ear[2][2]; } Speaker;

static void spk_set(Speaker *s, int slot, double fs, double radius, double az_deg, double tone_db, double gain)
{
    const double a = radius, c = 343.0, beta = 2.0 * c / a, K = 2.0 * fs;
    for (int e = 0; e < 2; e++) {                   /* az > 0 is right; e: 0 left, 1 right */
        Ear *x = &s->ear[slot][e];
        double inc = fabs(az_deg - (e ? 90.0 : -90.0));
        if (inc > 180.0) inc = 360.0 - inc;
        double th = inc * M_PI / 180.0;
        double t = th < M_PI / 2 ? -a / c * cos(th) : a / c * (th - M_PI / 2);
        double al = 1.05 + 0.95 * cos(inc / 150.0 * M_PI);
        x->itd = (int)lrint((t + a / c) * fs);
        x->b0 = (al * K + beta) / (K + beta);
        x->b1 = (beta - al * K) / (K + beta);
        x->a1 = (beta - K) / (K + beta);
        x->z = 0; x->ts.z1 = x->ts.z2 = 0;
        x->tone = highshelf(fs, 5000.0, tone_db);
        x->gain = gain;
    }
}
static inline double ear_run(const Delay *d, Ear *x)
{
    double v = dly_get(d, x->itd), y = x->b0 * v + x->z;
    x->z = x->b1 * v - x->a1 * y;
    return bq(&x->tone, &x->ts, y) * x->gain;
}
/* fade: 0 plays slot only, towards 1 the other slot takes over */
static inline void spk_run(Speaker *s, double x, double *l, double *r, int slot, double fade)
{
    dly_put(&s->d, x * 0.72);
    for (int e = 0; e < 2; e++) {
        double y = ear_run(&s->d, &s->ear[slot][e]);
        if (fade > 0) y += (ear_run(&s->d, &s->ear[!slot][e]) - y) * fade;
        if (e) *r += y; else *l += y;
    }
}

enum { SP_FL, SP_FR, SP_SL, SP_SR, SP_RL, SP_RR, SP_N };

typedef struct {
    Lr4 split; Lr4State ss[8];
    Speaker sp[SP_N];
    double fs, fade;                        /* crossfade between surround types */
    int type, slot, fading;
    double pll, prr, plr, kc, ka, cov;     /* centre / ambience extraction */
    Delay amb[2];
    int ad[4];
    /* room */
    Delay fdn[4]; int fd[4]; double fg[4], flp[4], damp; Delay pre; int pred;
    /* cross-talk cancellation for loudspeakers */
    double xl[8], xr[8]; int xw, xd; double xhl, xhr, xll, xlr, xh, xlc;
} Spatial;

static void spatial_type(Spatial *s, int type, int jump)
{
    if (s->fading || (type == s->type && !jump)) return;   /* a later change waits for this fade */
    int slot = jump ? s->slot : !s->slot;
    const Head *h = &HEADS[type];
    for (int i = 0; i < SP_N; i++) {
        double az = i < SP_SL ? h->front : i < SP_RL ? h->side : h->rear;
        spk_set(&s->sp[i], slot, s->fs, h->radius, i & 1 ? az : -az,
                i < SP_SL ? 0.0 : i < SP_RL ? h->side_db : h->rear_db, i < SP_SL ? 1.0 : h->around);
    }
    s->type = type;
    if (!jump) { s->fading = 1; s->fade = 0; }
}

static void spatial_init(Spatial *s, double fs)
{
    static const double fms[4] = { 23.1, 29.3, 34.7, 41.9 };
    static const double ams[4] = { 11.0, 13.7, 19.0, 23.3 };
    lr4_init(&s->split, fs, 177.0);                 /* LowFreqExtractFreqHz */
    s->fs = fs;
    spatial_type(s, 0, 1);
    s->cov = 1.0 - exp(-1.0 / (0.05 * fs));         /* Ambient/CenterExtractSmoothSec */
    for (int i = 0; i < 4; i++) {
        s->ad[i] = (int)clampd(ams[i] * 1e-3 * fs, 1, DLY - 1);
        s->fd[i] = (int)clampd(fms[i] * 1e-3 * fs, 1, DLY - 1);
        s->fg[i] = pow(10.0, -3.0 * s->fd[i] / fs / 0.35);
    }
    s->damp = 1.0 - exp(-2.0 * M_PI * 5000.0 / fs);
    s->pred = (int)clampd(0.008 * fs, 1, DLY - 1);
    s->xd = (int)clampd(lrint(68e-6 * fs), 1, 7);
    s->xh = 1.0 - exp(-2.0 * M_PI * 250.0 / fs);
    s->xlc = 1.0 - exp(-2.0 * M_PI * 5000.0 / fs);
}

typedef struct { double upmix, amount, reverb, phones; } SpatialPar;

/* in: FL FR FC LFE RL RR SL SR (2-channel input only uses the first two) */
static inline void spatial_run(Spatial *s, const double *in, int nin, const SpatialPar *p, double *ol, double *or_)
{
    double lo[8], hi[8], bl, br, fl, fr, fc, sl, sr, rl, rr;
    for (int c = 0; c < nin; c++) lr4_run(&s->split, &s->ss[c], in[c], &lo[c], &hi[c]);

    if (nin == 2) {
        double L = hi[0], R = hi[1], M = 0.5 * (L + R);
        s->pll += (L * L - s->pll) * s->cov;
        s->prr += (R * R - s->prr) * s->cov;
        s->plr += (L * R - s->plr) * s->cov;
        double sim = 2.0 * s->plr / (s->pll + s->prr + 1e-12);
        s->kc = sim > 0 ? sim : 0; s->ka = 1.0 - fabs(sim);
        double kc = s->kc * p->upmix, ka = s->ka * p->upmix * p->amount;
        fc = kc * M; fl = L - fc; fr = R - fc;
        dly_put(&s->amb[0], fl * ka); dly_put(&s->amb[1], fr * ka);
        sl = 0.55 * dly_get(&s->amb[0], s->ad[0]); sr = 0.55 * dly_get(&s->amb[1], s->ad[1]);
        rl = 0.45 * dly_get(&s->amb[0], s->ad[2]); rr = 0.45 * dly_get(&s->amb[1], s->ad[3]);
        bl = lo[0]; br = lo[1];
    } else {
        fl = hi[0]; fr = hi[1]; fc = hi[2] * M_SQRT1_2;
        rl = hi[4] * p->amount; rr = hi[5] * p->amount; sl = hi[6] * p->amount; sr = hi[7] * p->amount;
        double mono = M_SQRT1_2 * (lo[2] + lo[3] + hi[3]);
        bl = lo[0] + mono + M_SQRT1_2 * (lo[4] + lo[6]);
        br = lo[1] + mono + M_SQRT1_2 * (lo[5] + lo[7]);
    }

    /* loudspeakers: surround channels only, front stays untouched */
    double hl = 0, hr = 0, sul = 0, sur = 0;
    int k = s->slot;
    double f = s->fading ? s->fade : 0.0;
    spk_run(&s->sp[SP_SL], sl, &sul, &sur, k, f); spk_run(&s->sp[SP_SR], sr, &sul, &sur, k, f);
    spk_run(&s->sp[SP_RL], rl, &sul, &sur, k, f); spk_run(&s->sp[SP_RR], rr, &sul, &sur, k, f);
    spk_run(&s->sp[SP_FL], fl, &hl, &hr, k, f); spk_run(&s->sp[SP_FR], fr, &hl, &hr, k, f);
    if (s->fading && (s->fade += 1.0 / (0.05 * s->fs)) >= 1.0) { s->slot = !k; s->fading = 0; }
    hl += sul + fc; hr += sur + fc;

    int xr = (s->xw - s->xd) & 7;
    s->xll += (s->xr[xr] - s->xll) * s->xlc; s->xhl += (s->xll - s->xhl) * s->xh;
    s->xlr += (s->xl[xr] - s->xlr) * s->xlc; s->xhr += (s->xlr - s->xhr) * s->xh;
    double yl = sul - 0.7 * (s->xll - s->xhl), yr = sur - 0.7 * (s->xlr - s->xhr);
    s->xl[s->xw] = yl; s->xr[s->xw] = yr; s->xw = (s->xw + 1) & 7;

    /* a small room gives headphone sources a distance */
    dly_put(&s->pre, 0.5 * (fl + fr + sl + sr + rl + rr) + fc);
    double v = dly_get(&s->pre, s->pred), o[4];
    for (int i = 0; i < 4; i++) {
        double t = dly_get(&s->fdn[i], s->fd[i] - 1) * s->fg[i];
        s->flp[i] += (t - s->flp[i]) * s->damp; o[i] = s->flp[i];
    }
    double a = o[0] + o[1], b = o[0] - o[1], c = o[2] + o[3], d = o[2] - o[3];
    dly_put(&s->fdn[0], v + 0.5 * (a + c)); dly_put(&s->fdn[1], v + 0.5 * (b + d));
    dly_put(&s->fdn[2], v + 0.5 * (a - c)); dly_put(&s->fdn[3], v + 0.5 * (b - d));
    double wl = (o[0] - o[2]) * p->reverb, wr = (o[1] - o[3]) * p->reverb;

    double h = p->phones;
    *ol = bl + h * (hl + wl) + (1 - h) * (fl + fc + 0.7 * yl + 0.5 * wl);
    *or_ = br + h * (hr + wr) + (1 - h) * (fr + fc + 0.7 * yr + 0.5 * wr);
}

/* Plain fold-down used when surround is off (ITU coefficients). */
static inline void downmix(const double *in, int nin, double *l, double *r)
{
    if (nin == 2) { *l = in[0]; *r = in[1]; return; }
    double c = M_SQRT1_2 * (in[2] + in[3]);
    *l = in[0] + c + M_SQRT1_2 * (in[4] + in[6]);
    *r = in[1] + c + M_SQRT1_2 * (in[5] + in[7]);
}

/* ------------------------------------------------------------------ */
/* Render plugin                                                      */
/* ------------------------------------------------------------------ */

enum {
    C_POWER, C_INGAIN, C_EQ_ON, C_EQ0, C_EQ_LAST = C_EQ0 + EQ_BANDS - 1,
    C_BASS_ON, C_BASS_DB, C_BASS_HZ, C_TREBLE_ON, C_TREBLE_DB, C_VOICE_ON, C_VOICE_DB,
    C_LOUD_ON, C_LOUD_LEVEL, C_SURR_ON, C_SURR_PHONES, C_SURR_AMOUNT, C_UPMIX,
    C_REVERB_ON, C_REVERB_DB, C_CORR_ON, C_BOOST_DB, C_SURR_TYPE, C_NIGHT, C_REAR_OUT, C_FRONT_DB, C_COUNT
};

typedef struct { const char *name; float def, min, max; char kind; } Ctl; /* kind: t toggle, f float */
static const Ctl CTL[C_COUNT] = {
    [C_POWER] = { "Power", 1, 0, 1, 't' },
    [C_INGAIN] = { "Input Gain", 0, -36, 12, 'f' },
    [C_EQ_ON] = { "EQ On", 0, 0, 1, 't' },
    [C_EQ0 + 0] = { "EQ 31", 0, -12, 12, 'f' }, [C_EQ0 + 1] = { "EQ 62", 0, -12, 12, 'f' },
    [C_EQ0 + 2] = { "EQ 125", 0, -12, 12, 'f' }, [C_EQ0 + 3] = { "EQ 250", 0, -12, 12, 'f' },
    [C_EQ0 + 4] = { "EQ 500", 0, -12, 12, 'f' }, [C_EQ0 + 5] = { "EQ 1k", 0, -12, 12, 'f' },
    [C_EQ0 + 6] = { "EQ 2k", 0, -12, 12, 'f' }, [C_EQ0 + 7] = { "EQ 4k", 0, -12, 12, 'f' },
    [C_EQ0 + 8] = { "EQ 8k", 0, -12, 12, 'f' }, [C_EQ0 + 9] = { "EQ 16k", 0, -12, 12, 'f' },
    [C_BASS_ON] = { "Bass On", 0, 0, 1, 't' },
    [C_BASS_DB] = { "Bass Gain", 0, -12, 12, 'f' },
    [C_BASS_HZ] = { "Bass Frequency", 80, 20, 500, 'f' },
    [C_TREBLE_ON] = { "Treble On", 0, 0, 1, 't' },
    [C_TREBLE_DB] = { "Treble Gain", 0, -12, 12, 'f' },
    [C_VOICE_ON] = { "Voice On", 0, 0, 1, 't' },
    [C_VOICE_DB] = { "Voice Gain", 0, -12, 12, 'f' },
    [C_LOUD_ON] = { "Loudness On", 0, 0, 1, 't' },
    [C_LOUD_LEVEL] = { "Loudness Level", 1, 0, 1, 'f' },
    [C_SURR_ON] = { "Surround On", 0, 0, 1, 't' },
    [C_SURR_PHONES] = { "Surround Headphones", 1, 0, 1, 't' },
    [C_SURR_AMOUNT] = { "Surround Amount", 1, 0, 1, 'f' },
    [C_UPMIX] = { "Upmix On", 1, 0, 1, 't' },
    [C_REVERB_ON] = { "Reverb On", 1, 0, 1, 't' },
    [C_REVERB_DB] = { "Reverb Gain", 0, -36, 12, 'f' },
    [C_CORR_ON] = { "Correction On", 0, 0, 1, 't' },
    [C_BOOST_DB] = { "Volume Boost", 0, 0, 6, 'f' },
    [C_SURR_TYPE] = { "Surround Type", 1, 1, 5, 'f' },
    [C_NIGHT] = { "Night On", 0, 0, 1, 't' },
    [C_REAR_OUT] = { "Rear Out", 0, 0, 1, 't' },     /* rear channels are played elsewhere */
    [C_FRONT_DB] = { "Front Gain", 0, -12, 0, 'f' },
};
static const double EQ_HZ[EQ_BANDS] = { 31.25, 62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000 };

#define EQ_Q 1.41421356
#define VOICE_LO 500.0
#define VOICE_HI 4000.0
#define TREBLE_HZ 8000.0
#define BAND_OCT 0.707
#define LOUD_XO 200.0
#define LOUD_THR -36.0
#define LOUD_REF -12.0
#define LOUD_RATE 0.5
#define CEILING 0.9661 /* -0.3 dBFS */
#define NIGHT_REF -24.0
#define NIGHT_RATE 0.75
#define NIGHT_CEILING 0.355 /* -9 dBFS: even a sudden bang stays low */

typedef struct {
    double fs; int nin;
    const float *in[8]; float *out[2]; const float *ctl[C_COUNT];
    int started, warm;                       /* warm: samples surround has been fed while silent */

    double smooth;                           /* per-SUB smoothing coefficient */
    double v[C_COUNT];                       /* smoothed effective values */
    double eq_want[EQ_BANDS], eq_solved[EQ_BANDS], eq_now[EQ_BANDS];
    BellRamp eqc[EQ_BANDS], bassc, trebc, voicec;
    double last_bass_db, last_bass_hz, last_treb, last_voice, last_eq[EQ_BANDS];
    BqState eqs[2][EQ_BANDS], basss[2], trebs[2], voices[2];

    Lr4 lxo; Lr4State lxs[2];
    double lenv[2], lgain[2], latt, lrel[2];

    Spatial *sp;
    Fft fft; Conv *conv[2]; int have_corr;

    Lr4 bxo; Lr4State bxs[2]; double benv, batt, brel;
    Limiter lim;
    float *dry[2]; int dw;
    double wet;
} Render;

/* Neighbouring EQ bands overlap. Solve for band gains whose combined response
 * equals the slider values at every band centre. */
static void eq_solve(double fs, const double *want, double *g)
{
    memcpy(g, want, sizeof(double) * EQ_BANDS);
    for (int it = 0; it < 12; it++) {
        double err[EQ_BANDS];
        for (int b = 0; b < EQ_BANDS; b++) {
            double r = 0;
            for (int j = 0; j < EQ_BANDS; j++) r += bell_db(fs, EQ_HZ[j], EQ_Q, g[j], EQ_HZ[b]);
            err[b] = want[b] - r;
        }
        for (int b = 0; b < EQ_BANDS; b++) g[b] = clampd(g[b] + 0.7 * err[b], -24.0, 24.0);
    }
}

static void render_cleanup(LADSPA_Handle h);

static LADSPA_Handle render_new(unsigned long rate, int nin)
{
    Render *p = calloc(1, sizeof *p);
    if (!p) return NULL;
    double fs = p->fs = rate; p->nin = nin;
    p->smooth = 1.0 - exp(-SUB / (0.02 * fs));
    p->sp = calloc(1, sizeof *p->sp);
    if (!p->sp || lim_init(&p->lim, fs) || fft_init(&p->fft, CONV_N)) goto fail;
    for (int c = 0; c < 2; c++) if (!(p->dry[c] = calloc(p->lim.n, sizeof(float)))) goto fail;
    spatial_init(p->sp, fs);
    lr4_init(&p->lxo, fs, LOUD_XO);
    p->latt = 1.0 - exp(-1.0 / (0.010 * fs));
    p->lrel[0] = 1.0 - exp(-1.0 / (0.15 * fs));    /* Compressor1ReleaseSec */
    p->lrel[1] = 1.0 - exp(-1.0 / (0.05 * fs));    /* Compressor2ReleaseSec */
    lr4_init(&p->bxo, fs, 250.0);                  /* Limiter1FreqHz */
    p->batt = 1.0 - exp(-1.0 / (0.0025 * fs));
    p->brel = 1.0 - exp(-1.0 / (0.1 * fs));        /* Limiter1ReleaseSec */

    char path[4096];
    float *l = calloc(CONV_MAX_TAPS, sizeof(float)), *r = calloc(CONV_MAX_TAPS, sizeof(float));
    int taps = l && r && !correction_path(path, sizeof path) ? load_ir(path, fs, l, r) : 0;
    if (taps > 0) {
        int bad = 0;
        for (int c = 0; c < 2; c++) {
            p->conv[c] = malloc(sizeof(Conv));
            if (!p->conv[c]) { bad = 1; break; }
            if (conv_init(p->conv[c], &p->fft, c ? r : l, taps)) bad = 1;
        }
        p->have_corr = !bad;
    }
    free(l); free(r);
    return p;
fail:
    render_cleanup(p);
    return NULL;
}
static LADSPA_Handle render2_new(const LADSPA_Descriptor *d, unsigned long r) { (void)d; return render_new(r, 2); }
static LADSPA_Handle render8_new(const LADSPA_Descriptor *d, unsigned long r) { (void)d; return render_new(r, 8); }

static void render_cleanup(LADSPA_Handle h)
{
    Render *p = h;
    lim_free(&p->lim); fft_free(&p->fft);
    for (int c = 0; c < 2; c++) {
        free(p->dry[c]);
        if (p->conv[c]) { conv_free(p->conv[c]); free(p->conv[c]); }
    }
    free(p->sp); free(p);
}

static void render_connect(LADSPA_Handle h, unsigned long port, LADSPA_Data *d)
{
    Render *p = h; unsigned long n = (unsigned long)p->nin;
    if (port < n) p->in[port] = d;
    else if (port < n + 2) p->out[port - n] = d;
    else if (port < n + 2 + C_COUNT) p->ctl[port - n - 2] = d;
}

static double ctl_get(const Render *p, int i)
{
    float v = p->ctl[i] ? *p->ctl[i] : CTL[i].def;
    if (!isfinite(v)) v = CTL[i].def;
    v = (float)clampd(v, CTL[i].min, CTL[i].max);
    return CTL[i].kind == 't' ? (v >= 0.5f) : v;
}

static void render_params(Render *p, int n)
{
    double t[C_COUNT], want[EQ_BANDS];
    int first = !p->started, changed = first;
    for (int i = 0; i < C_COUNT; i++) t[i] = ctl_get(p, i);
    /* "off" is a 0 dB target, so switching an effect fades instead of clicking */
    if (!t[C_BASS_ON]) t[C_BASS_DB] = 0;
    if (!t[C_TREBLE_ON]) t[C_TREBLE_DB] = 0;
    if (!t[C_VOICE_ON]) t[C_VOICE_DB] = 0;
    if (!t[C_LOUD_ON]) t[C_LOUD_LEVEL] = t[C_NIGHT] = 0;
    if (!p->have_corr) t[C_CORR_ON] = 0;
    t[C_REVERB_DB] = t[C_REVERB_ON] ? 0.57 * db2lin(t[C_REVERB_DB]) * t[C_SURR_AMOUNT] : 0;
    /* feed surround silently for 60 ms first, so its delays hold current audio */
    if (!t[C_SURR_ON] && p->v[C_SURR_ON] <= 0) p->warm = 0;
    else if (t[C_SURR_ON] && !first && p->warm < 0.06 * p->fs) { p->warm += n; t[C_SURR_ON] = 0; }
    for (int b = 0; b < EQ_BANDS; b++) {
        want[b] = t[C_EQ_ON] ? t[C_EQ0 + b] : 0;
        if (want[b] != p->eq_want[b]) changed = 1;
    }
    if (changed) { memcpy(p->eq_want, want, sizeof want); eq_solve(p->fs, want, p->eq_solved); }

    spatial_type(p->sp, (int)lrint(t[C_SURR_TYPE]) - 1, first);
    double k = first ? 1.0 : p->smooth;
    for (int i = 0; i < C_COUNT; i++) {
        p->v[i] += (t[i] - p->v[i]) * k;
        if (fabs(t[i] - p->v[i]) < 1e-5) p->v[i] = t[i];
    }
    for (int b = 0; b < EQ_BANDS; b++) {
        p->eq_now[b] += (p->eq_solved[b] - p->eq_now[b]) * k;
        if (fabs(p->eq_solved[b] - p->eq_now[b]) < 1e-4) p->eq_now[b] = p->eq_solved[b];
        if (first || p->eq_now[b] != p->last_eq[b]) {
            ramp_to(&p->eqc[b], bell_q(p->fs, EQ_HZ[b], EQ_Q, p->eq_now[b]), n, first);
            p->last_eq[b] = p->eq_now[b];
        }
    }
    if (first || p->v[C_BASS_DB] != p->last_bass_db || p->v[C_BASS_HZ] != p->last_bass_hz) {
        ramp_to(&p->bassc, bell_oct(p->fs, p->v[C_BASS_HZ], BAND_OCT, p->v[C_BASS_DB]), n, first);
        p->last_bass_db = p->v[C_BASS_DB]; p->last_bass_hz = p->v[C_BASS_HZ];
    }
    if (first || p->v[C_TREBLE_DB] != p->last_treb)
        ramp_to(&p->trebc, bell_oct(p->fs, TREBLE_HZ, BAND_OCT, p->last_treb = p->v[C_TREBLE_DB]), n, first);
    if (first || p->v[C_VOICE_DB] != p->last_voice)
        ramp_to(&p->voicec, bell_oct(p->fs, sqrt(VOICE_LO * VOICE_HI), log2(VOICE_HI / VOICE_LO), p->last_voice = p->v[C_VOICE_DB]), n, first);
    p->started = 1;
}

/* Loudness levelling curve in dB: quiet passages rise, loud ones come down,
 * the reference level is unchanged. Near silence it does nothing, so that
 * background hiss is not pulled up. */
static double loud_curve(double level_db, double amount, double night)
{
    double held = level_db < LOUD_THR ? LOUD_THR : level_db;
    double g = LOUD_RATE * (LOUD_REF - held) * amount;
    /* night: a lower reference and a steeper curve, whatever the slider says */
    g += (NIGHT_RATE * (NIGHT_REF - held) - g) * night;
    if (level_db < -60.0) g *= clampd((level_db + 80.0) / 20.0, 0.0, 1.0);
    return g;
}

static void render_run(LADSPA_Handle h, unsigned long count)
{
    Render *p = h;
    unsigned long fp = fp_enter();
    double fs = p->fs;
    for (unsigned long at = 0; at < count; at += SUB) {
        int n = count - at < SUB ? (int)(count - at) : SUB;
        double surr = p->v[C_SURR_ON], corr = p->v[C_CORR_ON], pre = db2lin(p->v[C_INGAIN]), post = db2lin(p->v[C_BOOST_DB]);
        double rear = p->v[C_REAR_OUT], front = db2lin(p->v[C_FRONT_DB]);
        int cold = !p->started;
        render_params(p, n);
        const double *v = p->v;
        if (cold) { surr = v[C_SURR_ON]; corr = v[C_CORR_ON]; pre = db2lin(v[C_INGAIN]); post = db2lin(v[C_BOOST_DB]); rear = v[C_REAR_OUT]; front = db2lin(v[C_FRONT_DB]); }
        double drear = (v[C_REAR_OUT] - rear) / n, dfront = (db2lin(v[C_FRONT_DB]) - front) / n;
        double ceil_ = CEILING + (NIGHT_CEILING - CEILING) * v[C_NIGHT];
        /* ramp across the block; a step here would be heard as a click */
        double dsurr = (v[C_SURR_ON] - surr) / n, dcorr = (v[C_CORR_ON] - corr) / n;
        double dpre = (db2lin(v[C_INGAIN]) - pre) / n, dpost = (db2lin(v[C_BOOST_DB]) - post) / n;
        SpatialPar sp = { v[C_UPMIX], v[C_SURR_AMOUNT], v[C_REVERB_DB], v[C_SURR_PHONES] };
        int need_spat = surr > 0 || v[C_SURR_ON] > 0 || p->warm > 0, need_corr = p->have_corr;
        double lg[2];
        for (int b = 0; b < 2; b++) lg[b] = db2lin(loud_curve(10.0 * log10(p->lenv[b] + 1e-12), v[C_LOUD_LEVEL], v[C_NIGHT]));
        double gstep[2] = { (lg[0] - p->lgain[0]) / SUB, (lg[1] - p->lgain[1]) / SUB };
        double bufl[SUB], bufr[SUB], dl[SUB], dr[SUB], peak = 0;

        for (int i = 0; i < n; i++) {
            double x[8], l, r;
            surr += dsurr; corr += dcorr; pre += dpre; post += dpost;
            ramp_step(&p->bassc); ramp_step(&p->trebc); ramp_step(&p->voicec);
            for (int b = 0; b < EQ_BANDS; b++) ramp_step(&p->eqc[b]);
            for (int c = 0; c < p->nin; c++) {
                float s = p->in[c][at + i];
                x[c] = isfinite(s) ? s : 0.0;
            }
            rear += drear;
            for (int c = 4; c < p->nin; c++) x[c] *= 1.0 - rear;
            downmix(x, p->nin, &dl[i], &dr[i]);
            for (int c = 0; c < p->nin; c++) x[c] *= pre;

            /* voice clarity works on what is common to left and right */
            double m = 0.5 * (x[0] + x[1]), add = bell(&p->voicec.c, &p->voices[0], m) - m;
            x[0] += add; x[1] += add;
            if (p->nin == 8) x[2] = bell(&p->voicec.c, &p->voices[1], x[2]);

            downmix(x, p->nin, &l, &r);
            if (need_spat) {
                double a, b;
                spatial_run(p->sp, x, p->nin, &sp, &a, &b);
                l += (a - l) * surr; r += (b - r) * surr;
            }

            /* smart loudness, two bands, left and right linked */
            double ll, lh, rl, rh;
            lr4_run(&p->lxo, &p->lxs[0], l, &ll, &lh); lr4_run(&p->lxo, &p->lxs[1], r, &rl, &rh);
            double e0 = fmax(ll * ll, rl * rl) * 2.0, e1 = fmax(lh * lh, rh * rh) * 2.0;
            p->lenv[0] += (e0 - p->lenv[0]) * (e0 > p->lenv[0] ? p->latt : p->lrel[0]);
            p->lenv[1] += (e1 - p->lenv[1]) * (e1 > p->lenv[1] ? p->latt : p->lrel[1]);
            p->lgain[0] += gstep[0]; p->lgain[1] += gstep[1];
            l = ll * p->lgain[0] + lh * p->lgain[1];
            r = rl * p->lgain[0] + rh * p->lgain[1];

            l = bell(&p->trebc.c, &p->trebs[0], bell(&p->bassc.c, &p->basss[0], l));
            r = bell(&p->trebc.c, &p->trebs[1], bell(&p->bassc.c, &p->basss[1], r));
            for (int b = 0; b < EQ_BANDS; b++) {
                l = bell(&p->eqc[b].c, &p->eqs[0][b], l);
                r = bell(&p->eqc[b].c, &p->eqs[1][b], r);
            }
            if (need_corr) {
                double a = conv_run(p->conv[0], &p->fft, (float)l), b = conv_run(p->conv[1], &p->fft, (float)r);
                l += (a - l) * corr; r += (b - r) * corr;
            }
            l *= post; r *= post;

            /* hold bass peaks on their own so they do not duck everything else */
            double bl, hl, br, hr;
            lr4_run(&p->bxo, &p->bxs[0], l, &bl, &hl); lr4_run(&p->bxo, &p->bxs[1], r, &br, &hr);
            double e = fmax(fabs(bl), fabs(br));
            p->benv += (e - p->benv) * (e > p->benv ? p->batt : p->brel);
            double bg = p->benv > 0.85 ? 0.85 / p->benv : 1.0;
            l = bl * bg + hl; r = br * bg + hr;
            bufl[i] = l; bufr[i] = r;
            double a = fmax(fabs(l), fabs(r));
            if (a > peak) peak = a;
        }

        ramp_end(&p->bassc); ramp_end(&p->trebc); ramp_end(&p->voicec);
        for (int b = 0; b < EQ_BANDS; b++) ramp_end(&p->eqc[b]);

        /* slow gain riding takes most of a sustained overload */
        Limiter *L = &p->lim;
        double need = peak > CEILING ? lin2db(peak / CEILING) : 0.0, s0 = L->slow;
        L->slow += (need - L->slow) * (need > L->slow ? L->slow_att : L->slow_rel) * n / SUB;
        double g0 = db2lin(-0.7 * s0), g1 = db2lin(-0.7 * L->slow);
        double wet_step = 1.0 - exp(-1.0 / (0.01 * fs));

        for (int i = 0; i < n; i++) {
            double g = g0 + (g1 - g0) * (i + 1) / n, l = bufl[i] * g, r = bufr[i] * g;
            int w = p->dw, o = (w + 1) % L->n;
            lim_run(L, &l, &r, ceil_);
            front += dfront;
            p->dry[0][w] = (float)dl[i]; p->dry[1][w] = (float)dr[i];
            double a = p->dry[0][o], b = p->dry[1][o]; /* same delay as the limiter */
            p->dw = o;
            p->wet += (ctl_get(p, C_POWER) - p->wet) * wet_step;
            p->out[0][at + i] = (float)((a + (l - a) * p->wet) * front);
            p->out[1][at + i] = (float)((b + (r - b) * p->wet) * front);
        }
    }
    fp_leave(fp);
}

static void render_activate(LADSPA_Handle h)
{
    Render *p = h;
    p->started = 0; p->wet = ctl_get(p, C_POWER);
    p->lgain[0] = p->lgain[1] = 1.0;
}

/* ------------------------------------------------------------------ */
/* Microphone plugin                                                  */
/* ------------------------------------------------------------------ */

enum { M_POWER, M_NS_ON, M_NS_FLOOR, M_GATE_ON, M_GATE_THR, M_STAB_ON, M_STAB_LEVEL, M_GAIN, M_COUNT };
static const Ctl MCTL[M_COUNT] = {
    [M_POWER] = { "Power", 1, 0, 1, 't' },
    [M_NS_ON] = { "Noise Suppression On", 1, 0, 1, 't' },
    [M_NS_FLOOR] = { "Noise Floor", -30, -40, 0, 'f' },     /* 0.0316 in Chat.nsx */
    [M_GATE_ON] = { "Gate On", 0, 0, 1, 't' },
    [M_GATE_THR] = { "Gate Threshold", -45, -60, -10, 'f' },
    [M_STAB_ON] = { "Stabilizer On", 1, 0, 1, 't' },
    [M_STAB_LEVEL] = { "Stabilizer Level", 0.5, 0, 1, 'f' },
    [M_GAIN] = { "Mic Gain", 0, -12, 24, 'f' },
};

typedef struct {
    double fs; const float *in; float *out; const float *ctl[M_COUNT];
    int n, hop, bins, pos;
    Fft fft;
    float *win, *ring, *ola, *re, *im;
    float *pw, *noise, *mina, *minb, *gprev, *gain;
    int frames, min_frames; double pw_a;
    Coef hp; BqState hps;
    double genv, ggain, senv, sgain, gatt, grel, satt, srel, wet, fs_level;
    float *dry; int dp;
} Mic;

static void mic_cleanup(LADSPA_Handle h)
{
    Mic *p = h;
    fft_free(&p->fft);
    free(p->win); free(p->ring); free(p->ola); free(p->re); free(p->im); free(p->pw); free(p->noise);
    free(p->mina); free(p->minb); free(p->gprev); free(p->gain); free(p->dry); free(p);
}
static LADSPA_Handle mic_new(const LADSPA_Descriptor *d, unsigned long rate)
{
    (void)d;
    Mic *p = calloc(1, sizeof *p);
    if (!p) return NULL;
    p->fs = rate; p->n = rate >= 88000 ? 2048 : rate >= 32000 ? 1024 : 512;
    p->hop = p->n / 4; p->bins = p->n / 2 + 1;
    size_t n = p->n, b = p->bins, f = sizeof(float);
    p->win = calloc(n, f); p->ring = calloc(n, f); p->ola = calloc(n, f); p->re = calloc(n, f); p->im = calloc(n, f);
    p->pw = calloc(b, f); p->noise = calloc(b, f); p->mina = calloc(b, f); p->minb = calloc(b, f);
    p->gprev = calloc(b, f); p->gain = calloc(b, f); p->dry = calloc(n, f);
    if (fft_init(&p->fft, p->n) || !p->win || !p->ring || !p->ola || !p->re || !p->im || !p->pw || !p->noise ||
        !p->mina || !p->minb || !p->gprev || !p->gain || !p->dry) { mic_cleanup(p); return NULL; }
    for (int i = 0; i < p->n; i++) p->win[i] = (float)sqrt(0.5 - 0.5 * cos(2 * M_PI * i / p->n));
    for (int i = 0; i < p->bins; i++) { p->mina[i] = p->minb[i] = 1e9f; p->gprev[i] = 1.0f; }
    double hop_s = p->hop / p->fs;
    p->min_frames = (int)(1.0 / hop_s);                    /* ...StatPeriodTimeSec */
    p->pw_a = 1.0 - exp(-hop_s / 0.1);                     /* ...PowAvgTimeSec */
    p->hp = highpass(p->fs, 80.0);
    p->gatt = 1.0 - exp(-1.0 / (0.005 * p->fs)); p->grel = 1.0 - exp(-1.0 / (0.1 * p->fs));
    p->satt = 1.0 - exp(-1.0 / (0.1 * p->fs)); p->srel = 1.0 - exp(-1.0 / (0.3 * p->fs));
    return p;
}
static void mic_connect(LADSPA_Handle h, unsigned long port, LADSPA_Data *d)
{
    Mic *p = h;
    if (port == 0) p->in = d; else if (port == 1) p->out = d; else if (port < 2 + M_COUNT) p->ctl[port - 2] = d;
}
static double mctl(const Mic *p, int i)
{
    float v = p->ctl[i] ? *p->ctl[i] : MCTL[i].def;
    if (!isfinite(v)) v = MCTL[i].def;
    v = (float)clampd(v, MCTL[i].min, MCTL[i].max);
    return MCTL[i].kind == 't' ? (v >= 0.5f) : v;
}
static void mic_activate(LADSPA_Handle h) { Mic *p = h; p->ggain = p->sgain = 1.0; p->wet = mctl(p, M_POWER); }

/* One short-time frame: track the noise floor per bin by minimum statistics
 * and apply a Wiener gain. */
static void mic_frame(Mic *p)
{
    int n = p->n, nb = p->bins;
    int on = mctl(p, M_NS_ON) > 0.5;
    float floor_ = (float)db2lin(mctl(p, M_NS_FLOOR));
    for (int i = 0; i < n; i++) { p->re[i] = p->ring[(p->pos + i) % n] * p->win[i]; p->im[i] = 0; }
    fft_run(&p->fft, p->re, p->im, 0);
    int roll = ++p->frames % p->min_frames == 0;
    for (int k = 0; k < nb; k++) {
        float e = p->re[k] * p->re[k] + p->im[k] * p->im[k];
        p->pw[k] = p->frames == 1 ? e : p->pw[k] + (e - p->pw[k]) * (float)p->pw_a;
        if (p->pw[k] < p->mina[k]) p->mina[k] = p->pw[k];
        float mn = p->mina[k] < p->minb[k] ? p->mina[k] : p->minb[k];
        p->noise[k] = 1.8f * mn;                           /* minimum -> mean bias */
        if (roll) { p->minb[k] = p->mina[k]; p->mina[k] = p->pw[k]; }
        float nz = p->noise[k] + 1e-12f, post = e / nz;
        float prio = 0.96f * p->gprev[k] + 0.04f * (post > 1 ? post - 1 : 0);
        float g = prio / (1.0f + prio);
        p->gprev[k] = g * g * post;
        if (p->gprev[k] > 1e4f) p->gprev[k] = 1e4f;
        p->gain[k] = on ? (g < floor_ ? floor_ : g) : 1.0f;
    }
    for (int k = 0; k < nb; k++) {
        float a = p->gain[k ? k - 1 : 0], b = p->gain[k], c = p->gain[k + 1 < nb ? k + 1 : k];
        float g = 0.25f * a + 0.5f * b + 0.25f * c;
        p->re[k] *= g; p->im[k] *= g;
        if (k && k < n / 2) { p->re[n - k] = p->re[k]; p->im[n - k] = -p->im[k]; }
    }
    fft_run(&p->fft, p->re, p->im, 1);
    for (int i = 0; i < n; i++) p->ola[(p->pos + i) % n] += 0.5f * p->re[i] * p->win[i];
}

static void mic_run(LADSPA_Handle h, unsigned long count)
{
    Mic *p = h;
    unsigned long fp = fp_enter();
    double gate_thr = db2lin(mctl(p, M_GATE_THR)), lvl = mctl(p, M_STAB_LEVEL);
    int gate = mctl(p, M_GATE_ON) > 0.5, stab = mctl(p, M_STAB_ON) > 0.5;
    double gain = db2lin(mctl(p, M_GAIN)), power = mctl(p, M_POWER), ws = 1.0 - exp(-1.0 / (0.01 * p->fs));
    for (unsigned long i = 0; i < count; i++) {
        double x = isfinite(p->in[i]) ? p->in[i] : 0.0;
        double y = p->ola[p->pos]; p->ola[p->pos] = 0.0f;
        double dry = p->dry[p->pos]; p->dry[p->pos] = (float)x;
        p->ring[p->pos] = (float)bq(&p->hp, &p->hps, x);
        p->pos = (p->pos + 1) % p->n;
        if (p->pos % p->hop == 0) mic_frame(p);

        double a = fabs(y);
        p->genv += (a - p->genv) * (a > p->genv ? p->gatt : p->grel);
        double gt = !gate || p->genv > gate_thr ? 1.0 : 0.01;     /* -40 dB */
        p->ggain += (gt - p->ggain) * (gt > p->ggain ? p->gatt : p->grel);
        y *= p->ggain;

        /* voice stabiliser: bring speech toward -10 dB; hold during pauses */
        double e = 2.0 * y * y;
        p->fs_level += (e - p->fs_level) * p->satt * 2.0;
        if (p->fs_level > 1e-5) p->senv += (p->fs_level - p->senv) * (p->fs_level > p->senv ? p->satt : p->srel);
        if ((i & 31) == 0) {
            double L = 10.0 * log10(p->senv + 1e-12);
            double t = stab && p->senv > 1e-6 ? db2lin(lvl * (-10.0 - (L < -21.0 ? -21.0 : L))) : 1.0;
            p->sgain += (t - p->sgain) * 0.05;
        }
        y *= p->sgain * gain;
        double m = fabs(y);
        if (m > 0.8) y = copysign(0.8 + 0.19 * tanh((m - 0.8) / 0.19), y);
        p->wet += (power - p->wet) * ws;
        p->out[i] = (float)(dry + (y - dry) * p->wet);
    }
    fp_leave(fp);
}

/* ------------------------------------------------------------------ */
/* Rear speaker plugin (Easy Surround)                                */
/* ------------------------------------------------------------------ */

/* Plays the rear and side channels, or a copy of the front ones for stereo
 * material, after a delay the user can set to line the two devices up. */
enum { R_COPY, R_DELAY, R_COUNT };
static const Ctl RCTL[R_COUNT] = {
    [R_COPY] = { "Copy Front", 1, 0, 1, 't' },
    [R_DELAY] = { "Delay", 0, 0, 300, 'f' },          /* milliseconds */
};

typedef struct {
    double fs; const float *in[8]; float *out[2]; const float *ctl[R_COUNT];
    float *buf[2]; int size, w, started;
    int from, to; double fade, copy;                  /* delay in samples, crossfaded */
} Rear;

static void rear_cleanup(LADSPA_Handle h) { Rear *p = h; free(p->buf[0]); free(p->buf[1]); free(p); }
static LADSPA_Handle rear_new(const LADSPA_Descriptor *d, unsigned long rate)
{
    (void)d;
    Rear *p = calloc(1, sizeof *p);
    if (!p) return NULL;
    p->fs = rate; p->size = 1;
    while (p->size <= (int)(0.3 * rate) + 1) p->size <<= 1;
    for (int c = 0; c < 2; c++) if (!(p->buf[c] = calloc(p->size, sizeof(float)))) { rear_cleanup(p); return NULL; }
    return p;
}
static void rear_connect(LADSPA_Handle h, unsigned long port, LADSPA_Data *d)
{
    Rear *p = h;
    if (port < 8) p->in[port] = d;
    else if (port < 10) p->out[port - 8] = d;
    else if (port < 10 + R_COUNT) p->ctl[port - 10] = d;
}
static double rctl(const Rear *p, int i)
{
    float v = p->ctl[i] ? *p->ctl[i] : RCTL[i].def;
    if (!isfinite(v)) v = RCTL[i].def;
    return clampd(v, RCTL[i].min, RCTL[i].max);
}
static void rear_activate(LADSPA_Handle h) { Rear *p = h; p->started = 0; }
static void rear_run(LADSPA_Handle h, unsigned long count)
{
    Rear *p = h;
    unsigned long fp = fp_enter();
    int mask = p->size - 1, want = (int)lrint(rctl(p, R_DELAY) * 0.001 * p->fs);
    double copy = rctl(p, R_COPY) >= 0.5, k = 1.0 - exp(-1.0 / (0.01 * p->fs));
    if (!p->started) { p->from = p->to = want; p->copy = copy; p->fade = 1; p->started = 1; }
    for (unsigned long i = 0; i < count; i++) {
        double x[8];
        for (int c = 0; c < 8; c++) { float s = p->in[c][i]; x[c] = isfinite(s) ? s : 0.0; }
        if (p->fade >= 1 && want != p->to) { p->from = p->to; p->to = want; p->fade = 0; }
        if (p->fade < 1) p->fade = fmin(1.0, p->fade + 1.0 / (0.03 * p->fs));
        p->copy += (copy - p->copy) * k;
        p->w = (p->w + 1) & mask;
        for (int c = 0; c < 2; c++) {
            double back = x[4 + c] + x[6 + c];
            p->buf[c][p->w] = (float)clampd(back + (x[c] - back) * p->copy, -1.0, 1.0);
            double a = p->buf[c][(p->w - p->from) & mask], b = p->buf[c][(p->w - p->to) & mask];
            p->out[c][i] = (float)(a + (b - a) * p->fade);
        }
    }
    fp_leave(fp);
}

/* ------------------------------------------------------------------ */
/* LADSPA descriptors                                                 */
/* ------------------------------------------------------------------ */

#define MAXP (8 + 2 + C_COUNT)
typedef struct {
    LADSPA_Descriptor d;
    LADSPA_PortDescriptor pd[MAXP]; const char *pn[MAXP]; LADSPA_PortRangeHint ph[MAXP];
} Desc;

static Desc D[4];
static const char *IN8[8] = { "In FL", "In FR", "In FC", "In LFE", "In RL", "In RR", "In SL", "In SR" };

static LADSPA_PortRangeHintDescriptor hint_default(const Ctl *c)
{
    if (c->kind == 't') return LADSPA_HINT_TOGGLED | (c->def ? LADSPA_HINT_DEFAULT_1 : LADSPA_HINT_DEFAULT_0);
    int h = LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE;
    if (c->def == 0.0f) h |= LADSPA_HINT_DEFAULT_0;
    else if (c->def == 1.0f) h |= LADSPA_HINT_DEFAULT_1;
    else if (c->def == c->min) h |= LADSPA_HINT_DEFAULT_MINIMUM;
    else if (c->def < 0.6f * c->min + 0.4f * c->max) h |= LADSPA_HINT_DEFAULT_LOW;
    else h |= LADSPA_HINT_DEFAULT_MIDDLE;
    return h;
}
static void add_port(Desc *x, int kind, const char *name, const Ctl *c)
{
    unsigned long i = x->d.PortCount++;
    x->pd[i] = kind; x->pn[i] = name;
    if (c) { x->ph[i].HintDescriptor = hint_default(c); x->ph[i].LowerBound = c->min; x->ph[i].UpperBound = c->max; }
}

__attribute__((constructor)) static void build(void)
{
    const int AI = LADSPA_PORT_AUDIO | LADSPA_PORT_INPUT, AO = LADSPA_PORT_AUDIO | LADSPA_PORT_OUTPUT;
    const int CI = LADSPA_PORT_CONTROL | LADSPA_PORT_INPUT;
    static const char *label[4] = { "linhimic_stereo", "linhimic_71", "linhimic_mic", "linhimic_rear" };
    static const char *title[4] = { "Linhimic Enhancer (stereo)", "Linhimic Enhancer (7.1 to stereo)", "Linhimic Microphone",
                                    "Linhimic Rear Speakers" };
    for (int k = 0; k < 4; k++) {
        Desc *x = &D[k];
        x->d.UniqueID = 0x4C48u + (unsigned)k;
        x->d.Label = label[k]; x->d.Name = title[k]; x->d.Maker = "Linhimic"; x->d.Copyright = "MIT";
        x->d.Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE;
        x->d.PortDescriptors = x->pd; x->d.PortNames = x->pn; x->d.PortRangeHints = x->ph;
        if (k < 2) {
            for (int i = 0; i < (k ? 8 : 2); i++) add_port(x, AI, IN8[i], NULL);
            add_port(x, AO, "Out L", NULL); add_port(x, AO, "Out R", NULL);
            for (int i = 0; i < C_COUNT; i++) add_port(x, CI, CTL[i].name, &CTL[i]);
            x->d.instantiate = k ? render8_new : render2_new;
            x->d.connect_port = render_connect; x->d.activate = render_activate;
            x->d.run = render_run; x->d.cleanup = render_cleanup;
        } else if (k == 3) {
            for (int i = 0; i < 8; i++) add_port(x, AI, IN8[i], NULL);
            add_port(x, AO, "Out L", NULL); add_port(x, AO, "Out R", NULL);
            for (int i = 0; i < R_COUNT; i++) add_port(x, CI, RCTL[i].name, &RCTL[i]);
            x->d.instantiate = rear_new; x->d.connect_port = rear_connect; x->d.activate = rear_activate;
            x->d.run = rear_run; x->d.cleanup = rear_cleanup;
        } else {
            add_port(x, AI, "In", NULL); add_port(x, AO, "Out", NULL);
            for (int i = 0; i < M_COUNT; i++) add_port(x, CI, MCTL[i].name, &MCTL[i]);
            x->d.instantiate = mic_new; x->d.connect_port = mic_connect; x->d.activate = mic_activate;
            x->d.run = mic_run; x->d.cleanup = mic_cleanup;
        }
    }
}

__attribute__((visibility("default"))) const LADSPA_Descriptor *ladspa_descriptor(unsigned long i)
{
    return i < 4 ? &D[i].d : NULL;
}
