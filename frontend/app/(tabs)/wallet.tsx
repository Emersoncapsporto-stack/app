import { useQuery } from "@tanstack/react-query";
import React, { useState } from "react";
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { colors, radius, spacing } from "@/src/theme";

export const KIND: Record<string, string> = {
  promoter_credit: "Fichas adicionadas pelo promotor",
  daily_reward: "Recompensa diária",
  referral_bonus: "Bônus de indicação",
  promoter_debit: "Fichas retiradas pelo promotor",
  poker_buyin: "Buy-in no poker",
  poker_cashout: "Saída da mesa de poker",
  truco_stake: "Aposta no truco",
  truco_win: "Vitória no truco",
  rake: "Taxa da plataforma",
  tournament_fee: "Taxa de torneio",
  agent_credit: "Fichas do seu promotor",
  agent_debit: "Fichas retiradas pelo promotor",
  agent_commission: "Comissão de promotor",
  admin_refund: "Estorno da administração",
  truco_refund: "Estorno de aposta",
  tournament_entry: "Inscrição em torneio",
  tournament_refund: "Estorno de inscrição",
  tournament_rebuy: "Recompra em torneio",
  tournament_addon: "Add-on em torneio",
  tournament_prize: "Prêmio de torneio",
};

export default function Wallet() {
  const insets = useSafeAreaInsets();
  const q = useQuery({
    queryKey: ["wallet"],
    queryFn: () => api<{ balance: number; transactions: any[] }>("/wallet/transactions"),
    refetchInterval: 8000,
  });
  const reqs = useQuery({ queryKey: ["chip-requests"], queryFn: () => api<any[]>("/wallet/requests"), refetchInterval: 10000 });
  const [type, setType] = useState<"deposit" | "withdraw">("deposit");
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = (reqs.data ?? []).filter((r) => r.status === "pending");
  const send = async () => {
    setErr(null);
    if (!Number(amount)) return setErr("Informe a quantidade de fichas");
    setBusy(true);
    try { await api("/wallet/request", { body: { type, amount: Number(amount) } }); setAmount(""); reqs.refetch(); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.lg }]}>
        <Text style={styles.label}>Saldo de fichas</Text>
        <View style={styles.balanceRow}>
          <Icon name="poker-chip" size={30} color={colors.brand} />
          <Text style={styles.balance} testID="wallet-balance">{fmt(q.data?.balance)}</Text>
        </View>
        <Text style={styles.note}>Fichas fictícias. Peça ao seu promotor para adicionar ou retirar fichas.</Text>
        <View style={styles.reqRow} testID="wallet-request">
          {(["deposit", "withdraw"] as const).map((t) => (
            <Pressable key={t} testID={`wallet-req-${t}`} onPress={() => setType(t)} style={[styles.seg, type === t && styles.segOn]}>
              <Text style={[styles.segText, type === t && { color: colors.onBrand }]}>{t === "deposit" ? "Receber" : "Sacar"}</Text>
            </Pressable>
          ))}
          <TextInput testID="wallet-req-amount" value={amount} onChangeText={(v) => setAmount(v.replace(/\D/g, ""))} placeholder="Fichas" keyboardType="number-pad"
            placeholderTextColor={colors.muted} style={styles.reqInput} />
          <Button testID="wallet-req-send" label="Pedir" loading={busy} onPress={send} />
        </View>
        <ErrorText message={err} testID="wallet-req-error" />
        {pending.length ? <Text style={styles.note} testID="wallet-req-pending">{pending.length} pedido(s) aguardando o promotor · {pending.map((r) => `${r.type === "deposit" ? "+" : "−"}${fmt(r.amount)}`).join(", ")}</Text> : null}
      </View>
      <FlatList
        data={q.data?.transactions ?? []}
        keyExtractor={(t) => t.tx_id}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={q.refetch} tintColor={colors.brand} />}
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.sm, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }}
        ListHeaderComponent={<Text style={styles.section}>Histórico</Text>}
        ListEmptyComponent={
          <Text style={styles.empty} testID="wallet-empty">{q.isLoading ? "Carregando..." : "Nenhuma movimentação ainda."}</Text>
        }
        renderItem={({ item }) => (
          <View style={styles.tx} testID={`tx-${item.tx_id}`}>
            <View style={[styles.txIcon, { backgroundColor: item.amount > 0 ? "rgba(34,197,94,0.15)" : "rgba(239,68,68,0.15)" }]}>
              <Icon name={item.amount > 0 ? "arrow-down-left" : "arrow-up-right"} size={18} color={item.amount > 0 ? colors.success : colors.error} />
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.txTitle}>{KIND[item.kind] ?? item.kind}</Text>
              <Text style={styles.txSub}>
                {new Date(item.created_at).toLocaleString("pt-BR")}{item.room ? ` · mesa ${item.room}` : ""}{item.note ? ` · ${item.note}` : ""}
              </Text>
            </View>
            <Text style={[styles.amount, { color: item.amount > 0 ? colors.success : colors.error }]}>
              {item.amount > 0 ? "+" : ""}{fmt(item.amount)}
            </Text>
          </View>
        )}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { paddingHorizontal: spacing.lg, paddingBottom: spacing.lg, backgroundColor: colors.surfaceSecondary, borderBottomWidth: 1, borderBottomColor: colors.border },
  label: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase" },
  balanceRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: spacing.sm },
  balance: { color: colors.onSurface, fontSize: 40, fontWeight: "900", fontVariant: ["tabular-nums"] },
  note: { color: colors.muted, fontSize: 12, marginTop: spacing.sm },
  reqRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: spacing.md },
  seg: { height: 40, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.surfaceTertiary, justifyContent: "center" },
  segOn: { backgroundColor: colors.brand },
  segText: { color: colors.onSurfaceTertiary, fontWeight: "800", fontSize: 13 },
  reqInput: { flex: 1, minWidth: 0, height: 44, backgroundColor: colors.surface, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontWeight: "800", borderWidth: 1, borderColor: colors.border },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase", marginBottom: spacing.xs },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.xl },
  tx: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  txIcon: { width: 36, height: 36, borderRadius: 18, alignItems: "center", justifyContent: "center" },
  txTitle: { color: colors.onSurface, fontWeight: "700", fontSize: 14 },
  txSub: { color: colors.muted, fontSize: 12, marginTop: 2 },
  amount: { fontWeight: "900", fontSize: 16, fontVariant: ["tabular-nums"] },
});
