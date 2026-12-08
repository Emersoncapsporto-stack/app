import { Image } from "expo-image";
import React, { useEffect, useMemo } from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, { Easing, useAnimatedStyle, useSharedValue, withDelay, withSequence, withSpring, withTiming, ZoomIn } from "react-native-reanimated";

import { colors } from "@/src/theme";

const MASCOT = require("../../assets/images/mascot.png");

export type Callout = { id: string; text: string; who?: string; tone: "gold" | "blue" | "red" | "green" };

function Particle({ i, tone }: { i: number; tone: Callout["tone"] }) {
  const angle = (i / 14) * Math.PI * 2;
  const dist = 90 + (i % 3) * 30;
  const p = useSharedValue(0);
  useEffect(() => { p.value = withTiming(1, { duration: 700 + (i % 4) * 90, easing: Easing.out(Easing.cubic) }); }, [p, i]);
  const st = useAnimatedStyle(() => ({
    opacity: 1 - p.value,
    transform: [{ translateX: Math.cos(angle) * dist * p.value }, { translateY: Math.sin(angle) * dist * p.value }, { scale: 1 - p.value * 0.6 }],
  }));
  const color = i % 2 ? colors.neonCyan : tone === "red" ? colors.arcadeRed : colors.gold;
  return <Animated.View style={[styles.particle, { backgroundColor: color, width: 6 + (i % 3) * 3, height: 6 + (i % 3) * 3 }, st]} />;
}

/** Punchy centre-screen callout (TRUCO / SEIS / CORREU ...) with light particles and mascot; parent dismisses it. */
export function TrucoCallout({ c }: { c: Callout }) {
  const s = useSharedValue(0.3);
  const rot = useSharedValue(-8);
  useEffect(() => {
    s.value = withSequence(withSpring(1.15, { damping: 6, stiffness: 260 }), withSpring(1), withDelay(950, withTiming(0.6, { duration: 200 })));
    rot.value = withSequence(withSpring(4, { damping: 5 }), withSpring(-2));
  }, [s, rot]);
  const textSt = useAnimatedStyle(() => ({ transform: [{ scale: s.value }, { rotate: `${rot.value}deg` }] }));
  const parts = useMemo(() => Array.from({ length: 14 }), []);
  const main = c.tone === "red" ? colors.arcadeRed : c.tone === "blue" ? colors.neonCyan : c.tone === "green" ? colors.success : colors.gold;
  // mascot punchy bounce + shake
  const shake = useSharedValue(0);
  useEffect(() => { shake.value = withSequence(withTiming(-10, { duration: 60 }), withTiming(10, { duration: 60 }), withTiming(-6, { duration: 60 }), withTiming(6, { duration: 60 }), withTiming(0, { duration: 60 })); }, [shake]);
  const mascotSt = useAnimatedStyle(() => ({ transform: [{ rotate: `${shake.value}deg` }, { translateX: shake.value / 2 }] }));
  return (
    <View style={styles.root} pointerEvents="none" testID="truco-call-popup">
      <View style={styles.burst}>{parts.map((_, i) => <Particle key={i} i={i} tone={c.tone} />)}</View>
      <Animated.View entering={ZoomIn.springify().damping(9)} style={styles.badge}>
        <Animated.View style={mascotSt}>
          <Image source={MASCOT} style={[styles.mascot, c.tone === "red" && { opacity: 0.85 }]} contentFit="contain" />
        </Animated.View>
      </Animated.View>
      <Animated.View style={[styles.textBox, { borderColor: main }, textSt]}>
        <Text style={[styles.word, { color: main }]} numberOfLines={2} adjustsFontSizeToFit testID="truco-call-word">{c.text}</Text>
        {c.who ? <Text style={styles.who} numberOfLines={1}>{c.who}</Text> : null}
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { ...StyleSheet.absoluteFillObject, alignItems: "center", justifyContent: "center", zIndex: 20 },
  burst: { position: "absolute", alignItems: "center", justifyContent: "center" },
  particle: { position: "absolute", borderRadius: 8 },
  badge: { width: 104, height: 92, borderRadius: 52, marginBottom: -18, zIndex: 2, alignItems: "center", justifyContent: "center" },
  mascot: { width: 104, height: 92 },
  textBox: { backgroundColor: colors.glass, borderWidth: 3, borderRadius: 18, paddingHorizontal: 18, paddingTop: 14, paddingBottom: 8, alignItems: "center", maxWidth: 320 },
  word: { fontSize: 38, fontWeight: "900", fontStyle: "italic", letterSpacing: 1.5, textAlign: "center",
    textShadowColor: colors.cardBlack, textShadowOffset: { width: 3, height: 3 }, textShadowRadius: 0 },
  who: { color: colors.onSurface, fontWeight: "800", fontSize: 13, marginTop: 2 },
});
