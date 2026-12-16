"""Car UI sound sketches: confirm / cancel, two tastes, five concepts each, three banks.
Bank a: the sketches as briefed (./sounds, ./web16). Banks b "Tight" and c "Warm": re-imagined
briefs per sound, same concept ideas and shared rules (./sounds/<bank>, ./web16/<bank>).
48 kHz mono, 24-bit (sounds) and 16-bit (web16). Deterministic (fixed seed per bank).
Run with bank letters to render only those, e.g. `make_sounds.py b c`. Also writes manifest.json."""
import numpy as np, wave, os, json
from scipy.signal import butter, sosfilt, fftconvolve, lfilter, resample_poly

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sounds")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7)


# ---------------- helpers ----------------
def t(dur):
    return np.arange(int(SR * dur)) / SR

def env(dur, attack=0.003, tau=0.09):
    x = t(dur)
    return np.minimum(x / attack, 1.0) * np.exp(-np.maximum(x - attack, 0) / tau)

def place(buf, sig, at):
    i = int(at * SR)
    n = min(len(sig), len(buf) - i)
    buf[i:i + n] += sig[:n]

def bp(sig, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), sig)

def lp(sig, fc, order=2):
    return sosfilt(butter(order, fc, btype="low", fs=SR, output="sos"), sig)

def hp(sig, fc, order=2):
    return sosfilt(butter(order, fc, btype="high", fs=SR, output="sos"), sig)

def phase(f):
    """Phase from a per-sample frequency array."""
    return 2 * np.pi * np.cumsum(f) / SR

def room(sig, tau=0.05, length=0.22, mix_db=-20, lo=400, hi=6000):
    """Tiny diffuse tail: exponentially decaying band-limited noise impulse response."""
    n = int(SR * length)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (tau * SR))
    ir = bp(ir, lo, hi)
    ir /= np.sqrt(np.sum(ir ** 2))
    return sig + fftconvolve(sig, ir)[:len(sig)] * 10 ** (mix_db / 20)

def finish(sig, loud_db):
    """High-pass, fade ends, then level-match: loudest 50 ms window RMS = loud_db (peak capped at -1 dBFS)."""
    sig = hp(sig, 120)
    n = int(0.008 * SR)
    sig[-n:] *= np.linspace(1, 0, n)
    sig[:24] *= np.linspace(0, 1, 24)
    w = int(0.05 * SR)
    p = np.convolve(sig ** 2, np.ones(w) / w, mode="same").max()
    sig = sig * 10 ** (loud_db / 20) / np.sqrt(p)
    peak = np.abs(sig).max()
    return sig * min(1.0, 10 ** (-1 / 20) / peak)

CONFIRM_DB, CANCEL_DB = -17.0, -19.0      # cancel sits 2 dB under confirm by design


# ---------------- FUTURISTIC ----------------
def fm_note(f, dur, ratio=2.0, idx0=3.0, idx_tau=0.035, tau=0.09, glide=None, detune_cents=0.0, sub=0.25):
    """2-operator FM. glide: per-sample semitone offset array (or None)."""
    x = t(dur)
    fi = f * (2 ** (glide / 12) if glide is not None else np.ones(len(x)))
    ph = phase(fi)
    idx = idx0 * np.exp(-x / idx_tau) + 0.25
    out = np.sin(ph + idx * np.sin(ratio * ph))
    if detune_cents:
        ph2 = ph * 2 ** (detune_cents / 1200)
        out = 0.5 * (out + np.sin(ph2 + idx * np.sin(ratio * ph2)))
    out += sub * np.sin(ph / 2)
    return out * env(dur, 0.003, tau)

# F1 Step: two FM notes, interval carries the meaning
def f1_confirm():
    buf = np.zeros(int(SR * 0.38))
    place(buf, 0.85 * fm_note(1174.66, 0.24, idx0=2.5, tau=0.05), 0.0)       # D6
    place(buf, 1.00 * fm_note(1760.00, 0.29, idx0=3.0, tau=0.07), 0.085)     # A6
    x = t(0.16)
    place(buf, bp(rng.standard_normal(len(x)), 2500, 7000) * np.sin(np.pi * x / 0.16) ** 2 * 0.05, 0.02)
    return room(buf, tau=0.04, length=0.16, mix_db=-21)

def f1_cancel():
    buf = np.zeros(int(SR * 0.36))
    place(buf, 1.00 * fm_note(880.00, 0.20, ratio=1.0, idx0=1.6, tau=0.045, detune_cents=7), 0.0)   # A5
    x = t(0.26)
    place(buf, 0.70 * fm_note(659.26, 0.26, ratio=1.0, idx0=1.2, tau=0.060, glide=-1.0 * x / 0.26,
                              detune_cents=7), 0.075)                                               # E5, droops
    return room(lp(buf, 3200), tau=0.035, length=0.15, mix_db=-24)

# F2 Glass ping: ONE note; the pitch contour inside it carries the meaning
def f2_confirm():
    x = t(0.30)
    glide = -4.0 * np.exp(-x / 0.018)                       # scoops up into the note in ~40 ms
    return room(lp(fm_note(1318.51, 0.30, ratio=3.5, idx0=1.5, idx_tau=0.05, tau=0.075, glide=glide, sub=0.15), 6000),
                tau=0.045, length=0.18, mix_db=-20)         # E6, inharmonic glassy partials

def f2_cancel():
    x = t(0.24)
    glide = -5.0 * (x / 0.24) ** 1.3                        # sags a fourth while it decays
    return room(lp(fm_note(1174.66, 0.24, ratio=3.5, idx0=1.2, idx_tau=0.03, tau=0.055, glide=glide, sub=0.2), 3500),
                tau=0.03, length=0.14, mix_db=-24)

# F3 Sweep: no pitch, a filtered-noise gesture that mirrors the button animation
def svf_sweep(noise, fc, q):
    low = band = 0.0
    out = np.empty(len(noise))
    f = 2 * np.sin(np.pi * fc / SR)
    for i in range(len(noise)):
        low += f[i] * band
        high = noise[i] - low - q * band
        band += f[i] * high
        out[i] = band
    return out

def f3_confirm():
    d = 0.20
    x = t(d)
    fc = 700 * (4200 / 700) ** (x / d)                      # opens upward
    amp = (x / d) ** 1.6 * np.minimum((d - x) / 0.012, 1.0) # swells, then cuts
    buf = np.zeros(int(SR * 0.30))
    place(buf, svf_sweep(rng.standard_normal(len(x)), fc, 1 / 7) * amp, 0.0)
    place(buf, 1.6 * np.sin(2 * np.pi * 3136 * t(0.08)) * env(0.08, 0.001, 0.016), d - 0.006)   # arrival tick, G7
    return room(buf, tau=0.035, length=0.12, mix_db=-22)

