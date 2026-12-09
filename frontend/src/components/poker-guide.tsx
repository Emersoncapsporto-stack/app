import React from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { PlayingCard } from "@/src/components/playing-card";
import { Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const RANKS: [string, string, string[]][] = [
  ["Royal flush", "A K Q J 10 do mesmo naipe", ["AS", "KS", "QS", "JS", "TS"]],
  ["Straight flush", "5 em sequência, mesmo naipe", ["9H", "8H", "7H", "6H", "5H"]],
  ["Quadra", "4 cartas iguais", ["QC", "QD", "QH", "QS", "4D"]],
  ["Full house", "Trinca + par", ["KH", "KD", "KC", "7S", "7H"]],
  ["Flush (cor)", "5 do mesmo naipe", ["AD", "JD", "8D", "5D", "2D"]],
  ["Sequência", "5 em sequência", ["TC", "9D", "8S", "7H", "6C"]],
  ["Trinca", "3 cartas iguais", ["7C", "7D", "7S", "KH", "2C"]],
  ["Dois pares", "Dois pares", ["JH", "JS", "4C", "4D", "AH"]],
  ["Um par", "Um par", ["TH", "TD", "KS", "6C", "3D"]],
  ["Carta alta", "Carta mais alta", ["AH", "JC", "8D", "5S", "2H"]],
];

/** One-tap guide: the 10 Poker hand rankings + quick pot odds / outs reminders. */
export function HandGuide({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <Modal visible={open} transparent animationType="fade" onRequestClose={onClose}>
      <Pressable style={styles.backdrop} onPress={onClose}>
        <Pressable style={styles.box} onPress={() => {}} testID="poker-hand-guide">
          <View style={styles.head}>
            <Text style={styles.title}>Guia de Mãos</Text>
            <Pressable testID="poker-hand-guide-close" hitSlop={10} onPress={onClose} style={styles.close}>
              <Icon name="close" size={22} color={colors.onSurface} />
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={{ gap: spacing.sm, paddingBottom: spacing.md }}>
            {RANKS.map(([name, desc, cards], i) => (
              <View key={name} style={styles.row}>
                <Text style={styles.num}>{i + 1}</Text>
                <View style={{ flex: 1, gap: 2 }}>
                  <Text style={styles.name}>{name}</Text>
                  <Text style={styles.desc}>{desc}</Text>
                </View>
                <View style={styles.cards}>
                  {cards.map((c) => <PlayingCard key={c} card={c} size="xs" />)}
                </View>
              </View>
            ))}
            <View style={styles.tip}>
              <Text style={styles.tipTitle}>Chance do pote</Text>
              <Text style={styles.desc}>Quanto você paga ÷ (pote + sua aposta). Se sua chance de vitória for maior que a chance do pote, pagar tende a valer a pena.</Text>
              <Text style={styles.tipTitle}>Outs (cartas que te ajudam)</Text>
              <Text style={styles.desc}>Regra do 4 e 2: no flop, outs × 4 ≈ % até o river; no turn, outs × 2 ≈ % no river. Flush draw = 9 outs · Sequência aberta = 8 outs · Gutshot = 4 outs.</Text>
            </View>
          </ScrollView>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const ORDER = "23456789TJQKA";
const rankOf = (c: string) => ORDER.indexOf(c[0].toUpperCase()) + 2;

function subsets4<T>(xs: T[]): T[][] {
  const out: T[][] = [];
  for (let a = 0; a < xs.length; a++) for (let b = a + 1; b < xs.length; b++)
    for (let c = b + 1; c < xs.length; c++) for (let d = c + 1; d < xs.length; d++) out.push([xs[a], xs[b], xs[c], xs[d]]);
  return out;
}

/** Flush draw / straight draw hint (flop/turn). Draws must use my hole cards: Hold'em >= 1, Omaha exactly 2. */
export function drawHint(hole: string[] | undefined, board: string[] | undefined, omaha = false, madeRank = 0): string | null {
  if (!hole?.length || !board || board.length < 3 || board.length > 4) return null;
  const mine = new Set(hole);
  const sets = subsets4([...hole, ...board]).filter((q) => {
    const h = q.filter((c) => mine.has(c)).length;
    return omaha ? h === 2 : h >= 1;
  });
  let flush = false, open = false, gut = false;
  for (const q of sets) {
    if (q.every((c) => c[1].toLowerCase() === q[0][1].toLowerCase())) flush = true;
    for (const ace of [14, 1]) {
      const r = q.map((c) => (rankOf(c) === 14 ? ace : rankOf(c))).sort((x, y) => x - y);
      if (new Set(r).size !== 4) continue;
      const span = r[3] - r[0];
      if (span === 3 && r[0] >= 2 && r[3] <= 13) open = true;  // two-ended (not A-2-3-4 / J-Q-K-A)
      else if (span <= 4) gut = true;
    }
  }
  const hints: string[] = [];
  if (flush && madeRank < 5) hints.push("Projeto de flush");
  if (madeRank < 4) { if (open) hints.push("Sequência aberta"); else if (gut) hints.push("Gutshot"); }
  return hints.length ? hints.join(" · ") : null;
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.lg },
  box: { width: "100%", maxWidth: 420, maxHeight: "88%", backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.lg },
  head: { flexDirection: "row", alignItems: "center", marginBottom: spacing.sm },
  title: { flex: 1, color: colors.gold, fontSize: 20, fontWeight: "900" },
  close: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: colors.hudNavyBorder },
  num: { color: colors.gold, fontWeight: "900", width: 20, textAlign: "center" },
  name: { color: colors.onSurface, fontWeight: "900", fontSize: 14 },
  desc: { color: colors.onSurfaceTertiary, fontSize: 12 },
  cards: { flexDirection: "row", gap: 1 },
  tip: { backgroundColor: colors.glass, borderRadius: radius.md, padding: spacing.md, gap: 4 },
  tipTitle: { color: colors.neonCyan, fontWeight: "900", fontSize: 13 },
});
