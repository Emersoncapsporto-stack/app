import React, { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, useWindowDimensions } from "react-native";
import Animated, { FadeOut, ZoomIn } from "react-native-reanimated";

import { fx, soundSettings } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

type Msg = { id: number; text: string };

/** Dealer announcement pill: pops in under the dealer at key moments of the hand. */
export function DealerBanner({ room }: { room: any }) {
  const { width, height } = useWindowDimensions();
  const land = width > height;
  const st = room.state ?? {};
  const [msg, setMsg] = useState<Msg | null>(null);
  const prev = useRef<any>(null);
  const bigShown = useRef<number | null>(null);
  useEffect(() => {
    const p = prev.current;
    prev.current = st;
    if (!p || room.status === "finished") return;
    let text: string | null = null;
    if (st.hand_no && st.hand_no !== p.hand_no) text = "O jogo começou, boa sorte!";
    else if (st.street !== p.street && st.phase === "playing") {
      text = ({ flop: "Flop na mesa!", turn: "Turn virou!", river: "River decisivo!" } as Record<string, string>)[st.street] ?? null;
    } else if (st.phase === "hand_over" && p.phase === "playing") {
      const shown = Object.values(st.players ?? {}).filter((x: any) => x.hole && !x.folded).length;
      text = shown > 1 ? "Showdown! Quem leva o pote?" : null;
    } else if (st.last_action?.action === "allin" && JSON.stringify(st.last_action) !== JSON.stringify(p.last_action)) {
      text = "All In! Clima tenso na mesa!";
    }
    if (!text && st.phase === "playing" && st.bb && (st.pot ?? 0) >= st.bb * 30 && bigShown.current !== st.hand_no) {
      bigShown.current = st.hand_no;
      text = "Pote gigante na mesa!";
    }
    if (!text) return;
    fx("banner");
    const m = { id: Date.now(), text };
    setMsg(m);
    const id = setTimeout(() => setMsg((cur) => (cur?.id === m.id ? null : cur)), 2600);
    return () => clearTimeout(id);
  }, [room.version]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!msg) return null;
  return (
    <Animated.View key={msg.id} entering={ZoomIn.springify().damping(12)} exiting={FadeOut.duration(250)} style={[styles.banner, land && styles.bannerLand]} testID="dealer-banner" pointerEvents="none">
      <Text style={[styles.bannerText, land && styles.bannerTextLand]} numberOfLines={1}>{msg.text}</Text>
    </Animated.View>
  );
}

const BANTER = {
  win: ["Você é tão sortudo!", "Trapacear bem! 😏", "Boa mão!", "Que sorte! 🍀"],
  allin: ["Vem pro All In! 🔥", "Coragem! 😱", "Agora é tudo ou nada!"],
  fold: ["Essa foi por pouco!", "Medo? 😂", "Corre, corre!"],
  raise: ["Opa! 😎", "Tá blefando...", "Aumentou o clima!"],
};
const pick = (a: string[]) => a[Math.floor(Math.random() * a.length)];

/** Contextual table banter (client-side, toggle in Perfil): other seats react to big moments. */
export function useBanter(room: any): Record<number, string> {
  const [out, setOut] = useState<Record<number, string>>({});
  const prev = useRef<any>(null);
  useEffect(() => {
    const st = room.state ?? {};
    const p = prev.current;
    prev.current = st;
    if (!p || !soundSettings.get().banterOn) return;
    const seated = room.seats.map((s: any, i: number) => (s && !s.out ? i : -1)).filter((i: number) => i >= 0);
    const others = (actor: number) => seated.filter((i: number) => i !== actor && i !== room.my_seat);
    let actor: number | null = null;
    let line: string | null = null;
    const la = st.last_action;
    if (st.phase === "hand_over" && p.phase === "playing") {
      const w = (st.results ?? []).find((r: any) => r.amount > 0);
      if (w && Math.random() < 0.7) { actor = w.seat; line = pick(BANTER.win); }
    } else if (la && JSON.stringify(la) !== JSON.stringify(p.last_action) && ["allin", "raise", "fold"].includes(la.action) && Math.random() < 0.45) {
      actor = la.seat;
      line = pick(BANTER[la.action as "allin" | "raise" | "fold"]);
    }
    if (actor === null || !line) return;
    const who = others(actor);
    if (!who.length) return;
    const seat = who[Math.floor(Math.random() * who.length)];
    const t = setTimeout(() => {
      setOut((o) => ({ ...o, [seat]: line! }));
      setTimeout(() => setOut((o) => { const n = { ...o }; if (n[seat] === line) delete n[seat]; return n; }), 3200);
    }, 600);
    return () => clearTimeout(t);
  }, [room.version]); // eslint-disable-line react-hooks/exhaustive-deps
  return out;
}

const styles = StyleSheet.create({
  banner: {
    position: "absolute", top: "5%", alignSelf: "center", zIndex: 6, backgroundColor: "rgba(8,6,24,0.82)", borderRadius: radius.pill,
    paddingHorizontal: spacing.lg, paddingVertical: 6, borderWidth: 1, borderColor: colors.gold,
    shadowColor: colors.gold, shadowOpacity: 0.6, shadowRadius: 10, shadowOffset: { width: 0, height: 0 }, elevation: 8, maxWidth: "86%",
  },
  bannerLand: { top: "1%", paddingHorizontal: spacing.md, paddingVertical: 2, maxWidth: "60%" },
  bannerTextLand: { fontSize: 11 },
  bannerText: { color: colors.onSurface, fontWeight: "900", fontSize: 14, letterSpacing: 0.3 },
});
