import { router } from "expo-router";
import { Chip } from "./chip";
import { LinearGradient } from "expo-linear-gradient";
import React, { useEffect, useRef, useState } from "react";
import { Modal, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { Gesture, GestureDetector } from "react-native-gesture-handler";
import Animated, {
  SlideInDown, SlideInLeft, SlideInRight, SlideInUp, useAnimatedStyle, useSharedValue, withDelay, withSpring, withTiming, ZoomIn,
} from "react-native-reanimated";

import { api, fmt } from "@/src/api";
import { ArcadeButton } from "@/src/components/arcade-button";
import { PlayingCard } from "@/src/components/playing-card";
import { RoundSeat } from "@/src/components/round-seat";
import { seatBubbles, useCountdown } from "@/src/components/table-bits";
import { SeatBubbleLayer, useSeatAnchors } from "@/src/components/seat-bubbles";
import { Callout, TrucoCallout } from "@/src/components/truco-callout";
import { TrucoHud } from "@/src/components/truco-hud";
import { Icon } from "@/src/components/ui";
import { fx, voice } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

const CALL_NAME: Record<number, string> = { 3: "TRUCO", 4: "TRUCO", 6: "SEIS", 9: "NOVE", 10: "DEZ", 12: "DOZE" };
const MINEIRO_MANILHAS = ["4C", "7H", "AS", "7D"];
const T_RANKS = ["4", "5", "6", "7", "Q", "J", "K", "A", "2", "3"];
const T_SUITS = ["D", "S", "H", "C"];
/** same ordering as the server's card_power (display only: highlight the card that took the trick) */
const cardPower = (card: string, variant: string, vira?: string) => {
  const r = card.slice(0, -1), s = card.slice(-1);
  if (variant === "mineiro") { const k = MINEIRO_MANILHAS.indexOf(card); return k >= 0 ? 103 - k : T_RANKS.indexOf(r); }
  const man = vira ? T_RANKS[(T_RANKS.indexOf(vira.slice(0, -1)) + 1) % T_RANKS.length] : null;
  return r === man ? 100 + T_SUITS.indexOf(s) : T_RANKS.indexOf(r);
};
type Pos = "bottom" | "top" | "left" | "right";
const SLOT: Record<Pos, { left: number; top: number; rot: string }> = {
  bottom: { left: 80, top: 104, rot: "-4deg" }, top: { left: 80, top: 0, rot: "6deg" },
  left: { left: 14, top: 52, rot: "-12deg" }, right: { left: 146, top: 52, rot: "10deg" },
};
const ENTER = { bottom: SlideInDown, top: SlideInUp, left: SlideInLeft, right: SlideInRight };
const SWEEP: Record<Pos, { x: number; y: number }> = { bottom: { x: 0, y: 280 }, top: { x: 0, y: -280 }, left: { x: -240, y: 0 }, right: { x: 240, y: 0 } };

type Props = { room: any; act: (action: string, extra?: any) => void; busy: boolean; onRematch: () => void; bottomInset: number; onResume: () => void;
  /** room chat button, bottom-left */
  chat?: React.ReactNode;
  /** back / leave / share shown in the side panel when the screen header is hidden (landscape) */
  menu?: React.ReactNode };

/** flag the card that took the trick (covered cards never win; a tie has no single best card) */
const markBest = (cards: any[], st: any) => {
  const pw = (c: any) => (c.covered || !c.card ? -1 : cardPower(c.card, st.variant, st.vira));
  const top = Math.max(...cards.map(pw));
  const winners = cards.filter((c) => pw(c) === top);
  return cards.map((c) => ({ ...c, best: winners.length === 1 && pw(c) === top }));
};

const reasonIsRun = (st: any) => String(st?.last_result?.reason ?? "").startsWith("correu");

export function TrucoTable({ room, act, busy, onRematch, bottomInset, onResume, chat, menu }: Props) {
  const { width: winW, height: winH } = useWindowDimensions();
  const land = winW > winH;
  const st = room.state;
  const me: number = room.my_seat ?? 0;
  const n: number = room.max_players;
  const myTeam = me % 2;
  const rel = (k: number) => (me + k) % n;
  const left = useCountdown(st?.phase === "playing" ? st.deadline : null, room.server_time);
  const [cover, setCover] = useState(false);
  const [callout, setCallout] = useState<Callout | null>(null);
  const { root: bRoot, anchors, anchor } = useSeatAnchors();
  const [feltH, setFeltH] = useState(0);
  const seen = useRef<{ call?: string; end?: string; onze?: string; acc?: string; win?: string; pend?: any }>({});
  const seatName = (s: number) => (s === room.my_seat ? "Você" : room.seats[s]?.name?.split(" ")[0] ?? "?");

  // dramatic callouts: TRUCO / SEIS / ... , CORREU!, MÃO DE ONZE!
  useEffect(() => {
    if (!st) return;
    const fire = (c: Callout) => setCallout(c);
    const p = st.pending;
    // a pending call that disappeared while the hand goes on = accepted
    const prev = seen.current.pend;
    if (prev && !p && st.phase === "playing" && prev.hand === st.hand_no && seen.current.acc !== `${prev.hand}-${prev.value}`) {
      seen.current.acc = `${prev.hand}-${prev.value}`;
      fire({ id: `acc-${seen.current.acc}`, text: "ACEITO!", who: `Vale ${prev.value} pontos`, tone: "green" });
      fx("knock", 2);
      setTimeout(() => fx("clink"), 260);
    }
    seen.current.pend = p ? { hand: st.hand_no, value: p.value } : null;
    const winKey = st.phase === "hand_over" && !reasonIsRun(st) && st.last_result?.winner_team === myTeam ? `${st.hand_no}` : undefined;
    if (winKey && winKey !== seen.current.win) {
      seen.current.win = winKey;
      fire({ id: `win-${winKey}`, text: "VITÓRIA!", who: `+${st.last_result.points ?? st.value ?? 1} ${(st.last_result.points ?? 1) > 1 ? "pontos" : "ponto"}`, tone: "gold" });
      fx("fanfare");
      voice("vitoria");
      setTimeout(() => fx("cheer"), 200);
    }
    const callKey = p ? `${st.hand_no}-${p.value}-${p.by_seat}` : undefined;
    if (callKey && callKey !== seen.current.call) {
      seen.current.call = callKey;
      fire({ id: callKey, text: p.value <= 4 ? "TRUCO, SEU MALANDRO!" : `${CALL_NAME[p.value] ?? p.value}!`, who: `${seatName(p.by_seat)} pediu`, tone: "gold" });
    }
    const reason = String(st.last_result?.reason ?? "");
    const endKey = st.phase !== "playing" && reason.startsWith("correu") ? `${st.hand_no}` : undefined;
    if (endKey && endKey !== seen.current.end) {
      seen.current.end = endKey;
      const ranTeam = 1 - st.last_result.winner_team;
      fx("wahwah");
      fire({ id: `end-${endKey}`, text: "CORREU!", who: ranTeam === myTeam ? (n === 4 ? "Vocês correram" : "Você correu") : `${n === 4 ? "Eles correram" : "Rival correu"}`, tone: "red" });
    }
    const onzeKey = st.onze ? `${st.hand_no}` : undefined;
    if (onzeKey && onzeKey !== seen.current.onze) {
      seen.current.onze = onzeKey;
      fire({ id: `onze-${onzeKey}`, text: "MÃO DE ONZE!", who: st.onze.team === myTeam ? "Decida: jogar ou correr" : "Rivais decidindo", tone: "blue" });
    }
  }, [st?.pending?.value, st?.pending?.by_seat, st?.phase, st?.hand_no, st?.onze]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!callout) return;
    const t = setTimeout(() => setCallout(null), callout.tone === "gold" && callout.text !== "VITÓRIA!" ? 1700 : 1300);
    return () => clearTimeout(t);
  }, [callout]);
  useEffect(() => setCover(false), [st?.tricks?.length, st?.hand_no]);
  // never leave a stale TRUCO badge when the hand moves on
  useEffect(() => { setCallout((c) => (c && c.id.startsWith(`${(st?.hand_no ?? 0) - 1}-`) ? null : c)); }, [st?.hand_no]);
  const bots: number[] = st?.bots ?? [];
  const actorSeat: number | null = !st || st.phase !== "playing" ? null
    : st.onze ? (st.onze.team === 0 ? 0 : 1) : st.pending ? (st.pending.by_seat + 1) % n : st.turn;
  const meActing = room.my_seat !== null && room.my_seat !== undefined && actorSeat === me && !bots.includes(me);
  useEffect(() => { if (meActing && left > 0 && left <= 3) fx("tick"); }, [meActing, left]);

  if (!st) return null;
  const pending = st.pending;
  const spectator = room.my_seat === null || room.my_seat === undefined;
  const onze = st.onze;
  const myOnze = !spectator && onze && onze.team === myTeam;
  const iRespond = !spectator && pending && pending.by_team !== myTeam;
  const myTurn = !spectator && st.phase === "playing" && st.turn === me && !pending && !onze;
  const canCall = myTurn && !st.locked && st.last_raise_team !== myTeam && st.next_value;
  const tricksDone: number = st.tricks?.length ?? 0;
  const posOf = (s: number): Pos => {
    if (s === me) return "bottom";
    if (n === 2) return "top";
    return s === rel(1) ? "right" : s === rel(2) ? "top" : "left";
  };
  const isManilha = (c: string) =>
    st.variant === "mineiro" ? MINEIRO_MANILHAS.includes(c) : !!st.manilha && c.slice(0, -1) === st.manilha;
  const bubbles = seatBubbles(room);
  const shown: any[] = st.played ?? [];
  const lastTrick: any[] = st.last_trick ?? [];
  const trickWinner = st.tricks?.[tricksDone - 1];

  const seat = (s: number) => {
    const active = actorSeat === s;
    return (
      <View ref={anchor(s)} collapsable={false}>
      <RoundSeat
        testID={`truco-seat-${posOf(s)}`}
        seat={s === room.my_seat ? { ...room.seats[s], name: "Você" } : room.seats[s]}
        size={s === me ? 44 : 50}
        frame={s % 2 === myTeam ? "blue" : "gold"}
        active={active}
        timeLeft={active ? left : 0}
        total={st.turn_seconds ?? 15}
        coins={`${st.hand_counts?.[String(s)] ?? 0} cartas${room.free ? "" : ` · ${fmt(room.stake)}`}`}
        dealer={st.dealer === s}
        winner={st.phase === "game_over" && s % 2 === st.winner_team}
        compact={s === me}
        bot={bots.includes(s)}
      />
      </View>
    );
  };

  const handEl = (
    <View style={[styles.hand, land && styles.handRowLand]} testID="truco-my-hand">
      {st.my_hand.map((c: string, k: number) => (
        <HandCard key={`${st.hand_no}-${c}`} card={c} index={k} count={st.my_hand.length} enabled={myTurn && !busy}
          manilha={isManilha(c)} faceDown={cover} small={land} flat={land}
          onPlay={() => { act("play", { card: c, covered: cover }); setCover(false); }} />
      ))}
    </View>
  );

  return (
    <View ref={bRoot} style={[styles.root, land && styles.rootLand]}>
      <LinearGradient colors={[colors.navyTop, colors.navyBottom]} style={StyleSheet.absoluteFill} />
      <View style={{ flex: 1 }}>
      <TrucoHud st={st} myTeam={myTeam} four={n === 4} />

      <View style={[styles.rim, land && styles.rimLand]}>
        <LinearGradient colors={[colors.feltEmerald, colors.feltEmeraldDark]} style={styles.felt} onLayout={(e) => setFeltH(e.nativeEvent.layout.height)}>
          <View style={styles.watermark} pointerEvents="none">
            <Text style={styles.wmText}>♠ ♥</Text>
            <Text style={styles.wmText}>♣ ♦</Text>
          </View>

          <View style={[styles.topSeat, land && styles.topSeatLand]}>{seat(n === 2 ? rel(1) : rel(2))}</View>
          {n === 4 ? (
            <>
              <View style={[styles.leftSeat, land && styles.sideSeatLand]}>{seat(rel(3))}</View>
              <View style={[styles.rightSeat, land && styles.sideSeatLand]}>{seat(rel(1))}</View>
            </>
          ) : null}
          {!spectator ? <View style={[styles.bottomSeat, land && styles.bottomSeatLand]}>{seat(me)}</View> : null}

          <View style={[styles.viraBox, land && styles.viraBoxLand]} testID="truco-vira">
            <View style={styles.deck}>
              {[0, 1, 2].map((i) => (
                <View key={i} style={[styles.deckCard, { top: -i * 2, left: i * 1.5 }]}><PlayingCard card={null} faceDown blueBack size="sm" /></View>
              ))}
            </View>
            {st.variant === "paulista" && st.vira ? (
              <Animated.View key={`vira-${st.hand_no}`} entering={ZoomIn.duration(400).delay(500)} style={styles.vira}>
                <PlayingCard card={st.vira} size="sm" testID="truco-vira-card" />
              </Animated.View>
            ) : null}
            <Text style={styles.viraText}>{st.variant === "paulista" ? "VIRA" : "Manilhas fixas"}</Text>
          </View>

          {onze ? (
            <View style={styles.onzeBanner} testID="truco-onze-banner"><Text style={styles.onzeText}>MÃO DE ONZE</Text></View>
          ) : null}

          {st.phase === "playing" && (st.tricks ?? []).length === 0 && (st.played ?? []).length === 0 ? (
            <DealFlight key={`deal-${st.hand_no}`} targets={Array.from({ length: n }, (_, s) => posOf(s))} />
          ) : null}
          <View style={[styles.trickArea, land && trickLand(feltH)]} pointerEvents="none" testID="truco-trick-area">
            {shown.map((p) => <PlayedCard key={`${st.hand_no}-${tricksDone}-${p.seat}`} p={p} pos={posOf(p.seat)} manilha={!!p.card && isManilha(p.card)} />)}
            {!shown.length && lastTrick.length ? (
              <TrickSweep key={`${st.hand_no}-${tricksDone}`} cards={markBest(lastTrick, st)} posOf={posOf}
                to={trickWinner === undefined || trickWinner === -1 ? null : trickWinner === myTeam ? "bottom" : n === 4 ? "right" : "top"} />
            ) : null}
          </View>
        </LinearGradient>
        {land && st.phase === "playing" && !spectator ? <View style={styles.handLand} pointerEvents="box-none">{handEl}</View> : null}
      </View>
      </View>

      <View style={[styles.bottom, { paddingBottom: bottomInset + spacing.sm }, land && styles.bottomLand]}>
        {land ? (
          <View style={styles.landMenu}>{menu}</View>
        ) : chat ? <View style={styles.chatFab} testID="truco-chat-fab">{chat}</View> : null}
        {!spectator && bots.includes(me) && st.phase !== "game_over" ? (
          <Pressable testID="truco-bot-banner" onPress={onResume} style={[styles.botBanner, land && styles.botBannerLand]}>
            <Icon name="robot" size={land ? 18 : 22} color={colors.onSurfaceInverse} />
            <Text style={[styles.botText, land && { fontSize: 11 }]} numberOfLines={land ? 1 : 3}>{land ? "Jogada automática" : "Jogando automático por você"}</Text>
            <View style={[styles.botBtn, land && styles.botBtnLand]}><Text style={styles.botBtnText}>REASSUMIR</Text></View>
          </Pressable>
        ) : null}
        {myOnze && st.phase === "playing" && !land ? (
          <View style={styles.panel} testID="truco-onze-panel">
            <Text style={styles.panelTitle}>MÃO DE ONZE — veja suas cartas: jogar vale 3, correr dá 1 ao rival · {left}s</Text>
            {st.variant === "paulista" && st.vira ? (
              <View style={styles.partner} testID="truco-onze-vira">
                <Text style={styles.partnerLabel}>Vira</Text>
                <PlayingCard card={st.vira} size="sm" />
                <Text style={styles.onzeManilha} testID="truco-onze-manilha">Manilha: {st.manilha}</Text>
              </View>
            ) : null}
            {st.partner_hand?.length ? (
              <View style={styles.partner} testID="truco-partner-hand">
                <Text style={styles.partnerLabel}>Cartas do parceiro (só vocês veem)</Text>
                {st.partner_hand.map((c: string) => <PlayingCard key={c} card={c} size="sm" manilha={isManilha(c)} />)}
              </View>
            ) : null}
            <View style={[styles.actions, land && styles.actionsLand]}>
              <ArcadeButton compact={land} testID="truco-onze-run" label="CORRER" sub="rival +1" tone="red" disabled={busy} onPress={() => act("onze_run")} />
              <ArcadeButton compact={land} testID="truco-onze-play" label="JOGAR" sub="vale 3" tone="green" disabled={busy} onPress={() => act("onze_play")} />
            </View>
          </View>
        ) : null}
        {/* landscape: no room for the signal bar while the bot banner shows (it would push the banner under the menu) */}
        {n === 4 && !spectator && st.phase === "playing" && !(land && bots.includes(me)) ? <SignalBar code={room.code} partnerSignal={st.partner_signal} /> : null}
        {onze && !myOnze && st.phase === "playing" ? <Text style={styles.waitText}>Rivais decidindo a mão de onze... {left}s</Text> : null}

        {pending ? (
          <View testID="truco-pending-banner">
            <Text style={styles.pendingText} numberOfLines={land ? 1 : 2}>
              {land ? `${CALL_NAME[pending.value] ?? pending.value}! (vale ${pending.value})` : `${seatName(pending.by_seat)} pediu ${CALL_NAME[pending.value] ?? pending.value}! (vale ${pending.value})`}
            </Text>
            {iRespond ? (
              <View style={[styles.actions, land && styles.actionsLand]}>
                <ArcadeButton compact={land} testID="truco-run-button" label="CORRER" tone="red" disabled={busy} onPress={() => act("run")} />
                <ArcadeButton compact={land} testID="truco-accept-button" label="ACEITAR" tone="green" disabled={busy} onPress={() => act("accept")} />
                {pending.value < 12 ? (
                  <ArcadeButton compact={land} testID="truco-raise-button" label={CALL_NAME[st.next_value] ?? "+"} sub="AUMENTAR" tone="purple" disabled={busy} onPress={() => act("raise")} />
                ) : null}
              </View>
            ) : (
              <Text style={styles.waitText}>Aguardando resposta... {left}s</Text>
            )}
          </View>
        ) : null}

        {st.phase === "hand_over" && st.last_result ? (
          <View style={styles.result} testID="truco-hand-result">
            <Text style={styles.resultText}>
              {st.last_result.winner_team === -1
                ? "Mão empatada — ninguém pontua"
                : `${st.last_result.winner_team === myTeam ? (n === 4 ? "Vocês ganharam" : "Você ganhou") : n === 4 ? "Eles ganharam" : "Rival ganhou"} ${st.last_result.points} ponto(s)`}
            </Text>
            <Text style={styles.waitText}>Embaralhando a próxima mão...</Text>
          </View>
        ) : null}

        {st.phase === "playing" ? (
          <>
            {onze ? null : myTurn ? (
              <View style={[styles.actions, land && styles.actionsLand]}>
                <ArcadeButton compact={land} testID="truco-call-button" label={canCall ? CALL_NAME[st.next_value] ?? "TRUCO" : st.locked ? "SEM TRUCO" : "TRUCO"}
                  tone="gold" disabled={!canCall || busy} onPress={() => act("truco")} />
                {tricksDone >= 1 ? (
                  <ArcadeButton compact={land} testID="truco-cover-button" label="COBERTA" sub={cover ? "toque na carta" : "carta virada"} tone="blue" active={cover}
                    disabled={busy} onPress={() => setCover((c) => !c)} />
                ) : null}
                <ArcadeButton compact={land} testID="truco-fold-button" label="CORRER" sub={`rival +${st.value}`} tone="red" disabled={busy} onPress={() => act("fold")} />
              </View>
            ) : (
              <Text style={styles.turnText} testID="truco-turn-indicator">{pending ? "" : `Vez de ${seatName(st.turn)} · ${left}s`}</Text>
            )}
            {myTurn && !bots.includes(me) ? <Text style={[styles.turnText, { color: colors.gold }]} testID="truco-turn-indicator">Sua vez · toque ou arraste a carta · {left}s</Text> : null}
            {land ? null : handEl}
          </>
        ) : null}
        {land && chat ? <View style={styles.landChat} testID="truco-chat-fab">{chat}</View> : null}
      </View>

      {land && myOnze && st.phase === "playing" ? (
        <View style={styles.onzeOverlay} testID="truco-onze-panel">
          <Animated.View entering={ZoomIn.springify()} style={styles.onzeCard}>
            <Text style={styles.onzeTitle}>MÃO DE ONZE</Text>
            <Text style={styles.onzeSub}>Veja suas cartas e decida: jogar vale 3 pontos, correr dá 1 ponto ao rival · {left}s</Text>
            <View style={styles.onzeHands}>
              {st.variant === "paulista" && st.vira ? (
                <View style={styles.onzeHand} testID="truco-onze-vira">
                  <Text style={styles.partnerLabel}>Vira</Text>
                  <PlayingCard card={st.vira} size="md" />
                  <Text style={styles.onzeManilha} testID="truco-onze-manilha">Manilha: {st.manilha}</Text>
                </View>
              ) : st.variant !== "paulista" ? (
                <View style={styles.onzeHand}><Text style={styles.onzeManilha}>Manilhas fixas</Text></View>
              ) : null}
              <View style={styles.onzeHand}>
                <Text style={styles.partnerLabel}>Suas cartas</Text>
                <View style={styles.partner} testID="truco-onze-my-hand">
                  {st.my_hand.map((c: string) => <PlayingCard key={c} card={c} size="md" manilha={isManilha(c)} />)}
                </View>
              </View>
              {st.partner_hand?.length ? (
                <View style={styles.onzeHand} testID="truco-partner-hand">
                  <Text style={styles.partnerLabel}>Parceiro (só vocês veem)</Text>
                  <View style={styles.partner}>
                    {st.partner_hand.map((c: string) => <PlayingCard key={c} card={c} size="md" manilha={isManilha(c)} />)}
                  </View>
                </View>
              ) : null}
            </View>
            <View style={[styles.actions, styles.onzeActions]}>
              <ArcadeButton compact={land} testID="truco-onze-run" label="CORRER" sub="rival +1" tone="red" disabled={busy} onPress={() => act("onze_run")} />
              <ArcadeButton compact={land} testID="truco-onze-play" label="JOGAR" sub="vale 3" tone="green" disabled={busy} onPress={() => act("onze_play")} />
            </View>
          </Animated.View>
        </View>
      ) : null}
      <SeatBubbleLayer root={bRoot} anchors={anchors} bubbles={bubbles} />
      {callout && st.phase !== "game_over" ? <TrucoCallout key={callout.id} c={callout} /> : null}
      <MatchEnd room={room} myTeam={myTeam} onRematch={onRematch} />
    </View>
  );
}

