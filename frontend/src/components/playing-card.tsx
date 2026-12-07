import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius } from "@/src/theme";

const SUIT: Record<string, string> = { C: "♣", D: "♦", H: "♥", S: "♠" };
const SIZES = {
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
  onPress?: () => void;
  testID?: string;
};

export function PlayingCard({ card, size = "md", faceDown, highlight, dim, onPress, testID }: Props) {
  const d = SIZES[size];
  const box = { width: d.w, height: d.h };
  if (faceDown || !card) {
    return (
      <View testID={testID} style={[styles.card, styles.back, box]}>
        <View style={styles.backInner} />
      </View>
    );
  }
  const suit = card.slice(-1).toUpperCase();
  let rank = card.slice(0, -1);
  if (rank === "T") rank = "10";
  const red = suit === "H" || suit === "D";
  const fg = red ? colors.cardRed : colors.cardBlack;
  const body = (
    <View style={[styles.card, styles.front, box, highlight && styles.highlight, dim && styles.dim]}>
      <Text style={[styles.rank, { color: fg, fontSize: d.f }]}>{rank}</Text>
      <Text style={[styles.suit, { color: fg, fontSize: d.s }]}>{SUIT[suit]}</Text>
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
  rank: { fontWeight: "800" },
  suit: { alignSelf: "flex-end" },
  highlight: { borderColor: colors.brand, borderWidth: 2 },
  dim: { opacity: 0.45 },
});
