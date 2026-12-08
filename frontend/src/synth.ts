// Procedural table sounds for the web build (Web Audio API, no audio files) + pt-BR speech callouts.
// Every function is a silent no-op where Web Audio isn't available (native builds use the bundled files).

type Ctx = AudioContext;
let ctx: Ctx | null = null;
let unlocked = false;

function audio(): Ctx | null {
  if (typeof window === "undefined") return null;
  const AC = (window as any).AudioContext || (window as any).webkitAudioContext;
  if (!AC) return null;
  if (!ctx) ctx = new AC() as Ctx;
  return ctx;
}

/** Browsers start audio suspended: resume it (and warm up speech) on the first tap/click. */
export function installUnlock() {
  if (typeof document === "undefined" || unlocked) return;
  const unlock = () => {
    const c = audio();
    c?.resume().catch(() => undefined);
    try {
      const u = new (window as any).SpeechSynthesisUtterance("");
      u.volume = 0;
      window.speechSynthesis?.speak(u);
    } catch {
      // speech unsupported
    }
    unlocked = true;
    ["pointerdown", "touchstart", "keydown"].forEach((e) => document.removeEventListener(e, unlock, true));
  };
  ["pointerdown", "touchstart", "keydown"].forEach((e) => document.addEventListener(e, unlock, true));
}

