import React, { useEffect, useState } from "react";
import { LayoutChangeEvent, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { Gesture, GestureDetector } from "react-native-gesture-handler";
import Animated, { FadeInDown } from "react-native-reanimated";

import { api, fmtUnit } from "@/src/api";
import { ArcadeButton } from "@/src/components/arcade-button";
import { PlayingCard } from "@/src/components/playing-card";
import { colors, radius, spacing } from "@/src/theme";
import { tap } from "./ui";

type Info = { to_call: number; min_raise_to: number; max_raise_to: number };

/** Bottom-right poker controls: Fold / Check-Call / Raise with a sizing drawer (presets + slider + confirm). */
export function PokerControls({ st, info, busy, act, variant, myBet, cents, hole, onOpenChange, vertical }: {
  st: any; info: Info; busy: boolean; act: (a: string, extra?: any) => void; variant: string; myBet: number; cents?: boolean;
  /** hero's cards, mirrored small inside the bet panel (the panel overlays the table) */
  hole?: string[];
  onOpenChange?: (open: boolean) => void;
  /** landscape side column: buttons stacked, sizing drawer opens to the left */
  vertical?: boolean;
}) {
  const f = (v: number) => fmtUnit(v, cents);
  const [open, setOpen] = useState(false);
  const [to, setTo] = useState(info.min_raise_to);
  useEffect(() => { onOpenChange?.(open); }, [open, onOpenChange]);
  useEffect(() => () => onOpenChange?.(false), [onOpenChange]);
  useEffect(() => { setTo(info.min_raise_to); setOpen(false); }, [info.min_raise_to, st.hand_no, st.street]);
  const clamp = (v: number) => Math.max(info.min_raise_to, Math.min(info.max_raise_to, Math.round(v)));
  const bb = st.bb ?? 1;
  const pot = st.pot ?? 0;
  const cur = st.current_bet ?? 0;
  const canRaise = info.max_raise_to > cur;
  const pre = st.street === "preflop";
  const presets: [string, number][] = pre
    ? [["2x BB", bb * 2], ["3x BB", bb * 3], ["1/2 Pote", cur + 0.5 * (pot + info.to_call)], ["Tudo", info.max_raise_to]]
    : [["1/2 Pote", cur + 0.5 * (pot + info.to_call)], ["2/3 Pote", cur + (2 / 3) * (pot + info.to_call)], ["3/4 Pote", cur + 0.75 * (pot + info.to_call)], ["Tudo", info.max_raise_to]];
  const allIn = to >= info.max_raise_to;
  const add = to - myBet;
  const potPct = pot ? Math.round((add / pot) * 100) : 0;
  const word = info.to_call > 0 || cur > 0 ? "Aumentar" : "Apostar";
  const send = (amount: number) => {
    setOpen(false);
    act(amount >= info.max_raise_to && variant !== "omaha" ? "allin" : "raise", { amount });
  };
  const confirm = () => send(to);
  // presets bet straight away: one tap, no extra confirm
  const quick = (amount: number) => { setTo(amount); send(amount); };

  return (
    <View style={styles.wrap}>
      {open && canRaise ? (
        <Animated.View entering={FadeInDown.duration(180)} style={[styles.drawer, vertical ? styles.drawerSide : styles.drawerTop]} testID="poker-bet-drawer">
          <View style={styles.presets}>
            <Pressable testID="raise-minus" style={styles.step} onPress={() => setTo(clamp(to - bb))}><Text style={styles.stepText}>−</Text></Pressable>
            {presets.map(([l, v]) => (
              <Pressable key={l} testID={`raise-preset-${l.replace(/[^a-z0-9]/gi, "")}`} disabled={busy} onPress={() => { tap(); quick(clamp(v)); }}
                style={({ pressed }) => [styles.preset, clamp(v) === to && styles.presetOn, pressed && { opacity: 0.7 }]}>
                <Text style={styles.presetText}>{l}</Text>
              </Pressable>
            ))}
            <Pressable testID="raise-plus" style={styles.step} onPress={() => setTo(clamp(to + bb))}><Text style={styles.stepText}>+</Text></Pressable>
          </View>
          <View style={styles.sliderRow}>
            {hole?.length ? (
              <View style={styles.miniHole} testID="poker-drawer-hole">
                {hole.map((c) => <PlayingCard key={c} card={c} size="xs" />)}
              </View>
            ) : null}
            <View style={{ flex: 1 }}><BetSlider min={info.min_raise_to} max={info.max_raise_to} value={to} step={bb} onChange={setTo} /></View>
            <Text style={styles.sizeInfo} testID="raise-amount">{f(to)} · {potPct}% pote · {Math.round((add / Math.max(1, info.max_raise_to - myBet)) * 100)}% pilha</Text>
          </View>
        </Animated.View>
      ) : null}
      <View style={[styles.row, vertical && styles.col]}>
        <ArcadeButton testID="poker-fold-button" label="Desistir" sub="largar" tone="red" disabled={busy} onPress={() => act("fold")} />
        {info.to_call > 0 ? (
          <ArcadeButton testID="poker-call-button" label="Pagar" sub={f(Math.min(info.to_call, info.max_raise_to - myBet))} tone="blue" disabled={busy} onPress={() => act("call")} />
        ) : (
          <ArcadeButton testID="poker-check-button" label="Passar" sub="mesa" tone="blue" disabled={busy} onPress={() => act("check")} />
        )}
        {canRaise ? (
          <ArcadeButton testID="poker-raise-button" label={allIn ? "Tudo" : word} sub={f(to)}
            tone={allIn ? "red" : "purple"} disabled={busy} onPress={confirm} />
        ) : null}
        {canRaise ? (
          <Pressable testID="poker-size-toggle" accessibilityLabel="Ajustar valor da aposta" onPress={() => { tap(); setOpen((o) => !o); }}
            style={({ pressed }) => [styles.sizeBtn, vertical && styles.sizeBtnV, open && styles.sizeBtnOn, pressed && { transform: [{ scale: 0.92 }] }]}>
            <Text style={[styles.sizeBtnText, open && { color: colors.onSurfaceInverse }]}>{open ? "▼" : "±"}</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

function BetSlider({ min, max, value, step, onChange }: { min: number; max: number; value: number; step: number; onChange: (v: number) => void }) {
  const [w, setW] = useState(1);
  const frac = max > min ? (value - min) / (max - min) : 1;
  const set = (x: number) => {
    const f = Math.max(0, Math.min(1, x / w));
    const raw = min + f * (max - min);
    onChange(f >= 0.99 ? max : Math.max(min, Math.min(max, Math.round(raw / step) * step)));
  };
  const g = Gesture.Pan().runOnJS(true).minDistance(0).onBegin((e) => set(e.x)).onUpdate((e) => set(e.x));
  return (
    <GestureDetector gesture={g}>
      <View style={styles.track} onLayout={(e: LayoutChangeEvent) => setW(e.nativeEvent.layout.width)} testID="raise-slider">
        <View style={[styles.fill, { width: `${frac * 100}%` }]} />
        <View style={[styles.thumb, { left: Math.max(0, frac * w - 12) }]} />
      </View>
    </GestureDetector>
  );
}

const QUICK = ["👏", "😂", "😱", "🔥", "😎", "🍀", "😡", "🙏", "💪", "🤔"];

/** Bottom-left quick reactions (emoji + short phrases) sent to the table chat. */
export function QuickReactions({ code, inline }: { code: string; inline?: boolean }) {
  const [open, setOpen] = useState(false);
  const [sending, setSending] = useState(false);
  const send = async (v: string) => {
    tap();
    setSending(true);
    try {
      await api(`/rooms/${code}/chat`, { body: { kind: v.length <= 2 ? "emoji" : "text", text: v } });
    } catch {
      // moderation / not seated errors are shown in the full chat; quick bar stays silent
    } finally {
      setSending(false);
      setOpen(false);
    }
  };
  if (inline) {
    return (
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.qStrip} testID="poker-quick-strip" keyboardShouldPersistTaps="handled">
        {QUICK.map((q) => (
          <Pressable key={q} testID={`quick-reaction-${q.length <= 2 ? q : q.slice(0, 6)}`} disabled={sending} onPress={() => send(q)}
            style={q.length <= 2 ? styles.qEmoji : styles.qPhrase}>
            <Text style={q.length <= 2 ? styles.qEmojiText : styles.qPhraseText}>{q}</Text>
          </Pressable>
        ))}
      </ScrollView>
    );
  }
  return (
    <View style={styles.qWrap}>
      {open ? (
        <Animated.View entering={FadeInDown.duration(160)} style={styles.qBar} testID="poker-quick-bar">
          {QUICK.map((q) => (
            <Pressable key={q} testID={`quick-reaction-${q.length <= 2 ? q : q.slice(0, 6)}`} disabled={sending} onPress={() => send(q)}
              style={q.length <= 2 ? styles.qEmoji : styles.qPhrase}>
              <Text style={q.length <= 2 ? styles.qEmojiText : styles.qPhraseText}>{q}</Text>
            </Pressable>
          ))}
        </Animated.View>
      ) : null}
      <Pressable testID="poker-quick-toggle" accessibilityLabel="Reações rápidas" onPress={() => { tap(); setOpen((o) => !o); }} style={styles.qBtn}>
        <Text style={{ fontSize: 22 }}>😀</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  sizeInfo: { color: colors.onSurface, fontSize: 13, fontWeight: "800", textAlign: "center" },
  miniHole: { flexDirection: "row", gap: 2 },
  sizeBtn: { width: 44, minHeight: 52, borderRadius: radius.md, borderWidth: 2, borderColor: colors.gold, backgroundColor: colors.glass, alignItems: "center", justifyContent: "center" },
  sizeBtnOn: { backgroundColor: colors.gold },
  sizeBtnText: { color: colors.gold, fontSize: 20, fontWeight: "900" },
  wrap: { gap: spacing.sm, alignSelf: "stretch", position: "relative" },
  row: { flexDirection: "row", gap: spacing.sm },
  col: { flexDirection: "column", gap: 6 },
  sizeBtnV: { width: "100%", minHeight: 36 },
  drawerSide: { bottom: 0, right: "100%", width: 360, marginRight: 6 },
  drawerTop: { bottom: "100%", left: 0, right: 0, marginBottom: 4 },
  qStrip: { flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: spacing.sm },
  drawer: { position: "absolute", zIndex: 20, backgroundColor: colors.glass, borderRadius: radius.md, borderWidth: 1, borderColor: colors.gold, padding: 6, gap: 4 },
  sliderRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, minHeight: 28 },
  presets: { flexDirection: "row", gap: 4 },
  preset: { flex: 1, height: 44, borderRadius: radius.sm, backgroundColor: colors.arcadePurpleDark, alignItems: "center", justifyContent: "center", borderWidth: 1, borderColor: colors.arcadePurple },
  presetOn: { backgroundColor: colors.arcadePurple, borderColor: colors.gold },
  presetText: { color: colors.onSurface, fontWeight: "900", fontSize: 11 },
  track: { height: 28, justifyContent: "center", borderRadius: 14, backgroundColor: colors.hudNavyBorder, overflow: "visible" },
  fill: { position: "absolute", left: 0, top: 10, height: 8, borderRadius: 4, backgroundColor: colors.gold },
  thumb: { position: "absolute", top: 2, width: 24, height: 24, borderRadius: 12, backgroundColor: colors.cardFront, borderWidth: 3, borderColor: colors.gold },
  amountRow: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.md },
  step: { width: 44, height: 44, borderRadius: radius.sm, backgroundColor: colors.hudNavyBorder, alignItems: "center", justifyContent: "center" },
  stepText: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  amount: { color: colors.gold, fontSize: 20, fontWeight: "900", minWidth: 80, textAlign: "center", fontVariant: ["tabular-nums"] },
  qWrap: { alignItems: "flex-start", gap: spacing.xs, zIndex: 10 },
  qBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.gold, alignItems: "center", justifyContent: "center" },
  qBar: { position: "absolute", top: 48, left: 0, flexDirection: "row", flexWrap: "wrap", gap: 4, width: 260, backgroundColor: colors.glass, padding: 6, borderRadius: radius.md, borderWidth: 1, borderColor: colors.hudNavyBorder },
  qEmoji: { width: 40, height: 40, alignItems: "center", justifyContent: "center", borderRadius: 20, backgroundColor: colors.hudNavy },
  qEmojiText: { fontSize: 22 },
  qPhrase: { height: 40, paddingHorizontal: spacing.sm, justifyContent: "center", borderRadius: radius.pill, backgroundColor: colors.surfaceInverse },
  qPhraseText: { color: colors.onSurfaceInverse, fontWeight: "800", fontSize: 12 },
});
