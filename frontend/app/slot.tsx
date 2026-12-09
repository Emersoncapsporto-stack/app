import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { useLocalSearchParams, useRouter } from "expo-router";
import React, { useEffect, useRef, useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from "react-native";
import Animated, { BounceIn, ZoomIn } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import {
  Bulbs, CoinShower, GlowRing, Mascot, Rays, Reel, RollUp, SLOT_THEMES, SlotSymbol, SpinGlyph, WinTitle, prefetchSlotArt, tierOf,
} from "@/src/components/slot-fx";
import { ErrorText, Icon, tap } from "@/src/components/ui";
import { fx, initSound, soundSettings } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

const LINES = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 4, 8], [6, 4, 2]];
const AUTO = [0, 10, 25, 50];
const GAP = 4;
const PAD = 6;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** glowing payline beams over the reels */
function Beams({ lines, cell }: { lines: number[]; cell: number }) {
  const cx = (k: number) => cell / 2 + k * (cell + GAP);
  const cy = (r: number) => 4 + cell / 2 + r * cell;
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      {lines.map((li) => {
        const [a, b] = [LINES[li][0], LINES[li][2]];
        const x1 = cx(a % 3), y1 = cy(Math.floor(a / 3)), x2 = cx(b % 3), y2 = cy(Math.floor(b / 3));
        const len = Math.hypot(x2 - x1, y2 - y1) + cell * 0.6;
        const ang = Math.atan2(y2 - y1, x2 - x1);
        return (
          <Animated.View key={li} entering={ZoomIn.duration(300)} testID={`slot-beam-${li}`}
            style={[styles.beam, { width: len, left: (x1 + x2) / 2 - len / 2, top: (y1 + y2) / 2 - 4, transform: [{ rotate: `${ang}rad` }] }]} />
        );
      })}
    </View>
  );
}

