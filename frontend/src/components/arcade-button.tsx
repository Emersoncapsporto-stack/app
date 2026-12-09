import { LinearGradient } from "expo-linear-gradient";
import React from "react";
import { Pressable, StyleSheet, Text, ViewStyle } from "react-native";

import { colors, radius } from "@/src/theme";
import { tap } from "./ui";

const TONES = {
  gold: [colors.gold, colors.arcadeOrange],
  green: [colors.arcadeGreen, colors.arcadeGreenDark],
  red: [colors.arcadeRed, colors.arcadeRedDark],
  purple: [colors.arcadePurple, colors.arcadePurpleDark],
  blue: [colors.teamBlue, colors.teamBlueDark],
} as const;

type Props = { label: string; sub?: string; tone: keyof typeof TONES; onPress: () => void; disabled?: boolean; testID: string; style?: ViewStyle; active?: boolean; compact?: boolean };

/** Glossy arcade-style game button (gradient body, highlight strip, chunky label). */
export function ArcadeButton({ label, sub, tone, onPress, disabled, testID, style, active, compact }: Props) {
  const dark = tone === "gold";
  return (
    <Pressable testID={testID} disabled={disabled} onPress={() => { tap(); onPress(); }}
      style={({ pressed }) => [styles.wrap, { opacity: disabled ? 0.4 : 1, transform: [{ scale: pressed ? 0.95 : 1 }] }, active && styles.active, style]}>
      <LinearGradient colors={TONES[tone] as unknown as [string, string]} style={[styles.body, compact && { minHeight: 44 }]}>
        <LinearGradient colors={["rgba(255,255,255,0.45)", "rgba(255,255,255,0)"]} style={styles.gloss} />
        <Text style={[styles.label, { color: dark ? colors.onSurfaceInverse : colors.onError }, label.length > 8 && { fontSize: label.length > 11 ? 12 : 14, letterSpacing: 0 }]} numberOfLines={1} adjustsFontSizeToFit minimumFontScale={0.6}>{label}</Text>
        {sub ? <Text style={[styles.sub, { color: dark ? colors.onSurfaceInverse : colors.onError }]} numberOfLines={1}>{sub}</Text> : null}
      </LinearGradient>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, borderRadius: radius.md, borderWidth: 2, borderColor: "rgba(255,255,255,0.7)", overflow: "hidden",
    shadowColor: "#000", shadowOpacity: 0.5, shadowRadius: 6, shadowOffset: { width: 0, height: 4 }, elevation: 6 },
  active: { borderColor: colors.gold, borderWidth: 3 },
  body: { minHeight: 54, alignItems: "center", justifyContent: "center", paddingHorizontal: 6 },
  gloss: { position: "absolute", top: 0, left: 0, right: 0, height: "50%" },
  label: { fontSize: 17, fontWeight: "900", letterSpacing: 1, textShadowColor: "rgba(0,0,0,0.25)", textShadowRadius: 2 },
  sub: { fontSize: 11, fontWeight: "900", marginTop: -1, fontVariant: ["tabular-nums"] },
});
