"""One-time generator for game sound assets (frontend/assets/sounds). Not used at runtime.

SFX are synthesized with numpy; the truco shouts use OpenAI TTS (gpt-4o-mini-tts) via the Emergent key.
"""
import asyncio
import io
import os
import wave

import numpy as np
from dotenv import load_dotenv

OUT = "/app/frontend/assets/sounds"
SR = 22050
os.makedirs(OUT, exist_ok=True)
rng = np.random.default_rng(7)


def save(name, sig):
    sig = np.clip(sig, -1, 1)
    data = (sig * 32767 * 0.9).astype(np.int16)
    with wave.open(f"{OUT}/{name}.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def t(sec):
    return np.linspace(0, sec, int(SR * sec), endpoint=False)


def env(n, attack=0.005, decay=8.0):
    x = np.arange(n) / SR
    a = np.minimum(1, x / attack)
    return a * np.exp(-decay * x)


def tone(freq, sec, decay=6.0, harm=(1, 0.5, 0.25)):
    x = t(sec)
    s = sum(h * np.sin(2 * np.pi * freq * (i + 1) * x) for i, h in enumerate(harm))
    return s * env(len(x), decay=decay) / sum(harm)


def noise_burst(sec, decay, lp=0.5):
    n = rng.standard_normal(int(SR * sec))
    # crude low-pass via moving average
    k = max(1, int(1 / lp))
    n = np.convolve(n, np.ones(k) / k, mode="same")
    return n * env(len(n), attack=0.002, decay=decay)


# card played on the felt: short soft slap
save("card", noise_burst(0.12, 45, lp=0.35) * 0.9)
# dealing: quick series of flicks
deal = np.zeros(int(SR * 0.6))
for i in range(5):
    b = noise_burst(0.07, 60, lp=0.5) * 0.7
    s = int(i * 0.11 * SR)
    deal[s:s + len(b)] += b
save("deal", deal)
# shuffle: riffle (dense crackle)
sh = np.zeros(int(SR * 0.9))
for i in range(40):
    b = noise_burst(0.03, 120, lp=0.6) * (0.25 + 0.4 * rng.random())
    s = int((0.02 + i * 0.02) * SR)
    sh[s:s + len(b)] += b
save("shuffle", sh)
# chips: two metallic clinks
chip = np.zeros(int(SR * 0.35))
for i, f in enumerate((2600, 3150)):
    c = tone(f, 0.25, decay=18, harm=(1, 0.6, 0.3)) * 0.5
    s = int(i * 0.07 * SR)
    chip[s:s + len(c)] += c
save("chips", chip)
# win: rising major arpeggio
win = np.concatenate([tone(f, 0.18, decay=5) for f in (523.25, 659.25, 783.99)] + [tone(1046.5, 0.6, decay=3)])
save("win", win * 0.8)
# lose: descending minor
lose = np.concatenate([tone(f, 0.25, decay=4) for f in (392.0, 349.23, 311.13)] + [tone(261.63, 0.7, decay=2.5)])
save("lose", lose * 0.7)
# lobby music: 8-bar relaxed loop (bass + chords + light shaker), ~16s
bpm, bars = 96, 8
beat = 60 / bpm
music = np.zeros(int(SR * beat * 4 * bars))
prog = [(220.0, (440.0, 523.25, 659.25)), (174.61, (349.23, 440.0, 523.25)),
        (196.0, (392.0, 493.88, 587.33)), (164.81, (329.63, 415.30, 493.88))]
for bar in range(bars):
    root, chord = prog[bar % 4]
    for b in range(4):
        s = int((bar * 4 + b) * beat * SR)
        bass = tone(root / 2 if b % 2 == 0 else root, beat * 0.95, decay=3, harm=(1, 0.3)) * 0.35
        music[s:s + len(bass)] += bass[: len(music) - s]
        if b in (1, 3):
            ch = sum(tone(f, beat * 0.9, decay=4, harm=(1, 0.2)) for f in chord) * 0.12
            music[s:s + len(ch)] += ch[: len(music) - s]
        sk = noise_burst(0.05, 80, lp=0.9) * 0.06
        for off in (0, 0.5):
            ss = s + int(off * beat * SR)
            music[ss:ss + len(sk)] += sk[: max(0, len(music) - ss)]
save("music", music * 0.8)


async def shouts():
    load_dotenv("/app/backend/.env")
    from emergentintegrations.llm.openai import OpenAITextToSpeech
    tts = OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"])
    lines = {"truco": "TRUCO!", "seis": "SEIS!", "nove": "NOVE!", "dez": "DEZ!", "doze": "DOZE!"}
    for name, text in lines.items():
        audio = await tts.generate_speech(
            text=text, model="gpt-4o-mini-tts", voice="onyx", response_format="mp3",
            instructions="Brazilian Portuguese. Shout this single word loudly and confidently, like a "
                         "player slamming the table in a heated truco game in a São Paulo bar. Short and punchy.")
        with open(f"{OUT}/{name}.mp3", "wb") as f:
            f.write(audio)
        print("ok", name, len(audio))


asyncio.run(shouts())
print(os.listdir(OUT))
