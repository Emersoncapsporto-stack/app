import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

type Game = "truco" | "poker";
const VARIANTS = {
  truco: [
    { id: "paulista", label: "Paulista" },
    { id: "mineiro", label: "Mineiro" },
  ],
  poker: [
    { id: "holdem", label: "Texas Hold'em" },
    { id: "omaha", label: "Omaha (PL)" },
  ],
};
const STAKES: Record<Game, (number | string)[]> = { truco: [1, 2, 5, 10, 20, 50, 100, 500, 1000], poker: ["0.01/0.02", "0.02/0.05", "0.05/0.10", 2, 10, 20, 50, 100] };
const PLAYERS = { truco: [2, 4], poker: [2, 6, 9] };
/** micro-stakes big blind in centavos */
const MICRO_BB: Record<string, number> = { "0.01/0.02": 2, "0.02/0.05": 5, "0.05/0.10": 10 };
const brl = (v: number) => v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function Chips<T extends string | number>({ items, value, onChange, render, idPrefix }: {
  items: T[]; value: T; onChange: (v: T) => void; render: (v: T) => string; idPrefix: string;
}) {
  return (
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
      {items.map((it) => (
        <Pressable
          key={String(it)}
          testID={`${idPrefix}-${it}`}
          onPress={() => onChange(it)}
          style={[styles.chip, value === it && styles.chipOn]}
        >
          <Text style={[styles.chipText, value === it && styles.chipTextOn]}>{render(it)}</Text>
        </Pressable>
      ))}
    </ScrollView>
  );
}

