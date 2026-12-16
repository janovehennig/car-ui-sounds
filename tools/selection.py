"""Join a selection of sounds into one file for post-processing, and slice the processed file again.

  python3 tools/selection.py join  OUT.wav  f1a f2c f3c f4c f5a o1a o2a o3c o4c o5c
  python3 tools/selection.py slice IN.wav   OUT_FOLDER

IDs: taste letter (f = futuristic, o = organic), concept number, bank letter, as on the dev page.
Each ID brings two sounds, confirm then cancel, in the order given.

Layout of the joined file (fixed grid, so slicing needs no detection):
  - 1 s of silence, then one slot of SLOT seconds per sound, then 1 s of silence.
  - Each sound starts exactly at the start of its slot.
  - WAV cue markers name each slot, e.g. "f1a confirm".
  - A text file next to it (same name, .txt) lists slot, start time and target file name.

Post-processing rules, so slicing works: keep the sample rate, keep the length, do not trim or
shift the start. Effects tails may run up to the next slot start.

Slicing reads the layout from the .txt written by join (pass the joined file's .txt with --layout, or keep
a copy next to the processed file). Each slice runs from its slot start to GAP_S before the next slot
start, untrimmed and unfaded, so added room stays intact. Channels and 24-bit depth are kept.

  python3 tools/selection.py slice IN.wav OUT_FOLDER --layout private/selection/selection_for_post.txt [--trim]

Start: if processing moved a soft attack slightly before the slot start, the slice begins where the
attack begins (up to PREROLL_S earlier). With --trim, the slice ends once the room has decayed TRIM_DB
below the sound's peak (5 ms RMS, loudest channel), followed by a FADE_S raised-cosine fade.
"""
import json, os, struct, sys, wave
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MASTERS = os.path.join(HERE, "sounds")          # 24-bit renders from make_sounds.py
LEAD, SLOT, TAIL = 1.0, 1.0, 1.0
GAP_S = 0.010                                   # slices end this long before the next slot start
PREROLL_S = 0.010                               # look this far before the slot start for an early attack
ONSET_DBFS = -80                                # an early attack counts from this level
TRIM_DB = 60                                    # --trim: the tail ends this far below the sound's peak
FADE_S = 0.030                                  # --trim: fade-out length after that point
TASTES = {"f": "futuristic", "o": "organic"}
SLUGS = {("futuristic", 1): "step", ("futuristic", 2): "glass", ("futuristic", 3): "vowel", ("futuristic", 4): "bloom",
         ("futuristic", 5): "tick", ("organic", 1): "wood", ("organic", 2): "water", ("organic", 3): "bird",
         ("organic", 4): "pluck", ("organic", 5): "breath"}


def read(path):
    with wave.open(path) as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        x = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(x >= 2 ** 23, x - 2 ** 24, x) / 2 ** 23
    elif sw == 2:
        x = np.frombuffer(raw, "<i2") / 32768
    elif sw == 4:
        x = np.frombuffer(raw, "<i4") / 2 ** 31
    else:
        sys.exit(f"{path}: unsupported sample width {sw}")
    return x.reshape(-1, ch), sr