const SIGNALS: [string, string][] = [["zap", "Zap"], ["copas", "Copas"], ["espadilha", "Espadilha"], ["pica_fumo", "Pica-fumo"], ["tres", "Tem 3"], ["manilha", "Manilha"], ["nada", "Nada"]];

/** Truco em dupla: secret signals to the partner. The server only ever sends a signal to the sender's partner. */
function SignalBar({ code, partnerSignal }: { code: string; partnerSignal?: { s: string; at: number } | null }) {
  const [open, setOpen] = useState(false);
  const send = async (s: string) => {
    setOpen(false);
    try { await api(`/rooms/${code}/signal`, { body: { signal: s } }); } catch { /* ignore */ }
  };
  const label = partnerSignal ? SIGNALS.find(([k]) => k === partnerSignal.s)?.[1] : null;
  return (
    <View style={styles.sigWrap}>
      {label ? (
        <Animated.View key={`${partnerSignal?.at}`} entering={ZoomIn} style={styles.sigPartner} testID="truco-partner-signal">
          <Icon name="eye" size={14} color={colors.onSurfaceInverse} /><Text style={styles.sigPartnerText}>Parceiro: {label}</Text>
        </Animated.View>
      ) : null}
      {open ? (
        <View style={styles.sigRow}>
          {SIGNALS.map(([k, l]) => (
            <Pressable key={k} testID={`truco-signal-${k}`} onPress={() => send(k)} style={styles.sigChip}><Text style={styles.sigChipText}>{l}</Text></Pressable>
          ))}
        </View>
      ) : null}
      <Pressable testID="truco-signal-toggle" onPress={() => setOpen((o) => !o)} style={styles.sigBtn}>
        <Icon name="hand-wave" size={16} color={colors.gold} /><Text style={styles.sigBtnText}>Sinais (só o parceiro vê)</Text>
      </Pressable>
    </View>
  );
}