export function CreateRoomModal({ game, onClose }: { game: Game | null; onClose: () => void }) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const g: Game = game ?? "truco";
  const [variant, setVariant] = useState("paulista");
  const [stake, setStake] = useState<number | string>(10);
  const status = useQuery({ queryKey: ["platform-status"], queryFn: () => api<any>("/platform/status"), staleTime: 60_000 });
  const trucoFee = Number(status.data?.truco_fee_percent ?? 1);
  const micro = typeof stake === "string";
  const lo = micro ? Math.max(1, (MICRO_BB[stake] * 20) / 100) : (stake as number) * 20;
  const hi = micro ? Math.max(2, (MICRO_BB[stake] * 200) / 100) : (stake as number) * 200;
  const [players, setPlayers] = useState(4);
  const [buyIn, setBuyIn] = useState("");
  const [isPublic, setIsPublic] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!game) return;
    setVariant(VARIANTS[game][0].id);
    setStake(STAKES[game][game === "truco" ? 3 : 4]);
    setPlayers(game === "truco" ? 4 : 6);
    setErr(null);
  }, [game]);
  useEffect(() => setBuyIn(typeof stake === "string" ? brl(Math.max(1, (MICRO_BB[stake] * 50) / 100)) : String(stake * 50)), [stake]);

  const create = async () => {
    setBusy(true);
    setErr(null);
    try {
      const room = await api("/rooms", {
        body: { game: g, variant, stake: micro ? 1 : stake, micro: micro ? stake : undefined, players,
          buy_in: g === "poker" ? Number(buyIn.replace(",", ".")) : undefined, public: isPublic },
      });
      onClose();
      router.push(`/room/${room.code}`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal visible={!!game} transparent animationType="slide" onRequestClose={onClose}>
      <KeyboardAvoidingView behavior="padding" style={styles.backdrop}>
        <Pressable style={StyleSheet.absoluteFill} onPress={onClose} testID="create-room-backdrop" />
        <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing.lg }]} testID="create-room-modal">
          <View style={styles.handle} />
          <View style={styles.header}>
            <Text style={styles.title}>Nova mesa de {g === "truco" ? "Truco" : "Poker"}</Text>
            <Pressable onPress={onClose} testID="create-room-close" hitSlop={12}>
              <Icon name="close" size={24} color={colors.muted} />
            </Pressable>
          </View>
          <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={{ gap: spacing.sm }}>
            <Text style={styles.label}>Variante</Text>
            <Chips idPrefix="variant" items={VARIANTS[g].map((v) => v.id)} value={variant} onChange={setVariant}
              render={(id) => VARIANTS[g].find((v) => v.id === id)!.label} />
            <Text style={styles.label}>Jogadores</Text>
            <Chips idPrefix="players" items={PLAYERS[g]} value={players} onChange={setPlayers}
              render={(n) => (g === "truco" ? (n === 2 ? "1 x 1" : "2 x 2") : `${n} lugares`)} />
            <Text style={styles.label}>{g === "truco" ? "Aposta por jogador" : "Blinds"}</Text>
            <Chips idPrefix="stake" items={STAKES[g]} value={stake} onChange={setStake}
              render={(n) => (typeof n === "string" ? n.replace(/\./g, ",") : g === "poker" ? `${fmt(Math.max(1, Math.floor(n / 2)))}/${fmt(n)}` : fmt(n))} />
            {micro ? <Text style={styles.hint}>Micro-stakes: apostas e potes com centavos exatos. Buy-in a partir de 1,00.</Text> : null}
            {g === "poker" ? (
              <>
                <Text style={styles.label}>Seu buy-in ({micro ? brl(lo) : fmt(lo)} – {micro ? brl(hi) : fmt(hi)})</Text>
                <TextInput
                  testID="buy-in-input"
                  value={buyIn}
                  onChangeText={(t) => { setErr(null); setBuyIn(micro ? t.replace(".", ",").replace(/[^\d,]/g, "").replace(/(,\d*),/g, "$1").replace(/(,\d{2})\d+/, "$1") : t.replace(/\D/g, "")); }}
                  keyboardType={micro ? "decimal-pad" : "number-pad"}
                  style={styles.input}
                  placeholderTextColor={colors.muted}
                />
              </>
            ) : (
              <Text style={styles.hint}>
                Prêmio: {fmt(Math.floor(((stake as number) * players - Math.floor(((stake as number) * players * trucoFee) / 100)) / (players / 2)))} fichas para cada vencedor (12 pontos).
              </Text>
            )}
            <View style={{ flexDirection: "row", gap: spacing.sm, marginTop: spacing.sm }}>
              {[{ v: false, label: "Privada (código)", icon: "lock" }, { v: true, label: "Livre (aberta)", icon: "earth" }].map((o) => (
                <Pressable key={String(o.v)} testID={`room-visibility-${o.v ? "open" : "private"}`} onPress={() => setIsPublic(o.v)}
                  style={[styles.visBtn, isPublic === o.v && { borderColor: colors.brand, backgroundColor: colors.brandTertiary }]}>
                  <Icon name={o.icon} size={18} color={isPublic === o.v ? colors.brand : colors.muted} />
                  <Text style={[styles.visText, isPublic === o.v && { color: colors.brand }]}>{o.label}</Text>
                </Pressable>
              ))}
            </View>
            <Text style={styles.hint}>{isPublic ? "Aparece em Mesas livres: qualquer jogador pode entrar e a partida começa sozinha." : "Só entra quem tiver o código da mesa."}</Text>
            <ErrorText message={err} testID="create-room-error" />
            <Button testID="create-room-submit" label="Criar mesa" icon="plus" loading={busy} onPress={create}
              style={{ marginTop: spacing.sm }} />
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, justifyContent: "flex-end", backgroundColor: colors.overlay },
  sheet: {
    backgroundColor: colors.surfaceSecondary,
    borderTopLeftRadius: radius.lg,
    borderTopRightRadius: radius.lg,
    paddingHorizontal: spacing.lg,
    paddingTop: spacing.sm,
    maxHeight: "90%",
  },
  handle: { alignSelf: "center", width: 40, height: 4, borderRadius: 2, backgroundColor: colors.borderStrong, marginBottom: spacing.md },
  header: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: spacing.sm },
  title: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  label: { color: colors.muted, fontSize: 12, fontWeight: "700", textTransform: "uppercase", letterSpacing: 1, marginTop: spacing.sm },
  chipRow: { gap: spacing.sm, height: 56, alignItems: "center" },
  chip: {
    height: 44,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.pill,
    backgroundColor: colors.surfaceTertiary,
    borderWidth: 1,
    borderColor: colors.border,
    justifyContent: "center",
    flexShrink: 0,
  },
  chipOn: { backgroundColor: colors.brandTertiary, borderColor: colors.brand },
  chipText: { color: colors.onSurfaceTertiary, fontWeight: "700" },
  chipTextOn: { color: colors.brand },
  input: {
    backgroundColor: colors.surfaceTertiary,
    color: colors.onSurface,
    borderRadius: radius.md,
    paddingHorizontal: spacing.lg,
    height: 48,
    fontSize: 18,
    fontWeight: "700",
  },
  visBtn: { flex: 1, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, height: 48, borderRadius: radius.md, borderWidth: 2, borderColor: colors.border },
  visText: { color: colors.muted, fontWeight: "800", fontSize: 13 },
  hint: { color: colors.onSurfaceTertiary, fontSize: 14, marginTop: spacing.sm },
});
