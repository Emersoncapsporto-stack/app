import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import React, { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, {
  Easing, cancelAnimation, useAnimatedStyle, useSharedValue, withRepeat, withSequence, withSpring, withTiming,
} from "react-native-reanimated";

import { fmt } from "@/src/api";
import { Icon } from "@/src/components/ui";
import { colors, radius } from "@/src/theme";

export type SlotTheme = {
  id: string; title: string; mascot: string; top: string; bottom: string; cell: string; accent: string;
  /** symbol ids in paytable order (first = wild) */
  emoji: Record<string, string>; featureText: (f: any) => string;
  art: { mascot: any; bg: any; sym: Record<string, any> };
};

// original illustrated art generated for this app (backend/scripts/gen_slot_art.py)
const TIGER_ART = {
  mascot: require("../../assets/slots/tiger_mascot.png"), bg: require("../../assets/slots/tiger_bg.jpg"),
  sym: {
    tiger: require("../../assets/slots/tiger_wild.png"), gold: require("../../assets/slots/tiger_gold.png"),
    bag: require("../../assets/slots/tiger_bag.png"), envelope: require("../../assets/slots/tiger_envelope.png"),
    fireworks: require("../../assets/slots/tiger_fireworks.png"), orange: require("../../assets/slots/tiger_orange.png"),
    coin: require("../../assets/slots/tiger_coin.png"),
  },
};
const DRAGON_ART = {
  mascot: require("../../assets/slots/dragon_mascot.png"), bg: require("../../assets/slots/dragon_bg.jpg"),
  sym: {
    dragon: require("../../assets/slots/dragon_wild.png"), crown: require("../../assets/slots/dragon_crown.png"),
    lantern: require("../../assets/slots/dragon_lantern.png"), koi: require("../../assets/slots/dragon_koi.png"),
    bell: require("../../assets/slots/dragon_bell.png"), cherry: require("../../assets/slots/dragon_cherry.png"),
    clover: require("../../assets/slots/dragon_clover.png"),
  },
};

export const SLOT_THEMES: Record<string, SlotTheme> = {
  tiger: {
    id: "tiger", title: "TIGRE DA SORTE", mascot: "🐯", top: colors.slotTop, bottom: colors.slotBottom, cell: colors.slotCell, accent: colors.arcadeOrange,
    emoji: { tiger: "🐯", gold: "🥇", bag: "💰", envelope: "🧧", fireworks: "🎆", orange: "🍊", coin: "🪙", blank: "" },
    featureText: () => "TIGRE SOLTOU A CARTA!", art: TIGER_ART,
  },
  dragon: {
    id: "dragon", title: "DRAGÃO DOURADO", mascot: "🐲", top: colors.dragonTop, bottom: colors.dragonBottom, cell: colors.dragonCell, accent: colors.dragonAccent,
    emoji: { dragon: "🐉", crown: "👑", lantern: "🏮", koi: "🐠", bell: "🔔", cherry: "🍒", clover: "🍀", blank: "" },
    featureText: (f) => `DRAGÃO MULTIPLICOU ${f?.mult ?? ""}x!`, art: DRAGON_ART,
  },
};

export function SlotSymbol({ theme, id, size = 40 }: { theme: SlotTheme; id: string; size?: number }) {
  const src = theme.art.sym[id];
  if (!src) return <View style={{ width: size, height: size }} />;
  return <Image source={src} style={{ width: size, height: size }} contentFit="contain" transition={0} cachePolicy="memory" />;
}

/** big illustrated mascot: gentle float while idle, jumps on wins */
export function Mascot({ theme, height, celebrate }: { theme: SlotTheme; height: number; celebrate: number }) {
  const y = useSharedValue(0);
  const s = useSharedValue(1);
  useEffect(() => {
    y.value = withRepeat(withSequence(withTiming(-6, { duration: 1400, easing: Easing.inOut(Easing.quad) }), withTiming(0, { duration: 1400, easing: Easing.inOut(Easing.quad) })), -1);
  }, [y]);
  useEffect(() => {
    if (!celebrate) return;
    s.value = withSequence(withSpring(1.14, { damping: 5, stiffness: 220 }), withTiming(1.0, { duration: 260 }),
      withSpring(1.08, { damping: 6 }), withTiming(1, { duration: 300 }));
  }, [celebrate, s]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }, { scale: s.value }] }));
  return (
    <Animated.View style={st} testID="slot-mascot">
      <Image source={theme.art.mascot} style={{ width: height, height }} contentFit="contain" />
    </Animated.View>
  );
}

