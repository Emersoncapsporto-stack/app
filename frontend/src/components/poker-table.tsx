import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import React, { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Animated, { FlipInEasyY, SlideInUp, ZoomIn } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fmt } from "@/src/api";
import { PlayingCard } from "@/src/components/playing-card";
import { SeatTag, seatBubbles, useCountdown } from "@/src/components/table-bits";
import { Button, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

// Positions around the oval for opponents (relative offset 1..5 from me)
const POS: Record<number, any>[] = [
  { left: 4, bottom: "18%" },
  { left: 4, top: "16%" },
  { top: 6, alignSelf: "center" },
  { right: 4, top: "16%" },
  { right: 4, bottom: "18%" },
];
const SLOTS: Record<number, number[]> = { 1: [2], 2: [1, 3], 3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4] };
const STREET: Record<string, string> = { preflop: "Pré-flop", flop: "Flop", turn: "Turn", river: "River", showdown: "Showdown" };

type Props = {
  room: any; act: (action: string, extra?: any) => void; busy: boolean; bottomInset: number;
  onRebuy: () => void; onAddon: () => void; onBackToTournament: () => void;
};

export function PokerTable({ room, act, busy, bottomInset, onRebuy, onAddon, onBackToTournament }: Props) {
  const st = room.state ?? {};
  const me: number | null = room.my_seat;
  const n: number = room.max_players;
  const left = useCountdown(st.phase === "playing" ? st.deadline : null, room.server_time);
  const info = st.me;
  const [raiseTo, setRaiseTo] = useState(0);
  useEffect(() => {
    if (info) setRaiseTo(info.min_raise_to);
  }, [info?.min_raise_to, st.hand_no, st.street]); // eslint-disable-line react-hooks/exhaustive-deps

  const base = me ?? 0;
  const others = Array.from({ length: n - 1 }, (_, i) => (base + i + 1) % n);
  const slots = SLOTS[n - 1];
  const myTurn = st.phase === "playing" && st.turn === me;
  const p = (s: number) => st.players?.[String(s)];
  const bubbles = seatBubbles(room);
  const winnerSeats = new Set((st.results ?? []).filter((r: any) => r.amount > 0).map((r: any) => r.seat));
  const clamp = (v: number) => Math.max(info?.min_raise_to ?? 0, Math.min(info?.max_raise_to ?? 0, Math.round(v)));
  const potRaise = clamp((st.current_bet ?? 0) + (st.pot ?? 0) + (info?.to_call ?? 0));
  const step = st.bb ?? 1;
  const { width, height } = useWindowDimensions();
  const isLand = width > height;
  const insets = useSafeAreaInsets();
  const ti = room.tinfo;
  const mySeat = me !== null ? room.seats[me] : null;
  const canRebuy = ti?.rebuy_open && mySeat && !mySeat.out && mySeat.stack + mySeat.pending_add === 0 && mySeat.rebuys < ti.max_rebuys;
  const canAddon = ti?.addon_open && mySeat && !mySeat.out && !mySeat.addon_used;
  const myPl = me !== null ? st.players?.[String(me)] : null;
  const inHand = st.phase === "playing" && !!myPl && !myPl.folded && !myPl.allin;
  const [preFold, setPreFold] = useState(false);
  useEffect(() => setPreFold(false), [st.hand_no]);
  useEffect(() => {
    // "Fold antecipado": when the turn arrives, check if it's free, otherwise fold
    if (preFold && myTurn && info && !busy) {
      setPreFold(false);
      act(info.to_call > 0 ? "fold" : "check");
    }
  }, [preFold, myTurn, info?.to_call]); // eslint-disable-line react-hooks/exhaustive-deps

  const status = (s: number) => {
    const pl = p(s);
    const seat = room.seats[s];
    if (!seat) return "";
    if (seat.out) return "Eliminado";
    if (!pl) return `${fmt(seat.stack)}`;
    if (pl.folded) return "FOLD";
    const la = st.last_action;
    if (la && la.seat === s && st.turn !== s) return `${fmt(seat.stack)} · ${ACTION_WORD[la.action] ?? ""}`;
    return `${fmt(seat.stack)}${pl.allin ? " · ALL-IN" : ""}`;
  };

  return (
    <View style={[styles.root, isLand && { flexDirection: "row", paddingLeft: insets.left, paddingRight: insets.right }]}>
      <LinearGradient colors={[colors.casinoTop, colors.casinoBottom]} style={StyleSheet.absoluteFill} />
      <View style={{ flex: 1 }}>
      {ti ? (
        <View style={styles.tbar} testID="tournament-bar">
          <Icon name="trophy" size={16} color={colors.brand} />
          <Text style={styles.tbarText} numberOfLines={1}>
            {ti.name} · Nível {ti.level} · Blinds {fmt(ti.sb)}/{fmt(ti.bb)} · sobe em {ti.hands_to_next} mão(s)
          </Text>
        </View>
      ) : null}
      <Image source={DEALER} style={styles.dealer} contentFit="contain" testID="table-dealer" />
      <View style={styles.felt}>
        {others.map((s, i) => (
          <View key={s} style={[styles.opp, POS[slots[i]]]}>
            <SeatTag testID={`poker-seat-${s}`} seat={room.seats[s]} active={st.turn === s} sub={room.seats[s] ? status(s) : "Lugar livre"}
              badge={st.dealer === s && room.seats[s] ? "D" : undefined} timeLeft={st.turn === s ? left : undefined}
              winner={st.phase === "hand_over" && winnerSeats.has(s)} bubble={bubbles[s]} />
            <View style={styles.oppCards}>
              {p(s) && !p(s).folded && room.status !== "finished"
                ? (p(s).hole ?? Array(p(s).cards).fill(null)).map((c: string | null, k: number) => (
                    <PlayingCard key={k} card={c} faceDown={!c} size="sm" highlight={winnerSeats.has(s) && !!c} />
                  ))
                : null}
              {p(s)?.bet && room.status !== "finished" ? <Text style={styles.bet}>{fmt(p(s).bet)}</Text> : null}
            </View>
          </View>
        ))}
        <View style={[styles.centerBox, isLand && { marginTop: 104 }]}>
          <Text style={styles.street} testID="poker-street">{room.status === "finished" ? "Encerrado" : STREET[st.street] ?? "Aguardando"}</Text>
          <View style={styles.board} testID="poker-board">
            {[0, 1, 2, 3, 4].map((i) =>
              st.board?.[i] ? (
                <Animated.View key={`${st.hand_no}-${i}`} entering={FlipInEasyY.duration(450).delay(i < 3 ? i * 120 : 0)}>
                  <PlayingCard card={st.board[i]} size="sm" />
                </Animated.View>
              ) : <View key={i} style={styles.emptyCard} />,
            )}
          </View>
          {room.status !== "finished" ? <Animated.Text key={st.pot} entering={ZoomIn.duration(250)} style={styles.pot} testID="poker-pot">Pote: {fmt(st.pot)}</Animated.Text> : null}
        </View>
      </View>

      </View>

      <ScrollView style={isLand ? styles.bottomLand : styles.bottomPortrait} contentContainerStyle={[styles.bottom, { paddingBottom: bottomInset + spacing.md }]}
        scrollEnabled={isLand} showsVerticalScrollIndicator={false}>
        {st.my_hand_name && st.phase === "playing" ? (
          <View style={styles.handBanner} testID="poker-my-hand">
            <Icon name="cards" size={16} color={colors.gold} />
            <Text style={styles.handBannerText}>Você tem: {st.my_hand_name}</Text>
          </View>
        ) : null}
        {me !== null && st.phase === "hand_over" && winnerSeats.has(me) ? (
          <Text style={styles.bigWin} testID="poker-you-win">VOCÊ GANHOU!</Text>
        ) : null}
        {room.status === "finished" && ti ? (
          <View style={styles.result} testID="poker-tournament-finished">
            <Icon name="trophy" size={32} color={colors.brand} />
            <Text style={styles.resultText}>Torneio encerrado!</Text>
            <Button testID="poker-back-tournament" label="Ver resultado" icon="trophy" onPress={onBackToTournament} style={{ alignSelf: "stretch" }} />
          </View>
        ) : null}
        {mySeat?.out ? <Text style={styles.small} testID="poker-eliminated">Você foi eliminado do torneio. Pode continuar assistindo.</Text> : null}
        {ti?.rebuy_wait_until && canRebuy ? <Text style={[styles.small, { color: colors.warning }]}>Aguardando sua recompra para continuar...</Text> : null}
        {canRebuy || canAddon ? (
          <View style={styles.actions}>
            {canRebuy ? (
              <Button testID="poker-rebuy-button" label={`Rebuy ${fmt(ti.rebuy_fee)} → ${fmt(ti.rebuy_stack)}`} icon="refresh" variant="secondary"
                disabled={busy} onPress={onRebuy} style={{ flex: 1 }} />
            ) : null}
            {canAddon ? (
              <Button testID="poker-addon-button" label={`Add-on ${fmt(ti.addon_fee)} → ${fmt(ti.addon_stack)}`} icon="plus-circle" variant="ghost"
                disabled={busy} onPress={onAddon} style={{ flex: 1 }} />
            ) : null}
          </View>
        ) : null}
        {mySeat?.pending_add ? <Text style={styles.small}>+{fmt(mySeat.pending_add)} fichas entram na próxima mão</Text> : null}
        {st.phase === "hand_over" && st.results ? (
          <View style={styles.result} testID="poker-hand-result">
            {st.results.filter((r: any) => r.amount > 0).map((r: any) => (
              <Text key={r.seat} style={styles.resultText}>
                {r.seat === me ? "Você" : room.seats[r.seat]?.name ?? "Jogador"} ganhou {fmt(r.amount)} · {r.hand}
              </Text>
            ))}
            {st.rake ? <Text style={styles.small} testID="poker-rake">Taxa da casa ({room.rake_percent}%): {fmt(st.rake)}</Text> : null}
            <Text style={styles.small}>Dealer embaralhando a próxima mão...</Text>
          </View>
        ) : null}
        {st.phase === "waiting" ? (
          <Text style={styles.small} testID="poker-waiting">Aguardando pelo menos 2 jogadores com fichas...</Text>
        ) : null}

        <View style={styles.meRow}>
          <View style={{ flexDirection: "row", gap: 4 }} testID="poker-my-hole">
            {me !== null && p(me)?.hole
              ? p(me).hole.map((c: string, k: number) => (
                  <Animated.View key={`${st.hand_no}-${c}`} entering={SlideInUp.duration(420).delay(k * 140)}>
                    <PlayingCard card={c} size={p(me).hole.length > 2 ? "md" : "lg"} dim={p(me).folded} highlight={winnerSeats.has(me)} />
                  </Animated.View>
                ))
              : null}
          </View>
          <View style={{ alignItems: "flex-end", flex: 1 }}>
            <Text style={styles.small}>{st.dealer === me ? "Você é o dealer" : ""}</Text>
            <Text style={styles.myStack} testID="poker-my-stack">{fmt(me !== null ? room.seats[me]?.stack : 0)}</Text>
            {me !== null && p(me)?.bet ? <Text style={styles.small}>Aposta: {fmt(p(me).bet)}</Text> : null}
            <Text style={[styles.small, myTurn && { color: colors.brand, fontWeight: "900" }]} testID="poker-turn-indicator">
              {myTurn ? `Sua vez · ${left}s` : st.phase === "playing" && st.turn !== null ? `Vez de ${room.seats[st.turn]?.name ?? ""}` : ""}
            </Text>
          </View>
        </View>

        {myTurn && info ? (
          <>
            <View style={styles.raiseRow}>
              <Pressable testID="raise-minus" style={styles.step} onPress={() => setRaiseTo(clamp(raiseTo - step))}><Text style={styles.stepText}>−</Text></Pressable>
              <Text style={styles.raiseVal} testID="raise-amount">{fmt(raiseTo)}</Text>
              <Pressable testID="raise-plus" style={styles.step} onPress={() => setRaiseTo(clamp(raiseTo + step))}><Text style={styles.stepText}>+</Text></Pressable>
              {[["Mín", info.min_raise_to], ["Pote", potRaise], ["Máx", info.max_raise_to]].map(([l, v]) => (
                <Pressable key={l as string} testID={`raise-preset-${l}`} style={styles.preset} onPress={() => setRaiseTo(v as number)}>
                  <Text style={styles.presetText}>{l}</Text>
                </Pressable>
              ))}
            </View>
            <View style={styles.actions}>
              <Button testID="poker-fold-button" label="FOLD" icon="close-thick" variant="danger" disabled={busy} onPress={() => act("fold")} style={styles.foldBtn} />
              {info.to_call > 0 ? (
                <Button testID="poker-call-button" label={`CALL ${fmt(info.to_call)}`} variant="ghost" disabled={busy} onPress={() => act("call")} style={{ flex: 1.3 }} />
              ) : (
                <Button testID="poker-check-button" label="CHECK" variant="ghost" disabled={busy} onPress={() => act("check")} style={{ flex: 1.3 }} />
              )}
              <Button testID="poker-raise-button" label={raiseTo >= info.max_raise_to ? "ALL-IN" : "RAISE"} disabled={busy || info.max_raise_to <= (st.current_bet ?? 0)}
                onPress={() => act(raiseTo >= info.max_raise_to && room.variant !== "omaha" ? "allin" : "raise", { amount: raiseTo })} style={{ flex: 1.3 }} />
            </View>
          </>
        ) : null}
        {!myTurn && inHand ? (
          <Pressable testID="poker-prefold-toggle" onPress={() => setPreFold((v) => !v)}
            style={[styles.prefold, preFold && { backgroundColor: colors.error, borderColor: colors.error }]}>
            <Icon name={preFold ? "checkbox-marked" : "checkbox-blank-outline"} size={22} color={preFold ? colors.onError : colors.error} />
            <Text style={[styles.prefoldText, preFold && { color: colors.onError }]}>
              {preFold ? "Fold antecipado marcado (mesa se grátis)" : "Fold antecipado"}
            </Text>
          </Pressable>
        ) : null}
      </ScrollView>
    </View>
  );
}

