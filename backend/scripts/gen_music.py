"""One-time generator: upbeat lobby music loop (frontend/assets/sounds/music.wav). Not used at runtime."""
import wave

import numpy as np

SR = 22050
BPM = 128
BEAT = 60 / BPM
BARS = 8
rng = np.random.default_rng(3)
out = np.zeros(int(SR * BEAT * 4 * BARS) + SR)


def t(sec):
    return np.arange(int(SR * sec)) / SR


def add(sig, at):
    s = int(at * SR)
    e = min(len(out), s + len(sig))
    out[s:e] += sig[: e - s]


def kick():
    x = t(0.25)
    f = 120 * np.exp(-18 * x) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-9 * x) * 0.9


def hat():
    n = rng.standard_normal(int(SR * 0.05))
    n = np.diff(n, prepend=0)  # bright
    return n * np.exp(-60 * t(0.05)) * 0.12


def clap():
    n = rng.standard_normal(int(SR * 0.15))
    return n * np.exp(-25 * t(0.15)) * 0.25


def pluck(freq, sec, vol):
    x = t(sec)
    s = np.sign(np.sin(2 * np.pi * freq * x)) * 0.4 + np.sin(2 * np.pi * freq * 2 * x) * 0.3
    return s * np.exp(-7 * x) * vol


def bass(freq, sec):
    x = t(sec)
    return (np.sin(2 * np.pi * freq * x) + 0.4 * np.sin(2 * np.pi * freq * 2 * x)) * np.exp(-5 * x) * 0.35


# C - G - Am - F (happy pop progression), brazilian-ish syncopated melody on top
prog = [(130.81, (523.25, 659.25, 783.99)), (98.0, (493.88, 587.33, 783.99)),
        (110.0, (440.0, 523.25, 659.25)), (87.31, (440.0, 523.25, 698.46))]
melody = [784, 0, 880, 784, 659, 0, 587, 659, 784, 0, 659, 0, 523, 587, 659, 0]
for bar in range(BARS):
    root, chord = prog[bar % 4]
    b0 = bar * 4 * BEAT
    for b in range(4):
        add(kick(), b0 + b * BEAT)
        add(hat(), b0 + (b + 0.5) * BEAT)
        if b in (1, 3):
            add(clap(), b0 + b * BEAT)
        for off in (0, 0.5):  # pumping octave bass
            add(bass(root * (2 if off else 1), BEAT * 0.45), b0 + (b + off) * BEAT)
    for k in (0.5, 1.5, 2.5, 3.5):  # off-beat chord stabs
        for f in chord:
            add(pluck(f, BEAT * 0.4, 0.07), b0 + k * BEAT)
    if bar % 2 == 1 or bar >= 4:
        for i, f in enumerate(melody):
            if f:
                add(pluck(f, BEAT * 0.3, 0.09), b0 + i * BEAT / 4)

sig = out[: int(SR * BEAT * 4 * BARS)]
sig = sig / (np.max(np.abs(sig)) + 1e-9) * 0.85
with wave.open("/app/frontend/assets/sounds/music.wav", "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((sig * 32767).astype(np.int16).tobytes())
print("music ok", len(sig) / SR, "s")