function ImpactBurst() {
  const p = useSharedValue(0);
  useEffect(() => { p.value = withDelay(260, withTiming(1, { duration: 420 })); }, [p]);
  const st = useAnimatedStyle(() => ({ opacity: p.value === 0 ? 0 : 0.9 * (1 - p.value), transform: [{ scale: 0.4 + p.value * 1.4 }] }));
  return <Animated.View style={[styles.burst, st]} />;
}

/** Landscape: the trick area sits between the top of the felt and the hand row, scaled down on short phones. */
const HAND_ROW = 84;
function trickLand(feltH: number) {
  const avail = Math.max(0, feltH - HAND_ROW - 6);
  const scale = Math.max(0.5, Math.min(1, avail / 180));
  return { position: "absolute" as const, left: "50%" as const, marginLeft: -105, top: 4 + avail / 2 - 90, transform: [{ scale }] };
}

function PlayedCard({ p, pos, manilha }: { p: any; pos: Pos; manilha: boolean }) {
  const s = SLOT[pos];
  return (
    <Animated.View entering={ENTER[pos].springify().damping(16).stiffness(140)} style={[styles.slot, { left: s.left, top: s.top }]}
      testID={`truco-played-${pos}`}>
      <ImpactBurst />
      <View style={{ transform: [{ rotate: s.rot }] }}>
        <PlayingCard card={p.card} faceDown={!p.card} blueBack size="md" manilha={manilha} />
      </View>
    </Animated.View>
  );
}

