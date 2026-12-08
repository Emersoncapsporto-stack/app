import { useEffect, useRef } from "react";

import { initSound, play, SoundName, VOICE } from "@/src/sound";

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
    if (room.game === "truco") {
      if (room.status === "playing" && (p.status !== "playing" || st.hand_no !== ps.hand_no)) return play("deal");
      if (st.pending && (!ps.pending || ps.pending.value !== st.pending.value)) {
        const v = VOICE[st.pending.value];
        if (v) return play(v);
      }
      if (st.phase === "game_over" && ps.phase !== "game_over") {
        return me === null || me === undefined ? play("chips") : play(st.winner_team === me % 2 ? "win" : "lose");
      }
      const count = (x: any) => (x.played?.length ?? 0) + (x.tricks?.length ?? 0) * 10;
      if (count(st) > count(ps)) return play("card");
      if (st.phase === "hand_over" && ps.phase !== "hand_over") return play("chips");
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
      if (["p_fold", "p_check", "p_call", "p_raise", "p_allin"].includes(v)) return play(v);
    }
    if ((st.board?.length ?? 0) > (ps.board?.length ?? 0)) return play("deal");
    if ((st.pot ?? 0) > (ps.pot ?? 0)) return play("chips");
    if (st.turn !== ps.turn) return play("card");
  }, [room?.version, room?.code]); // eslint-disable-line react-hooks/exhaustive-deps
}