/** value rolling up 0 -> value */
export function RollUp({ value, style, prefix = "+", testID }: { value: number; style: any; prefix?: string; testID?: string }) {
  const [v, setV] = useState(0);
  useEffect(() => {
    const t0 = Date.now();
    const dur = Math.min(2200, 500 + value * 8);
    const id = setInterval(() => {
      const k = Math.min(1, (Date.now() - t0) / dur);
      setV(Math.round(value * (1 - Math.pow(1 - k, 3))));
      if (k >= 1) clearInterval(id);
    }, 40);
    return () => clearInterval(id);
  }, [value]);
  return <Text style={style} testID={testID}>{prefix}{fmt(v)}</Text>;
}

/** slowly rotating sun rays (behind mascot / win overlay) */
export function Rays({ size, fast }: { size: number; fast?: boolean }) {
  const r = useSharedValue(0);
  useEffect(() => {
    r.value = 0;
    r.value = withRepeat(withTiming(360, { duration: fast ? 6000 : 18000, easing: Easing.linear }), -1);
    return () => cancelAnimation(r);
  }, [fast, r]);
  const st = useAnimatedStyle(() => ({ transform: [{ rotate: `${r.value}deg` }] }));
  return (
    <Animated.View pointerEvents="none" style={[{ position: "absolute", width: size, height: size, alignItems: "center", justifyContent: "center" }, st]}>
      {Array.from({ length: 12 }, (_, i) => (
        <View key={i} style={[styles.ray, { width: size * 0.14, height: size, transform: [{ rotate: `${i * 15}deg` }] }]} />
      ))}
    </Animated.View>
  );
}

/** blinking marquee bulbs around the cabinet */
export function Bulbs({ count, active, accent }: { count: number; active: boolean; accent: string }) {
  const [t, setT] = useState(0);
  useEffect(() => {
    const id = setInterval(() => setT((x) => x + 1), active ? 160 : 520);
    return () => clearInterval(id);
  }, [active]);
  return (
    <View style={styles.bulbs} pointerEvents="none">
      {Array.from({ length: count }, (_, i) => {
        const on = active ? (i + t) % 3 === 0 : (i + t) % 2 === 0;
        return <View key={i} style={[styles.bulb, on ? { backgroundColor: colors.slotGoldLight, shadowColor: accent, shadowOpacity: 1, shadowRadius: 6 } : { backgroundColor: colors.slotGoldDark }]} />;
      })}
    </View>
  );
}

/** one reel column: strip scrolls while spinning, bounces when it lands */
export function Reel({ theme, syms, spinning, cell, winSet, dimOthers, col, locked }: {
  theme: SlotTheme; syms: string[]; spinning: boolean; cell: number; winSet: Set<number>; dimOthers: boolean; col: number; locked: boolean;
}) {
  const y = useSharedValue(0);
  useEffect(() => {
    if (spinning) {
      y.value = -cell;
      y.value = withRepeat(withTiming(0, { duration: 110, easing: Easing.linear }), -1);
    } else {
      cancelAnimation(y);
      y.value = -cell * 0.35;
      y.value = withSpring(0, { damping: 9, stiffness: 260, mass: 0.6 });
    }
  }, [spinning, cell, y]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }] }));
  const strip = spinning ? [syms[2], ...syms] : syms;
  return (
    <View style={[styles.reel, { height: cell * 3 + 8, width: cell }]}>
      <Animated.View style={[{ marginTop: spinning ? -cell : 0 }, st]}>
        {strip.map((s, k) => {
          const row = spinning ? k - 1 : k;
          const idx = row * 3 + col;
          return (
            <Tile key={`${k}`} theme={theme} id={s} cell={cell} win={!spinning && winSet.has(idx)}
              dim={!spinning && dimOthers && !winSet.has(idx)} blur={spinning} locked={locked && s !== "blank"} testID={row >= 0 ? `slot-cell-${idx}` : undefined} />
          );
        })}
      </Animated.View>
      <LinearGradient pointerEvents="none" colors={[colors.slotDim, "transparent", "transparent", colors.slotDim]} locations={[0, 0.16, 0.84, 1]} style={StyleSheet.absoluteFill} />
    </View>
  );
}