/** Completed trick stays in the centre briefly, then sweeps to the winner's side. */
/** 3 cards per player flying out of the central deck at the start of each hand. */
function DealFlight({ targets }: { targets: Pos[] }) {
  useEffect(() => { fx("deal"); }, []);
  return (
    <View style={[StyleSheet.absoluteFill, { alignItems: "center", justifyContent: "center" }]} pointerEvents="none" testID="truco-deal-flight">
      {[0, 1, 2].flatMap((k) => targets.map((pos, j) => <DealCard key={`${k}-${j}`} to={SWEEP[pos]} delay={(k * targets.length + j) * 90} />))}
    </View>
  );
}

function DealCard({ to, delay }: { to: { x: number; y: number }; delay: number }) {
  const p = useSharedValue(0);
  useEffect(() => { p.value = withDelay(delay, withTiming(1, { duration: 320 })); }, [p, delay]);
  const st = useAnimatedStyle(() => ({
    opacity: p.value === 0 ? 0 : p.value < 0.85 ? 1 : (1 - p.value) * 6.6,
    transform: [{ translateX: to.x * 1.6 * p.value }, { translateY: to.y * 1.6 * p.value }, { rotate: `${p.value * 540}deg` }, { scale: 0.7 + p.value * 0.3 }],
  }));
  return <Animated.View style={[{ position: "absolute" }, st]}><PlayingCard card={null} faceDown blueBack size="xs" /></Animated.View>;
}

