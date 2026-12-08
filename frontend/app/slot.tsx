import { useQuery, useQueryClient } from "@tanstack/react-query";
import { LinearGradient } from "expo-linear-gradient";
import { useRouter } from "expo-router";
import React, { useEffect, useRef, useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import Animated, { BounceIn, useAnimatedStyle, useSharedValue, withRepeat, withSequence, withTiming, ZoomIn } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { ErrorText, Icon, tap } from "@/src/components/ui";
import { fx, initSound, soundSettings } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

const EMOJI: Record<string, string> = {
  tiger: "🐯", bag: "💰", envelope: "🧧", fireworks: "🎆", orange: "🍊", coin: "🪙", blank: "",
};
const ALL = ["tiger", "gold", "bag", "envelope", "fireworks", "orange", "coin"];
const LINES = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 4, 8], [6, 4, 2]];
const AUTO = [0, 10, 25, 50];
const rand = () => Array.from({ length: 9 }, () => ALL[Math.floor(Math.random() * ALL.length)]);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function Symbol({ id, size = 40 }: { id: string; size?: number }) {
  if (id === "gold") return <Icon name="gold" size={size} color={colors.gold} />;
  return <Text style={{ fontSize: size * 0.9, lineHeight: size * 1.1 }}>{EMOJI[id] ?? ""}</Text>;
}

/** win value rolling up 0 -> value */
function RollUp({ value, style, prefix = "+", testID }: { value: number; style: any; prefix?: string; testID?: string }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    const t0 = Date.now();
    const dur = Math.min(1600, 400 + value * 6);
    const id = setInterval(() => {
      const k = Math.min(1, (Date.now() - t0) / dur);
      setV(Math.round(value * (1 - Math.pow(1 - k, 3))));
      if (k >= 1) clearInterval(id);
    }, 40);
    return () => clearInterval(id);
  }, [value]);
  return <Text style={style} testID={testID}>{prefix}{fmt(v)}</Text>;
}

function Cell({ id, win, spinning, locked, testID }: { id: string; win: boolean; spinning: boolean; locked: boolean; testID: string }) {
  const p = useSharedValue(1);
  useEffect(() => {
    p.value = win ? withRepeat(withSequence(withTiming(1.08, { duration: 260 }), withTiming(1, { duration: 260 })), -1) : withTiming(1);
  }, [win, p]);
  const st = useAnimatedStyle(() => ({ transform: [{ scale: p.value }] }));
  return (
    <Animated.View testID={testID} style={[styles.cell, win && styles.cellWin, spinning && styles.cellSpin, locked && styles.cellLocked, st]}>
      <Symbol id={id} />
    </Animated.View>
  );
}

/** glowing payline beams over the grid */
function Beams({ lines, w }: { lines: number[]; w: number }) {
  if (!w) return null;
  const cell = (w - 16 - 16) / 3; // frame padding 8*2, gaps 8*2
  const c = (k: number) => 8 + cell / 2 + k * (cell + 8);
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      {lines.map((li) => {
        const [a, b] = [LINES[li][0], LINES[li][2]];
        const x1 = c(a % 3), y1 = c(Math.floor(a / 3)), x2 = c(b % 3), y2 = c(Math.floor(b / 3));
        const len = Math.hypot(x2 - x1, y2 - y1);
        const ang = Math.atan2(y2 - y1, x2 - x1);
        return (
          <Animated.View key={li} entering={ZoomIn.duration(250)} testID={`slot-beam-${li}`}
            style={[styles.beam, { width: len, left: (x1 + x2) / 2 - len / 2, top: (y1 + y2) / 2 - 3, transform: [{ rotate: `${ang}rad` }] }]} />
        );
      })}
    </View>
  );
}

function Coin({ i }: { i: number }) {
  const y = useSharedValue(-60);
  useEffect(() => {
    y.value = withRepeat(withSequence(withTiming(260 + (i % 4) * 40, { duration: 900 + (i % 5) * 120 }), withTiming(-60, { duration: 0 })), -1);
  }, [y, i]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }, { rotate: `${y.value}deg` }] }));
  return <Animated.Text style={[styles.coin, { left: `${(i * 37) % 92}%` }, st]}>{i % 3 ? "🪙" : "✨"}</Animated.Text>;
}

function Mascot({ excited }: { excited: boolean }) {
  const y = useSharedValue(0);
  useEffect(() => {
    y.value = withRepeat(withSequence(withTiming(excited ? -14 : -6, { duration: excited ? 220 : 900 }), withTiming(0, { duration: excited ? 220 : 900 })), -1);
  }, [excited, y]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }] }));
  return <Animated.Text style={[styles.mascot, st]} testID="slot-mascot">🐯</Animated.Text>;
}

