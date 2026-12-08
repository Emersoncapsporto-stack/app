import { useQuery } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { Requests } from "@/app/painel-gestao-7x";
import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

/** Promoter (agent) self-service: metrics, linked players, chip moves within the credit limit, requests. */
export default function AgentPanel() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["agent-me"], queryFn: () => api<any>("/agent/me"), enabled: user?.admin_role === "agent" });
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState<string | null>(null);
  if (user?.admin_role !== "agent") return <Redirect href="/" />;
  const d = q.data;
  const move = async (uid: string, type: "credit" | "debit") => {
    setErr(null);
    try {
      await api("/agent/adjust", { body: { user_id: uid, amount: Number(amount), type, reason: "Movimentação do promotor" } });
      q.refetch();
    } catch (e: any) { setErr(e.message); }
  };
  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="agent-back" hitSlop={10} style={styles.iconBtn} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Painel do promotor</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xxl }}>
        {d ? (
          <>
            <View style={styles.card} testID="agent-summary">
              <Text style={styles.code}>Seu código: {d.code}</Text>
              <Text style={styles.muted}>Jogadores informam este código no Perfil para se vincular a você.</Text>
              <Text style={styles.muted}>Comissão {d.commission_pct}% · crédito {fmt(d.metrics.credit_used)}/{fmt(d.credit_limit)}</Text>
              <Text style={styles.muted}>Jogadores {d.metrics.players} · ativos {d.metrics.active_players} · volume {fmt(d.metrics.volume)}</Text>
              <Text style={styles.muted}>Taxa gerada {fmt(d.metrics.rake_generated)} · comissão {fmt(d.metrics.commission)} · pendente {fmt(d.metrics.pending)}</Text>
            </View>
            <Text style={styles.section}>Pedidos de fichas</Text>
            <Requests />
            <Text style={styles.section}>Meus jogadores</Text>
            <TextInput testID="agent-amount" value={amount} onChangeText={(v) => setAmount(v.replace(/\D/g, ""))} placeholder="Quantidade de fichas"
              keyboardType="number-pad" placeholderTextColor={colors.muted} style={styles.input} />
            <ErrorText message={err} testID="agent-panel-error" />
            {d.players_list.map((p: any) => (
              <View key={p.user_id} style={styles.card} testID={`agent-player-${p.user_id}`}>
                <Text style={styles.name}>{p.name} · {fmt(p.balance)} fichas</Text>
                <View style={styles.row}>
                  <Button testID={`agent-credit-${p.user_id}`} label="+ Fichas" variant="secondary" style={{ flex: 1 }} onPress={() => move(p.user_id, "credit")} />
                  <Button testID={`agent-debit-${p.user_id}`} label="− Fichas" variant="ghost" style={{ flex: 1 }} onPress={() => move(p.user_id, "debit")} />
                </View>
              </View>
            ))}
            {!d.players_list.length ? <Text style={styles.muted}>Nenhum jogador vinculado ainda.</Text> : null}
          </>
        ) : <Text style={styles.muted}>Carregando...</Text>}
      </KeyboardAwareScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.navyBottom },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, backgroundColor: colors.hudNavy },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  card: { backgroundColor: colors.hudNavy, borderRadius: radius.md, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: colors.hudNavyBorder },
  code: { color: colors.gold, fontWeight: "900", fontSize: 18 },
  name: { color: colors.onSurface, fontWeight: "800" },
  muted: { color: colors.onSurfaceTertiary, fontSize: 12 },
  section: { color: colors.neonCyan, fontSize: 12, fontWeight: "900", textTransform: "uppercase", letterSpacing: 1 },
  row: { flexDirection: "row", gap: spacing.sm },
  input: { height: 48, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontSize: 15, fontWeight: "700", borderWidth: 1, borderColor: colors.border },
});
