import Animated, { ZoomIn } from "react-native-reanimated";
import React, { useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { soundSettings } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";
import { Icon, tap } from "./ui";

const TRICK_NAMES = ["PRIMEIRA", "SEGUNDA", "TERCEIRA"];

type Props = { st: any; myTeam: number; four: boolean };

/** Truco top HUD: team scores, trick indicators, goal banner, hand value pips and mute toggle. */
export function TrucoHud({ st, myTeam, four }: Props) {
  const [sfx, setSfx] = useState(soundSettings.get().sfxOn);
  const ladder: number[] = st.variant === "mineiro" ? [2, 4, 6, 10, 12] : [1, 3, 6, 9, 12];
  const tricks: number[] = st.tricks ?? [];
  const current = Math.min(tricks.length, 2);
  return (
    <View style={styles.bar} testID="truco-scoreboard">
      <View style={[styles.team, { backgroundColor: colors.teamBlue, borderColor: colors.neonCyan }]}>
        <Text style={styles.teamLabel}>{four ? "NÓS" : "VOCÊ"}</Text>
        <Animated.Text key={`us-${st.scores[myTeam]}`} entering={ZoomIn.springify().damping(7)} style={styles.score} testID="truco-score-us">{st.scores[myTeam]}</Animated.Text>
      </View>

      <View style={styles.center}>
        <View style={styles.tricksRow}>
          {TRICK_NAMES.map((t, i) => {
            const w = tricks[i];
            const bg = w === undefined ? colors.hudNavyBorder : w === -1 ? colors.muted : w === myTeam ? colors.teamBlue : colors.teamRed;
            return (
              <View key={t} style={[styles.trick, { backgroundColor: bg }, i === current && st.phase === "playing" && styles.trickNow]} testID={`truco-trick-${i}`}>
                <Text style={styles.trickText}>{w === -1 ? "EMPATE" : t}</Text>
              </View>
            );
          })}
        </View>
        <View style={[styles.banner, st.locked && { borderColor: colors.gold }]}>
          <Text style={[styles.bannerText, st.locked && { color: colors.gold }]} numberOfLines={1} adjustsFontSizeToFit testID="truco-goal">
            {st.locked && st.phase !== "game_over"
              ? (st.scores?.[0] === st.scores?.[1] ? "MÃO DE FERRO" : st.variant === "mineiro" ? "MÃO DE DEZ" : "MÃO DE ONZE")
              : "CONSIGA 12 PONTOS PARA GANHAR"}
          </Text>
        </View>
        <View style={styles.pips} testID="truco-hand-value">
          {ladder.map((v) => (
            <View key={v} style={[styles.pip, v === st.value && styles.pipOn, v < st.value && styles.pipPast]}>
              <Text style={[styles.pipText, v === st.value && { color: colors.onSurfaceInverse }]}>{v}</Text>
            </View>
          ))}
        </View>
      </View>

      <View style={[styles.team, { backgroundColor: colors.teamRed, borderColor: colors.arcadeOrange }]}>
        <Text style={styles.teamLabel}>{four ? "ELES" : "RIVAL"}</Text>
        <Animated.Text key={`them-${st.scores[1 - myTeam]}`} entering={ZoomIn.springify().damping(7)} style={styles.score} testID="truco-score-them">{st.scores[1 - myTeam]}</Animated.Text>
      </View>
      <Pressable testID="truco-sound-toggle" accessibilityLabel={sfx ? "Desligar sons" : "Ligar sons"} hitSlop={10} style={styles.mute}
        onPress={() => { tap(); soundSettings.setSfx(!sfx); setSfx(!sfx); }}>
        <Icon name={sfx ? "volume-high" : "volume-off"} size={16} color={sfx ? colors.neonCyan : colors.muted} />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.hudNavy, paddingHorizontal: spacing.sm, paddingVertical: spacing.sm,
    borderBottomWidth: 2, borderBottomColor: colors.hudNavyBorder },
  team: { width: 64, borderRadius: radius.md, alignItems: "center", paddingVertical: 2, borderWidth: 2 },
  teamLabel: { color: colors.onError, fontWeight: "900", fontSize: 10, letterSpacing: 1 },
  score: { color: colors.onError, fontSize: 32, fontWeight: "900", lineHeight: 36, fontVariant: ["tabular-nums"], textShadowColor: "rgba(0,0,0,0.35)", textShadowRadius: 3 },
  center: { flex: 1, alignItems: "center", gap: 3 },
  tricksRow: { flexDirection: "row", gap: 3 },
  trick: { paddingHorizontal: 5, paddingVertical: 1, borderRadius: radius.sm },
  trickNow: { borderWidth: 1, borderColor: colors.neonCyan },
  trickText: { color: colors.onSurface, fontSize: 8, fontWeight: "900", letterSpacing: 0.5 },
  banner: { borderWidth: 1, borderColor: colors.neonCyanSoft, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 1, alignSelf: "stretch" },
  bannerText: { color: colors.neonCyan, fontSize: 9, fontWeight: "900", letterSpacing: 0.8, textAlign: "center" },
  pips: { flexDirection: "row", gap: 4 },
  pip: { width: 22, height: 18, borderRadius: 9, backgroundColor: colors.hudNavyBorder, alignItems: "center", justifyContent: "center" },
  pipPast: { backgroundColor: colors.teamBlueDark },
  pipOn: { backgroundColor: colors.gold, transform: [{ scale: 1.15 }] },
  pipText: { color: colors.onSurfaceTertiary, fontSize: 10, fontWeight: "900" },
  mute: { position: "absolute", bottom: -50, right: 4, width: 44, height: 44, alignItems: "center", justifyContent: "center", borderRadius: 12, backgroundColor: colors.glass },
});