export default function Slot() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { refresh } = useAuth();
  const cfg = useQuery({ queryKey: ["slot-config"], queryFn: () => api<any>("/slot/config") });
  const hist = useQuery({ queryKey: ["slot-history"], queryFn: () => api<any[]>("/slot/history") });
  const [grid, setGrid] = useState<string[]>(["tiger", "gold", "bag", "envelope", "tiger", "fireworks", "orange", "coin", "tiger"]);
  const [stopped, setStopped] = useState([true, true, true]);
  const [bet, setBet] = useState(1);
  const [turbo, setTurbo] = useState(false);
  const [auto, setAuto] = useState(0);
  const [autoLeft, setAutoLeft] = useState(0);
  const [spinning, setSpinning] = useState(false);
  const [res, setRes] = useState<any>(null);
  const [feature, setFeature] = useState<string | null>(null);
  const [mega, setMega] = useState<{ win: number; full: boolean } | null>(null);
  const [frameW, setFrameW] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [balance, setBalance] = useState<number | null>(null);
  const [muted, setMuted] = useState(!soundSettings.get().sfxOn);
  const stopAuto = useRef(false);

  useEffect(() => { initSound(); }, []);
  useEffect(() => { if (cfg.data) { setBalance(cfg.data.balance); if (!cfg.data.bets.includes(bet)) setBet(cfg.data.bets[0] ?? 1); } }, [cfg.data]); // eslint-disable-line react-hooks/exhaustive-deps

  const c = cfg.data;
  const winCells = new Set<number>((res?.wins ?? []).flatMap((w: any) => LINES[w.line]));
  const dailyLeft = res?.daily_left !== undefined ? res.daily_left : c?.daily_left;
  const limitHit = dailyLeft === 0;

  const spinOnce = async (): Promise<any | null> => {
    setErr(null);
    setRes(null);
    setSpinning(true);
    setStopped([false, false, false]);
    const reqP = api<any>("/slot/spin", { body: { bet } });
    // reels animate while the server decides; results are never computed on the client
    const t0 = Date.now();
    const spinMs = turbo ? 450 : 1100;
    let r: any;
    try {
      while (Date.now() - t0 < spinMs) {
        setGrid(rand());
        fx("reelTick");
        await sleep(turbo ? 50 : 80);
      }
      r = await reqP;
    } catch (e: any) {
      setErr(e.message);
      setStopped([true, true, true]);
      setSpinning(false);
      return null;
    }
    const base = r.feature ? r.feature.frames[0] : r.grid;
    for (let col = 0; col < 3; col++) {
      for (let k = 0; k < (turbo ? 2 : 4); k++) {
        setGrid((g) => g.map((s, i) => (i % 3 > col ? rand()[i] : i % 3 === col ? (k === (turbo ? 1 : 3) ? base[i] : rand()[i]) : s)));
        await sleep(turbo ? 40 : 70);
      }
      setStopped((st) => st.map((v, i) => (i <= col ? true : v)));
      fx("reelStop");
    }
    if (r.feature) {
      setFeature(r.feature.symbol);
      fx("alert");
      for (const f of r.feature.frames.slice(1)) {
        await sleep(turbo ? 350 : 700);
        setGrid(f);
        fx("reelStop");
      }
      await sleep(400);
      setFeature(null);
    }
    setGrid(r.grid);
    setRes(r);
    setBalance(r.balance);
    if (r.win > 0 && r.full) { setMega({ win: r.win, full: true }); fx("jackpot"); }
    else if (r.win >= bet * 10) { setMega({ win: r.win, full: false }); fx("bigWin", r.win >= bet * 30 ? 3 : r.win >= bet * 20 ? 2 : 1); }
    else if (r.win > 0) fx("lineWin", Math.min(12, 3 + r.wins.length * 3));
    setSpinning(false);
    return r;
  };

  useEffect(() => {
    if (!mega) return;
    const t = setTimeout(() => setMega(null), mega.full ? 3200 : 2400);
    return () => clearTimeout(t);
  }, [mega]);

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
        await sleep(turbo ? 250 : 600);
      }
      setAutoLeft(0);
    }
    qc.invalidateQueries({ queryKey: ["slot-history"] });
    refresh();
  };

  if (c && !c.enabled) {
    return (
      <View style={[styles.root, { paddingTop: insets.top + spacing.xl, alignItems: "center", padding: spacing.xl, gap: spacing.md }]}>
        <Text style={styles.mascot}>🐯</Text>
        <Text style={styles.title}>Tigre da Sorte desativado</Text>
        <Text style={styles.muted}>O jogo foi desligado temporariamente pela administração.</Text>
        <Pressable testID="slot-back" onPress={() => router.back()} style={styles.betChip}><Text style={styles.betText}>Voltar</Text></Pressable>
      </View>
    );
  }

  return (
    <LinearGradient colors={[colors.slotTop, colors.slotBottom]} style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="slot-back" hitSlop={10} style={styles.iconBtn} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>TIGRE DA SORTE</Text>
        <View style={styles.balance} testID="slot-balance">
          <Icon name="poker-chip" size={16} color={colors.gold} />
          <Text style={styles.balanceText}>{fmt(balance ?? c?.balance)}</Text>
        </View>
        <Pressable testID="slot-mute" hitSlop={10} style={styles.iconBtn}
          onPress={async () => { await soundSettings.setSfx(muted); setMuted(!muted); }}>
          <Icon name={muted ? "volume-off" : "volume-high"} size={22} color={colors.onSurface} />
        </Pressable>
      </View>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl, alignItems: "center" }}>
        <Mascot excited={spinning || !!res?.win} />
        {feature ? (
          <Animated.View entering={ZoomIn} style={styles.featureBanner} testID="slot-feature">
            <Text style={styles.featureText}>TIGRE SOLTOU A CARTA!</Text>
            <Symbol id={feature} size={26} />
          </Animated.View>
        ) : null}
        <View style={styles.frame} testID="slot-grid" onLayout={(e) => setFrameW(e.nativeEvent.layout.width)}>
          {res?.win > 0 && !spinning ? (
            <Animated.View entering={BounceIn} style={styles.ribbon} testID="slot-ribbon" pointerEvents="none">
              <Text style={styles.ribbonLabel}>GANHO</Text>
              <RollUp value={res.win} style={styles.ribbonValue} prefix="" />
            </Animated.View>
          ) : null}
          {[0, 1, 2].map((row) => (
            <View key={row} style={styles.row}>
              {[0, 1, 2].map((col) => {
                const i = row * 3 + col;
                return <Cell key={col} testID={`slot-cell-${i}`} id={grid[i]} win={!spinning && winCells.has(i)} spinning={!stopped[col]}
                  locked={!!feature && grid[i] !== "blank"} />;
              })}
            </View>
          ))}
          {!spinning && res?.wins?.length ? <Beams lines={res.wins.map((w: any) => w.line)} w={frameW} /> : null}
        </View>
        <View style={[styles.winBox, res?.win > 0 && !spinning && styles.winBoxOn]} testID="slot-win">
          {res ? (
            res.win > 0 ? (
              <Animated.View entering={BounceIn} style={{ alignItems: "center" }}>
                <Text style={styles.winLabel}>WIN{res.mult ? ` · ${res.mult}x` : ""}</Text>
                <RollUp value={res.win} style={styles.winText} testID="slot-win-value" />
              </Animated.View>
            ) : <Text style={styles.muted}>Sem prêmio desta vez</Text>
          ) : <Text style={styles.muted}>{spinning ? "Girando..." : "Boa sorte!"}</Text>}
          {res?.capped ? <Text style={styles.capText} testID="slot-capped">Prêmio limitado: {fmt(res.raw_win)} → {fmt(res.win)}</Text> : null}
        </View>
        {limitHit ? (
          <View style={styles.notice} testID="slot-daily-limit">
            <Icon name="information" size={18} color={colors.gold} />
            <Text style={styles.noticeText}>Limite diário de ganhos no Slot atingido por hoje</Text>
          </View>
        ) : c?.daily_win_cap ? (
          <Text style={styles.muted} testID="slot-daily-left">Ganhos hoje: {fmt(res?.won_today ?? c.won_today)} / {fmt(c.daily_win_cap)} fichas</Text>
        ) : null}
        <ErrorText message={err} testID="slot-error" />

        <Text style={styles.label}>Aposta por giro</Text>
        <View style={styles.betRow}>
          {(c?.bets ?? [1]).map((b: number) => (
            <Pressable key={b} testID={`slot-bet-${b}`} disabled={spinning} onPress={() => { tap(); setBet(b); }}
              style={[styles.betChip, bet === b && styles.betOn]}>
              <Text style={[styles.betText, bet === b && { color: colors.onSurfaceInverse }]}>{b}</Text>
            </Pressable>
          ))}
        </View>

        <View style={styles.controls}>
          <Pressable testID="slot-turbo" onPress={() => setTurbo(!turbo)} style={[styles.sideBtn, turbo && styles.sideOn]}>
            <Icon name="lightning-bolt" size={22} color={turbo ? colors.onSurfaceInverse : colors.gold} />
            <Text style={[styles.sideText, turbo && { color: colors.onSurfaceInverse }]}>Turbo</Text>
          </Pressable>
          <Pressable testID="slot-spin" onPress={autoLeft ? () => { stopAuto.current = true; } : spin}
            disabled={(spinning && !autoLeft) || (limitHit && !autoLeft)} style={({ pressed }) => [styles.spin, pressed && { transform: [{ scale: 0.95 }] }, ((spinning && !autoLeft) || limitHit) && { opacity: 0.5 }]}>
            <Icon name={autoLeft ? "stop" : "sync"} size={34} color={colors.onSurfaceInverse} />
            <Text style={styles.spinText}>{autoLeft ? `PARAR (${autoLeft})` : "GIRAR"}</Text>
          </Pressable>
          <Pressable testID="slot-auto" disabled={spinning} onPress={() => setAuto(AUTO[(AUTO.indexOf(auto) + 1) % AUTO.length])} style={[styles.sideBtn, auto > 0 && styles.sideOn]}>
            <Icon name="autorenew" size={22} color={auto ? colors.onSurfaceInverse : colors.gold} />
            <Text style={[styles.sideText, auto > 0 && { color: colors.onSurfaceInverse }]}>{auto ? `Auto ${auto}` : "Auto"}</Text>
          </Pressable>
        </View>
        <Text style={styles.muted}>Auto-giro para em prêmios grandes, saldo baixo ou limite diário.</Text>

        <Text style={styles.label}>Tabela de prêmios (3 na linha × aposta)</Text>
        <View style={styles.payTable}>
          {(c?.symbols ?? []).map((s: any) => (
            <View key={s.id} style={styles.payRow}>
              <Symbol id={s.id} size={22} />
              <Text style={styles.payName}>{s.name}{s.id === "tiger" ? " (coringa)" : ""}</Text>
              <Text style={styles.payVal}>{s.pay}x</Text>
            </View>
          ))}
          <Text style={styles.muted}>5 linhas: 3 horizontais + 2 diagonais · Tela cheia = {c?.full_mult ?? 10}x no prêmio total</Text>
        </View>

        {hist.data?.length ? (
          <>
            <Text style={styles.label}>Últimos giros</Text>
            {hist.data.slice(0, 8).map((h: any, i: number) => (
              <View key={i} style={styles.histRow} testID={`slot-history-${i}`}>
                <Text style={styles.histText}>Aposta {fmt(h.bet)}</Text>
                <Text style={[styles.histText, { color: h.paid ? colors.success : colors.muted }]}>
                  {h.paid ? `+${fmt(h.paid)}` : "0"}{h.capped ? ` (limitado de ${fmt(h.raw_win)})` : ""}{h.full ? " · 10x!" : ""}
                </Text>
              </View>
            ))}
          </>
        ) : null}
      </ScrollView>

      <Modal visible={mega !== null} transparent animationType="fade" onRequestClose={() => setMega(null)}>
        <Pressable style={styles.megaBackdrop} onPress={() => setMega(null)} testID="slot-mega">
          {Array.from({ length: 14 }, (_, i) => <Coin key={i} i={i} />)}
          <Animated.View entering={ZoomIn.springify()} style={styles.megaBox}>
            <Mascot excited />
            <Text style={styles.megaTitle} testID="slot-mega-title">{mega?.full ? "10x MULTIPLICADOR TOTAL!" : "GRANDE GANHO!"}</Text>
            {mega ? <RollUp value={mega.win} style={styles.megaWin} /> : null}
            <Text style={styles.muted}>fichas · toque para continuar</Text>
          </Animated.View>
        </Pressable>
      </Modal>
    </LinearGradient>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1 },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.md, paddingBottom: spacing.sm },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { flex: 1, color: colors.gold, fontSize: 18, fontWeight: "900", letterSpacing: 1 },
  balance: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.glass, borderRadius: radius.pill, paddingHorizontal: spacing.md, height: 32, borderWidth: 1, borderColor: colors.gold },
  balanceText: { color: colors.onSurface, fontWeight: "900", fontVariant: ["tabular-nums"] },
  mascot: { fontSize: 64, textAlign: "center" },
  featureBanner: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.lg, paddingVertical: 6 },
  featureText: { color: colors.arcadeRedDark, fontWeight: "900", fontSize: 15 },
  frame: { padding: spacing.sm, gap: spacing.sm, borderRadius: radius.lg, borderWidth: 4, borderColor: colors.gold, backgroundColor: colors.arcadeRedDark, width: "100%", maxWidth: 340 },
  row: { flexDirection: "row", gap: spacing.sm },
  cell: { flex: 1, aspectRatio: 1, borderRadius: radius.md, backgroundColor: colors.slotCell, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: colors.feltEmeraldDark },
  cellSpin: { opacity: 0.7 },
  cellWin: { borderColor: colors.gold, backgroundColor: colors.feltEmeraldDark, shadowColor: colors.gold, shadowOpacity: 0.9, shadowRadius: 10, shadowOffset: { width: 0, height: 0 }, elevation: 8 },
  cellLocked: { borderColor: colors.gold },
  winBox: { minHeight: 44, alignItems: "center", justifyContent: "center" },
  betRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "center", gap: spacing.sm, alignSelf: "stretch" },
  ribbon: { position: "absolute", top: -22, alignSelf: "center", zIndex: 5, flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.arcadePurple, borderRadius: radius.pill, borderWidth: 3, borderColor: colors.gold, paddingHorizontal: spacing.xl, paddingVertical: 4 },
  ribbonLabel: { color: colors.gold, fontWeight: "900", fontSize: 14, letterSpacing: 2 },
  ribbonValue: { color: colors.onSurface, fontWeight: "900", fontSize: 22, fontVariant: ["tabular-nums"] },
  beam: { position: "absolute", height: 6, borderRadius: 3, backgroundColor: colors.gold, opacity: 0.75, shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 10, shadowOffset: { width: 0, height: 0 } },
  winBoxOn: { borderWidth: 2, borderColor: colors.gold, borderRadius: radius.md, paddingHorizontal: spacing.xl, backgroundColor: colors.glass },
  winLabel: { color: colors.arcadeOrange, fontWeight: "900", fontSize: 12, letterSpacing: 2 },
  coin: { position: "absolute", top: 0, fontSize: 28 },
  winText: { color: colors.gold, fontSize: 28, fontWeight: "900", textShadowColor: colors.arcadeOrange, textShadowRadius: 8 },
  capText: { color: colors.onSurfaceTertiary, fontSize: 12 },
  notice: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.gold, alignSelf: "stretch" },
  noticeText: { flex: 1, color: colors.onSurface, fontWeight: "800", fontSize: 13 },
  muted: { color: colors.onSurfaceTertiary, fontSize: 12, textAlign: "center" },
  label: { color: colors.onSurface, fontWeight: "900", fontSize: 14, alignSelf: "flex-start" },
  betChip: { minWidth: 52, height: 44, borderRadius: radius.pill, borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center", paddingHorizontal: spacing.md, backgroundColor: colors.glass },
  betOn: { backgroundColor: colors.gold },
  betText: { color: colors.gold, fontWeight: "900", fontSize: 16 },
  controls: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", alignSelf: "stretch", gap: spacing.md },
  sideBtn: { width: 76, height: 64, borderRadius: radius.md, borderWidth: 2, borderColor: colors.gold, alignItems: "center", justifyContent: "center", backgroundColor: colors.glass },
  sideOn: { backgroundColor: colors.gold },
  sideText: { color: colors.gold, fontWeight: "800", fontSize: 12 },
  spin: { flex: 1, height: 84, borderRadius: radius.pill, backgroundColor: colors.gold, alignItems: "center", justifyContent: "center", borderWidth: 4, borderColor: colors.arcadeOrange },
  spinText: { color: colors.onSurfaceInverse, fontWeight: "900", fontSize: 18, letterSpacing: 1 },
  payTable: { alignSelf: "stretch", backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.md, gap: 6 },
  payRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  payName: { flex: 1, color: colors.onSurface, fontSize: 13 },
  payVal: { color: colors.gold, fontWeight: "900" },
  histRow: { flexDirection: "row", justifyContent: "space-between", alignSelf: "stretch", paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: colors.border },
  histText: { color: colors.onSurface, fontSize: 13 },
  megaBackdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.xl },
  megaBox: { alignItems: "center", gap: spacing.sm, backgroundColor: colors.arcadeRedDark, borderRadius: radius.lg, borderWidth: 4, borderColor: colors.gold, padding: spacing.xl },
  megaEmoji: { fontSize: 48 },
  megaTitle: { color: colors.gold, fontSize: 24, fontWeight: "900", textAlign: "center" },
  megaWin: { color: colors.onSurface, fontSize: 30, fontWeight: "900" },
});