function TrickSweep({ cards, posOf, to }: { cards: any[]; posOf: (s: number) => Pos; to: Pos | null }) {
  const p = useSharedValue(0);
  useEffect(() => { p.value = withDelay(1000, withTiming(1, { duration: 450 })); }, [p]);
  const d = to ? SWEEP[to] : { x: 0, y: 0 };
  const st = useAnimatedStyle(() => ({ opacity: 1 - p.value, transform: [{ translateX: d.x * p.value }, { translateY: d.y * p.value }, { scale: 1 - p.value * 0.4 }] }));
  return (
    <Animated.View style={[StyleSheet.absoluteFill, st]} testID="truco-trick-sweep">
      {cards.map((c) => {
        const s = SLOT[posOf(c.seat)];
        return (
          <View key={`${c.seat}`} style={[styles.slot, { left: s.left, top: s.top, transform: [{ rotate: s.rot }] },
            c.best && styles.bestCard]} testID={c.best ? "truco-trick-best" : undefined}>
            <PlayingCard card={c.card} faceDown={!c.card} blueBack size="md" highlight={!!c.best} />
          </View>
        );
      })}
    </Animated.View>
  );
}

function HandCard({ card, index, count, enabled, manilha, faceDown, onPlay, small, flat }: {
  card: string; index: number; count: number; enabled: boolean; manilha: boolean; faceDown: boolean; onPlay: () => void; small?: boolean;
  /** landscape: cards side by side, no fan (never overlap) */
  flat?: boolean;
}) {
  const size = small ? "md" : "lg";
  const ty = useSharedValue(0);
  const tx = useSharedValue(0);
  const mid = (count - 1) / 2;
  const rot = flat ? 0 : (index - mid) * 9;
  const lift = flat ? 0 : Math.abs(index - mid) * 8;
  const pan = Gesture.Pan().enabled(enabled).runOnJS(true)
    .onUpdate((e) => { ty.value = Math.min(0, e.translationY); tx.value = e.translationX * 0.5; })
    .onEnd((e) => {
      if (e.translationY < -70) onPlay();
      ty.value = withSpring(0);
      tx.value = withSpring(0);
    });
  const tapG = Gesture.Tap().enabled(enabled).runOnJS(true).onEnd(() => onPlay());
  const st = useAnimatedStyle(() => ({ transform: [{ translateX: tx.value }, { translateY: ty.value + lift - (enabled ? 6 : 0) }, { rotate: `${rot}deg` }] }));
  return (
    <GestureDetector gesture={Gesture.Exclusive(pan, tapG)}>
      <Animated.View entering={SlideInDown.duration(380).delay(index * 140)} style={[styles.handCard, flat && styles.handCardFlat, st]}>
        <View testID={`truco-card-${card}`} accessibilityRole="button" accessibilityLabel={`Jogar ${card}`}>
          {faceDown ? (
            <View><PlayingCard card={null} faceDown blueBack size={size} /><Text style={styles.coverTag}>{card}</Text></View>
          ) : (
            <PlayingCard card={card} size={size} highlight={enabled && !manilha} manilha={manilha} testID={`truco-hand-${card}`} />
          )}
        </View>
      </Animated.View>
    </GestureDetector>
  );
}

