import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius } from "@/src/theme";

const SUIT: Record<string, string> = { C: "♣", D: "♦", H: "♥", S: "♠" };
// classic court-card emblem in the centre of J / Q / K
const COURT: Record<string, string> = { J: "♞", Q: "♛", K: "♚" };
const SIZES = {
  xs: { w: 24, h: 34, f: 10, s: 10 },
  opp: { w: 20, h: 28, f: 9, s: 9 },
  board: { w: 56, h: 80, f: 24, s: 34 },
  hole: { w: 52, h: 74, f: 22, s: 30 },
  sm: { w: 34, h: 48, f: 13, s: 14 },
  md: { w: 50, h: 72, f: 18, s: 20 },
  lg: { w: 68, h: 98, f: 24, s: 28 },
};

type Props = {
  card?: string | null;
  size?: keyof typeof SIZES;
  faceDown?: boolean;
  highlight?: boolean;
  dim?: boolean;
  /** blue geometric back (Truco table) instead of the default red one */
  blueBack?: boolean;
  /** manilha: golden border + spark */
  manilha?: boolean;
  onPress?: () => void;
  testID?: string;
};

export function PlayingCard({ card, size = "md", faceDown, highlight, dim, blueBack, manilha, onPress, testID }: Props) {
  const d = SIZES[size];
  const box = { width: d.w, height: d.h };
  if (faceDown || !card) {
    return (
      <View testID={testID} style={[styles.card, styles.back, box, blueBack && styles.blueBack]}>
        <View style={[styles.backInner, blueBack && styles.blueInner]}>
          {blueBack ? (
            <View style={styles.pattern}>
              {Array.from({ length: 9 }).map((_, i) => <View key={i} style={[styles.diamond, { width: d.w / 5, height: d.w / 5 }]} />)}
            </View>
          ) : null}
        </View>
      </View>
    );
  }
  const suit = card.slice(-1).toUpperCase();
  let rank = card.slice(0, -1);
  if (rank === "T") rank = "10";
  const red = suit === "H" || suit === "D";
  const fg = red ? colors.cardRed : colors.cardBlack;
  const body = (
    <View style={[styles.card, styles.front, box, highlight && styles.highlight, manilha && styles.manilha, dim && styles.dim]}>
      <View style={styles.corner}>
        <Text style={[styles.rank, { color: fg, fontSize: d.f, lineHeight: d.f + 1 }]}>{rank}</Text>
        {d.w >= 40 ? <Text style={[styles.cornerSuit, { color: fg, fontSize: d.f * 0.7, lineHeight: d.f * 0.8 }]}>{SUIT[suit]}</Text> : null}
      </View>
      {COURT[rank] && d.w >= 40 ? (
        <View style={[styles.court, { borderColor: fg }]} pointerEvents="none">
          <Text style={{ color: fg, fontSize: d.s * 1.05, lineHeight: d.s * 1.2 }}>{COURT[rank]}</Text>
        </View>
      ) : null}
      {manilha ? <Text style={[styles.spark, { fontSize: d.s * 0.7 }]} testID={testID ? `${testID}-manilha` : undefined}>✦</Text> : null}
      {d.w >= 50 && !COURT[rank] ? (
        <Text style={[styles.bigSuit, { color: fg, fontSize: d.s * 1.25, lineHeight: d.s * 1.4 }]} pointerEvents="none">{SUIT[suit]}</Text>
      ) : null}
      <Text style={[styles.suit, { color: fg, fontSize: d.w >= 50 ? d.s * 0.55 : d.s }]}>{SUIT[suit]}</Text>
    </View>
  );
  if (!onPress) return <View testID={testID}>{body}</View>;
  return (
    <Pressable testID={testID} onPress={onPress} style={({ pressed }) => [pressed && { transform: [{ translateY: -8 }] }]}>
      {body}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: { borderRadius: radius.sm, overflow: "hidden" },
  front: {
    backgroundColor: colors.cardFront,
    paddingHorizontal: 4,
    paddingVertical: 2,
    justifyContent: "space-between",
    borderWidth: 1,
    borderColor: colors.borderStrong,
  },
  back: { backgroundColor: colors.cardBack, padding: 3, borderWidth: 1, borderColor: colors.cardFront },
  backInner: { flex: 1, borderRadius: 3, borderWidth: 1, borderColor: "rgba(255,255,255,0.35)" },
  rank: { fontWeight: "900", letterSpacing: -1 },
  corner: { alignItems: "center", alignSelf: "flex-start" },
  cornerSuit: { fontWeight: "900" },
  court: { position: "absolute", top: "26%", left: "22%", right: "22%", bottom: "26%", borderWidth: 1, borderRadius: 3, alignItems: "center", justifyContent: "center", opacity: 0.85 },
  suit: { alignSelf: "flex-end" },
  bigSuit: { position: "absolute", left: 0, right: 0, top: "34%", textAlign: "center" },
  highlight: { borderColor: colors.brand, borderWidth: 2 },
  dim: { opacity: 0.45 },
  blueBack: { backgroundColor: colors.cardBackBlue, borderColor: colors.cardFront, borderWidth: 2 },
  blueInner: { borderColor: colors.cardBackBlueLight, alignItems: "center", justifyContent: "center", overflow: "hidden" },
  pattern: { flexDirection: "row", flexWrap: "wrap", width: "100%", justifyContent: "space-around", alignContent: "space-around", height: "100%" },
  diamond: { transform: [{ rotate: "45deg" }], borderWidth: 1, borderColor: colors.cardBackBlueLight, margin: 1 },
  manilha: { borderColor: colors.gold, borderWidth: 3, shadowColor: colors.gold, shadowOpacity: 0.9, shadowRadius: 8, shadowOffset: { width: 0, height: 0 }, elevation: 8 },
  spark: { position: "absolute", top: 2, right: 4, color: colors.gold, textShadowColor: colors.arcadeOrange, textShadowRadius: 4 },
});