def f3_cancel():
    d = 0.19
    x = t(d)
    fc = 2600 * (450 / 2600) ** (x / d)                     # closes downward
    amp = np.minimum(x / 0.004, 1.0) * (1 - x / d) ** 1.4   # starts full, drains away
    buf = np.zeros(int(SR * 0.26))
    place(buf, svf_sweep(rng.standard_normal(len(x)), fc, 1 / 5) * amp, 0.0)
    return room(lp(buf, 3500), tau=0.025, length=0.10, mix_db=-26)

# F4 Bloom: harmony instead of melody, soft attack, brightness opens (confirm) or closes (cancel)
def pad(freqs, dur, bright, attack, tau, nharm=7):
    x = t(dur)
    out = np.zeros(len(x))
    for f in freqs:
        for det in (-4, 4):                                 # two voices, 8 cents apart
            ph = 2 * np.pi * f * 2 ** (det / 1200) * x
            for n in range(1, nharm + 1):
                out += np.sin(n * ph) * bright ** (n - 1) / n
    return out * np.minimum(x / attack, 1.0) * np.exp(-np.maximum(x - attack, 0) / tau)

def f4_confirm():
    d = 0.36
    x = t(d)
    bright = 0.15 + 0.6 * np.minimum(x / 0.14, 1.0)         # filter opens
    sig = pad([523.25, 783.99], d, bright, attack=0.022, tau=0.11)          # C5 + G5, open fifth
    hi = pad([1318.51], d, 0.3, attack=0.09, tau=0.10, nharm=3) * 0.5        # E6 blooms in: major chord completes
    return room(sig + hi, tau=0.05, length=0.18, mix_db=-19)

def f4_cancel():
    d = 0.28
    x = t(d)
    bright = 0.55 * np.exp(-x / 0.05) + 0.05                # filter closes
    lowv = pad([523.25], d, bright, attack=0.012, tau=0.075)                 # root stays
    upv = pad([783.99], d, bright, attack=0.012, tau=0.028)                  # fifth lets go
    return room(lowv + upv, tau=0.03, length=0.12, mix_db=-24)

# F5 Tick: minimal, haptic-like, for controls pressed many times per drive
def tick(f, tau, click_lo, click_hi, click=0.8, dur=0.09):
    out = np.sin(2 * np.pi * f * t(dur)) * env(dur, 0.0006, tau)
    n = int(0.003 * SR)
    out[:n] += click * bp(rng.standard_normal(n), click_lo, click_hi) * np.hanning(2 * n)[n:]
    return out

def f5_confirm():
    buf = np.zeros(int(SR * 0.16))
    place(buf, 0.8 * tick(2093.0, 0.011, 2500, 8000), 0.0)                   # C7
    place(buf, 1.0 * tick(2793.8, 0.016, 2500, 8000), 0.052)                 # F7, a fourth up
    return room(buf, tau=0.02, length=0.07, mix_db=-26)

def f5_cancel():
    buf = np.zeros(int(SR * 0.11))
    place(buf, tick(1244.5, 0.013, 800, 3000, click=1.0), 0.0)               # one dull tick, D#6
    return room(lp(buf, 3000), tau=0.015, length=0.05, mix_db=-28)


# ---------------- ORGANIC ----------------
def struck(f, dur, ratios, amps, taus, click=0.5, click_band=(1500, 6000)):
    x = t(dur)
    out = np.zeros(len(x))
    for r, a, tau in zip(ratios, amps, taus):
        out += a * np.sin(2 * np.pi * f * r * x) * np.exp(-x / tau)
    out *= np.minimum(x / 0.0015, 1.0)
    n = int(0.006 * SR)
    out[:n] += click * bp(rng.standard_normal(n), *click_band) * np.hanning(2 * n)[n:]
    return out

def bubble(f0, rise, tau, dur, level=1.0):
    """Water-drop bubble: decaying sine whose pitch rises as the bubble closes."""
    x = t(dur)
    f = f0 * (1 + rise * x / dur)
    return level * np.sin(phase(f)) * np.minimum(x / 0.002, 1.0) * np.exp(-x / tau)

# O1 Wood: struck bar and block
def o1_confirm():
    buf = np.zeros(int(SR * 0.40))
    bar = dict(ratios=(1, 4.0, 9.2), amps=(1.0, 0.28, 0.08), taus=(0.075, 0.030, 0.012))
    place(buf, 0.85 * struck(659.26, 0.28, **bar), 0.0)                      # E5
    place(buf, 1.00 * struck(987.77, 0.30, **bar), 0.095)                    # B5
    place(buf, bubble(1500, 0.8, 0.02, 0.045, 0.2), 0.100)
    return room(buf, tau=0.04, length=0.16, mix_db=-21, lo=300, hi=5000)

def o1_cancel():
    buf = np.zeros(int(SR * 0.34))
    block = dict(ratios=(1, 2.57, 4.9), amps=(1.0, 0.35, 0.12), taus=(0.045, 0.020, 0.008),
                 click=0.9, click_band=(600, 3000))
    place(buf, 1.00 * struck(587.33, 0.18, **block), 0.0)                    # D5
    place(buf, 0.65 * struck(440.00, 0.22, **block), 0.080)                  # A4
    return room(lp(buf, 4000), tau=0.03, length=0.12, mix_db=-24, lo=300, hi=4000)

# O2 Water: a drop's pitch rises by physics, so it is a natural "yes"
def o2_confirm():
    buf = np.zeros(int(SR * 0.30))
    place(buf, 0.8 * bubble(950, 0.55, 0.030, 0.12), 0.0)
    place(buf, 1.0 * bubble(1400, 0.70, 0.038, 0.16), 0.090)
    n = int(0.004 * SR)                                                      # tiny surface tap
    buf[:n] += 0.15 * bp(rng.standard_normal(n), 2000, 7000) * np.hanning(2 * n)[n:]
    return room(buf, tau=0.045, length=0.16, mix_db=-18, lo=500, hi=6000)

def o2_cancel():
    buf = np.zeros(int(SR * 0.24))
    place(buf, bubble(820, -0.42, 0.040, 0.18), 0.0)                         # one "plop" that sinks
    x = t(0.05)
    place(buf, 0.25 * lp(rng.standard_normal(len(x)), 1800) * np.exp(-x / 0.012), 0.0)
    return room(lp(buf, 3000), tau=0.03, length=0.12, mix_db=-22, lo=300, hi=3500)