function MatchEnd({ room, myTeam, onRematch }: { room: any; myTeam: number; onRematch: () => void }) {
  const st = room.state;
  const [hidden, setHidden] = useState(false);
  useEffect(() => setHidden(false), [st?.phase]);
  const spectator = room.my_seat === null || room.my_seat === undefined;
  if (st?.phase !== "game_over" || spectator) return null;
  const n = room.max_players;
  const won = st.winner_team === myTeam;
  const pot = room.stake * n;
  const prize = Math.floor((pot - Math.floor((pot * (room.rake_percent ?? 0)) / 100)) / (n / 2));
  const net = won ? prize - room.stake : -room.stake;
  return (
    <Modal transparent visible={!hidden} animationType="fade" onRequestClose={() => setHidden(true)}>
      <View style={styles.modalBg}>
        <Animated.View entering={ZoomIn.springify().damping(12)} style={[styles.modal, { borderColor: won ? colors.gold : colors.arcadeRed }]} testID="truco-game-over">
          <Icon name={won ? "trophy" : "emoticon-sad-outline"} size={54} color={won ? colors.gold : colors.arcadeRed} />
          <Text style={[styles.bigResult, { color: won ? colors.gold : colors.arcadeRed }]} testID="truco-game-over-title">{won ? "VITÓRIA!" : "DERROTA!"}</Text>
          {st.last_result?.reason === "abandono" ? <Text style={styles.waitText} testID="truco-abandon-text">{won ? (n === 4 ? "A dupla adversária abandonou a mesa" : "O adversário abandonou a mesa") : (n === 4 ? "Sua dupla abandonou a mesa" : "Você abandonou a mesa")}</Text> : null}
          <Text style={styles.score}>{st.scores[myTeam]} × {st.scores[1 - myTeam]}</Text>
          {room.tournament ? (
            <Text style={styles.waitText}>{won ? "Você avança na chave do torneio!" : "Você foi eliminado do torneio"}</Text>
          ) : room.free ? (
            <Text style={styles.waitText} testID="truco-free-result">Partida grátis · sem fichas em jogo</Text>
          ) : (
            <>
            {won ? (
              <View style={styles.fees} testID="truco-game-over-fees">
                <Text style={styles.feeLine}>Prêmio: {fmt(prize)} fichas</Text>
              </View>
            ) : null}
            <View style={styles.netRow} testID="truco-game-over-chips">
              <Chip size={22} />
              <Text style={[styles.net, { color: net >= 0 ? colors.success : colors.arcadeRed }]}>{net >= 0 ? "+" : ""}{fmt(net)} fichas</Text>
            </View>
            </>
          )}
          <View style={[styles.actions, { alignSelf: "stretch" }]}>
            <ArcadeButton style={{ flex: 0.7 }} testID="truco-leave-button" label="SAIR" tone="blue" onPress={() => { setHidden(true); router.back(); }} />
            <ArcadeButton testID="truco-rematch-button" label={room.tournament ? "TORNEIO" : "JOGAR DE NOVO"} tone="gold" onPress={() => { setHidden(true); onRematch(); }} />
          </View>
        </Animated.View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  bestCard: { shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 14, shadowOffset: { width: 0, height: 0 }, elevation: 10, zIndex: 3 },
  chatFab: { position: "absolute", left: 8, top: -58, zIndex: 25, width: 48, height: 48, borderRadius: 24, backgroundColor: colors.hudNavy,
    borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center" },
  botBannerLand: { minHeight: 40, paddingVertical: 2, marginBottom: 4 },
  botBanner: { flexDirection: "row", alignItems: "center", gap: spacing.xs, backgroundColor: colors.neonCyan, borderRadius: radius.md, padding: spacing.xs, marginHorizontal: spacing.xs, marginBottom: spacing.sm, minHeight: 48 },
  botText: { flex: 1, color: colors.onSurfaceInverse, fontWeight: "800", fontSize: 12 },
  botBtn: { backgroundColor: colors.onSurfaceInverse, borderRadius: radius.pill, paddingHorizontal: spacing.md, height: 32, justifyContent: "center" },
  botBtnLand: { paddingHorizontal: spacing.sm },
  botBtnText: { color: colors.neonCyan, fontWeight: "900", fontSize: 12 },
  root: { flex: 1 },
  rootLand: { flexDirection: "row" },
  sigWrap: { alignItems: "center", gap: 4 },
  sigRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 4 },
  sigChip: { minHeight: 44, paddingHorizontal: spacing.sm, borderRadius: radius.pill, backgroundColor: colors.hudNavy, borderWidth: 1, borderColor: colors.gold, justifyContent: "center" },
  sigChipText: { color: colors.onSurface, fontWeight: "800", fontSize: 12 },
  sigBtn: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.gold },
  sigBtnText: { color: colors.gold, fontWeight: "800", fontSize: 12 },
  sigPartner: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: 4 },
  sigPartnerText: { color: colors.onSurfaceInverse, fontWeight: "900", fontSize: 13 },
  rimLand: { borderRadius: 120, marginTop: 4 },
  bottomLand: { width: "30%", maxWidth: 280, justifyContent: "flex-end", paddingTop: 58 },
  handLand: { position: "absolute", bottom: 6, left: 0, right: 0, alignItems: "center", zIndex: 6 },
  handRowLand: { minHeight: 0, paddingTop: 0, gap: 8 },
  handCardFlat: { marginHorizontal: 0 },
  bottomSeatLand: { left: "5%", bottom: 22 },
  sideSeatLand: { top: "16%" },
  topSeatLand: { top: spacing.sm, right: "16%" },
  viraBoxLand: { top: "12%", left: "16%" },
  landMenu: { position: "absolute", top: 6, right: 0, flexDirection: "row", flexWrap: "wrap", gap: spacing.xs, justifyContent: "flex-end", zIndex: 5 },
  landChat: { alignItems: "center", justifyContent: "center", marginTop: spacing.xs },
  rim: { flex: 1, margin: spacing.sm, borderRadius: 150, borderWidth: 4, borderColor: colors.neonCyan, padding: 3, backgroundColor: colors.navyBottom,
    shadowColor: colors.neonCyan, shadowOpacity: 0.9, shadowRadius: 16, shadowOffset: { width: 0, height: 0 }, elevation: 12 },
  felt: { flex: 1, borderRadius: 145, overflow: "hidden", alignItems: "center", justifyContent: "center", borderWidth: 3, borderColor: colors.feltEmeraldDark },
  watermark: { position: "absolute", alignItems: "center" },
  wmText: { color: colors.feltWatermark, fontSize: 64, letterSpacing: 18, lineHeight: 72 },
  topSeat: { position: "absolute", top: spacing.lg },
  bottomSeat: { position: "absolute", bottom: spacing.md },
  leftSeat: { position: "absolute", left: spacing.xs, top: "40%" },
  rightSeat: { position: "absolute", right: spacing.xs, top: "40%" },
  viraBox: { position: "absolute", left: spacing.xl, top: "56%", flexDirection: "row", alignItems: "flex-end", gap: 2 },
  deck: { width: 40, height: 52 },
  deckCard: { position: "absolute", shadowColor: "#000", shadowOpacity: 0.4, shadowRadius: 3, shadowOffset: { width: 1, height: 2 }, elevation: 3 },
  vira: { marginLeft: -12, transform: [{ rotate: "14deg" }], shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 10, shadowOffset: { width: 0, height: 0 }, elevation: 10, borderRadius: radius.sm },
  viraText: { position: "absolute", top: "100%", left: 0, marginTop: 4, color: colors.gold, fontSize: 9, fontWeight: "900", letterSpacing: 1 },
  onzeBanner: { position: "absolute", top: "30%", backgroundColor: colors.glass, borderColor: colors.gold, borderWidth: 2, borderRadius: radius.pill, paddingHorizontal: spacing.lg, paddingVertical: 4, zIndex: 4 },
  onzeText: { color: colors.gold, fontWeight: "900", fontSize: 16, letterSpacing: 2 },
  trickArea: { width: 210, height: 180 },
  slot: { position: "absolute", shadowColor: "#000", shadowOpacity: 0.45, shadowRadius: 6, shadowOffset: { width: 2, height: 5 }, elevation: 8 },
  burst: { position: "absolute", left: -20, top: -10, width: 90, height: 90, borderRadius: 45, borderWidth: 4, borderColor: colors.gold },
  bottom: { paddingHorizontal: spacing.md, gap: spacing.sm },
  panel: { backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.sm, gap: spacing.sm, borderWidth: 2, borderColor: colors.gold },
  panelTitle: { color: colors.gold, fontWeight: "900", fontSize: 13, textAlign: "center" },
  partner: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 4 },
  partnerLabel: { color: colors.onSurfaceTertiary, fontSize: 11, fontWeight: "700", marginRight: 4 },
  actions: { flexDirection: "row", gap: spacing.sm },
  onzeActions: { width: "100%", maxWidth: 440 },
  actionsLand: { flexDirection: "column", gap: 4 },
  onzeOverlay: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", zIndex: 40, padding: spacing.sm },
  onzeCard: { width: "92%", maxWidth: 640, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 3, borderColor: colors.gold, padding: spacing.md, gap: spacing.sm, alignItems: "center" },
  onzeTitle: { color: colors.gold, fontSize: 26, fontWeight: "900", letterSpacing: 3 },
  onzeSub: { color: colors.onSurface, fontSize: 13, fontWeight: "700", textAlign: "center" },
  onzeHands: { flexDirection: "row", gap: spacing.lg, justifyContent: "center", flexWrap: "wrap" },
  onzeHand: { alignItems: "center", gap: 4 },
  onzeManilha: { color: colors.gold, fontSize: 13, fontWeight: "900" },
  pendingText: { color: colors.gold, fontSize: 15, fontWeight: "900", textAlign: "center", marginBottom: spacing.xs },
  waitText: { color: colors.onSurfaceTertiary, textAlign: "center", fontSize: 13 },
  turnText: { color: colors.onSurfaceTertiary, textAlign: "center", fontWeight: "800", fontSize: 12 },
  hand: { flexDirection: "row", justifyContent: "center", gap: -6, minHeight: 112, paddingTop: 4 },
  handCard: { marginHorizontal: -2, shadowColor: "#000", shadowOpacity: 0.5, shadowRadius: 6, shadowOffset: { width: 0, height: 4 }, elevation: 6 },
  coverTag: { position: "absolute", bottom: 4, alignSelf: "center", color: colors.onSurface, fontWeight: "900", fontSize: 12 },
  result: { backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.md, alignItems: "center", gap: 2, borderWidth: 1, borderColor: colors.hudNavyBorder },
  resultText: { color: colors.onSurface, fontSize: 15, fontWeight: "800", textAlign: "center" },
  modalBg: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.xl },
  modal: { width: "100%", maxWidth: 360, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 3, padding: spacing.xl, alignItems: "center", gap: spacing.sm },
  bigResult: { fontSize: 40, fontWeight: "900", fontStyle: "italic", letterSpacing: 2, textShadowColor: colors.cardBlack, textShadowOffset: { width: 3, height: 3 }, textShadowRadius: 0 },
  score: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  fees: { alignItems: "center", gap: 2 },
  feeLine: { color: colors.onSurfaceTertiary, fontSize: 13, fontWeight: "700" },
  netRow: { flexDirection: "row", alignItems: "center", gap: spacing.xs },
  net: { fontSize: 22, fontWeight: "900" },
});
