import { Image } from "expo-image";
import React, { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing } from "@/src/theme";

export const WALLPAPER = require("@/assets/wallpaper.jpg");

const TIPS = ["Embaralhando as cartas...", "Arrumando as fichas na mesa...", "Chamando o crupiê...", "Preparando o truco..."];
const BLOCKS = 14;

/** Wallpaper background with a dark veil so text stays readable. */
export function Wallpaper({ dim = 0.55 }: { dim?: number }) {
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none">
      <Image source={WALLPAPER} style={StyleSheet.absoluteFill} contentFit="cover" cachePolicy="memory-disk" />
      <View style={[StyleSheet.absoluteFill, { backgroundColor: colors.navyBottom, opacity: dim }]} />
    </View>
  );
}

/** App loading screen: wallpaper, T&P logo, block progress bar and a phrase in Portuguese. */
export function LoadingScreen() {
  const [n, setN] = useState(1);
  useEffect(() => {
    const t = setInterval(() => setN((x) => (x >= BLOCKS ? 1 : x + 1)), 110);
    return () => clearInterval(t);
  }, []);
  return (
    <View style={styles.root} testID="auth-loading">
      <Wallpaper dim={0.6} />
      <View style={styles.logo}>
        <Text style={styles.logoSuits}>♠ ♥</Text>
        <Text style={styles.logoText}>T{"&"}P</Text>
      </View>
      <View style={styles.bar} testID="loading-bar">
        {Array.from({ length: BLOCKS }, (_, i) => <View key={i} style={[styles.block, i < n && styles.blockOn]} />)}
      </View>
      <Text style={styles.tip}>{TIPS[Math.floor(n / 4) % TIPS.length]}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, alignItems: "center", justifyContent: "center", gap: spacing.md, backgroundColor: colors.surface },
  logo: { width: 96, height: 96, borderRadius: 48, borderWidth: 3, borderColor: colors.gold, backgroundColor: colors.hudNavy, alignItems: "center", justifyContent: "center" },
  logoSuits: { color: colors.gold, fontSize: 16, fontWeight: "900" },
  logoText: { color: colors.gold, fontSize: 30, fontWeight: "900", letterSpacing: 1 },
  bar: { flexDirection: "row", gap: 4, padding: 4, borderRadius: radius.sm, borderWidth: 1, borderColor: colors.gold },
  block: { width: 14, height: 14, borderRadius: 2, backgroundColor: colors.glass },
  blockOn: { backgroundColor: colors.gold },
  tip: { color: colors.onSurface, fontSize: 14, fontWeight: "700" },
});
