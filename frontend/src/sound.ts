import { AudioPlayer, createAudioPlayer, setAudioModeAsync } from "expo-audio";

import { storage } from "@/src/utils/storage";

// Game sound effects + lobby music. One module-level player per sound (never a hook per screen).
const SOURCES = {
  card: require("../assets/sounds/card.wav"),
  deal: require("../assets/sounds/deal.wav"),
  shuffle: require("../assets/sounds/shuffle.wav"),
  chips: require("../assets/sounds/chips.wav"),
  win: require("../assets/sounds/win.wav"),
  lose: require("../assets/sounds/lose.wav"),
  music: require("../assets/sounds/music.wav"),
  truco: require("../assets/sounds/truco.mp3"),
  seis: require("../assets/sounds/seis.mp3"),
  nove: require("../assets/sounds/nove.mp3"),
  dez: require("../assets/sounds/dez.mp3"),
  doze: require("../assets/sounds/doze.mp3"),
  p_fold: require("../assets/sounds/p_fold.mp3"),
  p_check: require("../assets/sounds/p_check.mp3"),
  p_call: require("../assets/sounds/p_call.mp3"),
  p_raise: require("../assets/sounds/p_raise.mp3"),
  p_allin: require("../assets/sounds/p_allin.mp3"),
};
export type SoundName = keyof typeof SOURCES;

const players: Partial<Record<SoundName, AudioPlayer>> = {};
let sfxOn = true;
let musicOn = true;
let musicWanted = false;
let initPromise: Promise<void> | null = null;

export function initSound() {
  if (!initPromise) {
    initPromise = (async () => {
      await setAudioModeAsync({ playsInSilentMode: true }).catch(() => undefined);
      sfxOn = (await storage.getItem("sfx_on", true)) ?? true;
      musicOn = (await storage.getItem("music_on", true)) ?? true;
    })();
  }
  return initPromise;
}

function player(n: SoundName) {
  if (!players[n]) players[n] = createAudioPlayer(SOURCES[n]);
  return players[n]!;
}

export function play(n: SoundName) {
  if (!sfxOn) return;
  try {
    const p = player(n);
    p.seekTo(0).catch(() => undefined);
    p.play();
  } catch {
    // audio unavailable (e.g. browser blocked autoplay) — the game keeps working silently
  }
}

export async function startMusic() {
  musicWanted = true;
  await initSound();
  if (!musicOn || !musicWanted) return;
  try {
    const p = player("music");
    p.loop = true;
    p.volume = 0.3;
    p.play();
  } catch {
    // ignore
  }
}

export function stopMusic() {
  musicWanted = false;
  try {
    players.music?.pause();
  } catch {
    // ignore
  }
}

export const soundSettings = {
  get: () => ({ sfxOn, musicOn }),
  async setSfx(v: boolean) {
    sfxOn = v;
    await storage.setItem("sfx_on", v);
  },
  async setMusic(v: boolean) {
    musicOn = v;
    await storage.setItem("music_on", v);
    if (!v) players.music?.pause();
  },
};

export const VOICE: Record<number, SoundName> = { 3: "truco", 4: "truco", 6: "seis", 9: "nove", 10: "dez", 12: "doze" };
