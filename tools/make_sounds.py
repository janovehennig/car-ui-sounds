"""Car UI sound sketches: confirm / cancel, two tastes, five concepts each, in three banks.
Bank a: the sketches as briefed (20 files in ./sounds and ./web16).
Bank b "Tight": shorter decays, drier tails, crisper attacks, slightly brighter.
Bank c "Warm": softer attacks, lower filters, bright concepts a whole tone lower, wetter tails.
b and c go to ./sounds/<bank> and ./web16/<bank>. 48 kHz mono, 24-bit (sounds) and 16-bit (web16).
Deterministic (fixed seed per bank). Also writes manifest.json."""
import numpy as np, wave, os, json
from scipy.signal import butter, sosfilt, fftconvolve, lfilter, resample_poly

SR = 48000
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sounds")
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7)

# Bank knobs. Bank a must stay at the identity values so its files do not change.
BANKS = {
    "a": dict(att=1.0, decay=1.0, tail=0.0, lp=1.0, semi=0, hp=0, fit=None),
    "b": dict(att=0.7, decay=0.7, tail=-3.5, lp=1.12, semi=0, hp=0, fit=(210, 160)),
    "c": dict(att=1.8, decay=1.0, tail=1.5, lp=0.8, semi=-2, hp=380, fit=(245, 200)),
}
K = BANKS["a"]


# ---------------- helpers ----------------
def t(dur):
    return np.arange(int(SR * dur)) / SR

def env(dur, attack=0.003, tau=0.09):
    x = t(dur)
    attack, tau = attack * K["att"], tau * K["decay"]
    return np.minimum(x / attack, 1.0) * np.exp(-np.maximum(x - attack, 0) / tau)

def place(buf, sig, at):
    i = int(at * SR)
    n = min(len(sig), len(buf) - i)
    buf[i:i + n] += sig[:n]

def bp(sig, lo, hi, order=2):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), sig)

def lp(sig, fc, order=2):
    return sosfilt(butter(order, min(fc * K["lp"], 0.45 * SR), btype="low", fs=SR, output="sos"), sig)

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
    return sig + fftconvolve(sig, ir)[:len(sig)] * 10 ** ((mix_db + K["tail"]) / 20)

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
    attack, tau = attack * K["att"], tau * K["decay"]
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
        out += a * np.sin(2 * np.pi * f * r * x) * np.exp(-x / (tau * K["decay"]))
    out *= np.minimum(x / (0.0015 * K["att"]), 1.0)
    n = int(0.006 * SR)
    out[:n] += click * bp(rng.standard_normal(n), *click_band) * np.hanning(2 * n)[n:]
    return out

def bubble(f0, rise, tau, dur, level=1.0):
    """Water-drop bubble: decaying sine whose pitch rises as the bubble closes."""
    x = t(dur)
    f = f0 * (1 + rise * x / dur)
    return level * np.sin(phase(f)) * np.minimum(x / (0.002 * K["att"]), 1.0) * np.exp(-x / (tau * K["decay"]))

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
    place(buf, 0.85 * pluck(440.00, 0.30, 0.985, 2800) * np.exp(-t(0.30) / (0.10 * K["decay"])), 0.0)     # A4
    place(buf, 1.00 * pluck(659.26, 0.32, 0.988, 3200) * np.exp(-t(0.32) / (0.11 * K["decay"])), 0.100)   # E5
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
    a = np.minimum(x / (attack * K["att"]), 1.0) * np.minimum((dur - x) / release, 1.0)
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


def ms20(x):
    e = np.abs(x)
    return np.where(e > 0.1 * e.max())[0][-1] / SR * 1000


def fit(sig, target_ms):
    """Extra fade so the sound is 20 dB below its peak by target_ms. Bisection on the fade constant."""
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


def post(sig, role, centroid_a):
    """Bank-level changes after synthesis: transposition (bright concepts only), low cut."""
    if K["semi"] and centroid_a > 1200:
        r = 2 ** (-K["semi"] / 12)                       # more samples at the same rate = lower and longer
        sig = resample_poly(sig, int(round(400 * r)), 400)
    if K["hp"]:
        sig = hp(sig, K["hp"])
    return sig


if __name__ == "__main__":
    import sys
    banks = sys.argv[1:] or list(BANKS)
    web = os.path.join(HERE, "web16"); os.makedirs(web, exist_ok=True)
    manifest = []
    centroid_a = {}
    for bank in banks:
        K = BANKS[bank]
        rng = np.random.default_rng(7)
        sub = "" if bank == "a" else bank
        for d in (os.path.join(OUT, sub), os.path.join(web, sub)):
            os.makedirs(d, exist_ok=True)
        for taste, num, slug, fc, fx in CONCEPTS:
            for role, fn, db in (("confirm", fc, CONFIRM_DB), ("cancel", fx, CANCEL_DB)):
                name = f"{taste}_{num}_{slug}_{role}.wav"
                if bank == "a":
                    sig = finish(fn(), db)
                    centroid_a[name] = stats(sig)["centroid"]
                else:
                    raw = finish(post(fn(), role, centroid_a.get(name, 0)), db)
                    target = K["fit"][0 if role == "confirm" else 1]
                    aim = target                                 # finish() can lengthen a little: aim lower until it fits
                    for _ in range(12):
                        sig = finish(fit(raw, aim), db)
                        if ms20(sig) <= target:
                            break
                        aim -= 8
                save(os.path.join(OUT, sub, name), sig, 24)
                save(os.path.join(web, sub, name), sig, 16)
                s = stats(sig); s.update(file=os.path.join(sub, name), bank=bank, taste=taste, num=num, slug=slug, role=role)
                manifest.append(s)
                print(f"{bank} {name:36s} -20dB@{s['ms20']:4d} ms  centroid {s['centroid']:5d} Hz  500-4k {s['band']:3d}%")
    json.dump(manifest, open(os.path.join(HERE, "manifest.json"), "w"), indent=1)