const ACTION_WORD: Record<string, string> = { fold: "FOLD", check: "CHECK", call: "CALL", raise: "RAISE", allin: "ALL-IN" };

const DEALER = require("../../assets/images/dealer.png");

const styles = StyleSheet.create({
  dealer: { width: 86, height: 112, alignSelf: "center", marginBottom: -26 },
  root: { flex: 1 },
  bottomPortrait: { flexGrow: 0 },
  bottomLand: { width: 320, flexGrow: 0 },
  handBanner: { flexDirection: "row", alignItems: "center", gap: 6, alignSelf: "flex-start", backgroundColor: "rgba(10,4,25,0.85)", borderColor: colors.gold, borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: spacing.md, height: 32 },
  handBannerText: { color: colors.gold, fontWeight: "900", fontSize: 13 },
  bigWin: { color: colors.gold, fontSize: 28, fontWeight: "900", textAlign: "center", letterSpacing: 2 },
  foldBtn: { flex: 1.2, height: 56 },
  prefold: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.sm, height: 48, borderRadius: radius.md, borderWidth: 2, borderColor: colors.error },
  prefoldText: { color: colors.error, fontWeight: "900", fontSize: 15 },
  tbar: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.brandTertiary, paddingHorizontal: spacing.lg, paddingVertical: spacing.sm },
  tbarText: { color: colors.onBrandTertiary, fontWeight: "800", fontSize: 12, flex: 1 },
  felt: { flex: 1, backgroundColor: colors.tableFeltBright, margin: spacing.md, marginTop: 0, borderRadius: 140, borderWidth: 8, borderColor: colors.gold, justifyContent: "center", alignItems: "center" },
  opp: { position: "absolute", alignItems: "center", gap: 4 },
  oppCards: { flexDirection: "row", gap: 2, alignItems: "center", minHeight: 20 },
  bet: { color: colors.onBrand, backgroundColor: colors.brand, fontWeight: "900", fontSize: 11, paddingHorizontal: 6, paddingVertical: 2, borderRadius: radius.pill, marginLeft: 4, overflow: "hidden" },
  centerBox: { alignItems: "center", gap: spacing.sm, marginTop: spacing.xxxl },
  street: { color: colors.onSurfaceTertiary, fontWeight: "800", fontSize: 11, letterSpacing: 1.5, textTransform: "uppercase" },
  board: { flexDirection: "row", gap: 4 },
  emptyCard: { width: 34, height: 48, borderRadius: radius.sm, borderWidth: 1, borderColor: "rgba(255,255,255,0.15)", borderStyle: "dashed" },
  pot: { color: colors.brand, fontWeight: "900", fontSize: 18, fontVariant: ["tabular-nums"] },
  bottom: { paddingHorizontal: spacing.lg, gap: spacing.sm },
  result: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, gap: 4, alignItems: "center" },
  resultText: { color: colors.onSurface, fontWeight: "800", fontSize: 15, textAlign: "center" },
  small: { color: colors.muted, fontSize: 12, textAlign: "center" },
  meRow: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  myStack: { color: colors.brand, fontSize: 26, fontWeight: "900", fontVariant: ["tabular-nums"] },
  raiseRow: { flexDirection: "row", alignItems: "center", gap: 4, flexWrap: "nowrap" },
  step: { width: 44, height: 44, borderRadius: radius.md, backgroundColor: colors.surfaceTertiary, alignItems: "center", justifyContent: "center" },
  stepText: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  raiseVal: { color: colors.onSurface, fontSize: 18, fontWeight: "900", minWidth: 64, textAlign: "center", fontVariant: ["tabular-nums"] },
  preset: { flex: 1, minWidth: 44, height: 44, borderRadius: radius.md, backgroundColor: colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  presetText: { color: colors.brand, fontWeight: "800", fontSize: 12 },
  actions: { flexDirection: "row", gap: spacing.sm },
});