function Tile({ theme, id, cell, win, dim, blur, locked, testID }: {
  theme: SlotTheme; id: string; cell: number; win: boolean; dim: boolean; blur: boolean; locked: boolean; testID?: string;
}) {
  const p = useSharedValue(1);
  useEffect(() => {
    p.value = win ? withRepeat(withSequence(withTiming(1.14, { duration: 240 }), withTiming(0.98, { duration: 240 })), -1) : withTiming(1);
  }, [win, p]);
  const st = useAnimatedStyle(() => ({ transform: [{ scale: p.value }, { rotate: `${(p.value - 1) * 40}deg` }] }));
  const wild = id === Object.keys(theme.emoji)[0];
  return (
    <View testID={testID} style={{ width: cell, height: cell, padding: 3, opacity: dim ? 0.32 : 1 }}>
      <LinearGradient colors={wild ? [colors.slotGoldLight, colors.gold, colors.slotGoldDark] : [colors.slotTileTop, theme.cell, colors.slotTileBottom]}
        style={[styles.tile, win && { borderColor: colors.slotGoldLight, borderWidth: 3, shadowColor: colors.gold, shadowOpacity: 1, shadowRadius: 16, elevation: 10 }, locked && { borderColor: theme.accent }]}>
        <View style={styles.shine} />
        <Animated.View style={[{ opacity: blur ? 0.7 : 1, transform: [{ scaleY: blur ? 1.12 : 1 }] }]}>
          <Animated.View style={st}>
            <SlotSymbol theme={theme} id={id} size={cell * (wild ? 0.84 : 0.8)} />
          </Animated.View>
        </Animated.View>
        {wild && !blur ? <View style={styles.wildPlate}><Text style={styles.wildTag}>WILD</Text></View> : null}
      </LinearGradient>
    </View>
  );
}

const COIN = require("../../assets/slots/tiger_coin.png");

function Coin({ i, h }: { i: number; h: number }) {
  const y = useSharedValue(-80);
  const r = useSharedValue(0);
  useEffect(() => {
    const d = 1100 + (i % 6) * 160;
    y.value = withRepeat(withSequence(withTiming(-80, { duration: (i % 7) * 90 }), withTiming(h + 40, { duration: d, easing: Easing.in(Easing.quad) })), -1);
    r.value = withRepeat(withTiming(720, { duration: d, easing: Easing.linear }), -1);
  }, [y, r, i, h]);
  const st = useAnimatedStyle(() => ({ transform: [{ translateY: y.value }, { rotateY: `${r.value}deg` }] }));
  const sz = 26 + (i % 3) * 10;
  return (
    <Animated.View style={[styles.coin, { left: `${(i * 37) % 94}%` }, st]}>
      <Image source={COIN} style={{ width: sz, height: sz, opacity: i % 4 ? 1 : 0.75 }} contentFit="contain" />
    </Animated.View>
  );
}

export function CoinShower({ count = 26, h = 800 }: { count?: number; h?: number }) {
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      {Array.from({ length: count }, (_, i) => <Coin key={i} i={i} h={h} />)}
    </View>
  );
}

