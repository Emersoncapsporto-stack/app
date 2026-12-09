import { AudioPlayer, createAudioPlayer, setAudioModeAsync } from "expo-audio";
import { Platform } from "react-native";

import { synth, installUnlock } from "@/src/synth";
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
  // Truco voice pack: recorded pt-BR bar-table lines
  // Truco voice pack v2: synthetic pt-BR voices (male/female, picked by the player's profile)
  tv_xo_m: require("../assets/sounds/tv_xo_m.mp3"),
  tv_xo_f: require("../assets/sounds/tv_xo_f.mp3"),
  tv_nove_m: require("../assets/sounds/tv_nove_m.mp3"),
  tv_doze_m: require("../assets/sounds/tv_doze_m.mp3"),
  tv_nove_f: require("../assets/sounds/tv_nove_f.mp3"),
  tv_doze_f: require("../assets/sounds/tv_doze_f.mp3"),
  tv_tofora_m: require("../assets/sounds/tv_tofora_m.mp3"),
  tv_vounada_m: require("../assets/sounds/tv_vounada_m.mp3"),
  tv_desce_m: require("../assets/sounds/tv_desce_m.mp3"),
  tv_podejogar_m: require("../assets/sounds/tv_podejogar_m.mp3"),
  tv_truco_m: require("../assets/sounds/tv_truco_m.mp3"),
  tv_seis_m: require("../assets/sounds/tv_seis_m.mp3"),
  tv_fecha_m: require("../assets/sounds/tv_fecha_m.mp3"),
  tv_podefechar_m: require("../assets/sounds/tv_podefechar_m.mp3"),
  tv_tofora_f: require("../assets/sounds/tv_tofora_f.mp3"),
  tv_vounada_f: require("../assets/sounds/tv_vounada_f.mp3"),
  tv_desce_f: require("../assets/sounds/tv_desce_f.mp3"),
  tv_podejogar_f: require("../assets/sounds/tv_podejogar_f.mp3"),
  tv_truco_f: require("../assets/sounds/tv_truco_f.mp3"),
  tv_seis_f: require("../assets/sounds/tv_seis_f.mp3"),
  tv_fecha_f: require("../assets/sounds/tv_fecha_f.mp3"),
  tv_podefechar_f: require("../assets/sounds/tv_podefechar_f.mp3"),
  v_aceito: require("../assets/sounds/v_aceito.mp3"),
  v_vitoria: require("../assets/sounds/v_vitoria.mp3"),
  v_malandro: require("../assets/sounds/v_malandro.mp3"),
  v_vaitu: require("../assets/sounds/v_vaitu.mp3"),
  v_pato: require("../assets/sounds/v_pato.mp3"),
  v_nada: require("../assets/sounds/v_nada.mp3"),
  v_beleza: require("../assets/sounds/v_beleza.mp3"),
  v_melhor: require("../assets/sounds/v_melhor.mp3"),
  v_bom: require("../assets/sounds/v_bom.mp3"),
  v_ufa: require("../assets/sounds/v_ufa.mp3"),
  v_zap: require("../assets/sounds/v_zap.mp3"),
  v_corre: require("../assets/sounds/v_corre.mp3"),
};

/** quick-chat phrase -> recorded clip */
const PHRASE_CLIP: Record<string, SoundName> = {
  "Truco, seu malandro!": "v_malandro", "Vai tu!": "v_vaitu", "Pato!": "v_pato", "Não tenho nada": "v_nada",
  "Beleza": "v_beleza", "Melhor jogo": "v_melhor", "Bom!": "v_bom", "Ufa": "v_ufa", "Tô com zap!": "v_zap", "Corre!": "v_corre",
};
export type SoundName = keyof typeof SOURCES;

const players: Partial<Record<SoundName, AudioPlayer>> = {};
let sfxOn = true;
let musicOn = true;
let banterOn = true;
let musicWanted = false;
let initPromise: Promise<void> | null = null;