def write(path, x, sr, bits=24, cues=None):
    """Write PCM WAV (mono or multi-channel) with optional cue markers [(sample, label)]."""
    if x.ndim == 1:
        x = x[:, None]
    ch = x.shape[1]
    if bits == 24:                                  # same scale as read(), so a copy is bit-exact
        q = np.clip(np.round(x * 2 ** 23), -2 ** 23, 2 ** 23 - 1).astype(np.int32).reshape(-1)
        data = (q & 0xFFFFFF).astype("<u4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    else:
        data = np.clip(np.round(x * 32768), -32768, 32767).astype("<i2").tobytes()
    fmt = struct.pack("<HHIIHH", 1, ch, sr, sr * ch * bits // 8, ch * bits // 8, bits)
    chunks = [b"fmt " + struct.pack("<I", len(fmt)) + fmt, b"data" + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")]
    if cues:
        cue = struct.pack("<I", len(cues)) + b"".join(
            struct.pack("<II4sIII", i + 1, pos, b"data", 0, 0, pos) for i, (pos, _) in enumerate(cues))
        chunks.append(b"cue " + struct.pack("<I", len(cue)) + cue)
        adtl = b"adtl"
        for i, (_, label) in enumerate(cues):
            txt = label.encode() + b"\0"
            body = struct.pack("<I", i + 1) + txt + (b"\0" if len(txt) % 2 else b"")
            adtl += b"labl" + struct.pack("<I", 4 + len(txt)) + body
        chunks.append(b"LIST" + struct.pack("<I", len(adtl)) + adtl)
    body = b"WAVE" + b"".join(chunks)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)


def parse(sid):
    sid = sid.strip().lower()
    taste, num, bank = TASTES.get(sid[:1]), int(sid[1:-1]), sid[-1]
    slug = SLUGS.get((taste, num))
    if not taste or not slug or bank not in "abc":
        sys.exit(f"Unknown sound ID: {sid}")
    return taste, num, slug, bank


def join(out, ids):
    slots = []
    for sid in ids:
        taste, num, slug, bank = parse(sid)
        for role in ("confirm", "cancel"):
            name = f"{taste}_{num}_{slug}_{role}.wav"
            src = os.path.join(MASTERS, "" if bank == "a" else bank, name)
            if not os.path.exists(src):
                sys.exit(f"Missing master: {src}. Run make_sounds.py first.")
            slots.append(dict(id=sid, role=role, file=name, src=src))
    sr = None
    sigs = []
    for s in slots:
        x, r = read(s["src"])
        sr = sr or r
        if r != sr:
            sys.exit(f"{s['src']}: sample rate {r}, expected {sr}")
        if len(x) / sr > SLOT:
            sys.exit(f"{s['src']} is longer than a slot ({SLOT} s)")
        sigs.append(x[:, 0])
    n = int((LEAD + SLOT * len(slots) + TAIL) * sr)
    buf = np.zeros(n)
    cues = []
    for i, (s, x) in enumerate(zip(slots, sigs)):
        at = int((LEAD + SLOT * i) * sr)
        buf[at:at + len(x)] += x
        s["start_s"] = LEAD + SLOT * i
        cues.append((at, f"{s['id']} {s['role']}"))
    write(out, buf, sr, 24, cues)
    layout = dict(sample_rate=sr, lead_s=LEAD, slot_s=SLOT, tail_s=TAIL, length_samples=n,
                  slots=[{k: s[k] for k in ("id", "role", "file", "start_s")} for s in slots])
    base = os.path.splitext(out)[0]
    with open(base + ".txt", "w") as f:
        f.write(f"Joined selection: {os.path.basename(out)}\n")
        f.write(f"{sr} Hz, 24-bit, mono, {n / sr:.1f} s. Keep the sample rate and length; do not trim or shift the start.\n\n")
        f.write("slot  start    ID    role     file\n")
        for i, s in enumerate(layout["slots"]):
            f.write(f"{i + 1:4d}  {s['start_s']:5.1f} s  {s['id']:4s}  {s['role']:7s}  {s['file']}\n")
        f.write("\nlayout (used by slicing): " + json.dumps(layout) + "\n")
    print(f"Wrote {out} ({n / sr:.1f} s, {len(slots)} sounds) and {base}.txt")


def load_layout(path):
    for cand in (path if path.endswith(".txt") else os.path.splitext(path)[0] + ".txt",):
        if os.path.exists(cand):
            for line in open(cand):
                if line.startswith("layout (used by slicing): "):
                    return json.loads(line.split(": ", 1)[1])
    sys.exit(f"No layout file next to {path}. Copy the .txt written by join next to it, with the same name.")


def envelope_db(y, sr, win_s=0.005):
    k = np.ones(max(1, int(win_s * sr))) / max(1, int(win_s * sr))
    return 10 * np.log10(np.max([np.convolve(y[:, c] ** 2, k, "same") for c in range(y.shape[1])], axis=0) + 1e-20)


def slice_(src, out_dir, layout=None, trim=False):
    layout = layout or load_layout(src)
    x, sr = read(src)
    if sr != layout["sample_rate"]:
        sys.exit(f"Sample rate changed: {sr} Hz, expected {layout['sample_rate']} Hz.")
    if abs(len(x) - layout["length_samples"]) > sr * 0.05:
        print(f"Warning: length changed by {(len(x) - layout['length_samples']) / sr * 1000:.0f} ms. Slices assume the start was not shifted.")
    os.makedirs(out_dir, exist_ok=True)
    for s in layout["slots"]:
        a = int(round(s["start_s"] * sr))
        b = min(len(x), int(round((s["start_s"] + layout["slot_s"] - GAP_S) * sr)))
        pre = np.abs(x[a - int(PREROLL_S * sr):a]).max(axis=1)
        loud = np.where(pre > 10 ** (ONSET_DBFS / 20))[0]
        early = len(pre) - loud[0] if len(loud) else 0
        a -= early
        y = x[a:b].copy()
        if np.abs(y).max() == 0:
            sys.exit(f"Slot {s['id']} {s['role']} is silent.")
        note = f"starts {early / sr * 1000:.1f} ms early" if early else ""
        if trim:
            e = envelope_db(y, sr)
            end = int(np.where(e > e.max() - TRIM_DB)[0][-1])
            fade = int(FADE_S * sr)
            y = y[:min(len(y), end + fade)]
            n = len(y) - end
            if n > 0:
                y[end:] *= (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n)))[:, None]
        write(os.path.join(out_dir, s["file"]), y, sr, 24)
        print(f"{s['id']} {s['role']:7s} -> {os.path.join(out_dir, s['file'])} ({len(y) / sr * 1000:.0f} ms, {y.shape[1]} ch) {note}")


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "join":
        join(sys.argv[2], sys.argv[3:])
    elif len(sys.argv) >= 4 and sys.argv[1] == "slice":
        rest = sys.argv[4:]
        trim = "--trim" in rest
        lay = load_layout(rest[rest.index("--layout") + 1]) if "--layout" in rest else None
        slice_(sys.argv[2], sys.argv[3], lay, trim)
    else:
        sys.exit(__doc__)