# O3 Bird: two-syllable upward call / one falling whistle
def chirp(f0, f1, dur, vib=0.0, h2=0.18):
    x = t(dur)
    f = f0 * (f1 / f0) ** ((x / dur) ** 0.8)
    f = f * (1 + vib * np.sin(2 * np.pi * 38 * x))
    ph = phase(f)
    a = np.sin(np.pi * np.minimum(x / dur, 1.0)) ** 0.7
    return (np.sin(ph) + h2 * np.sin(2 * ph)) * a

def o3_confirm():
    buf = np.zeros(int(SR * 0.30))
    place(buf, 0.75 * chirp(2100, 2900, 0.065), 0.0)
    place(buf, 1.00 * chirp(2500, 3700, 0.090, vib=0.012), 0.095)
    return room(buf, tau=0.05, length=0.18, mix_db=-17, lo=1200, hi=7000)

def o3_cancel():
    buf = np.zeros(int(SR * 0.26))
    place(buf, chirp(2900, 1750, 0.14, vib=0.008, h2=0.1), 0.0)              # single falling "pew"
    return room(lp(buf, 4500), tau=0.035, length=0.14, mix_db=-21, lo=1000, hi=5000)

# O4 Pluck: plucked string (Karplus-Strong), open vs. hand-muted
def pluck(f, dur, g, excite_fc):
    os_ = 4
    n = int(round(os_ * SR / f - 0.5))
    exc = np.zeros(int(os_ * SR * dur))
    burst = rng.uniform(-1, 1, n)
    exc[:n] = sosfilt(butter(2, excite_fc, btype="low", fs=os_ * SR, output="sos"), burst)
    a = np.zeros(n + 2); a[0] = 1; a[n] = -g / 2; a[n + 1] = -g / 2
    y = resample_poly(lfilter([1], a, exc), 1, os_)
    return y[:int(SR * dur)]

def o4_confirm():
    buf = np.zeros(int(SR * 0.42))
    place(buf, 0.85 * pluck(440.00, 0.30, 0.985, 2800) * np.exp(-t(0.30) / 0.10), 0.0)     # A4
    place(buf, 1.00 * pluck(659.26, 0.32, 0.988, 3200) * np.exp(-t(0.32) / 0.11), 0.100)   # E5
    return room(lp(buf, 4500), tau=0.05, length=0.18, mix_db=-20, lo=250, hi=5000)

def o4_cancel():
    buf = np.zeros(int(SR * 0.28))
    place(buf, 1.00 * pluck(587.33, 0.16, 0.93, 1800), 0.0)                  # D5, muted
    place(buf, 0.70 * pluck(440.00, 0.18, 0.92, 1500), 0.085)                # A4, muted
    return room(lp(buf, 3000), tau=0.025, length=0.10, mix_db=-25, lo=250, hi=3500)

# O5 Breath: blown-pipe tone with audible air, soft attack
def blown(f, dur, attack, release, air=0.35):
    x = t(dur)
    ph = phase(f)
    tone = np.sin(ph) + 0.22 * np.sin(2 * ph) + 0.10 * np.sin(3 * ph)
    fm = float(np.mean(f))
    noise = bp(rng.standard_normal(len(x)), fm * 0.8, fm * 2.6)
    a = np.minimum(x / attack, 1.0) * np.minimum((dur - x) / release, 1.0)
    chiff = np.exp(-x / 0.012)                                               # air burst at the start
    return (tone + air * noise / np.abs(noise).max() * (1 + 2.5 * chiff)) * a

def o5_confirm():
    d = 0.30
    x = t(d)
    step = 1 / (1 + np.exp(-(x - 0.11) / 0.008))                             # legato slur up a major third
    f = 783.99 * 2 ** (4 * step / 12)                                        # G5 -> B5
    return room(blown(f, d, 0.022, 0.09), tau=0.05, length=0.18, mix_db=-19, lo=400, hi=5000)

def o5_cancel():
    d = 0.22
    x = t(d)
    f = 698.46 * 2 ** (-3.0 * (x / d) ** 1.5 / 12)                           # F5 sighing down a minor third
    return room(lp(blown(f, d, 0.018, 0.14, air=0.5), 3200), tau=0.03, length=0.12, mix_db=-23, lo=300, hi=3500)


CONCEPTS = [
    ("futuristic", 1, "step",  f1_confirm, f1_cancel),
    ("futuristic", 2, "glass", f2_confirm, f2_cancel),
    ("futuristic", 3, "sweep", f3_confirm, f3_cancel),
    ("futuristic", 4, "bloom", f4_confirm, f4_cancel),
    ("futuristic", 5, "tick",  f5_confirm, f5_cancel),
    ("organic",    1, "wood",  o1_confirm, o1_cancel),
    ("organic",    2, "water", o2_confirm, o2_cancel),
    ("organic",    3, "bird",  o3_confirm, o3_cancel),
    ("organic",    4, "pluck", o4_confirm, o4_cancel),
    ("organic",    5, "breath", o5_confirm, o5_cancel),
]


