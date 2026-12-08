"""One-time generator: original samba / pagode lobby loop (frontend/assets/sounds/music.wav).
100% synthesized here (own composition) -> no copyright. Not used at runtime."""
import wave

import numpy as np

SR = 22050
BPM = 98
Q = 60 / BPM          # quarter note
S = Q / 4             # 16th note
BARS = 12
rng = np.random.default_rng(7)
total = int(SR * Q * 4 * BARS)
out = np.zeros(total + SR * 2)


def t(sec):
    return np.arange(int(SR * sec)) / SR


def add(sig, at, vol=1.0):
    s = int(at * SR)
    e = min(len(out), s + len(sig))
    if e > s:
        out[s:e] += sig[: e - s] * vol


def surdo(open_=True):
    x = t(0.6)
    f = 70 * np.exp(-4 * x) + 52
    s = np.sin(2 * np.pi * np.cumsum(f) / SR)
    return s * np.exp(-(4 if open_ else 14) * x) * 0.9


def ganza(acc):
    n = rng.standard_normal(int(SR * 0.06))
    n = np.diff(n, prepend=0)
    return n * np.exp(-45 * t(0.06)) * (0.10 if acc else 0.05)


def tamborim():
    x = t(0.08)
    return (np.sin(2 * np.pi * 1250 * x) * 0.5 + rng.standard_normal(len(x)) * 0.3) * np.exp(-55 * x) * 0.22


def agogo(high):
    x = t(0.25)
    f = 1180 if high else 880
    return (np.sin(2 * np.pi * f * x) + 0.4 * np.sin(2 * np.pi * f * 2.76 * x)) * np.exp(-14 * x) * 0.09


_ks: dict = {}


def pluck(freq, sec=0.5, bright=0.5):
    """Karplus-Strong plucked string (cavaquinho / violão 7 cordas), cached per pitch."""
    key = (round(freq, 2), sec, bright)
    if key not in _ks:
        n = int(SR * sec)
        p = max(2, int(SR / freq))
        buf = rng.uniform(-1, 1, p)
        y = np.empty(n)
        for i in range(n):
            y[i] = buf[i % p]
            buf[i % p] = 0.996 * (bright * buf[i % p] + (1 - bright) * buf[(i + 1) % p])
        _ks[key] = y
    return _ks[key]


def flute(freq, sec):
    x = t(sec)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.5 * x)
    ph = 2 * np.pi * np.cumsum(freq * vib) / SR
    env = np.minimum(1, x / 0.03) * np.exp(-1.6 * x)
    return (np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.02 * rng.standard_normal(len(x))) * env * 0.22


def hz(n):  # midi -> Hz
    return 440 * 2 ** ((n - 69) / 12)


# classic samba harmony: C6 - A7 - Dm7 - G7 (I - VI7 - ii - V7)
CHORDS = [[60, 64, 67, 69], [61, 64, 67, 69], [62, 65, 69, 72], [59, 62, 65, 67]]
BASS = [[36, 43, 40, 43], [33, 40, 37, 40], [38, 45, 41, 45], [31, 38, 35, 31]]  # 7-string "baixaria"
# cavaquinho strum pattern on 16ths (1 = down accent, 2 = soft)
STRUM = [1, 0, 2, 1, 0, 2, 1, 0, 1, 0, 2, 1, 0, 2, 1, 0]
TAMB = [1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 1, 0, 1, 0, 1]  # teleco-teco feel
# original melody (midi, length in 16ths), 2 bars per phrase, major with chromatic approach tones
PHRASES = [
    [(72, 2), (74, 1), (76, 3), (74, 2), (72, 2), (69, 2), (67, 4), (0, 2), (69, 1), (70, 1), (71, 2), (72, 4), (74, 2), (76, 6)],
    [(77, 2), (76, 1), (74, 3), (72, 2), (69, 2), (72, 2), (74, 4), (0, 2), (71, 1), (72, 1), (74, 2), (76, 2), (74, 2), (72, 8)],
]

for bar in range(BARS):
    b0 = bar * 4 * Q
    ci = bar % 4
    # surdo: muted on 1, open (stronger) on 3 -> samba "marcação"
    add(surdo(False), b0, 0.6)
    add(surdo(True), b0 + 2 * Q, 0.9)
    for k in range(16):
        at = b0 + k * S
        add(ganza(k % 4 == 0 or k % 4 == 3), at)
        if TAMB[k] and bar >= 1:
            add(tamborim(), at)
        if STRUM[k]:
            vol = 0.11 if STRUM[k] == 1 else 0.06
            for j, n in enumerate(CHORDS[ci]):
                add(pluck(hz(n + 12), 0.35, 0.5), at + j * 0.008, vol)
    for j, n in enumerate(BASS[ci]):
        add(pluck(hz(n), 0.9, 0.6), b0 + j * Q, 0.30)
    if bar % 2 == 1:  # agogô answer
        for k, hi in ((0, True), (2, False), (3, True), (6, False), (8, True), (11, False)):
            add(agogo(hi), b0 + k * S * 2)
    if bar >= 4 and bar % 2 == 0:  # melody enters after the groove is set
        ph = PHRASES[(bar // 2) % 2]
        pos = b0
        for n, ln in ph:
            if n:
                add(flute(hz(n), ln * S * 1.1), pos)
            pos += ln * S

sig = out[:total]
# tiny fade at edges so the loop is seamless
f = int(SR * 0.01)
sig[:f] *= np.linspace(0, 1, f)
sig[-f:] *= np.linspace(1, 0, f)
sig = sig / (np.max(np.abs(sig)) + 1e-9) * 0.8
with wave.open("/app/frontend/assets/sounds/music.wav", "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((sig * 32767).astype(np.int16).tobytes())
print("samba ok", round(len(sig) / SR, 1), "s")
