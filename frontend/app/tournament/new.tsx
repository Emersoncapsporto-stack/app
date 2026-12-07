import { useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const SPLITS = ["100", "70,30", "60,30,10", "50,30,20"];

function Chip({ label, on, onPress, testID }: { label: string; on: boolean; onPress: () => void; testID: string }) {
  return (
    <Pressable testID={testID} onPress={onPress} style={[styles.chip, on && styles.chipOn]}>
      <Text style={[styles.chipText, on && styles.chipTextOn]}>{label}</Text>
    </Pressable>
  );
}

function Num({ label, value, onChange, testID }: { label: string; value: string; onChange: (v: string) => void; testID: string }) {
  return (
    <View style={{ flex: 1, gap: 4 }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput testID={testID} value={value} onChangeText={(t) => onChange(t.replace(/\D/g, ""))} keyboardType="number-pad"
        style={styles.input} placeholderTextColor={colors.muted} placeholder="0" />
    </View>
  );
}

export default function NewTournament() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { user } = useAuth();
  const [game, setGame] = useState<"poker" | "truco">("poker");
  const [variant, setVariant] = useState("holdem");
  const [teamSize, setTeamSize] = useState(1);
  const [name, setName] = useState("");
  const [f, setF] = useState({
    max_players: "6", entry_fee: "100", bonus: "0", starting_stack: "1500", big_blind: "20", hands_per_level: "8",
    rebuy_fee: "100", rebuy_stack: "1500", rebuy_levels: "3", max_rebuys: "3", addon_fee: "100", addon_stack: "2000",
  });
  const [split, setSplit] = useState("60,30,10");
  const [rebuy, setRebuy] = useState(true);
  const [addon, setAddon] = useState(true);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const set = (k: keyof typeof f) => (v: string) => { setErr(null); setF({ ...f, [k]: v }); };
  const pickGame = (g: "poker" | "truco") => {
    setGame(g);
    setVariant(g === "poker" ? "holdem" : "paulista");
    setF({ ...f, max_players: g === "poker" ? "6" : "8" });
  };
  const splitArr = split.split(/[,;\s]+/).filter(Boolean).map(Number);
  const splitOk = splitArr.length > 0 && splitArr.every((n) => n > 0) && splitArr.reduce((a, b) => a + b, 0) === 100;
  const estPool = Number(f.entry_fee || 0) * Number(f.max_players || 0) + Number(f.bonus || 0);

  const submit = async () => {
    if (name.trim().length < 2) return setErr("Dê um nome ao torneio");
    if (!splitOk) return setErr("A divisão do prêmio deve somar 100%");
    setBusy(true);
    setErr(null);
    try {
      const n = (k: keyof typeof f) => Number(f[k] || 0);
      const t = await api("/tournaments", {
        body: {
          name: name.trim(), game, variant, team_size: game === "truco" ? teamSize : 1, max_players: n("max_players"),
          entry_fee: n("entry_fee"), bonus: n("bonus"), prize_split: splitArr,
          ...(game === "poker"
            ? {
                starting_stack: n("starting_stack"), big_blind: n("big_blind"), hands_per_level: n("hands_per_level"),
                rebuy_enabled: rebuy, rebuy_fee: n("rebuy_fee"), rebuy_stack: n("rebuy_stack"), rebuy_levels: n("rebuy_levels") || 1,
                max_rebuys: n("max_rebuys") || 1, addon_enabled: addon, addon_fee: n("addon_fee"), addon_stack: n("addon_stack"),
              }
            : {}),
        },
      });
      qc.invalidateQueries({ queryKey: ["tournaments"] });
      router.replace(`/tournament/${t.tid}`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (user?.role !== "promoter") return <Redirect href="/" />;
  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="new-tournament-back" onPress={() => router.back()} hitSlop={12} style={styles.back}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Novo torneio</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl }}>
        <Text style={styles.label}>Nome</Text>
        <TextInput testID="tournament-name-input" value={name} onChangeText={(t) => { setErr(null); setName(t); }} maxLength={60}
          placeholder="Ex: Torneio de Sexta" placeholderTextColor={colors.muted} style={styles.input} />

        <Text style={styles.label}>Jogo</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
          <Chip testID="t-game-poker" label="Poker" on={game === "poker"} onPress={() => pickGame("poker")} />
          <Chip testID="t-game-truco" label="Truco" on={game === "truco"} onPress={() => pickGame("truco")} />
          {(game === "poker" ? [["holdem", "Hold'em"], ["omaha", "Omaha PL"]] : [["paulista", "Paulista"], ["mineiro", "Mineiro"]]).map(([id, l]) => (
            <Chip key={id} testID={`t-variant-${id}`} label={l} on={variant === id} onPress={() => setVariant(id)} />
          ))}
          {game === "truco" ? (
            <>
              <Chip testID="t-team-1" label="1x1" on={teamSize === 1} onPress={() => setTeamSize(1)} />
              <Chip testID="t-team-2" label="Duplas (sorteio)" on={teamSize === 2} onPress={() => setTeamSize(2)} />
            </>
          ) : null}
        </ScrollView>

        <View style={styles.row}>
          <Num testID="t-max-players" label={game === "poker" ? "Vagas (2-6)" : "Vagas (2-32)"} value={f.max_players} onChange={set("max_players")} />
          <Num testID="t-entry-fee" label="Inscrição" value={f.entry_fee} onChange={set("entry_fee")} />
          <Num testID="t-bonus" label="Seu bônus" value={f.bonus} onChange={set("bonus")} />
        </View>

        <Text style={styles.label}>Divisão do prêmio (% por colocação)</Text>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.chipRow}>
          {SPLITS.map((s) => (
            <Chip key={s} testID={`t-split-${s}`} label={s.split(",").map((x) => `${x}%`).join(" / ")} on={split === s} onPress={() => setSplit(s)} />
          ))}
        </ScrollView>
        <TextInput testID="t-split-input" value={split} onChangeText={(t) => { setErr(null); setSplit(t); }} placeholder="Ex: 50,30,20"
          placeholderTextColor={colors.muted} style={[styles.input, !splitOk && { borderColor: colors.error }]} />
        <Text style={styles.hint}>
          Prêmio estimado com mesa cheia: {fmt(estPool)} fichas{game === "poker" ? " + recompras/add-ons" : ""}
        </Text>

        {game === "poker" ? (
          <>
            <View style={styles.row}>
              <Num testID="t-starting-stack" label="Fichas iniciais" value={f.starting_stack} onChange={set("starting_stack")} />
              <Num testID="t-big-blind" label="Big blind inicial" value={f.big_blind} onChange={set("big_blind")} />
              <Num testID="t-hands-level" label="Mãos por nível" value={f.hands_per_level} onChange={set("hands_per_level")} />
            </View>
            <View style={styles.toggle}>
              <View style={{ flex: 1 }}>
                <Text style={styles.toggleTitle}>Rebuy (recompra)</Text>
                <Text style={styles.hint}>Quem zerar as fichas pode recomprar durante os primeiros níveis</Text>
              </View>
              <Switch testID="t-rebuy-switch" value={rebuy} onValueChange={setRebuy} trackColor={{ true: colors.brandPrimary, false: colors.surfaceTertiary }} thumbColor={colors.onSurface} />
            </View>
            {rebuy ? (
              <View style={styles.row}>
                <Num testID="t-rebuy-fee" label="Valor" value={f.rebuy_fee} onChange={set("rebuy_fee")} />
                <Num testID="t-rebuy-stack" label="Fichas" value={f.rebuy_stack} onChange={set("rebuy_stack")} />
                <Num testID="t-rebuy-levels" label="Até nível" value={f.rebuy_levels} onChange={set("rebuy_levels")} />
                <Num testID="t-max-rebuys" label="Máx/jog." value={f.max_rebuys} onChange={set("max_rebuys")} />
              </View>
            ) : null}
            <View style={styles.toggle}>
              <View style={{ flex: 1 }}>
                <Text style={styles.toggleTitle}>Add-on</Text>
                <Text style={styles.hint}>Compra única de fichas extras até o fim do período de rebuy (+1 nível)</Text>
              </View>
              <Switch testID="t-addon-switch" value={addon} onValueChange={setAddon} trackColor={{ true: colors.brandPrimary, false: colors.surfaceTertiary }} thumbColor={colors.onSurface} />
            </View>
            {addon ? (
              <View style={styles.row}>
                <Num testID="t-addon-fee" label="Valor" value={f.addon_fee} onChange={set("addon_fee")} />
                <Num testID="t-addon-stack" label="Fichas" value={f.addon_stack} onChange={set("addon_stack")} />
              </View>
            ) : null}
          </>
        ) : (
          <Text style={styles.hint}>
            Chave mata-mata sorteada automaticamente{teamSize === 2 ? " (duplas sorteadas)" : ""}. Cada partida vai a 12 pontos. Vagas que faltarem viram passe direto (bye).
          </Text>
        )}
        <ErrorText message={err} testID="new-tournament-error" />
        <Button testID="create-tournament-submit" label="Criar torneio" icon="trophy" loading={busy} onPress={submit} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.border },
  back: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  label: { color: colors.muted, fontSize: 11, fontWeight: "800", textTransform: "uppercase", letterSpacing: 0.8 },
  input: { height: 48, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontSize: 16, fontWeight: "700", borderWidth: 1, borderColor: colors.border },
  row: { flexDirection: "row", gap: spacing.sm },
  chipRow: { gap: spacing.sm, height: 56, alignItems: "center" },
  chip: { height: 36, paddingHorizontal: spacing.lg, borderRadius: radius.pill, backgroundColor: colors.surfaceTertiary, borderWidth: 1, borderColor: colors.border, justifyContent: "center", flexShrink: 0 },
  chipOn: { backgroundColor: colors.brandTertiary, borderColor: colors.brand },
  chipText: { color: colors.onSurfaceTertiary, fontWeight: "700" },
  chipTextOn: { color: colors.brand },
  hint: { color: colors.muted, fontSize: 12 },
  toggle: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  toggleTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 15 },
});