export function initSound() {
  if (!initPromise) {
    if (Platform.OS === "web") installUnlock();
    initPromise = (async () => {
      await setAudioModeAsync({ playsInSilentMode: true }).catch(() => undefined);
      sfxOn = (await storage.getItem("sfx_on", true)) ?? true;
      musicOn = (await storage.getItem("music_on", true)) ?? true;
      banterOn = (await storage.getItem("banter_on", true)) ?? true;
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
  get: () => ({ sfxOn, musicOn, banterOn }),
  async setBanter(v: boolean) {
    banterOn = v;
    await storage.setItem("banter_on", v);
  },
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

/** spoken pt-BR line: recorded clip when we have one (web + phones), else browser speech on web */
export function speakLine(text: string) {
  if (!sfxOn) return;
  const clip = PHRASE_CLIP[text];
  if (clip) return play(clip);
  if (Platform.OS === "web") synth.speak(text);
}

/** recorded voice for a truco moment */
export function voice(kind: "aceito" | "correu" | "vitoria") {
  if (sfxOn) play(`v_${kind}` as SoundName);
}

export type FxName = "allin" | "clink" | "pop" | "banner" | "tick" | "alert" | "reelTick" | "reelStop" | "coins" | "fanfare"
  | "lineWin" | "bigWin" | "jackpot" | "cheer" | "knock" | "wahwah" | "deal";

/** Short procedural effects (web); phones fall back to the closest bundled file. */
export function fx(kind: FxName, arg?: number) {
  if (!sfxOn) return;
  if (Platform.OS === "web" && synth.available()) return (synth[kind] as (a?: number) => void)(arg);
  const files: Record<FxName, SoundName | null> = { allin: "p_allin", clink: "chips", pop: null, banner: null, tick: null, alert: "lose",
    reelTick: null, reelStop: "card", coins: "chips", fanfare: "win", lineWin: "chips", bigWin: "win", jackpot: "win",
    cheer: "win", knock: "card", wahwah: "lose", deal: "card" };
  const f = files[kind];
  if (f) play(f);
}

export type TrucoSfx = "deal" | "play" | "call" | "trick_win" | "trick_lose" | "correu" | "hand_win" | "victory" | "defeat";

/** Truco table sounds: procedural Web Audio on the web, bundled files on phones. `value` = called stake. */
export function trucoSfx(kind: TrucoSfx, value?: number) {
  if (!sfxOn) return;
  if (Platform.OS === "web" && synth.available()) {
    const calls: Record<string, () => void> = {
      deal: () => synth.flick(3),
      play: () => synth.slap(),
      call: () => {
        setTimeout(() => synth.cheer(), 250);  // the whole bar shouts along
        synth.impact(({ 3: 1, 4: 1, 6: 2, 9: 3, 10: 3, 12: 4 } as Record<number, number>)[value ?? 3] ?? 1);
      },
      trick_win: () => synth.chime(),
      trick_lose: () => synth.slap(),
      correu: () => synth.buzzer(),
      hand_win: () => synth.chord(),
      victory: () => synth.fanfare(),
      defeat: () => synth.buzzer(),
    };
    return calls[kind]();
  }
  const files: Record<TrucoSfx, SoundName> = {
    deal: "deal", play: "card", call: "card", trick_win: "chips", trick_lose: "card",
    correu: "lose", hand_win: "chips", victory: "v_vitoria", defeat: "lose",
  };
  play(files[kind]);
}

export type TrucoLine = "xo" | "tofora" | "vounada" | "desce" | "podejogar" | "truco" | "seis" | "nove" | "doze" | "fecha" | "podefechar";

/** a truco shout in the speaker's voice (m = homem, f = mulher) */
export function trucoVoice(line: TrucoLine, gender?: string) {
  if (sfxOn) play(`tv_${line}_${gender === "f" ? "f" : "m"}` as SoundName);
}

export const VOICE: Record<number, SoundName> = { 3: "truco", 4: "truco", 6: "seis", 9: "nove", 10: "dez", 12: "doze" };
