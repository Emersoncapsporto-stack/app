import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import React from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, { SlideInDown, SlideInLeft, SlideInRight, SlideInUp, ZoomIn } from "react-native-reanimated";

import { fmt } from "@/src/api";
import { PlayingCard } from "@/src/components/playing-card";
import { SeatTag, seatBubbles, useCountdown } from "@/src/components/table-bits";
import { Button, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const CALL_NAME: Record<number, string> = { 3: "TRUCO", 4: "TRUCO", 6: "SEIS", 9: "NOVE", 10: "DEZ", 12: "DOZE" };
const SUIT_PT: Record<string, string> = { "4": "4", Q: "Dama", J: "Valete", K: "Rei", A: "Ás" };

type Props = {
  room: any;
  act: (action: string, extra?: any) => void;
  busy: boolean;
  onRematch: () => void;
  bottomInset: number;
};

export function TrucoTable({ room, act, busy, onRematch, bottomInset }: Props) {
  const st = room.state;
  const me: number = room.my_seat ?? 0;
  const n: number = room.max_players;
  const myTeam = me % 2;
  const rel = (k: number) => (me + k) % n;
  const left = useCountdown(st?.phase === "playing" ? st.deadline : null, room.server_time);
  if (!st) return null;
  const seatName = (s: number) => room.seats[s]?.name ?? "?";
  const pending = st.pending;
  const iRespond = pending && room.my_seat !== null && room.my_seat !== undefined && pending.by_team !== myTeam;
  const spectator = room.my_seat === null || room.my_seat === undefined;
  const myTurn = !spectator && st.phase === "playing" && st.turn === me && !pending;
  const canCall = myTurn && !st.locked && st.last_raise_team !== myTeam && st.next_value;
  const positions = n === 2 ? { top: rel(1) } : { right: rel(1), top: rel(2), left: rel(3) };
  const shown: any[] = st.played?.length ? st.played : [];
  const cardOf = (s: number) => shown.find((p) => p.seat === s)?.card;

  const seatTag = (s: number, pos: string) => (
    <SeatTag
      testID={`truco-seat-${pos}`}
      seat={room.seats[s]}
      active={st.phase === "playing" && st.turn === s && !pending}
      sub={`${st.hand_counts?.[String(s)] ?? 0} cartas`}
      badge={st.dealer === s ? "D" : undefined}
      timeLeft={st.phase === "playing" && st.turn === s && !pending ? left : undefined}
      winner={st.phase === "game_over" && s % 2 === st.winner_team}
      bubble={seatBubbles(room)[s]}
    />
  );

  return (
    <View style={styles.root}>
      <LinearGradient colors={[colors.casinoTop, colors.casinoBottom]} style={StyleSheet.absoluteFill} />
      <View style={styles.scoreBar} testID="truco-scoreboard">
        <View style={styles.scoreBox}>
          <Text style={[styles.scorePill, { backgroundColor: colors.success }]}>{n === 4 ? "NÓS" : "VOCÊ"}</Text>
          <Text style={[styles.score, { color: colors.success }]} testID="truco-score-us">{st.scores[myTeam]}</Text>
        </View>
        <View style={styles.center}>
          <Text style={styles.valueLabel}>MÃO VALE</Text>
          <Text style={styles.value} testID="truco-hand-value">{st.value}</Text>
          <View style={styles.tricks}>
            {[0, 1, 2].map((i) => {
              const t = st.tricks?.[i];
              const bg = t === undefined ? colors.surfaceTertiary : t === -1 ? colors.muted : t === myTeam ? colors.success : colors.error;
              return <View key={i} style={[styles.trickDot, { backgroundColor: bg }]} />;
            })}
          </View>
        </View>
        <View style={styles.scoreBox}>
          <Text style={[styles.scorePill, { backgroundColor: colors.error }]}>{n === 4 ? "ELES" : "OPONENTE"}</Text>
          <Text style={[styles.score, { color: colors.error }]} testID="truco-score-them">{st.scores[1 - myTeam]}</Text>
        </View>
      </View>

      <Text style={[styles.goal, st.locked && { color: colors.gold }]} testID="truco-goal">
        {st.locked ? "MÃO DE ONZE" : "12 PONTOS PARA GANHAR"}
      </Text>
      <Image source={DEALER} style={styles.dealer} contentFit="contain" testID="table-dealer" />
      <View style={styles.felt}>
        <View style={styles.topSeat}>{seatTag(positions.top, "top")}</View>
        {n === 4 ? (
          <>
            <View style={styles.leftSeat}>{seatTag(positions.left!, "left")}</View>
            <View style={styles.rightSeat}>{seatTag(positions.right!, "right")}</View>
          </>
        ) : null}

        <View style={styles.viraBox} testID="truco-vira">
          {st.variant === "paulista" ? (
            <>
              <View style={styles.deck}><PlayingCard card={null} faceDown size="sm" /></View>
              <Animated.View key={`vira-${st.hand_no}`} entering={ZoomIn.duration(400).delay(500)}>
                <PlayingCard card={st.vira} size="sm" />
              </Animated.View>
              <Text style={styles.viraText}>Vira{"\n"}Manilha: {SUIT_PT[st.manilha] ?? st.manilha}</Text>
            </>
          ) : (
            <Text style={styles.viraText}>Manilhas fixas:{"\n"}Zap 4♣ · 7♥ · A♠ · 7♦</Text>
          )}
        </View>

        <View style={styles.trick}>
          <View style={styles.trickTop}>{cardOf(positions.top) ? <Animated.View key={cardOf(positions.top)} entering={SlideInUp.duration(320)}><PlayingCard card={cardOf(positions.top)} size="md" /></Animated.View> : null}</View>
          <View style={styles.trickMid}>
            <View style={styles.slot}>{n === 4 && cardOf(positions.left!) ? <Animated.View key={cardOf(positions.left!)} entering={SlideInLeft.duration(320)}><PlayingCard card={cardOf(positions.left!)} size="md" /></Animated.View> : null}</View>
            <View style={styles.slot}>{n === 4 && cardOf(positions.right!) ? <Animated.View key={cardOf(positions.right!)} entering={SlideInRight.duration(320)}><PlayingCard card={cardOf(positions.right!)} size="md" /></Animated.View> : null}</View>
          </View>
          <View style={styles.trickTop}>{cardOf(me) ? <Animated.View key={cardOf(me)} entering={SlideInDown.duration(320)}><PlayingCard card={cardOf(me)} size="md" /></Animated.View> : null}</View>
        </View>
        {!shown.length && st.last_trick?.length && st.phase === "playing" ? (
          <View style={styles.lastTrick}>
            <Text style={styles.lastLabel}>Última rodada</Text>
            <View style={{ flexDirection: "row", gap: 4 }}>
              {st.last_trick.map((p: any) => <PlayingCard key={p.card} card={p.card} size="sm" dim />)}
            </View>
          </View>
        ) : null}
        {pending ? (
          <Animated.View key={`call-${pending.value}`} entering={ZoomIn.springify()} style={styles.callPop} pointerEvents="none" testID="truco-call-popup">
            <Text style={styles.callWord}>{CALL_NAME[pending.value] ?? pending.value}!</Text>
            <Text style={styles.callWho}>{pending.by_seat === me ? "Você" : seatName(pending.by_seat)}</Text>
          </Animated.View>
        ) : null}
      </View>

      <View style={[styles.bottom, { paddingBottom: bottomInset + spacing.md }]}>
        {pending ? (
          <View style={styles.pending} testID="truco-pending-banner">
            <Text style={styles.pendingText}>
              {pending.by_seat === me ? "Você" : seatName(pending.by_seat)} pediu {CALL_NAME[pending.value] ?? pending.value}! (vale {pending.value})
            </Text>
            {iRespond ? (
              <View style={styles.actions}>
                <Button testID="truco-accept-button" label="Aceitar" variant="secondary" disabled={busy} onPress={() => act("accept")} style={{ flex: 1 }} />
                <Button testID="truco-run-button" label="Correr" variant="danger" disabled={busy} onPress={() => act("run")} style={{ flex: 1 }} />
                {pending.value < 12 ? (
                  <Button testID="truco-raise-button" label={CALL_NAME[st.next_value] ?? "+"} disabled={busy} onPress={() => act("raise")} style={{ flex: 1 }} />
                ) : null}
              </View>
            ) : (
              <Text style={styles.waitText}>Aguardando resposta dos adversários... {left}s</Text>
            )}
          </View>
        ) : null}

        {st.phase === "hand_over" && st.last_result ? (
          <View style={styles.result} testID="truco-hand-result">
            <Text style={styles.resultText}>
              {st.last_result.winner_team === -1
                ? "Mão empatada — ninguém pontua"
                : `${st.last_result.winner_team === myTeam ? "Vocês" : "Eles"} ganharam ${st.last_result.points} ponto(s)${st.last_result.reason === "correu" ? " (correram)" : ""}`}
            </Text>
            <Text style={styles.waitText}>Dealer embaralhando a próxima mão...</Text>
          </View>
        ) : null}

        {st.phase === "game_over" ? (
          <View style={styles.result} testID="truco-game-over">
            <Icon name={st.winner_team === myTeam ? "trophy" : "emoticon-sad-outline"} size={36} color={colors.brand} />
            <Text style={styles.bigResult}>{st.winner_team === myTeam ? "VITÓRIA!" : "DERROTA"}</Text>
            <Text style={styles.waitText}>
              {room.tournament
                ? st.winner_team === myTeam ? "Você avança na chave do torneio!" : "Você foi eliminado do torneio"
                : st.winner_team === myTeam ? `+${fmt(Math.floor((room.stake * n - Math.floor((room.stake * n * (room.rake_percent ?? 0)) / 100)) / (n / 2)))} fichas` : `Prêmio para a outra ${n === 4 ? "dupla" : "pessoa"}`}
            </Text>
            <Button testID="truco-rematch-button" label={room.tournament ? "Voltar ao torneio" : "Revanche"} icon={room.tournament ? "trophy" : "refresh"} onPress={onRematch} style={{ alignSelf: "stretch" }} />
          </View>
        ) : null}

        {st.phase === "playing" ? (
          <>
            <Text style={[styles.turnText, myTurn && { color: colors.brand }]} testID="truco-turn-indicator">
              {myTurn ? `Sua vez · ${left}s` : pending ? "" : `Vez de ${seatName(st.turn)} · ${left}s`}
            </Text>
            <View style={styles.hand} testID="truco-my-hand">
              {st.my_hand.map((c: string, k: number) => (
                <Animated.View key={`${st.hand_no}-${c}`} entering={SlideInUp.duration(380).delay(k * 140)}>
                <PlayingCard testID={`truco-card-${c}`} card={c} size="lg" highlight={myTurn}
                  onPress={myTurn && !busy ? () => act("play", { card: c }) : undefined} />
                </Animated.View>
              ))}
            </View>
            <Button
              testID="truco-call-button"
              label={canCall ? `Pedir ${CALL_NAME[st.next_value] ?? st.next_value}` : st.locked ? "Mão de ferro — sem truco" : "Truco"}
              icon="fire"
              disabled={!canCall || busy}
              onPress={() => act("truco")}
            />
            {myTurn ? (
              <Button testID="truco-fold-button" label={`Correr (eles ganham ${st.value})`} icon="run-fast" variant="danger"
                disabled={busy} onPress={() => act("fold")} />
            ) : null}
          </>
        ) : null}
      </View>
    </View>
  );
}

const DEALER = require("../../assets/images/dealer.png");

const styles = StyleSheet.create({
  dealer: { width: 86, height: 112, alignSelf: "center", marginBottom: -26 },
  root: { flex: 1 },
  scorePill: { color: colors.onSuccess, fontWeight: "900", fontSize: 11, letterSpacing: 1, paddingHorizontal: spacing.sm, paddingVertical: 2, borderRadius: radius.pill, overflow: "hidden" },
  goal: { color: colors.onSurfaceTertiary, fontSize: 11, fontWeight: "900", letterSpacing: 1.5, textAlign: "center", marginTop: 4 },
  deck: { marginRight: -18, transform: [{ rotate: "-8deg" }] },
  callPop: { position: "absolute", alignSelf: "center", top: "16%", alignItems: "center", backgroundColor: "rgba(10,4,25,0.8)", paddingHorizontal: spacing.xl, paddingVertical: spacing.md, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold },
  callWord: { color: colors.gold, fontSize: 44, fontWeight: "900", letterSpacing: 3, textShadowColor: colors.warning, textShadowRadius: 18 },
  callWho: { color: colors.onSurface, fontSize: 14, fontWeight: "800" },
  scoreBar: { flexDirection: "row", alignItems: "center", paddingHorizontal: spacing.lg, paddingVertical: spacing.sm, backgroundColor: colors.surfaceSecondary },
  scoreBox: { flex: 1, alignItems: "center" },
  scoreLabel: { color: colors.muted, fontWeight: "800", fontSize: 11, letterSpacing: 1.5 },
  score: { fontSize: 34, fontWeight: "900", fontVariant: ["tabular-nums"] },
  center: { alignItems: "center", paddingHorizontal: spacing.lg },
  valueLabel: { color: colors.muted, fontSize: 10, fontWeight: "800", letterSpacing: 1 },
  value: { color: colors.brand, fontSize: 26, fontWeight: "900" },
  tricks: { flexDirection: "row", gap: 6, marginTop: 4 },
  trickDot: { width: 10, height: 10, borderRadius: 5 },
  felt: { flex: 1, backgroundColor: colors.tableFeltBright, margin: spacing.md, marginTop: 0, borderRadius: 72, borderWidth: 8, borderColor: colors.gold, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  topSeat: { position: "absolute", top: spacing.lg },
  leftSeat: { position: "absolute", left: spacing.sm, top: "42%" },
  rightSeat: { position: "absolute", right: spacing.sm, top: "56%" },
  viraBox: { position: "absolute", left: spacing.xxxl, bottom: spacing.xxxl, flexDirection: "row", alignItems: "center", gap: 6, maxWidth: 140 },
  viraText: { color: colors.onSurfaceTertiary, fontSize: 10, fontWeight: "700" },
  trick: { alignItems: "center", gap: 4 },
  trickTop: { height: 72, justifyContent: "center" },
  trickMid: { flexDirection: "row", gap: 56 },
  slot: { width: 50, height: 72 },
  lastTrick: { position: "absolute", right: spacing.xxxl, bottom: spacing.xxxl, alignItems: "flex-end", gap: 2 },
  lastLabel: { color: colors.onSurfaceTertiary, fontSize: 10, fontWeight: "700" },
  bottom: { paddingHorizontal: spacing.lg, gap: spacing.sm },
  turnText: { color: colors.muted, textAlign: "center", fontWeight: "800", fontSize: 13 },
  hand: { flexDirection: "row", justifyContent: "center", gap: spacing.md, minHeight: 100 },
  pending: { backgroundColor: colors.brandTertiary, borderRadius: radius.md, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: colors.brand },
  pendingText: { color: colors.brand, fontSize: 18, fontWeight: "900", textAlign: "center" },
  actions: { flexDirection: "row", gap: spacing.sm },
  waitText: { color: colors.onSurfaceTertiary, textAlign: "center", fontSize: 13 },
  result: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.lg, alignItems: "center", gap: spacing.sm },
  resultText: { color: colors.onSurface, fontSize: 16, fontWeight: "800", textAlign: "center" },
  bigResult: { color: colors.brand, fontSize: 32, fontWeight: "900" },
});
