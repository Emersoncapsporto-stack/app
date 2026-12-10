import { Image } from "expo-image";
import { Chip } from "./chip";
import { LinearGradient } from "expo-linear-gradient";
import { useRouter } from "expo-router";
import React, { useEffect, useRef, useState } from "react";
import { LayoutChangeEvent, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Animated, { FlipInEasyY, SlideInDown, useAnimatedStyle, useSharedValue, withDelay, withTiming, ZoomIn } from "react-native-reanimated";

import { api, fmtUnit } from "@/src/api";
import { ArcadeButton } from "@/src/components/arcade-button";
import { PlayingCard } from "@/src/components/playing-card";
import { BonusButton } from "@/src/components/poker-bonus";
import { PokerControls, QuickReactions } from "@/src/components/poker-controls";
import { DealerBanner, useBanter } from "@/src/components/poker-fx";
import { drawHint, HandGuide } from "@/src/components/poker-guide";
import { RoundSeat, SeatStatus } from "@/src/components/round-seat";
import { seatBubbles, useCountdown } from "@/src/components/table-bits";
import { SeatBubbleLayer, useSeatAnchors } from "@/src/components/seat-bubbles";
import { Icon, tap } from "@/src/components/ui";
import { fx, soundSettings } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";
import { openPromoterWhatsApp } from "@/src/whatsapp";

type P = { x: number; y: number };
// seat anchor points (fractions of the felt box), clockwise from the main player
// vertical oval: dealer top-centre, me bottom-centre
const POS: Record<string, P> = {
  bottom: { x: 0.5, y: 0.95 }, midLeft: { x: 0.1, y: 0.66 }, upLeft: { x: 0.14, y: 0.24 }, upRight: { x: 0.86, y: 0.24 }, midRight: { x: 0.9, y: 0.66 },
};
// horizontal oval (landscape phones)
// big oval filling the screen: seats on the rail, board band (x .3-.7, y .33-.61) always free
const POS_LAND: Record<string, P> = {
  bottom: { x: 0.5, y: 1.06 }, midLeft: { x: 0.02, y: 0.5 }, upLeft: { x: 0.26, y: 0.0 }, upRight: { x: 0.74, y: 0.0 }, midRight: { x: 0.98, y: 0.5 },
};
/** up to 8 opponents evenly around the oval (tournament tables of 6–9 seats) */
// 8 opponent anchors (clockwise from the hero) kept out of the board's horizontal band and away from the hero's cards
const RING_P: P[] = [{ x: 0.13, y: 0.86 }, { x: 0.06, y: 0.66 }, { x: 0.06, y: 0.31 }, { x: 0.25, y: 0.09 },
  { x: 0.75, y: 0.09 }, { x: 0.94, y: 0.31 }, { x: 0.94, y: 0.66 }, { x: 0.87, y: 0.86 }];
const RING_L: P[] = [{ x: 0.14, y: 0.92 }, { x: 0.01, y: 0.62 }, { x: 0.04, y: 0.18 }, { x: 0.3, y: -0.02 },
  { x: 0.7, y: -0.02 }, { x: 0.96, y: 0.18 }, { x: 0.99, y: 0.62 }, { x: 0.86, y: 0.92 }];
const RING_PICK: Record<number, number[]> = { 5: [1, 2, 3, 5, 6], 6: [1, 2, 3, 4, 5, 6], 7: [0, 1, 2, 3, 4, 5, 6], 8: [0, 1, 2, 3, 4, 5, 6, 7] };
const ringPos = (k: number, land: boolean): Record<string, P> => {
  const out: Record<string, P> = { bottom: (land ? POS_LAND : POS).bottom };
  const ring = land ? RING_L : RING_P;
  (RING_PICK[k] ?? RING_PICK[8]).forEach((idx, j) => { out[`s${j + 1}`] = ring[idx]; });
  return out;
};
const SLOTS: Record<number, string[]> = { 1: ["upRight"], 2: ["upLeft", "upRight"], 3: ["midLeft", "upLeft", "upRight"], 4: ["midLeft", "upLeft", "upRight", "midRight"] };
const STREET: Record<string, string> = { preflop: "Pré-flop", flop: "Flop", turn: "Turn", river: "River", showdown: "Revelação" };
const HAND_EN = ["Carta alta", "Um par", "Dois pares", "Trinca", "Sequência", "Flush (cor)", "Full house", "Quadra", "Straight flush"];
const ACTION: Record<string, SeatStatus> = {
  fold: { text: "Desistiu", tone: "fold" }, check: { text: "Passou", tone: "info" }, call: { text: "Pagou", tone: "call" },
  raise: { text: "Aumentou", tone: "call" }, bet: { text: "Apostou", tone: "call" }, allin: { text: "Tudo!", tone: "allin" },
};
const SEAT_W = 100;
const SEAT_H = 104;
const DEALER = require("../../assets/images/dealer.png");

type Props = {
  room: any; act: (action: string, extra?: any) => void; busy: boolean; bottomInset: number;
  onRebuy: () => void; onAddon: () => void; onBackToTournament: () => void; onTopup: () => void;
  /** room chat button, shown at the bottom-left, above the action bar */
  chat?: React.ReactNode;
  /** back / leave / share buttons shown in the side rail when the screen header is hidden (landscape) */
  menu?: React.ReactNode;
};

export function PokerTable({ room, act, busy, bottomInset, onRebuy, onAddon, onBackToTournament, onTopup, chat, menu }: Props) {
  const st = room.state ?? {};
  const me: number | null = room.my_seat;
  const n: number = room.max_players;
  const left = useCountdown(st.phase === "playing" ? st.deadline : null, room.server_time);
  const info = st.me;
  const { root: bRoot, anchors, anchor } = useSeatAnchors();
  const [box, setBox] = useState({ w: 0, h: 0 });
  const [drawerOpen, setDrawerOpen] = useState(false);
  const router = useRouter();
  const [sfx, setSfx] = useState(soundSettings.get().sfxOn);
  const [guide, setGuide] = useState(false);
  // remember the bets of the street that just closed so they can fly into the pot
  const lastBets = useRef<{ key: string; bets: Record<number, number> }>({ key: "", bets: {} });
  const [collect, setCollect] = useState<{ key: string; seat: number; bet: number }[]>([]);
  const streetKey = `${st.hand_no}-${st.street}`;
  useEffect(() => {
    const prev = lastBets.current;
    if (prev.key && prev.key !== streetKey) {
      const fly = Object.entries(prev.bets).filter(([, b]) => b > 0).map(([s, b]) => ({ key: prev.key, seat: Number(s), bet: b }));
      setCollect(fly);
      if (fly.length) { const t = setTimeout(() => setCollect([]), 700); lastBets.current = { key: streetKey, bets: {} }; return () => clearTimeout(t); }
    }
    lastBets.current = { key: streetKey, bets: prev.key === streetKey ? prev.bets : {} };
  }, [streetKey]);
  useEffect(() => {
    const b: Record<number, number> = {};
    Object.entries(st.players ?? {}).forEach(([s, pl]: [string, any]) => { if (pl?.bet) b[Number(s)] = pl.bet; });
    if (Object.keys(b).length) lastBets.current = { key: streetKey, bets: b };
  }, [st.players, streetKey]);
  const f = (v: number | null | undefined) => fmtUnit(v, room.cents);
  const { width, height } = useWindowDimensions();
  const isLand = width > height;
  const big = n > 5;
  const pos = big ? ringPos(n - 1, isLand) : isLand ? POS_LAND : POS;

  const base = me ?? 0;
  const others = Array.from({ length: n - 1 }, (_, i) => (base + i + 1) % n);
  const slots = big ? others.map((_, i) => `s${i + 1}`) : SLOTS[Math.min(4, n - 1)] ?? SLOTS[4];
  const posOfSeat: Record<number, string> = {};
  others.forEach((s, i) => { posOfSeat[s] = slots[i]; });
  if (me !== null) posOfSeat[me] = "bottom";
  const myTurn = st.phase === "playing" && st.turn === me;
  const p = (s: number) => st.players?.[String(s)];
  const banter = useBanter(room);
  const bubbles = { ...banter, ...seatBubbles(room) };
  useEffect(() => { if (myTurn && left > 0 && left <= 3) fx("tick"); }, [myTurn, left]);
  const notice = room.notice && room.server_time - room.notice.at < 8 ? room.notice.text : null;
  const winners: number[] = (st.results ?? []).filter((r: any) => r.amount > 0).map((r: any) => r.seat);
  const ti = room.tinfo;
  const mySeat = me !== null ? room.seats[me] : null;
  const myPl = me !== null ? p(me) : null;
  const canRebuy = ti?.rebuy_open && st.phase !== "playing" && mySeat && !mySeat.out && mySeat.stack + mySeat.pending_add === 0 && mySeat.rebuys < ti.max_rebuys;
  const addonLeft = ti?.addon_until ? Math.max(0, Math.ceil(ti.addon_until - Date.now() / 1000)) : 0;
  const canShow = me !== null && !!myPl?.hole && !myPl?.shown && (myPl.folded || st.phase === "hand_over");
  const showCards = async () => {
    tap();
    try { await api(`/rooms/${room.code}/show`, { method: "POST" }); } catch { /* hand moved on */ }
  };
  const canAddon = ti?.addon_open && addonLeft > 0 && mySeat && !mySeat.out && !mySeat.addon_used;
  const inLiveHand = st.phase === "playing" && myPl && !myPl.folded;
  const cashBust = !ti && mySeat && mySeat.stack === 0 && !inLiveHand;
  // cash rebuy as soon as the stack drops below the player's own buy-in (between hands / after folding)
  const refillTo = Math.min(room.max_buy_in ?? Infinity, Math.max(mySeat?.buy_in ?? 0, room.min_buy_in ?? 0));
  const refill = !ti && mySeat && !cashBust && !inLiveHand && room.status !== "finished" && mySeat.stack < refillTo ? refillTo - mySeat.stack : 0;
  const xy = (k: string) => ({ x: pos[k].x * box.w, y: pos[k].y * box.h });
  const center = { x: box.w / 2, y: box.h / 2 };
  const lerp = (a: P, b: P, t: number) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t });

  // live percentages
  const toCall = info?.to_call ?? 0;
  const potOdds = toCall > 0 ? Math.round((toCall / ((st.pot ?? 0) + toCall)) * 100) : null;
  const totalChips = room.seats.reduce((a: number, s: any) => a + (s?.stack ?? 0), 0) + (st.pot ?? 0);
  const tableShare = mySeat && totalChips ? Math.round(((mySeat.stack + (myPl?.bet ?? 0)) / totalChips) * 100) : null;

  const status = (s: number): SeatStatus | undefined => {
    const seat = room.seats[s];
    const pl = p(s);
    if (!seat) return undefined;
    if (seat.out) return { text: "Eliminado", tone: "fold" };
    if (seat.away) return { text: "Ausente", tone: "fold" };
    if (seat.stack === 0 && !pl?.allin && st.phase !== "playing") return { text: "Sem fichas", tone: "fold" };
    if (!pl) return undefined;
    if (pl.folded) return ACTION.fold;
    if (pl.allin) return ACTION.allin;
    const la = st.last_action;
    if (la && la.seat === s && st.turn !== s) return ACTION[la.action];
    return undefined;
  };

  const hint = drawHint(myPl?.hole, st.board, room.variant === "omaha", st.my_hand_rank);
  const handPills = (
    <View style={{ flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: 4 }}>
      {st.my_hand_rank !== undefined && st.my_hand_rank !== null && st.phase !== "waiting" ? (
        <View style={styles.handPill} testID="poker-my-hand"><Icon name="cards" size={14} color={colors.gold} />
          <Text style={styles.handText}>{HAND_EN[st.my_hand_rank]}</Text></View>
      ) : null}
      {hint && !myPl?.folded ? (
        <View style={[styles.handPill, styles.drawPill]} testID="poker-draw-hint"><Icon name="trending-up" size={14} color={colors.neonCyan} />
          <Text style={[styles.handText, { color: colors.neonCyan }]}>{hint}</Text></View>
      ) : null}
    </View>
  );

  const seatView = (s: number) => {
    const pos = posOfSeat[s];
    const a = xy(pos);
    const seat = room.seats[s];
    const pl = p(s);
    const isMe = s === me;
    const active = st.phase === "playing" && st.turn === s;
    return (
      <View key={s} ref={anchor(s)} collapsable={false} style={[styles.seat, { left: a.x - SEAT_W / 2, top: a.y - SEAT_H / 2 }]} pointerEvents="box-none">
        {seat ? (
          <RoundSeat testID={`poker-seat-${isMe ? "me" : s}`} seat={isMe ? { ...seat, name: "Você" } : seat} size={isLand ? (isMe ? 42 : 36) : isMe ? 46 : big ? 36 : 44}
            active={active} timeLeft={active ? left : 0} total={30} coins={f(seat.stack)}
            dealer={st.dealer === s && st.phase !== "waiting"} blind={st.phase === "playing" ? (st.sb_seat === s ? "SB" : st.bb_seat === s ? "BB" : undefined) : undefined}
            status={status(s)} winner={st.phase === "hand_over" && winners.includes(s)} />
        ) : (
          <View style={[styles.empty, big && styles.emptySmall]}><Icon name="plus" size={big ? 14 : 18} color={colors.muted} /><Text style={styles.emptyText}>Assento livre</Text></View>
        )}
        {!isMe && pl && !pl.folded && room.status !== "finished" ? (
          <View style={styles.oppCards}>
            {(pl.hole ?? Array(pl.cards).fill(null)).map((c: string | null, k: number) => (
              <Animated.View key={`${st.hand_no}-${k}-${c ?? "x"}`} entering={c ? FlipInEasyY.duration(380) : ZoomIn.delay(k * 120)}
                style={{ marginLeft: k ? (c ? -8 : -6) : 0 }}>
                <View style={{ transform: [{ rotate: `${(k - 0.5) * 12}deg` }] }}>
                  <PlayingCard card={c} faceDown={!c} blueBack size={c ? "sm" : "opp"} highlight={winners.includes(s) && !!c} />
                </View>
              </Animated.View>
            ))}
          </View>
        ) : null}
      </View>
    );
  };

  if (isLand) {
    return (
      <View ref={bRoot} style={[styles.root, styles.rootLand, { paddingBottom: bottomInset }]}>
      <LinearGradient colors={[colors.casinoTop, colors.casinoBottom]} style={StyleSheet.absoluteFill} />
      <View style={styles.motifs} pointerEvents="none">
        {["♠", "♥", "♣", "♦", "♠", "♥"].map((m, i) => <Text key={i} style={[styles.motif, { left: `${8 + i * 16}%`, top: i % 2 ? "8%" : "72%" }]}>{m}</Text>)}
      </View>
      <View style={styles.glow} pointerEvents="none" />

        <View style={styles.sideRail} testID="poker-side-rail">
          {menu}
          {room.variant === "holdem" && !ti && !room.cents ? <BonusButton code={room.code} stake={room.stake} bonus={room.bonus} onDone={() => undefined} /> : null}
          <Pressable testID="poker-minislots-btn" accessibilityLabel="Mini-slots" style={styles.railBtn} onPress={() => { tap(); router.push("/slot"); }}>
            <Icon name="slot-machine" size={18} color={colors.gold} />
            <Text style={styles.railBtnText}>Slots</Text>
          </Pressable>
          {chat && !drawerOpen ? <View style={styles.railChat} testID="poker-chat-fab">{chat}</View> : null}
        </View>
        <View style={{ flex: 1 }}>
      <View style={[styles.topBar, styles.topBarLand]} pointerEvents="box-none">
        <View style={styles.topLeft}>
          {ti ? (
            <View style={styles.badge} testID="tournament-bar"><Icon name="trophy" size={14} color={colors.gold} />
              <Text style={styles.badgeText} numberOfLines={1}>
                {ti.prize_pool ? `Prêmio ${fmtUnit(ti.prize_pool, false)} · ` : ""}{ti.final_table ? "Mesa final" : ti.tables > 1 ? `Mesa ${ti.table_no}/${ti.tables}` : ti.name} · Nível {ti.level}{ti.remaining ? ` · ${ti.remaining} rest.` : ""}
              </Text></View>
          ) : null}
          <Text style={styles.street} testID="poker-street">{room.status === "finished" ? "Encerrado" : STREET[st.street] ?? "Aguardando"}</Text>
        </View>
        <View style={{ alignItems: "flex-end", gap: 4 }}>
          <View style={styles.badge} testID="poker-blind-badge"><Text style={styles.badgeText}>{room.cents ? "Micro · " : ""}Blind: {f(ti?.sb ?? st.sb)}/{f(ti?.bb ?? st.bb)}</Text></View>
          <View style={[styles.stats, width < 800 && { display: "none" }]} testID="poker-stats">
            {st.equity !== undefined && st.equity !== null ? <Stat id="equity" label="Vitória" value={`${st.equity}%`} color={colors.success} /> : null}
            
            
          </View>
        </View>
      </View>

      <View style={[styles.tableWrap, styles.tableWrapLand]}>
        <Image source={DEALER} style={[styles.dealer, styles.dealerLand]} contentFit="contain" testID="table-dealer" />
        <DealerBanner room={room} />
        {notice ? (
          <Animated.View key={notice} entering={ZoomIn} style={styles.notice} testID="poker-seat-notice" pointerEvents="none">
            <Icon name="swap-horizontal" size={14} color={colors.gold} />
            <Text style={styles.noticeText} numberOfLines={1}>{notice}</Text>
          </Animated.View>
        ) : null}
        <LinearGradient colors={[colors.gold, colors.brandPrimary, colors.tableRim]} style={styles.rail}>
          <View style={styles.bevel}>
            <LinearGradient colors={[colors.tableFeltBright, colors.tableFelt]} style={[styles.felt, { paddingBottom: 52 }]} onLayout={(e: LayoutChangeEvent) => setBox({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}>
              <View style={styles.centerBox}>
                {room.status !== "finished" ? (
                  <Animated.View key={`pot-${st.pot}`} entering={ZoomIn.duration(220)} style={styles.pot} testID="poker-pot">
                    <Chip size={16} />
                    <Text style={styles.potText}>Pote: {f(st.pot ?? 0)}</Text>
                  </Animated.View>
                ) : null}
                {st.runout && st.phase === "playing" ? (
                  <Animated.View key={`ro-${st.board?.length}`} entering={ZoomIn.springify().damping(10)} style={styles.runoutBanner} testID="poker-runout-banner">
                    <Icon name="fire" size={16} color={colors.gold} />
                    <Text style={styles.runoutText}>{(st.board?.length ?? 0) >= 5 ? "E O RIVER É..." : (st.board?.length ?? 0) >= 4 ? "VEM O RIVER!" : "TUDO! VEM O TURN"}</Text>
                  </Animated.View>
                ) : null}
                <View style={styles.board} testID="poker-board">
                  {[0, 1, 2, 3, 4].map((i) =>
                    st.board?.[i] ? (
                      <Animated.View key={`${st.hand_no}-${i}`} entering={FlipInEasyY.duration(st.runout && i >= 3 ? 900 : 450).delay(i < 3 ? i * (st.runout ? 260 : 140) : 0)}
                        style={st.runout && i === st.board.length - 1 ? styles.revealGlow : undefined}>
                        <PlayingCard card={st.board[i]} size="board" />
                      </Animated.View>
                    ) : <View key={i} style={styles.emptyCard} />,
                  )}
                </View>
              </View>
            </LinearGradient>
          </View>
        </LinearGradient>

        {box.w ? (
          <View style={[StyleSheet.absoluteFill, styles.overlay]} pointerEvents="box-none">
            {/* bets in front of each seat, flying in from the seat */}
            {Object.keys(posOfSeat).map((k) => {
              const s = Number(k);
              const bet = p(s)?.bet;
              if (!bet || room.status === "finished") return null;
              const from = xy(posOfSeat[s]);
              // hero chips sit beside the avatar (cards are above it on big tables); others stop short of the board
              // side seats: chip goes straight inward next to the avatar, above the name plate
              const side = Math.abs(from.x - center.x) > box.w * 0.3;
              const to = s === me ? (isLand ? { x: center.x + 130, y: box.h * 0.84 } : { x: from.x + 66, y: from.y - 10 })
                : from.y > box.h * 0.75 ? { x: from.x + (from.x < center.x ? 1 : -1) * 34, y: from.y - 52 }  // bottom corners: up, clear of the hero's cards
                : side ? { x: from.x + (from.x < center.x ? 1 : -1) * 58, y: from.y + 22 } : lerp(from, center, big ? 0.27 : 0.33);
              return <ChipFly key={`b-${st.hand_no}-${st.street}-${s}-${bet}`} from={from} to={to} label={f(bet)} stay testID={`poker-bet-${s}`} />;
            })}
            {/* when a street closes, the bets slide into the pot */}
            {collect.map((c) => posOfSeat[c.seat] ? (
              <ChipFly key={`c-${c.key}-${c.seat}`} from={lerp(xy(posOfSeat[c.seat]), center, 0.42)} to={center} label={f(c.bet)} testID="poker-chip-collect" />
            ) : null)}
            {/* pot awarded to the winners */}
            {st.phase === "hand_over" ? winners.map((s) => posOfSeat[s] ? (
              <ChipFly key={`w-${st.hand_no}-${s}`} from={center} to={xy(posOfSeat[s])} label={`+${f((st.results ?? []).find((r: any) => r.seat === s)?.amount ?? 0)}`} />
            ) : null) : null}
            {Object.keys(posOfSeat).filter((k) => Number(k) !== me).map((k) => seatView(Number(k)))}
            {/* hero: seat + cards on the bottom-center rail of the table (below the board, never over it) */}
            <View style={styles.heroBox} testID="poker-hero-box" pointerEvents="box-none">
              {me !== null && mySeat ? (
                <View ref={anchor(me)} collapsable={false}>
                <RoundSeat testID="poker-seat-me" seat={{ ...mySeat, name: "Você" }} size={40} active={myTurn} timeLeft={myTurn ? left : 0} total={30} coins={f(mySeat.stack)}
                  dealer={st.dealer === me && st.phase !== "waiting"} blind={st.phase === "playing" ? (st.sb_seat === me ? "SB" : st.bb_seat === me ? "BB" : undefined) : undefined}
                  status={status(me)} winner={st.phase === "hand_over" && winners.includes(me)} compact />
                </View>
              ) : null}
              {me !== null && myPl?.hole ? (
                <View style={[styles.hole, styles.heroHole]} testID="poker-my-hole">
                  {myPl.hole.map((c: string, k: number) => (
                    <Animated.View key={`${st.hand_no}-${c}`} entering={SlideInDown.duration(380).delay(k * 140)} style={{ marginLeft: k ? -10 : 0 }}>
                      <View style={{ transform: [{ rotate: `${(k - (myPl.hole.length - 1) / 2) * 6}deg` }] }}>
                        <PlayingCard card={c} size={myPl.hole.length > 2 ? "sm" : "hole"} dim={myPl.folded} highlight={winners.includes(me)} />
                      </View>
                    </Animated.View>
                  ))}
                </View>
              ) : null}
              <View style={styles.heroPills} pointerEvents="none">{handPills}</View>
            </View>

          </View>
        ) : null}
      </View>

          <View style={styles.qStripWrap} testID="poker-quick-row"><QuickReactions code={room.code} inline /></View>
        </View>
        <View style={styles.sideRight} pointerEvents="box-none" testID="poker-side-right">
          <View style={styles.rightTools}>
            <Pressable testID="poker-whatsapp-chips" accessibilityLabel="Adicionar fichas pelo WhatsApp" style={styles.waBtn} onPress={() => { tap(); openPromoterWhatsApp(); }}>
              <Icon name="whatsapp" size={18} color="#FFFFFF" />
              <Text style={styles.waText}>+ Fichas</Text>
            </Pressable>
            <Pressable testID="poker-hand-guide-btn" accessibilityLabel="Guia de mãos" style={styles.iconBtn} onPress={() => setGuide(true)}>
              <Icon name="help-circle-outline" size={20} color={colors.gold} />
            </Pressable>
            <Pressable testID="poker-sound-toggle" accessibilityLabel="Som" style={styles.iconBtn} onPress={() => { soundSettings.setSfx(!sfx); setSfx(!sfx); }}>
              <Icon name={sfx ? "volume-high" : "volume-off"} size={20} color={sfx ? colors.neonCyan : colors.muted} />
            </Pressable>
          </View>
          <View style={{ flex: 1 }} />
          {canShow ? (
            <Pressable testID="poker-show-cards" onPress={showCards} style={({ pressed }) => [styles.showBtn, pressed && { opacity: 0.7 }]}>
              <Icon name="cards-outline" size={18} color={colors.onBrand} />
              <Text style={styles.showText}>Mostrar cartas</Text>
            </Pressable>
          ) : myPl?.shown ? <Text style={styles.small} testID="poker-cards-shown">Cartas mostradas</Text> : null}
            <View style={styles.brLeft} pointerEvents="box-none">
        {st.phase === "hand_over" && st.results ? (
          <View style={styles.result} testID="poker-hand-result">
            {me !== null && winners.includes(me) ? <Text style={[styles.bigWin, { fontSize: 13 }]} testID="poker-you-win">VOCÊ GANHOU!</Text> : null}
            {st.results.filter((r: any) => r.amount > 0).slice(0, 2).map((r: any) => (
              <Text key={r.seat} style={styles.resultText} numberOfLines={1}>{r.seat === me ? "Você" : room.seats[r.seat]?.name ?? "Jogador"} +{f(r.amount)} · {r.hand}</Text>
            ))}
            <Text style={styles.small}>Próxima mão em instantes...</Text>
          </View>
        ) : null}
        {room.status === "finished" && ti ? (
          <View style={styles.result} testID="poker-tournament-finished">
            <Text style={styles.resultText}>Torneio encerrado!</Text>
            <ArcadeButton testID="poker-back-tournament" label="Ver resultado" tone="gold" onPress={onBackToTournament} style={{ flex: 0 }} />
          </View>
        ) : null}
        {mySeat?.out ? <Text style={styles.small} testID="poker-eliminated">Você foi eliminado do torneio.</Text> : null}
        {canRebuy || canAddon ? (
          <View style={styles.row}>
            {canRebuy ? <ArcadeButton testID="poker-rebuy-button" label="Rebuy" sub={`${f(ti.rebuy_fee)} → ${f(ti.rebuy_stack)}`} tone="green" disabled={busy} onPress={onRebuy} /> : null}
            {canAddon ? <ArcadeButton testID="poker-addon-button" label={`Add-on · ${addonLeft}s`} sub={`${f(ti.addon_fee)} → ${f(ti.addon_stack)}`} tone="purple" disabled={busy} onPress={onAddon} /> : null}
          </View>
        ) : null}
        {cashBust ? (
          <View style={styles.result} testID="poker-bust">
            <Text style={styles.resultText}>Suas fichas acabaram</Text>
            <ArcadeButton testID="poker-topup-button" label="RECOMPRAR" sub={`${f(room.min_buy_in ?? room.stake * 20)} fichas da carteira`} tone="green" disabled={busy} onPress={onTopup} style={{ flex: 0 }} />
            <Pressable testID="poker-bust-whatsapp" accessibilityLabel="Pedir fichas pelo WhatsApp" style={[styles.waBtn, { alignSelf: "center" }]} onPress={() => { tap(); openPromoterWhatsApp(); }}>
              <Icon name="whatsapp" size={18} color="#FFFFFF" />
              <Text style={styles.waText}>Fichas pelo WhatsApp</Text>
            </Pressable>
          </View>
        ) : null}
        {refill > 0 && !myTurn && st.phase !== "hand_over" ? (
          <Pressable testID="poker-refill-button" disabled={busy} onPress={() => { tap(); onTopup(); }} style={({ pressed }) => [styles.refill, pressed && { transform: [{ scale: 0.95 }] }, busy && { opacity: 0.5 }]}>
            <Icon name="plus-circle" size={18} color={colors.onSuccess} />
            <Text style={styles.refillText}>Recomprar +{f(refill)}</Text>
          </Pressable>
        ) : null}
        {st.phase === "waiting" && !cashBust ? <Text style={styles.small} testID="poker-waiting">Aguardando pelo menos 2 jogadores com fichas...</Text> : null}
            </View>
            <View style={styles.brRight} pointerEvents="box-none">
        {myTurn && info ? (
          <PokerControls vertical st={st} info={info} busy={busy} act={act} variant={room.variant} myBet={myPl?.bet ?? 0} cents={room.cents} hole={myPl?.hole} onOpenChange={setDrawerOpen} />
        ) : st.phase === "playing" ? (
          <Text style={styles.turnText} testID="poker-turn-indicator">{st.turn !== null ? `Vez de ${room.seats[st.turn]?.name?.split(" ")[0] ?? ""} · ${left}s` : ""}</Text>
        ) : null}
        {myTurn ? (
          <View style={styles.timerWrap} testID="poker-turn-timer">
            <View style={styles.timerTrack}>
              <View style={[styles.timerFill, { width: `${Math.max(0, Math.min(1, left / 30)) * 100}%`, backgroundColor: left <= 5 ? colors.arcadeRed : colors.gold }]} />
            </View>
            <Text style={[styles.turnText, { color: left <= 5 ? colors.arcadeRed : colors.gold }]} testID="poker-turn-indicator">Sua vez · {left}s</Text>
          </View>
        ) : null}
            </View>
        </View>
        <SeatBubbleLayer root={bRoot} anchors={anchors} bubbles={bubbles} />
        <HandGuide open={guide} onClose={() => setGuide(false)} />
      </View>
    );
  }

  return (
    <View ref={bRoot} style={[styles.root, { paddingBottom: bottomInset }]}>
      <LinearGradient colors={[colors.casinoTop, colors.casinoBottom]} style={StyleSheet.absoluteFill} />
      <View style={styles.motifs} pointerEvents="none">
        {["♠", "♥", "♣", "♦", "♠", "♥"].map((m, i) => <Text key={i} style={[styles.motif, { left: `${8 + i * 16}%`, top: i % 2 ? "8%" : "72%" }]}>{m}</Text>)}
      </View>
      <View style={styles.glow} pointerEvents="none" />

      <View style={styles.topBar}>
        <View style={styles.topLeft}>
          <QuickReactions code={room.code} />
          <Pressable testID="poker-whatsapp-chips" accessibilityLabel="Adicionar fichas pelo WhatsApp" style={styles.waBtn} onPress={() => { tap(); openPromoterWhatsApp(); }}>
            <Icon name="whatsapp" size={18} color="#FFFFFF" />
            <Text style={styles.waText}>+ Fichas</Text>
          </Pressable>
          <Pressable testID="poker-hand-guide-btn" accessibilityLabel="Guia de mãos" style={styles.iconBtn} onPress={() => setGuide(true)}>
            <Icon name="help-circle-outline" size={20} color={colors.gold} />
          </Pressable>
          <Pressable testID="poker-sound-toggle" accessibilityLabel="Som" style={styles.iconBtn} onPress={() => { soundSettings.setSfx(!sfx); setSfx(!sfx); }}>
            <Icon name={sfx ? "volume-high" : "volume-off"} size={20} color={sfx ? colors.neonCyan : colors.muted} />
          </Pressable>
          {ti ? (
            <View style={styles.badge} testID="tournament-bar"><Icon name="trophy" size={14} color={colors.gold} />
              <Text style={styles.badgeText} numberOfLines={1}>
                {ti.prize_pool ? `Prêmio ${fmtUnit(ti.prize_pool, false)} · ` : ""}{ti.final_table ? "Mesa final" : ti.tables > 1 ? `Mesa ${ti.table_no}/${ti.tables}` : ti.name} · Nível {ti.level}{ti.remaining ? ` · ${ti.remaining} rest.` : ""}
              </Text></View>
          ) : null}
          <Text style={styles.street} testID="poker-street">{room.status === "finished" ? "Encerrado" : STREET[st.street] ?? "Aguardando"}</Text>
        </View>
        <View style={{ alignItems: "flex-end", gap: 4 }}>
          <View style={styles.badge} testID="poker-blind-badge"><Text style={styles.badgeText}>{room.cents ? "Micro · " : ""}Blind: {f(ti?.sb ?? st.sb)}/{f(ti?.bb ?? st.bb)}</Text></View>
          <View style={styles.stats} testID="poker-stats">
            {st.equity !== undefined && st.equity !== null ? <Stat id="equity" label="Vitória" value={`${st.equity}%`} color={colors.success} /> : null}
            {potOdds !== null && myTurn ? <Stat id="potodds" label="Chance do pote" value={`${potOdds}%`} color={colors.neonCyan} /> : null}
            {tableShare !== null ? <Stat id="share" label="% Mesa" value={`${tableShare}%`} color={colors.gold} /> : null}
          </View>
        </View>
      </View>

      <View style={styles.tableWrap}>
        <Image source={DEALER} style={styles.dealer} contentFit="contain" testID="table-dealer" />
        <DealerBanner room={room} />
        {notice ? (
          <Animated.View key={notice} entering={ZoomIn} style={styles.notice} testID="poker-seat-notice" pointerEvents="none">
            <Icon name="swap-horizontal" size={14} color={colors.gold} />
            <Text style={styles.noticeText} numberOfLines={1}>{notice}</Text>
          </Animated.View>
        ) : null}
        <LinearGradient colors={[colors.gold, colors.brandPrimary, colors.tableRim]} style={styles.rail}>
          <View style={styles.bevel}>
            <LinearGradient colors={[colors.tableFeltBright, colors.tableFelt]} style={styles.felt} onLayout={(e: LayoutChangeEvent) => setBox({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height })}>
              <View style={styles.centerBox}>
                {room.status !== "finished" ? (
                  <Animated.View key={`pot-${st.pot}`} entering={ZoomIn.duration(220)} style={styles.pot} testID="poker-pot">
                    <Chip size={16} />
                    <Text style={styles.potText}>Pote: {f(st.pot ?? 0)}</Text>
                  </Animated.View>
                ) : null}
                {st.runout && st.phase === "playing" ? (
                  <Animated.View key={`ro-${st.board?.length}`} entering={ZoomIn.springify().damping(10)} style={styles.runoutBanner} testID="poker-runout-banner">
                    <Icon name="fire" size={16} color={colors.gold} />
                    <Text style={styles.runoutText}>{(st.board?.length ?? 0) >= 5 ? "E O RIVER É..." : (st.board?.length ?? 0) >= 4 ? "VEM O RIVER!" : "TUDO! VEM O TURN"}</Text>
                  </Animated.View>
                ) : null}
                <View style={styles.board} testID="poker-board">
                  {[0, 1, 2, 3, 4].map((i) =>
                    st.board?.[i] ? (
                      <Animated.View key={`${st.hand_no}-${i}`} entering={FlipInEasyY.duration(st.runout && i >= 3 ? 900 : 450).delay(i < 3 ? i * (st.runout ? 260 : 140) : 0)}
                        style={st.runout && i === st.board.length - 1 ? styles.revealGlow : undefined}>
                        <PlayingCard card={st.board[i]} size="board" />
                      </Animated.View>
                    ) : <View key={i} style={styles.emptyCard} />,
                  )}
                </View>
              </View>
            </LinearGradient>
          </View>
        </LinearGradient>

        {box.w ? (
          <View style={[StyleSheet.absoluteFill, styles.overlay]} pointerEvents="box-none">
            {/* bets in front of each seat, flying in from the seat */}
            {Object.keys(posOfSeat).map((k) => {
              const s = Number(k);
              const bet = p(s)?.bet;
              if (!bet || room.status === "finished") return null;
              const from = xy(posOfSeat[s]);
              // hero chips sit beside the avatar (cards are above it on big tables); others stop short of the board
              // side seats: chip goes straight inward next to the avatar, above the name plate
              const side = Math.abs(from.x - center.x) > box.w * 0.3;
              const to = s === me ? (isLand ? { x: from.x - 78, y: from.y - 14 } : { x: from.x + 66, y: from.y - 10 })
                : from.y > box.h * 0.75 ? { x: from.x + (from.x < center.x ? 1 : -1) * 34, y: from.y - 52 }  // bottom corners: up, clear of the hero's cards
                : side ? { x: from.x + (from.x < center.x ? 1 : -1) * 58, y: from.y + 22 } : lerp(from, center, big ? 0.27 : 0.33);
              return <ChipFly key={`b-${st.hand_no}-${st.street}-${s}-${bet}`} from={from} to={to} label={f(bet)} stay testID={`poker-bet-${s}`} />;
            })}
            {/* when a street closes, the bets slide into the pot */}
            {collect.map((c) => posOfSeat[c.seat] ? (
              <ChipFly key={`c-${c.key}-${c.seat}`} from={lerp(xy(posOfSeat[c.seat]), center, 0.42)} to={center} label={f(c.bet)} testID="poker-chip-collect" />
            ) : null)}
            {/* pot awarded to the winners */}
            {st.phase === "hand_over" ? winners.map((s) => posOfSeat[s] ? (
              <ChipFly key={`w-${st.hand_no}-${s}`} from={center} to={xy(posOfSeat[s])} label={`+${f((st.results ?? []).find((r: any) => r.seat === s)?.amount ?? 0)}`} />
            ) : null) : null}
            {Object.keys(posOfSeat).map((k) => seatView(Number(k)))}
      {/* my hole cards + live hand strength, beside my seat */}
      <View style={[styles.mine, isLand ? { left: xy("bottom").x + 44, width: 120, top: xy("bottom").y - 44 } : { left: xy("bottom").x - 70, width: 140, bottom: box.h - xy("bottom").y + 46 }]} pointerEvents="box-none">
        {isLand ? null : handPills}
        {me !== null && myPl?.hole ? (
          <View style={styles.hole} testID="poker-my-hole">
            {myPl.hole.map((c: string, k: number) => (
              <Animated.View key={`${st.hand_no}-${c}`} entering={SlideInDown.duration(380).delay(k * 140)}
                style={{ marginLeft: k ? -12 : 0, marginTop: myPl.hole.length === 2 ? 0 : 4 }}>
                <View style={{ transform: [{ rotate: `${myPl.hole.length === 2 ? (k ? 5 : -5) : (k - (myPl.hole.length - 1) / 2) * 7}deg` }] }}>
                  <PlayingCard card={c} size={myPl.hole.length > 2 ? "xs" : "hole"} dim={myPl.folded} highlight={winners.includes(me)} />
                </View>
              </Animated.View>
            ))}
          </View>
        ) : null}
      </View>

          </View>
        ) : null}
      </View>

      {/* bottom action bar & messages, below my seat */}
      <View style={styles.br} pointerEvents="box-none">
        {chat && !drawerOpen ? <View style={styles.chatFab} testID="poker-chat-fab">{chat}</View> : null}
        {st.phase === "hand_over" && st.results ? (
          <View style={styles.result} testID="poker-hand-result">
            {me !== null && winners.includes(me) ? <Text style={styles.bigWin} testID="poker-you-win">VOCÊ GANHOU!</Text> : null}
            {st.results.filter((r: any) => r.amount > 0).map((r: any) => (
              <Text key={r.seat} style={styles.resultText} numberOfLines={1}>{r.seat === me ? "Você" : room.seats[r.seat]?.name ?? "Jogador"} +{f(r.amount)} · {r.hand}</Text>
            ))}
            <Text style={styles.small}>Próxima mão em instantes...</Text>
          </View>
        ) : null}
        {room.status === "finished" && ti ? (
          <View style={styles.result} testID="poker-tournament-finished">
            <Text style={styles.resultText}>Torneio encerrado!</Text>
            <ArcadeButton testID="poker-back-tournament" label="Ver resultado" tone="gold" onPress={onBackToTournament} style={{ flex: 0 }} />
          </View>
        ) : null}
        {mySeat?.out ? <Text style={styles.small} testID="poker-eliminated">Você foi eliminado do torneio.</Text> : null}
        {canRebuy || canAddon ? (
          <View style={styles.row}>
            {canRebuy ? <ArcadeButton testID="poker-rebuy-button" label="Rebuy" sub={`${f(ti.rebuy_fee)} → ${f(ti.rebuy_stack)}`} tone="green" disabled={busy} onPress={onRebuy} /> : null}
            {canAddon ? <ArcadeButton testID="poker-addon-button" label={`Add-on · ${addonLeft}s`} sub={`${f(ti.addon_fee)} → ${f(ti.addon_stack)}`} tone="purple" disabled={busy} onPress={onAddon} /> : null}
          </View>
        ) : null}
        {cashBust ? (
          <View style={styles.result} testID="poker-bust">
            <Text style={styles.resultText}>Suas fichas acabaram</Text>
            <ArcadeButton testID="poker-topup-button" label="RECOMPRAR" sub={`${f(room.min_buy_in ?? room.stake * 20)} fichas da carteira`} tone="green" disabled={busy} onPress={onTopup} style={{ flex: 0 }} />
            <Pressable testID="poker-bust-whatsapp" accessibilityLabel="Pedir fichas pelo WhatsApp" style={[styles.waBtn, { alignSelf: "center" }]} onPress={() => { tap(); openPromoterWhatsApp(); }}>
              <Icon name="whatsapp" size={18} color="#FFFFFF" />
              <Text style={styles.waText}>Fichas pelo WhatsApp</Text>
            </Pressable>
          </View>
        ) : null}
        {refill > 0 && !myTurn ? (
          <Pressable testID="poker-refill-button" disabled={busy} onPress={() => { tap(); onTopup(); }} style={({ pressed }) => [styles.refill, pressed && { transform: [{ scale: 0.95 }] }, busy && { opacity: 0.5 }]}>
            <Icon name="plus-circle" size={18} color={colors.onSuccess} />
            <Text style={styles.refillText}>Recomprar +{f(refill)}</Text>
          </Pressable>
        ) : null}
        {st.phase === "waiting" && !cashBust ? <Text style={styles.small} testID="poker-waiting">Aguardando pelo menos 2 jogadores com fichas...</Text> : null}
        {myTurn && info ? (
          <PokerControls st={st} info={info} busy={busy} act={act} variant={room.variant} myBet={myPl?.bet ?? 0} cents={room.cents} hole={myPl?.hole} onOpenChange={setDrawerOpen} />
        ) : st.phase === "playing" ? (
          <Text style={styles.turnText} testID="poker-turn-indicator">{st.turn !== null ? `Vez de ${room.seats[st.turn]?.name?.split(" ")[0] ?? ""} · ${left}s` : ""}</Text>
        ) : null}
        {myTurn ? (
          <View style={styles.timerWrap} testID="poker-turn-timer">
            <View style={styles.timerTrack}>
              <View style={[styles.timerFill, { width: `${Math.max(0, Math.min(1, left / 30)) * 100}%`, backgroundColor: left <= 5 ? colors.arcadeRed : colors.gold }]} />
            </View>
            <Text style={[styles.turnText, { color: left <= 5 ? colors.arcadeRed : colors.gold }]} testID="poker-turn-indicator">Sua vez · {left}s</Text>
          </View>
        ) : null}
      </View>
      <SeatBubbleLayer root={bRoot} anchors={anchors} bubbles={bubbles} />
      <HandGuide open={guide} onClose={() => setGuide(false)} />
    </View>
  );
}

function Stat({ id, label, value, color }: { id: string; label: string; value: string; color: string }) {
  return (
    <View style={styles.stat} testID={`poker-stat-${id}`}>
      <Text style={styles.statLabel}>{label}</Text>
      <Text style={[styles.statValue, { color }]}>{value}</Text>
    </View>
  );
}

/** A chip that slides from one table point to another; `stay` keeps it there as the seat's bet marker. */
function ChipFly({ from, to, label, stay, testID }: { from: P; to: P; label: string; stay?: boolean; testID?: string }) {
  const t = useSharedValue(0);
  useEffect(() => { t.value = withTiming(1, { duration: stay ? 420 : 650 }); }, [t, stay]);
  const fade = useSharedValue(1);
  useEffect(() => { if (!stay) fade.value = withDelay(1500, withTiming(0, { duration: 400 })); }, [fade, stay]);
  const st = useAnimatedStyle(() => ({
    opacity: fade.value,
    transform: [{ translateX: from.x + (to.x - from.x) * t.value - 30 }, { translateY: from.y + (to.y - from.y) * t.value - 11 }],
  }));
  return (
    <Animated.View style={[styles.chip, st]} pointerEvents="none" testID={testID}>
      <Chip size={14} />
      <Text style={styles.chipText} numberOfLines={1}>{label}</Text>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  motifs: { ...StyleSheet.absoluteFill },
  motif: { position: "absolute", fontSize: 56, color: "rgba(255,255,255,0.04)" },
  glow: { position: "absolute", alignSelf: "center", top: "20%", width: "70%", height: "60%", borderRadius: 400, backgroundColor: "rgba(160,90,255,0.10)" },
  topBar: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", paddingHorizontal: spacing.md, paddingTop: 4, zIndex: 3 },
  topLeft: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: spacing.xs, flexShrink: 1 },
  rootLand: { flexDirection: "row" },
  sideRail: { width: 56, alignItems: "center", gap: 4, paddingTop: 4, paddingLeft: 4, zIndex: 5 },
  railChat: { width: 48, height: 48, borderRadius: 24, backgroundColor: colors.hudNavy, borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center" },
  topBarLand: { position: "absolute", top: 0, left: 0, right: 0, paddingHorizontal: spacing.sm, paddingTop: 2, zIndex: 6 },
  tableWrapLand: { marginTop: 42, marginBottom: 6, marginLeft: 30, marginRight: 30 },
  heroBox: { position: "absolute", left: 0, right: 0, bottom: -8, flexDirection: "row", alignItems: "flex-end", justifyContent: "center", zIndex: 6 },
  heroHole: { position: "absolute", left: "50%", marginLeft: 30, bottom: 14 },
  heroPills: { position: "absolute", right: "50%", marginRight: 32, bottom: 18, maxWidth: 170, alignItems: "flex-end" },
  brLand: { flexDirection: "row", alignItems: "flex-end", justifyContent: "flex-end", gap: spacing.sm, paddingHorizontal: spacing.sm, paddingBottom: 4, height: 90 },
  brLeft: { alignSelf: "stretch", alignItems: "stretch", justifyContent: "flex-end", gap: 4, zIndex: 8 },
  brRight: { alignSelf: "stretch", gap: 4 },
  sideRight: { width: 150, justifyContent: "flex-end", gap: 6, paddingRight: 6, paddingBottom: 6, paddingTop: 34, zIndex: 9 },
  rightTools: { flexDirection: "row", justifyContent: "flex-end", gap: 6 },
  qStripWrap: { height: 46, justifyContent: "center" },
  railBtn: { width: 48, minHeight: 48, borderRadius: radius.md, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.gold, alignItems: "center", justifyContent: "center" },
  railBtnText: { color: colors.gold, fontSize: 9, fontWeight: "900" },
  showBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 4, minHeight: 44, borderRadius: radius.pill, backgroundColor: colors.gold, paddingHorizontal: spacing.sm },
  showText: { color: colors.onBrand, fontWeight: "900", fontSize: 12 },
  badge: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.sm, height: 26, maxWidth: 220 },
  badgeText: { color: colors.gold, fontWeight: "900", fontSize: 12 },
  street: { color: colors.onSurfaceTertiary, fontWeight: "900", fontSize: 11, letterSpacing: 1.5, textTransform: "uppercase" },
  tableWrap: { flex: 1, marginTop: 64, marginBottom: spacing.xl, marginHorizontal: 44 },
  dealer: { position: "absolute", width: 80, height: 86, top: -70, alignSelf: "center", zIndex: 0 },
  dealerLand: { width: 52, height: 56, top: -44 },
  rail: { flex: 1, borderRadius: 999, padding: 7, shadowColor: "#000", shadowOpacity: 0.6, shadowRadius: 14, shadowOffset: { width: 0, height: 8 }, elevation: 10 },
  bevel: { flex: 1, borderRadius: 999, padding: 5, backgroundColor: colors.cardBlack },
  felt: { flex: 1, borderRadius: 999, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  overlay: { top: 12, left: 12, right: 12, bottom: 12 },
  centerBox: { alignItems: "center", gap: 10, paddingVertical: 12 },
  pot: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.glass, paddingHorizontal: spacing.md, paddingVertical: 3, borderRadius: radius.pill },
  potText: { color: colors.gold, fontWeight: "900", fontSize: 15, fontVariant: ["tabular-nums"] },
  board: { flexDirection: "row", gap: 3 },
  emptyCard: { width: 56, height: 80, borderRadius: radius.sm, borderWidth: 1, borderColor: "rgba(255,255,255,0.07)", borderStyle: "dashed" },
  notice: { position: "absolute", top: "33%", alignSelf: "center", zIndex: 6, flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.glass, borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: 4, borderWidth: 1, borderColor: colors.neonCyan, maxWidth: "86%" },
  noticeText: { color: colors.onSurface, fontWeight: "800", fontSize: 12 },
  seat: { position: "absolute", width: SEAT_W, height: SEAT_H, alignItems: "center", justifyContent: "center" },
  empty: { width: 52, height: 52, borderRadius: 26, borderWidth: 2, borderStyle: "dashed", borderColor: colors.muted, alignItems: "center", justifyContent: "center" },
  emptyText: { color: colors.muted, fontSize: 8, fontWeight: "800", textAlign: "center", lineHeight: 9 },
  emptySmall: { width: 40, height: 40, borderRadius: 20, opacity: 0.55 },
  drawPill: { borderColor: colors.neonCyan },
  oppCards: { position: "absolute", top: 22, right: -6, flexDirection: "row" },
  chip: { position: "absolute", left: 0, top: 0, width: 60, height: 22, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 2, backgroundColor: colors.glass, borderRadius: 11, borderWidth: 1, borderColor: colors.gold },
  chipText: { color: colors.onSurface, fontWeight: "900", fontSize: 11, fontVariant: ["tabular-nums"] },
  mine: { position: "absolute", alignItems: "center", gap: 4, zIndex: 4 },
  hole: { flexDirection: "row" },
  handPill: { flexDirection: "row", alignItems: "center", gap: 4, alignSelf: "flex-start", backgroundColor: colors.glass, borderColor: colors.gold, borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: spacing.sm, height: 26 },
  handText: { color: colors.gold, fontWeight: "900", fontSize: 12 },
  stats: { flexDirection: "row", gap: 3 },
  stat: { backgroundColor: colors.glass, borderRadius: radius.sm, paddingHorizontal: 6, paddingVertical: 2, alignItems: "center", borderWidth: 1, borderColor: colors.hudNavyBorder },
  statLabel: { color: colors.muted, fontSize: 8, fontWeight: "900", textTransform: "uppercase" },
  statValue: { fontSize: 13, fontWeight: "900", fontVariant: ["tabular-nums"] },
  waBtn: { height: 44, minWidth: 44, paddingHorizontal: 10, borderRadius: 22, flexDirection: "row", gap: 4, alignItems: "center", justifyContent: "center", backgroundColor: "#25D366" },
  waText: { color: "#FFFFFF", fontWeight: "900", fontSize: 12 },
  iconBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.hudNavyBorder, alignItems: "center", justifyContent: "center" },
  br: { alignItems: "stretch", gap: spacing.xs, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, minHeight: 60 },
  row: { flexDirection: "row", gap: spacing.sm },
  result: { backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.sm, gap: 2, alignItems: "center", borderWidth: 1, borderColor: colors.gold },
  bigWin: { color: colors.gold, fontSize: 22, fontWeight: "900", letterSpacing: 2 },
  resultText: { color: colors.onSurface, fontWeight: "800", fontSize: 13, textAlign: "center" },
  small: { color: colors.onSurfaceTertiary, fontSize: 11, textAlign: "center" },
  revealGlow: { borderRadius: 6, shadowColor: colors.gold, shadowOpacity: 0.9, shadowRadius: 12, shadowOffset: { width: 0, height: 0 }, elevation: 8 },
  runoutBanner: { position: "absolute", top: -34, alignSelf: "center", flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.arcadeRed,
    borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: 4, borderWidth: 2, borderColor: colors.gold },
  runoutText: { color: colors.onSurface, fontWeight: "900", fontSize: 13, letterSpacing: 1 },
  refill: { flexDirection: "row", alignItems: "center", alignSelf: "center", gap: 6, minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radius.pill,
    backgroundColor: colors.success, borderWidth: 2, borderColor: colors.slotGoldLight },
  refillText: { color: colors.onSuccess, fontWeight: "900", fontSize: 14 },
  chatFab: { position: "absolute", left: 4, top: -56, zIndex: 25, width: 48, height: 48, borderRadius: 24, backgroundColor: colors.hudNavy,
    borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center" },
  timerWrap: { gap: 4, alignSelf: "stretch" },
  timerTrack: { height: 6, borderRadius: 3, backgroundColor: colors.hudNavyBorder, overflow: "hidden" },
  timerFill: { height: 6, borderRadius: 3 },
  turnText: { color: colors.onSurfaceTertiary, fontWeight: "800", fontSize: 12, textAlign: "center" },
});