def save(path, sig, bits):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setframerate(SR); w.setsampwidth(bits // 8)
        if bits == 24:
            pcm = np.round(sig * (2 ** 23 - 1)).astype(np.int32)
            w.writeframes((pcm & 0xFFFFFF).astype("<u4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
        else:
            w.writeframes(np.round(sig * 32767).astype("<i2").tobytes())


def stats(x):
    e = np.abs(x)
    S = np.abs(np.fft.rfft(x)) ** 2
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return dict(ms=round(len(x) / SR * 1000),
                ms20=round(np.where(e > 0.1 * e.max())[0][-1] / SR * 1000),
                peak=round(20 * np.log10(e.max()), 1),
                centroid=round(float((S * f).sum() / S.sum())),
                band=round(float(S[(f >= 500) & (f <= 4000)].sum() / S.sum() * 100)))

# =====================================================================
# Banks B "Tight" and C "Warm": re-imagined briefs (private/bank_briefs_b_c.md).
# Same concept ideas and shared rules as bank a; new gesture, source, envelope, space.
# =====================================================================
def saw(f, dur, top=6000):
    """Band-limited sawtooth. f: number or per-sample array."""
    x = t(dur)
    fa = f * np.ones(len(x)) if np.isscalar(f) else f
    ph = phase(fa)
    out = np.zeros(len(x))
    for n in range(1, int(top / float(np.max(fa))) + 1):
        out += np.sin(n * ph) / n
    return out

def tri(f, dur, top=7000, detune_cents=0.0):
    """Band-limited triangle; optional second voice detuned by detune_cents."""
    x = t(dur)
    fa = f * np.ones(len(x)) if np.isscalar(f) else f
    out = np.zeros(len(x))
    for det in ((0.0,) if not detune_cents else (-detune_cents / 2, detune_cents / 2)):
        ph = phase(fa * 2 ** (det / 1200))
        for k, n in enumerate(range(1, int(top / float(np.max(fa))) + 1, 2)):
            out += (-1) ** k * np.sin(n * ph) / n ** 2
    return out

def slur(f0, f1, dur, at, width=0.006):
    """Per-sample frequency: f0, then a smooth step to f1 around time `at`."""
    x = t(dur)
    s = 1 / (1 + np.exp(-(x - at) / width))
    return f0 * (f1 / f0) ** s

def glide(f0, f1, dur, curve=1.0):
    x = t(dur)
    return f0 * (f1 / f0) ** ((x / dur) ** curve)

def click(n_ms, lo, hi, level=1.0):
    n = int(n_ms / 1000 * SR)
    return level * bp(rng.standard_normal(n), lo, hi) * np.hanning(2 * n)[n:]

def partials(f, dur, ratios, amps, taus, attack):
    """Sum of decaying sines over a frequency (number or array)."""
    x = t(dur)
    fa = f * np.ones(len(x)) if np.isscalar(f) else f
    ph = phase(fa)
    out = np.zeros(len(x))
    for r, a, tau in zip(ratios, amps, taus):
        out += a * np.sin(r * ph) * np.exp(-x / tau)
    return out * np.minimum(x / attack, 1.0)


# ---------- bank b: Tight ----------
def b_f1_confirm():                                  # rising major triad of pulses
    buf = np.zeros(int(SR * 0.26))
    for i, f in enumerate((1046.5, 1318.51, 1567.98)):
        place(buf, (0.8 + 0.1 * i) * saw(f, 0.12) * env(0.12, 0.001, 0.022), 0.038 * i)
    return room(lp(buf, 5000), tau=0.02, length=0.08, mix_db=-27)

def b_f1_cancel():                                   # down a fourth
    buf = np.zeros(int(SR * 0.2))
    place(buf, saw(783.99, 0.11) * env(0.11, 0.001, 0.020), 0.0)
    place(buf, 0.7 * saw(587.33, 0.12) * env(0.12, 0.001, 0.020), 0.040)
    return room(lp(buf, 2800), tau=0.02, length=0.06, mix_db=-29)

def b_f2_confirm():                                  # one A6, flicks up a tone
    f = slur(1760.0, 1975.53, 0.16, 0.045, 0.004)
    return room(fm_note(f, 0.16, ratio=1.41, idx0=1.4, idx_tau=0.02, tau=0.040, sub=0.0), tau=0.02, length=0.08, mix_db=-27)

def b_f2_cancel():                                   # one G6, flicks down a tone
    f = slur(1567.98, 1396.91, 0.13, 0.035, 0.004)
    return room(lp(fm_note(f, 0.13, ratio=1.41, idx0=1.0, idx_tau=0.015, tau=0.030, sub=0.0), 3000),
                tau=0.015, length=0.06, mix_db=-30)

def _train(gaps, centres, levels, dur):
    buf = np.zeros(int(SR * dur))
    at = 0.0
    for g, c, l in zip(gaps, centres, levels):
        n = int(0.012 * SR)
        x = np.arange(n) / SR
        burst = bp(rng.standard_normal(n), c * 0.7, c * 1.4) * np.exp(-x / 0.004) * np.minimum(x / 0.0003, 1)
        place(buf, l * burst, at)
        at += g
    return buf

def b_f3_confirm():                                  # accelerating ratchet, rising band
    gaps = np.geomspace(0.026, 0.010, 7)
    centres = np.geomspace(900, 3500, 7)
    return _train(gaps, centres, np.linspace(0.6, 1.0, 7), 0.2)

def b_f3_cancel():                                   # decelerating ratchet, falling band
    gaps = np.geomspace(0.010, 0.026, 5)
    centres = np.geomspace(2200, 700, 5)
    return lp(_train(gaps, centres, np.linspace(1.0, 0.45, 5), 0.16), 3000)

def _epiano(f, dur, tau, idx=1.5):
    return fm_note(f, dur, ratio=1.0, idx0=idx, idx_tau=0.02, tau=tau, sub=0.0)

def b_f4_confirm():                                  # major stab plus octave sparkle
    buf = np.zeros(int(SR * 0.22))
    for f in (1046.5, 1318.51, 1567.98):
        place(buf, 0.6 * _epiano(f, 0.18, 0.045), 0.0)
    place(buf, 0.35 * _epiano(2093.0, 0.14, 0.035, idx=0.8), 0.030)
    return room(buf, tau=0.02, length=0.08, mix_db=-26)

def b_f4_cancel():                                   # open fifth, the fifth stops first
    buf = np.zeros(int(SR * 0.18))
    place(buf, 0.8 * _epiano(1046.5, 0.16, 0.040), 0.0)
    place(buf, 0.6 * _epiano(1567.98, 0.16, 0.015), 0.0)
    return room(lp(buf, 2500), tau=0.015, length=0.06, mix_db=-29)

def b_f5_confirm():                                  # two needle clicks
    buf = np.zeros(int(SR * 0.08))
    place(buf, 0.8 * tick(2400.0, 0.005, 2500, 6000, click=0.7, dur=0.03), 0.0)
    place(buf, 1.0 * tick(3200.0, 0.005, 2500, 6000, click=0.7, dur=0.03), 0.022)
    return buf

def b_f5_cancel():                                   # one blunt click
    buf = np.zeros(int(SR * 0.05))
    place(buf, tick(1600.0, 0.005, 1000, 3000, click=1.0, dur=0.03), 0.0)
    return lp(buf, 3000)

def b_o1_confirm():                                  # claves, up a fifth
    buf = np.zeros(int(SR * 0.2))
    bar = dict(ratios=(1, 2.76, 5.4), amps=(1.0, 0.25, 0.06), taus=(0.030, 0.012, 0.005), click=0.6, click_band=(2000, 7000))
    place(buf, 0.85 * struck(1567.98, 0.12, **bar), 0.0)
    place(buf, 1.00 * struck(2349.32, 0.12, **bar), 0.045)
    return room(buf, tau=0.015, length=0.06, mix_db=-28)

def b_o1_cancel():                                   # damped knocks, down a fourth
    buf = np.zeros(int(SR * 0.16))
    bar = dict(ratios=(1, 2.76, 5.4), amps=(1.0, 0.2, 0.04), taus=(0.018, 0.008, 0.004), click=0.8, click_band=(800, 3000))
    place(buf, 1.00 * struck(1174.66, 0.09, **bar), 0.0)
    place(buf, 0.70 * struck(880.0, 0.09, **bar), 0.040)
    return room(lp(buf, 3000), tau=0.012, length=0.05, mix_db=-30)

def b_o2_confirm():                                  # one quick drop, strong rise
    buf = np.zeros(int(SR * 0.14))
    place(buf, bubble(1150, 0.9, 0.025, 0.09), 0.0)
    buf[:int(0.002 * SR)] += click(2, 2500, 8000, 0.25)
    return room(buf, tau=0.02, length=0.07, mix_db=-26)

def b_o2_cancel():                                   # one short sinking drip
    buf = np.zeros(int(SR * 0.11))
    place(buf, bubble(900, -0.35, 0.020, 0.07), 0.0)
    x = t(0.03)
    place(buf, 0.15 * lp(rng.standard_normal(len(x)), 1800) * np.exp(-x / 0.008), 0.0)
    return room(lp(buf, 2800), tau=0.015, length=0.05, mix_db=-28)

def b_o3_confirm():                                  # tweet plus chip
    buf = np.zeros(int(SR * 0.16))
    place(buf, chirp(2200, 3600, 0.050), 0.0)
    place(buf, 0.7 * chirp(3300, 3500, 0.022), 0.070)
    return room(buf, tau=0.02, length=0.07, mix_db=-26, lo=1200, hi=7000)

def b_o3_cancel():                                   # one falling chip
    buf = np.zeros(int(SR * 0.1))
    place(buf, chirp(3000, 2000, 0.045, h2=0.1), 0.0)
    return room(lp(buf, 4000), tau=0.015, length=0.05, mix_db=-28, lo=1000, hi=5000)

def b_o4_confirm():                                  # bright pick, up an octave
    buf = np.zeros(int(SR * 0.24))
    place(buf, 0.85 * pluck(659.26, 0.16, 0.99, 5000) * np.exp(-t(0.16) / 0.060), 0.0)
    place(buf, 1.00 * pluck(1318.51, 0.16, 0.99, 6000) * np.exp(-t(0.16) / 0.055), 0.060)
    return room(lp(buf, 6000), tau=0.02, length=0.08, mix_db=-26, lo=250, hi=6000)

def b_o4_cancel():                                   # muted ghost notes, down a fourth
    buf = np.zeros(int(SR * 0.16))
    place(buf, 1.00 * pluck(987.77, 0.09, 0.90, 1800), 0.0)
    place(buf, 0.70 * pluck(739.99, 0.10, 0.90, 1500), 0.055)
    return room(lp(buf, 2800), tau=0.015, length=0.05, mix_db=-29, lo=300, hi=3500)




# ---------- bank c: Warm ----------
def c_f1_confirm():                                  # legato slur up a major sixth
    d = 0.26
    f = slur(783.99, 1318.51, d, 0.090, 0.010)
    return room(tri(f, d, detune_cents=12) * env(d, 0.012, 0.080), tau=0.05, length=0.18, mix_db=-18)

def c_f1_cancel():                                   # legato slur down a minor third
    d = 0.2
    f = slur(659.26, 554.37, d, 0.070, 0.010)
    return room(lp(tri(f, d, detune_cents=12) * env(d, 0.010, 0.060), 2000), tau=0.04, length=0.14, mix_db=-20)

def c_f2_confirm():                                  # rubbed glass rising a minor third
    d = 0.28
    f = glide(1174.66, 1396.91, d, 0.7)
    return room(partials(f, d, (1, 2.32, 4.25), (1.0, 0.3, 0.1), (0.080, 0.05, 0.03), 0.025), tau=0.05, length=0.18, mix_db=-17)

def c_f2_cancel():                                   # rubbed glass falling a minor third
    d = 0.22
    f = glide(987.77, 830.61, d, 0.7)
    return room(lp(partials(f, d, (1, 2.32, 4.25), (1.0, 0.25, 0.06), (0.055, 0.035, 0.02), 0.020), 2400),
                tau=0.04, length=0.14, mix_db=-20)

def c_f3_confirm():                                  # whoosh opening upward
    d = 0.2
    x = t(d)
    fc = 500 * (3000 / 500) ** (x / 0.18)
    amp = np.sin(np.pi * np.minimum(x / d, 1)) ** 1.2
    sig = svf_sweep(rng.standard_normal(len(x)), np.minimum(fc, 3000), 1 / 1.6) * amp
    return room(sig, tau=0.05, length=0.16, mix_db=-18)

def c_f3_cancel():                                   # whoosh closing downward
    d = 0.16
    x = t(d)
    fc = 2000 * (450 / 2000) ** (x / 0.15)
    amp = np.minimum(x / 0.006, 1.0) * (1 - x / d) ** 1.6
    sig = svf_sweep(rng.standard_normal(len(x)), np.maximum(fc, 450), 1 / 1.4) * amp
    return room(lp(sig, 2500), tau=0.04, length=0.12, mix_db=-21)

def c_f4_confirm():                                  # rolled F major, opening
    d = 0.3
    buf = np.zeros(int(SR * 0.32))
    for i, f in enumerate((698.46, 880.0, 1046.5)):
        di = d - 0.025 * i
        bright = 0.15 + 0.45 * np.minimum(t(di) / 0.12, 1.0)
        place(buf, (0.9 - 0.1 * i) * pad([f], di, bright, attack=0.030, tau=0.090), 0.025 * i)
    return room(buf, tau=0.05, length=0.18, mix_db=-17)

def c_f4_cancel():                                   # open fifth drifting flat, dimming
    d = 0.22
    x = t(d)
    bright = 0.5 * np.exp(-x / 0.05) + 0.05
    sig = pad([698.46, 1046.5], d, bright, attack=0.020, tau=0.060)
    drift = 2 ** (-15 / 1200 * x / d)
    sig = np.interp(np.cumsum(drift) - drift[0], np.arange(len(sig)), sig)   # slow pitch drift down
    return room(lp(sig, 1800), tau=0.04, length=0.14, mix_db=-21)

def c_f5_confirm():                                  # two padded tocks
    buf = np.zeros(int(SR * 0.12))
    for i, f in enumerate((1600.0, 2100.0)):
        x = t(0.06)
        ping = np.sin(2 * np.pi * f * x) * np.minimum(x / 0.002, 1) * np.exp(-x / 0.014)
        ping[:int(0.002 * SR)] += click(2, 600, 2000, 0.5)
        place(buf, (0.85 + 0.15 * i) * ping, 0.045 * i)
    return room(buf, tau=0.025, length=0.08, mix_db=-22)

def c_f5_cancel():                                   # one muffled tock
    buf = np.zeros(int(SR * 0.08))
    x = t(0.05)
    ping = np.sin(2 * np.pi * 1100 * x) * np.minimum(x / 0.002, 1) * np.exp(-x / 0.012)
    ping[:int(0.002 * SR)] += click(2, 500, 1500, 0.5)
    place(buf, ping, 0.0)
    return room(lp(buf, 2000), tau=0.02, length=0.06, mix_db=-24)

def c_o1_confirm():                                  # slit drum, up a major third
    buf = np.zeros(int(SR * 0.34))
    log = dict(ratios=(1, 2.0, 3.1), amps=(1.0, 0.35, 0.08), taus=(0.090, 0.040, 0.015), click=0.25, click_band=(500, 1500))
    place(buf, 0.85 * lp(struck(880.0, 0.22, **log), 3000), 0.0)
    place(buf, 1.00 * lp(struck(1108.73, 0.22, **log), 3000), 0.100)
    return room(buf, tau=0.05, length=0.16, mix_db=-18, lo=400, hi=4000)

def c_o1_cancel():                                   # slit drum, down a minor third, low cut
    buf = np.zeros(int(SR * 0.26))
    log = dict(ratios=(1, 2.0, 3.1), amps=(1.0, 0.3, 0.06), taus=(0.060, 0.025, 0.010), click=0.25, click_band=(500, 1400))
    place(buf, 1.00 * struck(659.26, 0.16, **log), 0.0)
    place(buf, 0.75 * struck(554.37, 0.16, **log), 0.085)
    return room(hp(lp(buf, 2200), 450), tau=0.04, length=0.12, mix_db=-21, lo=450, hi=3000)

def c_o2_confirm():                                  # trickle of three rising drops
    buf = np.zeros(int(SR * 0.3))
    for i, f in enumerate((800, 1000, 1250)):
        b = bubble(f, 0.4, 0.030, 0.1) * np.minimum(t(0.1) / 0.003, 1)
        place(buf, (0.75 + 0.12 * i) * b, 0.060 * i)
    return room(buf, tau=0.05, length=0.18, mix_db=-16, lo=500, hi=5000)

def c_o2_cancel():                                   # two sinking drops
    buf = np.zeros(int(SR * 0.22))
    for i, f in enumerate((950, 700)):
        b = bubble(f, -0.3, 0.030, 0.1) * np.minimum(t(0.1) / 0.003, 1)
        place(buf, (1.0 - 0.25 * i) * b, 0.070 * i)
    return room(lp(buf, 2500), tau=0.04, length=0.12, mix_db=-20, lo=400, hi=3000)

def c_o3_confirm():                                  # trilled whistle, then a short rise
    buf = np.zeros(int(SR * 0.3))
    x = t(0.14)
    trill = 1 - 0.5 * np.sin(np.pi * 28 * x) ** 2
    place(buf, chirp(1400, 2100, 0.14, h2=0.06) * trill, 0.0)
    place(buf, 0.8 * chirp(2000, 2500, 0.07, h2=0.06), 0.150)
    return room(buf, tau=0.05, length=0.16, mix_db=-16, lo=900, hi=5000)

def c_o3_cancel():                                   # soft falling whistle
    buf = np.zeros(int(SR * 0.22))
    place(buf, chirp(2000, 1300, 0.15, h2=0.0), 0.0)
    return room(lp(buf, 3000), tau=0.04, length=0.12, mix_db=-20, lo=800, hi=3500)

def c_o4_confirm():                                  # soft thumb, up a major third
    buf = np.zeros(int(SR * 0.34))
    place(buf, 0.85 * pluck(659.26, 0.22, 0.992, 1200) * np.exp(-t(0.22) / 0.120), 0.0)
    place(buf, 1.00 * pluck(830.61, 0.22, 0.992, 1300) * np.exp(-t(0.22) / 0.120), 0.090)
    return room(lp(buf, 3000), tau=0.05, length=0.16, mix_db=-18, lo=300, hi=4000)

def c_o4_cancel():                                   # thumb-muted, down a major third
    buf = np.zeros(int(SR * 0.24))
    place(buf, 1.00 * pluck(830.61, 0.12, 0.90, 900), 0.0)
    place(buf, 0.75 * pluck(659.26, 0.13, 0.90, 800), 0.080)
    return room(lp(buf, 2000), tau=0.04, length=0.12, mix_db=-21, lo=300, hi=3000)




# =====================================================================
# Futuristic 3 "Vowel" replaces "Sweep" (and the "Pulse" trial) in all banks:
# the timbre opens or closes like a mouth. A steady tone through three moving formants.
# Confirm opens "oo" to "ah" or "ae" ("wa"). Cancel closes "ah" to "oo" ("ow"), shorter and darker.
# =====================================================================
VOWELS = {                       # formant centres F1, F2, F3 in Hz
    "oo": (350, 800, 2300),
    "oh": (550, 900, 2400),
    "ah": (750, 1200, 2500),
    "ae": (700, 1750, 2600),
    "ee": (320, 2200, 2900),
}

def vowel(f0, dur, start, end, move, curve=0.6, widths=(300, 450, 600), gains=(0.6, 1.0, 0.2), top=4500, tilt=0.3):
    """Additive source-filter voice: each harmonic of f0 gets its level from three formants that
    glide from vowel `start` to `end` within `move` seconds. No filter start-up, so the vowel change is clean."""
    x = t(dur)
    k = np.minimum(x / move, 1.0) ** curve
    out = np.zeros(len(x))
    for n in range(1, int(top / f0) + 1):
        fn = n * f0
        amp = np.zeros(len(x))
        for a, b, w, g in zip(VOWELS[start], VOWELS[end], widths, gains):
            fc = a * (b / a) ** k
            amp += g / (1 + ((fn - fc) / (w / 2)) ** 2)
        out += amp * np.sin(2 * np.pi * fn * x) / n ** tilt
    return out

def a_vowel_confirm():                               # "wa": oo opens to ae on D5
    d = 0.24
    sig = vowel(587.33, d, "oo", "ee", 0.10)
    return room(sig * env(d, 0.010, 0.070), tau=0.04, length=0.14, mix_db=-21)

def a_vowel_cancel():                                # "ow": ah closes to oo on C#5
    d = 0.17
    sig = vowel(554.37, d, "ae", "oo", 0.05, curve=0.8, top=3500)
    return room(lp(sig * env(d, 0.008, 0.065), 2500), tau=0.03, length=0.10, mix_db=-24)

def b_vowel_confirm():                               # fast, nasal "wa" on E5
    d = 0.16
    sig = vowel(659.26, d, "oo", "ee", 0.050, curve=0.6, widths=(220, 350, 450), gains=(0.6, 1.0, 0.3))
    return room(sig * env(d, 0.002, 0.055), tau=0.015, length=0.06, mix_db=-28)

def b_vowel_cancel():                                # fast "ow" on D5
    d = 0.1
    sig = vowel(587.33, d, "ae", "oo", 0.025, curve=0.8, widths=(220, 350, 450), gains=(0.6, 1.0, 0.2), top=3200)
    return room(lp(sig * env(d, 0.002, 0.030), 2600), tau=0.012, length=0.05, mix_db=-30)

def c_vowel_confirm():                               # slow, breathy "wow" on C5
    d = 0.28
    x = t(d)
    sig = vowel(523.25, d, "oo", "ae", 0.15, curve=0.8, widths=(380, 550, 700), top=4000)
    k = np.minimum(x / 0.18, 1.0) ** 0.8
    breath = bp(rng.standard_normal(len(x)), 600, 2600) * (0.25 + 0.35 * k)          # breath opens with the vowel
    return room(lp((sig + 0.5 * breath * np.abs(sig).max()) * env(d, 0.025, 0.090), 3500), tau=0.05, length=0.18, mix_db=-17)

def c_vowel_cancel():                                # breathy "ow" closing on C5
    d = 0.2
    x = t(d)
    sig = vowel(523.25, d, "ae", "oo", 0.08, curve=0.9, widths=(380, 550, 700), top=3000)
    k = np.minimum(x / 0.09, 1.0) ** 0.9
    breath = bp(rng.standard_normal(len(x)), 500, 1800) * (0.6 - 0.35 * k)
    return room(lp((sig + 0.5 * breath * np.abs(sig).max()) * env(d, 0.015, 0.070), 2000), tau=0.04, length=0.12, mix_db=-20)

def keep_stream(old_fn, new_fn):
    """Render new_fn with its own noise generator, and run old_fn only to advance the shared one.
    The sounds after this concept then get exactly the same noise as before, so they stay byte-identical."""
    def run():
        global rng
        old_fn()
        shared, rng = rng, np.random.default_rng(31)
        try:
            return new_fn()
        finally:
            rng = shared
    return run

CONCEPTS[2] = ("futuristic", 3, "vowel", keep_stream(f3_confirm, a_vowel_confirm), keep_stream(f3_cancel, a_vowel_cancel))


# =====================================================================
# Organic 5 "Breath", re-imagined in all banks: blown pipe with audible air; the gentlest.
# a: air becomes a note (confirm) or a note becomes air (cancel). b: shakuhachi. c: ocarina.
# =====================================================================
def tone_air(f, dur, attack, release, tone_c, air_c, harm=(1.0, 0.2, 0.07), band=(0.7, 2.2)):
    """Pipe tone plus band-limited breath, each with its own level curve over time."""
    x = t(dur)
    ph = phase(f)
    tone = sum(a * np.sin((n + 1) * ph) for n, a in enumerate(harm))
    fm = float(np.mean(f))
    air = bp(rng.standard_normal(len(x)), fm * band[0], fm * band[1])
    air = air / np.abs(air).max()
    a = np.minimum(x / attack, 1.0) * np.minimum((dur - x) / release, 1.0)
    return (tone * tone_c + air * air_c) * a

def a_o5_confirm():                                  # breath condenses into a tone that rises a fourth
    d = 0.24
    x = t(d)
    f = slur(783.99, 1046.5, d, 0.110, 0.010)                                 # G5 -> C6
    tone_c = np.clip((x - 0.015) / 0.06, 0, 1)
    air_c = 0.25 + 0.9 * np.exp(-x / 0.04)
    return room(tone_air(f, d, 0.015, 0.090, tone_c, air_c), tau=0.05, length=0.18, mix_db=-19, lo=400, hi=5000)

def a_o5_cancel():                                   # the tone dissolves into breath, sighing down a minor third
    d = 0.2
    x = t(d)
    f = glide(698.46, 587.33, d, 1.3)                                         # F5 -> D5
    tone_c = np.exp(-x / 0.05)
    air_c = 0.25 + 0.6 * np.clip(x / 0.08, 0, 1)
    return room(lp(tone_air(f, d, 0.012, 0.120, tone_c, air_c), 3000), tau=0.035, length=0.12, mix_db=-23, lo=300, hi=3500)

def b_o5_confirm():                                  # shakuhachi: breathy attack, scoop up into A5, step up to D6
    d = 0.24
    x = t(d)
    scoop = 2 ** (-2.0 * np.exp(-x / 0.015) / 12)                             # kari: bend up into the note
    step = (1174.66 / 880.0) ** (1 / (1 + np.exp(-(x - 0.12) / 0.008)))
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * x) * np.clip((x - 0.13) / 0.05, 0, 1)
    f = 880.0 * scoop * step * vib
    tone_c = np.clip(x / 0.012, 0, 1)
    air_c = 0.45 + 1.3 * np.exp(-x / 0.02)                                    # muraiki: noisy attack
    return room(tone_air(f, d, 0.008, 0.080, tone_c, air_c, harm=(1.0, 0.3, 0.12), band=(0.6, 3.0)),
                tau=0.05, length=0.18, mix_db=-20, lo=400, hi=5000)

def b_o5_cancel():                                   # shakuhachi: G5 bends down a whole tone, air takes over
    d = 0.18
    x = t(d)
    f = 783.99 * 2 ** (-2.0 * np.clip(x / 0.12, 0, 1) ** 1.5 / 12)            # meri: bend down
    tone_c = np.exp(-x / 0.07)
    air_c = 0.5 + 0.6 * np.clip(x / 0.1, 0, 1)
    return room(lp(tone_air(f, d, 0.008, 0.100, tone_c, air_c, harm=(1.0, 0.25, 0.08), band=(0.6, 2.5)), 2800),
                tau=0.035, length=0.12, mix_db=-23, lo=300, hi=3500)

def c_o5_confirm():                                  # ocarina: round tone slurring up a major sixth
    d = 0.24
    x = t(d)
    f = slur(659.26, 1108.73, d, 0.100, 0.006)                                # E5 -> C#6
    tone_c = np.ones(len(x))
    air_c = 0.12 + 0.6 * np.exp(-x / 0.01)                                    # soft puff, then nearly pure
    return room(tone_air(f, d, 0.020, 0.080, tone_c, air_c, harm=(1.0, 0.06, 0.02), band=(0.8, 2.0)),
                tau=0.05, length=0.18, mix_db=-18, lo=400, hi=5000)

def c_o5_cancel():                                   # ocarina: soft slide down a major third
    d = 0.18
    x = t(d)
    f = glide(880.0, 698.46, d, 1.0)                                          # A5 -> F5
    tone_c = np.ones(len(x))
    air_c = 0.15 + 0.4 * np.exp(-x / 0.01)
    return room(lp(tone_air(f, d, 0.015, 0.100, tone_c, air_c, harm=(1.0, 0.05, 0.0), band=(0.8, 1.8)), 2400),
                tau=0.04, length=0.12, mix_db=-21, lo=300, hi=3000)

CONCEPTS[9] = ("organic", 5, "breath", a_o5_confirm, a_o5_cancel)

# =====================================================================
# Futuristic 4 "Bloom", re-voiced in all banks: richer chords than a triad, brighter source,
# brightness opening further. Confirm rolls the chord upward and opens; cancel rolls a reduced
# voicing downward and closes. No semitones between voices, so nothing turns dissonant.
#   a: F add9 (F5 C6 G6 A6)   b: F 6/9 (F5 A5 D6 G6)   c: quartal, stacked fourths (D5 G5 C6 F6)
# =====================================================================
def bright_voice(f, dur, attack, tau, bright, nharm=14, detune=6.0):
    """Two detuned sawtooth-like voices; `bright` (array) sets how fast the harmonics fall off."""
    x = t(dur)
    out = np.zeros(len(x))
    for det in (-detune / 2, detune / 2):
        ph = 2 * np.pi * f * 2 ** (det / 1200) * x
        for n in range(1, nharm + 1):
            if n * f > 7000:
                break
            out += np.sin(n * ph) * bright ** (n - 1) / n ** 0.7
    return out * np.minimum(x / attack, 1.0) * np.exp(-np.maximum(x - attack, 0) / tau)

def rolled(freqs, d, stagger, attack, tau, b0, b1, b_time, level_step=0.08, lp_hz=5000, tail=-17):
    buf = np.zeros(int(SR * (d + 0.02)))
    for i, f in enumerate(freqs):
        di = d - stagger * i
        x = t(di)
        bright = b0 + (b1 - b0) * np.minimum(x / b_time, 1.0) if b1 >= b0 else b1 + (b0 - b1) * np.exp(-x / b_time)
        place(buf, (1.0 - level_step * i) * bright_voice(f, di, attack, tau, bright), stagger * i)
    return room(lp(buf, lp_hz), tau=0.05, length=0.16, mix_db=tail)

CHORDS = {
    "a": ((698.46, 1046.5, 1567.98, 1760.0), (1567.98, 1046.5, 698.46)),     # F add9 / G6 C6 F5
    "b": ((698.46, 880.0, 1174.66, 1567.98), (1174.66, 880.0, 698.46)),      # F 6/9 / D6 A5 F5
    "c": ((587.33, 783.99, 1046.5, 1396.91), (1046.5, 783.99, 587.33)),      # quartal D5 G5 C6 F6 / C6 G5 D5
}

def bloom_confirm(bank):
    tau = 0.066 if bank == "a" else 0.076            # add9's top note enters last, so it decays a bit faster
    return rolled(CHORDS[bank][0], 0.26, 0.022, 0.025, tau, 0.25, 0.85, 0.13, lp_hz=5500, tail=-17)

def bloom_cancel(bank):
    return rolled(CHORDS[bank][1], 0.2, 0.020, 0.015, 0.055, 0.7, 0.15, 0.05, level_step=-0.1, lp_hz=2600, tail=-21)

CONCEPTS[3] = ("futuristic", 4, "bloom", keep_stream(f4_confirm, lambda: bloom_confirm("a")),
               keep_stream(f4_cancel, lambda: bloom_cancel("a")))


SLUGS = [("futuristic", 1, "step"), ("futuristic", 2, "glass"), ("futuristic", 3, "vowel"), ("futuristic", 4, "bloom"),
         ("futuristic", 5, "tick"), ("organic", 1, "wood"), ("organic", 2, "water"), ("organic", 3, "bird"),
         ("organic", 4, "pluck"), ("organic", 5, "breath")]

def bank_concepts(prefix):
    g = globals()
    out = []
    for taste, num, slug in SLUGS:
        k = f"{prefix}_{taste[0]}{num}"
        if slug == "bloom":
            out.append((taste, num, slug, keep_stream(g[k + "_confirm"], lambda p=prefix: bloom_confirm(p)),
                        keep_stream(g[k + "_cancel"], lambda p=prefix: bloom_cancel(p))))
        elif slug == "vowel":
            out.append((taste, num, slug, keep_stream(g[k + "_confirm"], g[prefix + "_vowel_confirm"]),
                        keep_stream(g[k + "_cancel"], g[prefix + "_vowel_cancel"])))
        else:
            out.append((taste, num, slug, g[k + "_confirm"], g[k + "_cancel"]))
    return out

BANKS = {"a": CONCEPTS, "b": bank_concepts("b"), "c": bank_concepts("c")}
TARGET_MS = 245          # brief: -20 dB within 250 ms


def ms20(x):
    e = np.abs(x)
    return np.where(e > 0.1 * e.max())[0][-1] / SR * 1000


def fit(sig, target_ms):
    """Safety net for banks b and c: extra fade so the sound is 20 dB down by target_ms."""
    if ms20(sig) <= target_ms:
        return sig
    x = np.arange(len(sig)) / SR
    hold = 0.5 * target_ms / 1000
    lo, hi = 0.001, 1.0
    for _ in range(40):
        tau = (lo + hi) / 2
        if ms20(sig * np.exp(-np.maximum(x - hold, 0) / tau)) <= target_ms:
            lo = tau
        else:
            hi = tau
    return sig * np.exp(-np.maximum(x - hold, 0) / lo)


if __name__ == "__main__":
    import sys
    banks = sys.argv[1:] or list(BANKS)
    web = os.path.join(HERE, "web16")
    manifest = []
    for bank in banks:
        rng = np.random.default_rng(7)
        sub = "" if bank == "a" else bank
        for d in (os.path.join(OUT, sub), os.path.join(web, sub)):
            os.makedirs(d, exist_ok=True)
        for taste, num, slug, fc, fx in BANKS[bank]:
            for role, fn, db in (("confirm", fc, CONFIRM_DB), ("cancel", fx, CANCEL_DB)):
                name = f"{taste}_{num}_{slug}_{role}.wav"
                sig = finish(fn(), db)
                if bank != "a":
                    fitted = False
                    aim = TARGET_MS
                    while ms20(sig) > TARGET_MS and aim > 80:
                        sig = finish(fit(sig, aim), db); aim -= 8; fitted = True
                save(os.path.join(OUT, sub, name), sig, 24)
                save(os.path.join(web, sub, name), sig, 16)
                s = stats(sig); s.update(file=os.path.join(sub, name), bank=bank, taste=taste, num=num, slug=slug, role=role)
                manifest.append(s)
                print(f"{bank} {name:36s} -20dB@{s['ms20']:4d} ms  centroid {s['centroid']:5d} Hz  500-4k {s['band']:3d}%")
    json.dump(manifest, open(os.path.join(HERE, "manifest.json"), "w"), indent=1)