export default function Slot() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { refresh } = useAuth();
  const { height: winH, width: winW } = useWindowDimensions();
  const params = useLocalSearchParams<{ game?: string }>();
  const gid = params.game && SLOT_THEMES[params.game] ? params.game : "tiger";
  const T = SLOT_THEMES[gid];
  const ALL = Object.keys(T.emoji).filter((k) => k !== "blank");

  const cfg = useQuery({ queryKey: ["slot-config", gid], queryFn: () => api<any>(`/slot/config?game_id=${gid}`) });
  const hist = useQuery({ queryKey: ["slot-history"], queryFn: () => api<any[]>("/slot/history") });
  const [grid, setGrid] = useState<string[]>(() => [ALL[1], ALL[2], ALL[3], ALL[4], ALL[0], ALL[5], ALL[6], ALL[3], ALL[2]]);
  const [stopped, setStopped] = useState([true, true, true]);
  const [bet, setBet] = useState(1);
  const [turbo, setTurbo] = useState(false);
  const [auto, setAuto] = useState(0);
  const [autoLeft, setAutoLeft] = useState(0);
  const [spinning, setSpinning] = useState(false);
  const [res, setRes] = useState<any>(null);
  const [feature, setFeature] = useState<any>(null);
  const [mega, setMega] = useState<{ win: number; label: string; level: number; stack?: boolean } | null>(null);
  const [frameW, setFrameW] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [balance, setBalance] = useState<number | null>(null);
  const [muted, setMuted] = useState(!soundSettings.get().sfxOn);
  const [info, setInfo] = useState(false);
  const [freeAvail, setFreeAvail] = useState(false);
  const stopAuto = useRef(false);

  useEffect(() => { initSound(); prefetchSlotArt(T); }, [T]);
  useEffect(() => { if (cfg.data) { setBalance(cfg.data.balance); setFreeAvail(!!cfg.data.free_spin); if (!cfg.data.bets.includes(bet)) setBet(cfg.data.bets[0] ?? 1); } }, [cfg.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const c = cfg.data;
  const bets: number[] = c?.bets ?? [1];
  const winCells = React.useMemo(() => new Set<number>((res?.wins ?? []).flatMap((w: any) => LINES[w.line])), [res]);
  const dailyLeft = res?.daily_left !== undefined ? res.daily_left : c?.daily_left;
  const limitHit = dailyLeft === 0;
  const cell = frameW ? Math.floor((frameW - PAD * 2 - GAP * 2) / 3) : 0;
  const hasWin = !spinning && res?.win > 0;

  const stepBet = (d: number) => {
    const i = Math.max(0, Math.min(bets.length - 1, bets.indexOf(bet) + d));
    tap();
    setBet(bets[i]);
  };

  const spinOnce = async (free = false): Promise<any | null> => {
    setErr(null);
    setRes(null);
    setFeature(null);
    setSpinning(true);
    setStopped([false, false, false]);
    const reqP = api<any>("/slot/spin", { body: { bet, game: gid, free } });
    reqP.catch(() => {}); // handled below after the reel animation; avoids an "unhandled rejection" while the reels spin
    // reels animate while the server decides; results are never computed on the client
    const t0 = Date.now();
    const spinMs = turbo ? 500 : 1200;
    let r: any;
    try {
      // reels scroll on the UI thread; only a light tick sound runs here (no per-frame React state updates)
      while (Date.now() - t0 < spinMs) {
        fx("reelTick");
        await sleep(turbo ? 110 : 170);
      }
      r = await reqP;
    } catch (e: any) {
      setErr(e.message);
      setStopped([true, true, true]);
      setSpinning(false);
      return null;
    }
    const respin = r.feature?.type === "respin" || (r.feature && r.feature.frames);
    const base = respin ? r.feature.frames[0] : r.grid;
    // reels stop one by one, left to right; the last reel teases a little longer
    setGrid(base);
    for (let col = 0; col < 3; col++) {
      await sleep(turbo ? 90 : col === 2 ? 560 : 320);  // the last reel teases a little longer
      setStopped((st) => st.map((v, i) => (i <= col ? true : v)));
      fx("reelStop");
    }
    if (respin) {
      setFeature(r.feature);
      fx("alert");
      for (const f of r.feature.frames.slice(1)) {
        await sleep(turbo ? 350 : 700);
        setGrid(f);
        fx("reelStop");
      }
      await sleep(400);
    } else if (r.feature?.type === "stack") {
      setFeature(r.feature);
      fx("alert");
      await sleep(turbo ? 400 : 900);
    } else if (r.feature?.type === "multiplier") {
      setFeature(r.feature);
      fx("alert");
      await sleep(turbo ? 400 : 900);
    }
    setGrid(r.grid);
    setRes(r);
    setBalance(r.balance);
    setFreeAvail(!!r.free_spin);
    let tier: { label: string; level: number; stack?: boolean } | null = r.win > 0 ? tierOf(r.win, free ? 1 : bet, r.full) : null;
    // stacked WILD that lands a big prize (10x the bet or more): golden full-screen celebration
    if (r.feature?.type === "stack" && r.win >= (free ? 1 : bet) * 10) tier = { label: "WILD EMPILHADO!", level: Math.max(2, tier?.level ?? 2), stack: true };
    if (tier) { setMega({ win: r.win, ...tier }); if (tier.level >= 3) fx("jackpot"); else fx("bigWin", tier.level); }
    else if (r.win > 0) fx("lineWin", Math.min(12, 3 + r.wins.length * 3));
    setSpinning(false);
    return r;
  };

  useEffect(() => {
    if (!mega) return;
    const t = setTimeout(() => setMega(null), 2400 + mega.level * 700);
    return () => clearTimeout(t);
  }, [mega]);

  const spinFree = async () => {
    if (spinning || limitHit) return;
    tap();
    const r = await spinOnce(true);
    if (!r) setFreeAvail(false);
    qc.invalidateQueries({ queryKey: ["slot-history"] });
    qc.invalidateQueries({ queryKey: ["slot-config"] });
    refresh();
  };

  const spin = async () => {
    if (spinning || limitHit) return;
    tap();
    if (!auto) {
      await spinOnce();
    } else {
      stopAuto.current = false;
      for (let n = auto; n > 0; n--) {
        setAutoLeft(n);
        const r = await spinOnce();
        if (!r || stopAuto.current || r.full || r.win >= bet * 10 || r.balance < bet || r.capped_daily || r.daily_left === 0) break;
        await sleep(r.win > 0 ? (turbo ? 900 : 1600) : turbo ? 250 : 600);  // let wins be seen
      }
      setAutoLeft(0);
    }
    qc.invalidateQueries({ queryKey: ["slot-history"] });
    refresh();
  };

  if (c && !c.enabled) {
    return (
      <View style={[styles.root, { backgroundColor: T.bottom, paddingTop: insets.top + spacing.xl, alignItems: "center", padding: spacing.xl, gap: spacing.md }]}>
        <Mascot theme={T} height={160} celebrate={0} />
        <Text style={styles.title}>Slots desativados</Text>
        <Text style={styles.muted}>O jogo foi desligado temporariamente pela administração.</Text>
        <Pressable testID="slot-back" onPress={() => router.back()} style={styles.pill}><Text style={styles.pillText}>Voltar</Text></Pressable>
      </View>
    );
  }

  const spinDisabled = (spinning && !autoLeft) || (limitHit && !autoLeft);
  const land = winW > winH;
  // size everything from the screen so the reels, the win strip and the spin bar all fit without scrolling
  const mascotH = land ? Math.max(80, Math.min(200, winH - 190)) : Math.max(70, Math.min(210, winH - 700));
  const fixedH = insets.top + 56 + mascotH + 28 + 88 + 150 + insets.bottom;
  const cabW = land ? Math.max(200, Math.min(420, winH - insets.top - insets.bottom - 56 - 44, winW * 0.4))
    : Math.max(240, Math.min(400, winW - 24, (winH - fixedH - 30) / 0.97));

  const heroEl = (
    <>
        {/* big illustrated mascot over rotating rays + title plaque */}
        <View style={[styles.hero, { height: mascotH + 28 }, land && { width: undefined, flex: 1 }]}>
          <Rays size={mascotH * 1.7} fast={spinning || hasWin} />
          <Mascot theme={T} height={mascotH} celebrate={hasWin ? res.win : 0} pose={mega || (hasWin && res.win >= (res.free ? 1 : bet) * 5) ? "win" : undefined} />
          <LinearGradient colors={[colors.slotGoldLight, colors.gold, colors.slotGoldDark]} style={[styles.plaque, land && { minWidth: 0, maxWidth: "100%" }]}>
            <View style={[styles.plaqueInner, { backgroundColor: T.bottom }]}>
              <Text style={[styles.logo, { textShadowColor: T.accent }, land && { fontSize: 16, letterSpacing: 1 }]} numberOfLines={1}>{T.title}</Text>
            </View>
          </LinearGradient>
        </View>
    </>
  );
  const cabEl = (
    <>
        {/* ornate gold cabinet */}
        <View style={[styles.cabinetWrap, { maxWidth: cabW }]}>
          <LinearGradient colors={[colors.slotGoldLight, colors.gold, colors.slotGoldDark, colors.gold, colors.slotGoldLight]} style={styles.cabinet}>
            {[styles.cornerTL, styles.cornerTR, styles.cornerBL, styles.cornerBR].map((cs, i) => (
              <LinearGradient key={i} colors={[colors.slotGoldLight, colors.arcadeOrange]} style={[styles.corner, cs]} />
            ))}
            <Bulbs count={13} active={spinning || hasWin} accent={T.accent} />
            <LinearGradient colors={[T.top, T.bottom]} style={styles.frame}>
              <View testID="slot-grid" onLayout={(e) => setFrameW(e.nativeEvent.layout.width + PAD * 2)}>
                {feature ? (
                  <Animated.View entering={ZoomIn} style={[styles.featureBanner, { borderColor: T.accent }]} testID="slot-feature" pointerEvents="none">
                    {feature.type === "respin" && feature.symbol ? <SlotSymbol theme={T} id={feature.symbol} size={26} /> : <Icon name={feature.type === "stack" ? "layers-triple" : "fire"} size={20} color={colors.arcadeRedDark} />}
                    <Text style={styles.featureText}>{feature.type === "stack" ? "WILD EMPILHADO!" : T.featureText(feature)}</Text>
                  </Animated.View>
                ) : null}
                {cell > 0 ? (
                  <View style={styles.reels}>
                    {[0, 1, 2].map((col) => (
                      <Reel key={col} col={col} theme={T} cell={cell} syms={[grid[col], grid[3 + col], grid[6 + col]]}
                        spinning={!stopped[col]} winSet={winCells} dimOthers={hasWin} locked={feature?.type === "respin"} />
                    ))}
                    {feature?.type === "stack" && stopped[feature.col] ? (
                      <Animated.View entering={ZoomIn.springify()} pointerEvents="none" testID="slot-stacked-wild"
                        style={[styles.stackWild, { left: feature.col * (cell + GAP), width: cell, height: cell * 3 + 8 }]}>
                        <LinearGradient colors={[colors.slotGoldLight, colors.gold, colors.slotGoldDark]} style={styles.stackInner}>
                          <SlotSymbol theme={T} id={Object.keys(T.emoji)[0]} size={cell * 0.95} />
                          <Text style={styles.stackText}>WILD</Text>
                          <Text style={styles.stackSub}>EMPILHADO</Text>
                        </LinearGradient>
                      </Animated.View>
                    ) : null}
                    {hasWin && res?.wins?.length ? <Beams lines={res.wins.map((w: any) => w.line)} cell={cell} /> : null}
                  </View>
                ) : <View style={{ height: 260 }} />}
              </View>
            </LinearGradient>
            <Bulbs count={13} active={spinning || hasWin} accent={T.accent} />
          </LinearGradient>
        </View>
    </>
  );
  const stripEl = (
    <>
        {/* big win strip */}
        <LinearGradient colors={hasWin ? [colors.arcadePurpleDark, colors.arcadePurple, colors.arcadePurpleDark] : [colors.slotDim, colors.glass, colors.slotDim]}
          start={{ x: 0, y: 0.5 }} end={{ x: 1, y: 0.5 }} style={[styles.winStrip, { maxWidth: land ? 300 : cabW }, hasWin && styles.winStripOn]} testID="slot-win">
          <View style={[styles.stripGem, { left: 10 }]} /><View style={[styles.stripGem, { right: 10 }]} />
          {res ? (
            res.win > 0 ? (
              <Animated.View key={`w-${res.balance}`} entering={BounceIn} style={styles.winRow} testID="slot-ribbon">
                <Text style={styles.winLabel}>GANHO{res.feature?.type === "multiplier" ? ` ${res.feature.mult}x` : ""}</Text>
                <RollUp value={res.win} style={styles.winText} prefix="" testID="slot-win-value" />
              </Animated.View>
            ) : <Text style={[styles.stripMuted, cabW < 320 && { fontSize: 12 }]} numberOfLines={2}>Sem prêmio. Tente de novo!</Text>
          ) : <Text style={styles.stripMuted} numberOfLines={1}>{spinning ? "Girando..." : "Boa sorte!"}</Text>}
        </LinearGradient>
        {res?.capped ? <Text style={styles.capText} testID="slot-capped">Prêmio limitado: {fmt(res.raw_win)} → {fmt(res.win)}</Text> : null}
        {limitHit ? (
          <View style={styles.notice} testID="slot-daily-limit">
            <Icon name="information" size={18} color={colors.gold} />
            <Text style={styles.noticeText}>Limite diário de ganhos no Slot atingido por hoje</Text>
          </View>
        ) : c?.daily_win_cap ? (
          <Text style={styles.muted} testID="slot-daily-left">Ganhos hoje: {fmt(res?.won_today ?? c.won_today)} / {fmt(c.daily_win_cap)} fichas</Text>
        ) : null}
        <ErrorText message={err} testID="slot-error" />
    </>
  );
  const freeEl = (
    <>
        {freeAvail && !limitHit ? (
          <Animated.View entering={BounceIn} style={styles.freeWrap}>
            <Pressable testID="slot-free-spin" disabled={spinning || !!autoLeft} onPress={spinFree}
              style={({ pressed }) => [pressed && { transform: [{ scale: 0.95 }] }, (spinning || !!autoLeft) && { opacity: 0.5 }]}>
              <LinearGradient colors={[colors.arcadeGreen, colors.arcadeGreenDark]} style={styles.freeBtn}>
                <Icon name="gift" size={22} color={colors.onSurface} />
                <View style={{ flexShrink: 1 }}>
                  <Text style={styles.freeTitle} numberOfLines={1}>GIRO GRÁTIS DO DIA</Text>
                  <Text style={styles.freeSub} numberOfLines={1}>1 por dia, em qualquer slot · vale aposta de {c?.free_bet ?? 1}</Text>
                </View>
              </LinearGradient>
            </Pressable>
          </Animated.View>
        ) : res?.free ? <Text style={styles.muted} testID="slot-free-used">Giro grátis usado. Volte amanhã para outro!</Text> : null}
        {autoLeft ? <Text style={styles.muted}>Toque no botão para parar o auto-giro</Text> : null}
    </>
  );
  const controls = (
    <>
        <View style={styles.barRow}>
          <View style={styles.sideCol}>
            <Pressable testID="slot-turbo" hitSlop={8} onPress={() => { tap(); setTurbo(!turbo); }} style={[styles.roundBtn, turbo && styles.roundOn]}>
              <Icon name="lightning-bolt" size={22} color={turbo ? colors.onSurfaceInverse : colors.gold} />
            </Pressable>
            <Text style={styles.sideText}>Turbo</Text>
          </View>
          <Pressable testID="slot-bet-minus" hitSlop={8} disabled={spinning || bet === bets[0]} onPress={() => stepBet(-1)} style={[styles.stepBtn, (spinning || bet === bets[0]) && { opacity: 0.4 }]}>
            <Icon name="minus" size={22} color={colors.onSurfaceInverse} />
          </Pressable>
          <View style={styles.spinCol}>
            <View style={styles.spinWrap}>
              <GlowRing size={124} on={!spinning && !limitHit} />
              <Pressable testID="slot-spin" onPress={autoLeft ? () => { stopAuto.current = true; } : spin} disabled={spinDisabled}
                style={({ pressed }) => [pressed && { transform: [{ scale: 0.92 }] }, spinDisabled && !spinning && { opacity: 0.5 }]}>
                <LinearGradient colors={[colors.slotGoldLight, colors.gold, colors.slotGoldDark]} style={styles.spinOuter}>
                  <LinearGradient colors={[T.accent, T.top]} style={styles.spin}>
                    <SpinGlyph spinning={spinning} auto={autoLeft} />
                  </LinearGradient>
                </LinearGradient>
              </Pressable>
            </View>
            <View style={styles.betPill}>
              <Text style={styles.betLabel}>APOSTA</Text>
              <Text style={styles.betValue} testID="slot-bet-value">{fmt(bet)}</Text>
            </View>
          </View>
          <Pressable testID="slot-bet-plus" hitSlop={8} disabled={spinning || bet === bets[bets.length - 1]} onPress={() => stepBet(1)} style={[styles.stepBtn, (spinning || bet === bets[bets.length - 1]) && { opacity: 0.4 }]}>
            <Icon name="plus" size={22} color={colors.onSurfaceInverse} />
          </Pressable>
          <View style={styles.sideCol}>
            <Pressable testID="slot-auto" hitSlop={8} disabled={spinning} onPress={() => { tap(); setAuto(AUTO[(AUTO.indexOf(auto) + 1) % AUTO.length]); }} style={[styles.roundBtn, auto > 0 && styles.roundOn]}>
              <Icon name="autorenew" size={22} color={auto ? colors.onSurfaceInverse : colors.gold} />
            </Pressable>
            <Text style={styles.sideText}>{auto ? `Auto ${auto}` : "Auto"}</Text>
          </View>
        </View>
    </>
  );

  return (
    <View style={[styles.root, { backgroundColor: T.bottom }]}>
      <Image source={T.art.bg} style={StyleSheet.absoluteFill} contentFit="cover" />
      <LinearGradient colors={["transparent", colors.slotDim, T.bottom]} locations={[0, 0.55, 1]} style={StyleSheet.absoluteFill} />
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="slot-back" hitSlop={10} style={styles.iconBtn} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <View style={styles.balance} testID="slot-balance">
          <Icon name="poker-chip" size={16} color={colors.gold} />
          <Text style={styles.balanceText}>{fmt(balance ?? c?.balance)}</Text>
        </View>
        <View style={{ flex: 1 }} />
        <Pressable testID="slot-info" hitSlop={10} style={styles.iconBtn} onPress={() => setInfo(true)}>
          <Icon name="information-outline" size={22} color={colors.onSurface} />
        </Pressable>
        <Pressable testID="slot-mute" hitSlop={10} style={styles.iconBtn}
          onPress={async () => { await soundSettings.setSfx(muted); setMuted(!muted); }}>
          <Icon name={muted ? "volume-off" : "volume-high"} size={22} color={colors.onSurface} />
        </Pressable>
      </View>

      {land ? (
        <View style={[styles.landRow, { paddingLeft: insets.left + spacing.sm, paddingRight: insets.right + spacing.sm, paddingBottom: insets.bottom + spacing.xs }]}>
          <View style={styles.landSide}>{heroEl}</View>
          <View style={{ width: cabW + 20, justifyContent: "center" }}>{cabEl}</View>
          <ScrollView style={styles.landSide} contentContainerStyle={styles.landCtrl}>
            {stripEl}
            <View style={[styles.landBar, { transform: [{ scale: Math.min(0.8, ((winW - cabW - 40 - insets.left - insets.right) / 2 - 8) / 330) }] }]}>{controls}</View>
            {freeEl}
          </ScrollView>
        </View>
      ) : (
        <>
          <ScrollView style={{ flex: 1 }} contentContainerStyle={{ paddingHorizontal: spacing.md, gap: spacing.sm, paddingBottom: spacing.lg + 44, alignItems: "center" }}>
            {heroEl}
            {cabEl}
            {stripEl}
            {freeEl}
          </ScrollView>
          {/* themed control bar with the big spin button in the center */}
          <LinearGradient colors={[T.top, T.bottom]} style={[styles.bar, { paddingBottom: insets.bottom + spacing.sm }]}>
            {controls}
          </LinearGradient>
        </>
      )}

      <Modal visible={info} transparent animationType="fade" onRequestClose={() => setInfo(false)}>
        <Pressable style={styles.megaBackdrop} onPress={() => setInfo(false)} testID="slot-info-modal">
          <ScrollView style={{ maxHeight: winH * 0.85, width: "100%", maxWidth: 420 }} contentContainerStyle={{ gap: spacing.md }}>
            <Pressable onPress={() => {}} style={[styles.card, styles.infoCard]}>
              <Pressable testID="slot-info-close" hitSlop={10} onPress={() => setInfo(false)} style={styles.closeBtn}>
                <Icon name="close" size={22} color={colors.onSurface} />
              </Pressable>
              <Text style={styles.infoTitle}>Tabela de prêmios</Text>
              <Text style={styles.muted}>3 símbolos na linha × aposta</Text>
              {(c?.symbols ?? []).map((s: any, i: number) => (
                <View key={s.id} style={styles.payRow}>
                  <SlotSymbol theme={T} id={s.id} size={40} />
                  <Text style={styles.payName}>{s.name}{i === 0 ? " (coringa)" : ""}</Text>
                  <Text style={styles.payVal}>{s.pay}x</Text>
                </View>
              ))}
              <Text style={styles.muted}>5 linhas: 3 horizontais + 2 diagonais · Tela cheia = {c?.full_mult ?? 10}x no prêmio total</Text>
              <Text style={styles.muted}>{c?.feature === "multiplier" ? "Bônus: o Dragão pode multiplicar um prêmio por 2x, 3x, 5x ou 10x." : gid === "carnaval" ? "Bônus: a Arara puxa o bloco — um símbolo fica preso e gira de novo até formar uma linha." : "Bônus: o Tigre solta a carta e gira de novo até formar uma linha."}</Text>
              <Text style={styles.muted}>Auto-giro para em prêmios grandes, saldo baixo ou limite diário. Fichas fictícias, sem valor real.</Text>
            </Pressable>
            {hist.data?.length ? (
              <Pressable onPress={() => {}} style={styles.card}>
                <Text style={styles.label}>Últimos giros</Text>
                {hist.data.slice(0, 8).map((h: any, i: number) => (
                  <View key={i} style={styles.histRow} testID={`slot-history-${i}`}>
                    <Text style={styles.histText}>{h.game === "dragon" ? "Dragão" : h.game === "carnaval" ? "Carnaval" : "Tigre"} · Aposta {fmt(h.bet)}</Text>
                    <Text style={[styles.histText, { color: h.paid ? colors.success : colors.muted, fontWeight: "800" }]}>
                      {h.paid ? `+${fmt(h.paid)}` : "0"}{h.capped ? ` (limitado de ${fmt(h.raw_win)})` : ""}{h.full ? " · 10x!" : ""}{h.free ? " · grátis" : ""}
                    </Text>
                  </View>
                ))}
              </Pressable>
            ) : null}
          </ScrollView>
        </Pressable>
      </Modal>

      <Modal visible={mega !== null} transparent animationType="fade" onRequestClose={() => setMega(null)}>
        <Pressable style={styles.megaBackdrop} onPress={() => setMega(null)} testID="slot-mega">
          {mega?.stack ? (
            <LinearGradient colors={[colors.slotGoldDark, colors.gold, colors.slotGoldLight, colors.gold, colors.slotGoldDark]} style={[StyleSheet.absoluteFill, { opacity: 0.85 }]} testID="slot-mega-gold" />
          ) : null}
          <Rays size={620} fast />
          <CoinShower count={14 + (mega?.level ?? 1) * 10} h={winH} />
          <Animated.View entering={ZoomIn.springify()} style={[styles.megaBox, mega?.stack && styles.megaBoxGold]}>
            <Mascot theme={T} height={mega?.stack ? Math.min(260, winH * 0.5) : 200} celebrate={mega?.win ?? 0} pose="win" />
            <WinTitle text={mega?.label ?? ""} testID="slot-mega-title" />
            <LinearGradient colors={[colors.arcadePurpleDark, colors.arcadePurple, colors.arcadePurpleDark]} start={{ x: 0, y: 0.5 }} end={{ x: 1, y: 0.5 }} style={styles.megaStrip}>
              {mega ? <RollUp value={mega.win} style={styles.megaWin} prefix="" /> : null}
            </LinearGradient>
            <Text style={styles.megaHint}>fichas · toque para continuar</Text>
          </Animated.View>
        </Pressable>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  megaBoxGold: { backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 3, borderColor: colors.slotGoldLight, padding: spacing.md },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.md, paddingBottom: spacing.xs },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center", borderRadius: 22, backgroundColor: colors.glass },
  title: { color: colors.gold, fontSize: 18, fontWeight: "900" },
  balance: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.glass, borderRadius: radius.pill, paddingHorizontal: spacing.md, height: 36, borderWidth: 1.5, borderColor: colors.gold },
  balanceText: { color: colors.onSurface, fontWeight: "900", fontSize: 15, fontVariant: ["tabular-nums"] },
  hero: { width: "100%", alignItems: "center", justifyContent: "flex-end", overflow: "hidden" },
  plaque: { marginTop: -26, borderRadius: radius.pill, padding: 3, minWidth: 230, shadowColor: colors.gold, shadowOpacity: 0.6, shadowRadius: 12, shadowOffset: { width: 0, height: 0 } },
  plaqueInner: { borderRadius: radius.pill, paddingHorizontal: spacing.xl, paddingVertical: 4, alignItems: "center" },
  logo: { color: colors.gold, fontSize: 24, fontWeight: "900", letterSpacing: 2, textShadowRadius: 10, textShadowOffset: { width: 0, height: 2 } },
  cabinetWrap: { width: "100%", maxWidth: 400, borderRadius: 30, shadowColor: colors.gold, shadowOpacity: 0.5, shadowRadius: 24, shadowOffset: { width: 0, height: 0 }, elevation: 12 },
  cabinet: { borderRadius: 30, padding: 7, gap: 5, paddingVertical: 9 },
  corner: { position: "absolute", width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: colors.slotGoldLight, zIndex: 3 },
  cornerTL: { top: -6, left: -6 }, cornerTR: { top: -6, right: -6 }, cornerBL: { bottom: -6, left: -6 }, cornerBR: { bottom: -6, right: -6 },
  frame: { borderRadius: 22, padding: PAD, borderWidth: 2, borderColor: colors.slotGoldDark },
  reels: { flexDirection: "row", gap: GAP },
  stackWild: { position: "absolute", top: 0, borderRadius: radius.md, borderWidth: 3, borderColor: colors.slotGoldLight, overflow: "hidden", shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 18, elevation: 14 },
  stackInner: { flex: 1, alignItems: "center", justifyContent: "center", gap: 4 },
  stackText: { color: colors.arcadeRedDark, fontSize: 26, fontWeight: "900", letterSpacing: 2 },
  stackSub: { color: colors.arcadeRedDark, fontSize: 11, fontWeight: "900", letterSpacing: 2 },
  featureBanner: { position: "absolute", bottom: -24, alignSelf: "center", zIndex: 6, flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.gold, borderRadius: radius.pill, borderWidth: 3, paddingHorizontal: spacing.lg, paddingVertical: 4 },
  featureText: { color: colors.arcadeRedDark, fontWeight: "900", fontSize: 14 },
  beam: { position: "absolute", height: 8, borderRadius: 4, backgroundColor: colors.gold, opacity: 0.7, shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 12, shadowOffset: { width: 0, height: 0 } },
  closeBtn: { position: "absolute", top: 8, right: 8, width: 44, height: 44, borderRadius: 22, alignItems: "center", justifyContent: "center", backgroundColor: colors.glass, zIndex: 2 },
  winStrip: { width: "100%", maxWidth: 400, minHeight: 64, paddingHorizontal: 40, alignItems: "center", justifyContent: "center", borderRadius: radius.md, borderWidth: 2, borderColor: colors.slotGoldDark, marginTop: spacing.xs },
  winStripOn: { borderColor: colors.slotGoldLight, borderWidth: 3, shadowColor: colors.arcadePurple, shadowOpacity: 0.9, shadowRadius: 18, shadowOffset: { width: 0, height: 0 }, elevation: 10 },
  stripGem: { position: "absolute", top: "50%", marginTop: -9, width: 18, height: 18, borderRadius: 9, backgroundColor: colors.gold, borderWidth: 2, borderColor: colors.slotGoldLight },
  winRow: { flexDirection: "row", alignItems: "baseline", gap: spacing.md },
  winLabel: { color: colors.slotGoldLight, fontWeight: "900", fontSize: 18, letterSpacing: 1 },
  winText: { color: colors.gold, fontSize: 36, fontWeight: "900", fontVariant: ["tabular-nums"], textShadowColor: colors.arcadeOrange, textShadowRadius: 12, textShadowOffset: { width: 0, height: 2 } },
  stripMuted: { color: colors.onSurfaceSecondary, fontSize: 13, fontWeight: "800", textAlign: "center", flexShrink: 1, paddingHorizontal: 22 },
  capText: { color: colors.onSurfaceTertiary, fontSize: 12 },
  notice: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.gold, alignSelf: "center", width: "100%", maxWidth: 420 },
  noticeText: { flex: 1, color: colors.onSurface, fontWeight: "800", fontSize: 13 },
  muted: { color: colors.onSurfaceTertiary, fontSize: 12, textAlign: "center" },
  label: { color: colors.onSurface, fontWeight: "900", fontSize: 14 },
  pill: { height: 44, borderRadius: radius.pill, borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center", paddingHorizontal: spacing.xl },
  pillText: { color: colors.gold, fontWeight: "900", fontSize: 16 },
  landRow: { flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.sm },
  landSide: { flex: 1, alignSelf: "stretch" },
  landCtrl: { flexGrow: 1, justifyContent: "center", alignItems: "center", gap: spacing.sm, paddingVertical: spacing.sm },
  landBar: { width: 330, paddingTop: 40, marginVertical: -24 },
  bar: { borderTopWidth: 3, borderTopColor: colors.gold, paddingTop: 4, paddingHorizontal: spacing.md },
  barRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", alignSelf: "center", width: "100%", maxWidth: 420 },
  sideCol: { alignItems: "center", gap: 4, width: 52 },
  roundBtn: { width: 48, height: 48, borderRadius: 24, borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center", backgroundColor: colors.glass },
  roundOn: { backgroundColor: colors.gold },
  sideText: { color: colors.gold, fontWeight: "800", fontSize: 11 },
  stepBtn: { width: 46, height: 46, borderRadius: 23, backgroundColor: colors.gold, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: colors.slotGoldLight },
  spinCol: { alignItems: "center", marginTop: -40 },
  spinWrap: { width: 124, height: 124, alignItems: "center", justifyContent: "center" },
  spinOuter: { width: 112, height: 112, borderRadius: 56, padding: 6, shadowColor: colors.gold, shadowOpacity: 0.8, shadowRadius: 16, shadowOffset: { width: 0, height: 0 }, elevation: 12 },
  spin: { flex: 1, borderRadius: 50, alignItems: "center", justifyContent: "center", borderWidth: 3, borderColor: colors.slotGoldLight },
  betPill: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.slotDim, borderRadius: radius.pill, paddingHorizontal: spacing.md, paddingVertical: 2, borderWidth: 1, borderColor: colors.slotGoldDark },
  betLabel: { color: colors.onSurfaceTertiary, fontWeight: "900", fontSize: 10, letterSpacing: 2 },
  betValue: { color: colors.onSurface, fontWeight: "900", fontSize: 16, fontVariant: ["tabular-nums"] },
  freeWrap: { alignSelf: "center", width: "100%", maxWidth: 400 },
  freeBtn: { flexDirection: "row", alignItems: "center", gap: spacing.md, minHeight: 52, borderRadius: radius.pill, paddingHorizontal: spacing.lg, overflow: "hidden", borderWidth: 2, borderColor: colors.gold },
  freeTitle: { color: colors.onSurface, fontWeight: "900", fontSize: 15, letterSpacing: 0.5 },
  freeSub: { color: colors.onSurfaceSecondary, fontSize: 11, fontWeight: "700" },
  card: { alignSelf: "center", backgroundColor: colors.surface, borderRadius: radius.lg, padding: spacing.md, gap: 6, width: "100%" },
  infoCard: { borderWidth: 2, borderColor: colors.gold, gap: spacing.sm },
  infoTitle: { color: colors.gold, fontWeight: "900", fontSize: 18, textAlign: "center" },
  payRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  payName: { flex: 1, color: colors.onSurface, fontSize: 14 },
  payVal: { color: colors.gold, fontWeight: "900", fontSize: 15 },
  histRow: { flexDirection: "row", justifyContent: "space-between", paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: colors.border },
  histText: { color: colors.onSurface, fontSize: 13 },
  megaBackdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.xl, overflow: "hidden" },
  megaBox: { alignItems: "center", gap: spacing.sm, padding: spacing.xl },
  megaStrip: { borderRadius: radius.md, borderWidth: 3, borderColor: colors.slotGoldLight, paddingHorizontal: spacing.xxl, paddingVertical: spacing.sm, minWidth: 240, alignItems: "center" },
  megaWin: { color: colors.gold, fontSize: 46, fontWeight: "900", fontVariant: ["tabular-nums"], textShadowColor: colors.arcadeOrange, textShadowRadius: 14 },
  megaHint: { color: colors.onSurfaceTertiary, fontSize: 13 },
});