function noiseBuffer(c: Ctx, seconds: number) {
  const buf = c.createBuffer(1, Math.ceil(c.sampleRate * seconds), c.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  return buf;
}

/** Filtered noise burst with a fast decay — the base of every card sound. */
function noise(at: number, dur: number, freq: number, q: number, gain: number, type: BiquadFilterType = "bandpass") {
  const c = audio();
  if (!c) return;
  const src = c.createBufferSource();
  src.buffer = noiseBuffer(c, dur);
  const f = c.createBiquadFilter();
  f.type = type;
  f.frequency.value = freq;
  f.Q.value = q;
  const g = c.createGain();
  const t = c.currentTime + at;
  g.gain.setValueAtTime(gain, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  src.connect(f).connect(g).connect(c.destination);
  src.start(t);
  src.stop(t + dur);
}

function tone(at: number, dur: number, freq: number, gain: number, type: OscillatorType = "sine", toFreq?: number) {
  const c = audio();
  if (!c) return;
  const o = c.createOscillator();
  o.type = type;
  const g = c.createGain();
  const t = c.currentTime + at;
  o.frequency.setValueAtTime(freq, t);
  if (toFreq) o.frequency.exponentialRampToValueAtTime(toFreq, t + dur);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(gain, t + 0.012);
  g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
  o.connect(g).connect(c.destination);
  o.start(t);
  o.stop(t + dur + 0.02);
}

const NOTE = (semi: number) => 440 * Math.pow(2, semi / 12);

export const synth = {
  available: () => !!audio(),
  /** crisp card flick, `count` times (dealing) */
  flick(count = 1) {
    for (let i = 0; i < count; i++) noise(i * 0.11, 0.06, 3800, 1.2, 0.55, "highpass");
  },
  /** heavier slap of a card hitting the felt */
  slap() {
    noise(0, 0.09, 2400, 0.9, 0.7);
    noise(0, 0.16, 180, 0.8, 0.9, "lowpass");
    tone(0, 0.12, 120, 0.35, "sine", 60);
  },
  /** assertive table-slap impact for TRUCO / SEIS / NOVE / DOZE; `level` 1..4 grows heavier with each raise */
  impact(level = 1) {
    const k = Math.min(4, Math.max(1, level));
    noise(0, 0.08, 2600, 0.9, 0.6 + 0.1 * k);               // palm crack on the table
    noise(0, 0.3 + 0.08 * k, 700, 0.6, 0.8 + 0.1 * k, "lowpass");
    tone(0, 0.3 + 0.08 * k, 150 - 15 * k, 0.5 + 0.1 * k, "sawtooth", 45);
    tone(0.02, 0.25, NOTE(7 + 2 * k), 0.12 + 0.03 * k, "square", NOTE(19 + 2 * k));
    for (let i = 1; i < k; i++) noise(0.09 * i, 0.07, 2200, 0.9, 0.35);  // extra knocks
  },
  /** ALL IN: heavy bass drop + chip-stack slam + rising tension sweep */
  allin() {
    tone(0, 0.7, 110, 0.75, "sine", 32);
    tone(0, 0.5, 220, 0.25, "sawtooth", 55);
    [0.05, 0.09, 0.12, 0.16, 0.19].forEach((t) => noise(t, 0.05, 5200, 2, 0.4, "bandpass"));
    noise(0.05, 0.25, 300, 0.7, 0.8, "lowpass");
    tone(0.3, 0.9, 200, 0.12, "sawtooth", 1400);
    noise(0.3, 0.9, 1200, 0.4, 0.15, "highpass");
  },
  /** reel spin tick */
  reelTick() {
    noise(0, 0.025, 3800, 2, 0.18);
  },
  /** heavier thud when a reel stops */
  reelStop() {
    tone(0, 0.14, 140, 0.45, "sine", 60);
    noise(0, 0.06, 900, 1, 0.3, "lowpass");
  },
  /** coin-cascade chime on wins */
  coins() {
    [0, 0.07, 0.14, 0.21, 0.28, 0.35].forEach((t, i) => tone(t, 0.12, NOTE(12 + (i % 3) * 4), 0.14, "triangle"));
  },
  /** line win: rising brass/chime arpeggio, then rapid coin clinks */
  lineWin(clinks = 6) {
    [0, 4, 7, 12, 16].forEach((n, i) => {
      tone(i * 0.1, 0.22, NOTE(n), 0.2, "sawtooth");
      tone(i * 0.1, 0.25, NOTE(n + 12), 0.1, "triangle");
    });
    for (let i = 0; i < clinks; i++) {
      noise(0.55 + i * 0.08, 0.04, 5400, 2.4, 0.4, "bandpass");
      tone(0.55 + i * 0.08, 0.07, 2600 + (i % 3) * 300, 0.09, "triangle");
    }
  },
  /** big win: impact + celebratory chords + rolling coin shower, `energy` 1..3 */
  bigWin(energy = 1) {
    const e = Math.min(3, Math.max(1, energy));
    tone(0, 0.5, 120, 0.6, "sine", 40);
    noise(0, 0.25, 600, 0.7, 0.7, "lowpass");
    [[0, 4, 7], [5, 9, 12], [7, 11, 14], [12, 16, 19]].forEach((ch, i) =>
      ch.forEach((n) => tone(0.12 + i * 0.22, 0.4, NOTE(n), 0.11 + 0.02 * e, "square")));
    const coins = 10 + e * 8;
    for (let i = 0; i < coins; i++) {
      const t = 0.3 + i * (1.4 / coins) + Math.random() * 0.03;
      noise(t, 0.05, 4800 + Math.random() * 1500, 2.2, 0.35, "bandpass");
      tone(t, 0.08, 2200 + Math.random() * 1400, 0.07, "triangle");
    }
  },
  /** full-grid 10x: build-up sweep, triumphant chord burst, cascading chimes */
  jackpot() {
    tone(0, 1.0, 180, 0.18, "sawtooth", 1600);
    noise(0, 1.0, 900, 0.5, 0.25, "highpass");
    [0, 4, 7, 12, 16, 19].forEach((n) => tone(1.0, 1.1, NOTE(n), 0.12, "square"));
    tone(1.0, 0.6, 90, 0.7, "sine", 40);
    for (let i = 0; i < 28; i++) tone(1.15 + i * 0.06, 0.12, NOTE(19 + (i % 7) * 2), 0.08, "triangle");
  },
  /** big fanfare for 10x / mega wins */
  fanfare() {
    [0, 4, 7, 12].forEach((n, i) => tone(i * 0.12, 0.3, NOTE(n), 0.2, "square"));
    tone(0.5, 0.9, NOTE(12), 0.22, "sawtooth");
    tone(0.5, 0.9, NOTE(16), 0.16, "triangle");
    [0.5, 0.6, 0.7, 0.8].forEach((t) => noise(t, 0.05, 5200, 2, 0.3, "bandpass"));
  },
  /** bar crowd cheer: whooping noise swell + two whistles */
  cheer() {
    noise(0, 0.9, 1400, 0.7, 0.35, "bandpass");
    noise(0.05, 0.7, 2600, 1.2, 0.2, "bandpass");
    tone(0.1, 0.35, 1800, 0.12, "sine", 2900);
    tone(0.45, 0.4, 2000, 0.12, "sine", 3300);
    [0.12, 0.2, 0.31, 0.42, 0.5, 0.63].forEach((t) => noise(t, 0.03, 3000, 1.5, 0.35));  // claps
  },
  /** knuckles on the wooden bar table */
  knock(times = 1) {
    for (let i = 0; i < Math.max(1, times); i++) {
      tone(i * 0.13, 0.09, 220, 0.5, "sine", 90);
      noise(i * 0.13, 0.04, 1200, 1.2, 0.5, "lowpass");
    }
  },
  /** sad trombone "wah-wah" when someone runs (CORREU) */
  wahwah() {
    [[0, 392, 370], [0.3, 370, 349], [0.6, 349, 330], [0.9, 330, 262]].forEach(([t, a, b], i) =>
      tone(t, i === 3 ? 0.7 : 0.28, a, 0.22, "sawtooth", b));
  },
  /** card shuffle/deal flicks */
  deal() {
    for (let i = 0; i < 9; i++) noise(i * 0.09, 0.05, 3400, 1.4, 0.3);
  },
  /** chip clink */
  clink() {
    noise(0, 0.04, 5200, 2.2, 0.45);
    tone(0, 0.08, 2900, 0.1, "triangle", 2600);
  },
  /** speech-bubble / reaction pop (~80ms) */
  pop() {
    tone(0, 0.08, 520, 0.28, "sine", 1100);
  },
  /** short two-note dealer banner tone */
  banner() {
    tone(0, 0.12, NOTE(7), 0.16, "triangle");
    tone(0.1, 0.2, NOTE(12), 0.16, "triangle");
  },
  /** final seconds of the turn clock */
  tick() {
    tone(0, 0.05, 1500, 0.2, "square");
  },
  /** bot takeover alert */
  alert() {
    tone(0, 0.14, NOTE(12), 0.2, "square");
    tone(0.16, 0.14, NOTE(7), 0.2, "square");
    tone(0.32, 0.22, NOTE(12), 0.2, "square");
  },
  chime() {
    [NOTE(3), NOTE(7), NOTE(10)].forEach((f, i) => tone(i * 0.07, 0.35, f, 0.22, "triangle"));
  },
  chord() {
    [NOTE(0), NOTE(4), NOTE(7), NOTE(12)].forEach((f, i) => tone(i * 0.05, 0.6, f, 0.18, "triangle"));
  },
  buzzer() {
    tone(0, 0.45, 220, 0.25, "sawtooth", 70);
    tone(0, 0.45, 233, 0.18, "square", 74);
  },
  /** pt-BR voice line; falls back to a chime when speech is blocked or unsupported */
  speak(text: string) {
    const ss = typeof window !== "undefined" ? window.speechSynthesis : undefined;
    const Utt = typeof window !== "undefined" ? (window as any).SpeechSynthesisUtterance : undefined;
    if (!ss || !Utt) return synth.chime();
    try {
      const u = new Utt(text);
      u.lang = "pt-BR";
      const v = ss.getVoices().find((x) => x.lang?.toLowerCase().startsWith("pt"));
      if (v) u.voice = v;
      u.rate = 1.25;
      u.pitch = 1.2;
      u.volume = 1;
      u.onerror = () => synth.chime();
      ss.cancel();
      ss.speak(u);
    } catch {
      synth.chime();
    }
  },
};