export function tierOf(win: number, bet: number, full: boolean) {
  if (full || win >= bet * 50) return { label: "SUPER GANHO!", level: 3 };
  if (win >= bet * 25) return { label: "MEGA GANHO!", level: 2 };
  if (win >= bet * 10) return { label: "GRANDE GANHO!", level: 1 };
  return null;
}

/** pulsing big-win title */
export function WinTitle({ text, testID }: { text: string; testID?: string }) {
  const s = useSharedValue(0.3);
  useEffect(() => {
    s.value = withSequence(withSpring(1.15, { damping: 6 }), withRepeat(withSequence(withTiming(1.05, { duration: 380 }), withTiming(0.95, { duration: 380 })), -1));
  }, [s]);
  const st = useAnimatedStyle(() => ({ transform: [{ scale: s.value }] }));
  return <Animated.Text testID={testID} numberOfLines={1} adjustsFontSizeToFit style={[styles.winTitle, st]}>{text}</Animated.Text>;
}

/** spin button with idle glow pulse and spinning icon */
export function SpinGlyph({ spinning, auto }: { spinning: boolean; auto: number }) {
  const r = useSharedValue(0);
  useEffect(() => {
    if (spinning) r.value = withRepeat(withTiming(r.value + 360, { duration: 600, easing: Easing.linear }), -1);
    else { cancelAnimation(r); r.value = 0; }
  }, [spinning, r]);
  const st = useAnimatedStyle(() => ({ transform: [{ rotate: `${r.value}deg` }] }));
  if (auto) return (<><Icon name="stop" size={34} color={colors.onSurfaceInverse} /><Text style={styles.spinSmall}>{auto}</Text></>);
  return <Animated.View style={st}><Icon name="sync" size={46} color={colors.onSurfaceInverse} /></Animated.View>;
}

export function GlowRing({ size, on }: { size: number; on: boolean }) {
  const s = useSharedValue(1);
  useEffect(() => {
    s.value = on ? withRepeat(withSequence(withTiming(1.12, { duration: 700 }), withTiming(1, { duration: 700 })), -1) : withTiming(1);
  }, [on, s]);
  const st = useAnimatedStyle(() => ({ transform: [{ scale: s.value }], opacity: 2 - s.value * 1.4 }));
  return <Animated.View pointerEvents="none" style={[{ position: "absolute", width: size, height: size, borderRadius: size / 2, borderWidth: 4, borderColor: colors.gold }, st]} />;
}

const styles = StyleSheet.create({
  ray: { position: "absolute", backgroundColor: colors.slotRay, borderRadius: radius.pill },
  bulbs: { flexDirection: "row", justifyContent: "space-between", paddingHorizontal: 10, height: 12, alignItems: "center" },
  bulb: { width: 8, height: 8, borderRadius: 4 },
  reel: { overflow: "hidden", borderRadius: radius.md, paddingVertical: 4 },
  tile: { flex: 1, borderRadius: 14, alignItems: "center", justifyContent: "center", borderWidth: 1.5, borderColor: colors.slotShine, overflow: "hidden" },
  shine: { position: "absolute", top: 0, left: 0, right: 0, height: "42%", backgroundColor: colors.slotShine, opacity: 0.35, borderBottomLeftRadius: 30, borderBottomRightRadius: 30 },
  wildPlate: { position: "absolute", bottom: 3, backgroundColor: colors.arcadeRedDark, borderRadius: radius.pill, paddingHorizontal: 8, borderWidth: 1.5, borderColor: colors.slotGoldLight },
  wildTag: { fontSize: 10, fontWeight: "900", color: colors.slotGoldLight, letterSpacing: 1.5 },
  coin: { position: "absolute", top: 0 },
  winTitle: { color: colors.gold, fontSize: 30, marginVertical: 8, fontWeight: "900", textAlign: "center", letterSpacing: 1, textShadowColor: colors.arcadeOrange, textShadowRadius: 16, textShadowOffset: { width: 0, height: 0 } },
  spinSmall: { color: colors.onSurfaceInverse, fontWeight: "900", fontSize: 13 },
});
