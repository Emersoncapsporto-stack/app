import { useEffect, useRef } from "react";

import { fx, initSound, play, SoundName, soundSettings, speakLine, trucoSfx, trucoVoice } from "@/src/sound";

/** Plays table sounds by diffing consecutive room snapshots (cards, chips, truco shouts, win/lose). */
export function useGameSounds(room: any) {
  const prev = useRef<any>(null);
  useEffect(() => {
    initSound();
  }, []);
  useEffect(() => {
    if (!room) return;
    const p = prev.current;
    prev.current = room;
    if (!p || p.code !== room.code) return;
    const st = room.state ?? {};
    const ps = p.state ?? {};
    const me = room.my_seat;
    // a new chat bubble / reaction on the table
    const lastChat = room.chat?.[room.chat.length - 1]?.id;
    if (lastChat && lastChat !== p.chat?.[p.chat.length - 1]?.id) {
      fx("pop");
      // quick-chat voice lines on the truco table (web speech, falls back to a chime)
      const txt = room.chat[room.chat.length - 1]?.text;
      if (room.game === "truco" && txt && txt.length < 30 && soundSettings.get().sfxOn) speakLine(txt);
    }
    if (room.game === "truco") {
      const bots = (st.bots ?? []) as number[];
      if (me !== null && me !== undefined && bots.includes(me) && !(ps.bots ?? []).includes(me)) fx("alert");
      const seated = me !== null && me !== undefined;
      const myTeam = seated ? me % 2 : 0;
      if (room.status === "playing" && (p.status !== "playing" || st.hand_no !== ps.hand_no)) return trucoSfx("deal");
      const n = room.max_players ?? 2;
      const voiceOf = (s: number | undefined) => (s === undefined || s === null ? "m" : room.seats?.[s]?.voice);
      // "fecha": winning this call would close the game (the calling team reaches 12)
      const closes = (pd: any) => (st.scores?.[pd.by_team] ?? 0) + pd.value >= 12;
      const alt = (st.hand_no ?? 0) % 2 === 0;  // same pick for everyone at the table
      if (st.pending && (!ps.pending || ps.pending.value !== st.pending.value)) {
        const v = st.pending.value;
        // 9 and 12 always have their own shout; "Truco fecha" is for truco/seis calls that would close the game
        const line = v === 12 ? "doze" : v === 9 ? "nove" : closes(st.pending) ? "fecha" : v === 6 ? "seis" : "truco";
        trucoVoice(line, voiceOf(st.pending.by_seat));
        return trucoSfx("call", v);
      }
      const ended = (st.phase === "hand_over" || st.phase === "game_over") && ps.phase === "playing";
      const ranAway = ended && String(st.last_result?.reason ?? "").startsWith("correu");
      // the seat that really answered (server records it); fallback: next seat after the caller
      const answerer = st.answer && st.answer.hand_no === ps.hand_no ? st.answer.seat : ps.pending ? (ps.pending.by_seat + 1) % n : undefined;
      if (ranAway) {
        trucoSfx("correu");
        // truco seco na primeira mão (no card played yet) -> "Xô"; otherwise "Tô fora" / "Vou nada"
        // note: the server sends last_trick = [] on a fresh hand (an empty array is truthy), so check length
        const seco = ps.pending?.value === 3 && !(ps.played?.length) && !(ps.last_trick?.length) && !(ps.tricks?.length);
        trucoVoice(seco ? "xo" : alt ? "tofora" : "vounada", voiceOf(answerer ?? (st.last_result?.winner_team === 0 ? 1 : 0)));
      }
      // call accepted: the pending call is gone and the hand goes on
      if (!ranAway && ps.pending && !st.pending && st.phase === "playing" && st.hand_no === ps.hand_no) {
        trucoVoice(ps.pending.value <= 6 && closes(ps.pending) ? "podefechar" : alt ? "desce" : "podejogar", voiceOf(answerer));
      }
      if (st.phase === "game_over" && ps.phase !== "game_over") {
        const fin = () => trucoSfx(!seated ? "hand_win" : st.winner_team === myTeam ? "victory" : "defeat");
        return ranAway ? void setTimeout(fin, 900) : fin();
      }
      if (ranAway) return;
      const tricks = st.tricks?.length ?? 0;
      const prevTricks = ps.hand_no === st.hand_no ? ps.tricks?.length ?? 0 : 0;
      const played = (st.played?.length ?? 0) + tricks * 10;
      if (played > (ps.played?.length ?? 0) + prevTricks * 10) trucoSfx("play");
      if (tricks > prevTricks || (st.phase === "hand_over" && ps.phase === "playing")) {
        const last = st.phase === "hand_over" ? st.last_result?.winner_team : st.tricks[tricks - 1];
        const good = seated && last === myTeam;
        setTimeout(() => trucoSfx(st.phase === "hand_over" ? (good ? "hand_win" : "trick_lose") : good ? "trick_win" : "trick_lose"), 250);
      }
      return;
    }
    if (st.hand_no && st.hand_no !== ps.hand_no) return play("shuffle");
    if (st.phase === "hand_over" && ps.phase !== "hand_over") {
      // hand ended on a fold (common heads-up): announce the fold first, the result sound follows
      if (st.last_action?.action === "fold" && JSON.stringify(st.last_action) !== JSON.stringify(ps.last_action)) {
        play("p_fold");
        const won = (st.results ?? []).some((r: any) => r.seat === me && r.amount > 0);
        setTimeout(() => play(won ? "win" : "chips"), 700);
        return;
      }
      const won = (st.results ?? []).some((r: any) => r.seat === me && r.amount > 0);
      const inHand = me !== null && me !== undefined && st.players?.[String(me)];
      return play(won ? "win" : inHand ? "lose" : "chips");
    }
    const la = st.last_action, pla = ps.last_action;
    if (la && st.hand_no === ps.hand_no && JSON.stringify(la) !== JSON.stringify(pla)) {
      const v = `p_${la.action}` as SoundName;
      if (v === "p_allin") { fx("allin"); return play(v); }
      if (["p_fold", "p_check", "p_call", "p_raise"].includes(v)) return play(v);
    }
    if ((st.board?.length ?? 0) > (ps.board?.length ?? 0)) return play("deal");
    if ((st.pot ?? 0) > (ps.pot ?? 0)) return fx("clink");
    if (st.turn !== ps.turn) return play("card");
  }, [room?.version, room?.code]); // eslint-disable-line react-hooks/exhaustive-deps
}
