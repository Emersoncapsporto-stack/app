import { useQuery } from "@tanstack/react-query";
import { Chip } from "@/src/components/chip";
import React, { useState } from "react";
import { FlatList, Modal, Pressable, RefreshControl, StyleSheet, Text, TextInput, View } from "react-native";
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
  const [open, setOpen] = useState(false);
  const [amount, setAmount] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pending = (reqs.data ?? []).filter((r) => r.status === "pending" && r.type === "withdraw");
  const send = async () => {
    setErr(null);
    if (!Number(amount)) return setErr("Informe a quantidade de fichas");
    setBusy(true);
    try { await api("/wallet/request", { body: { type: "withdraw", amount: Number(amount) } }); setAmount(""); setOpen(false); reqs.refetch(); }
    catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.lg }]}>
        <Text style={styles.label}>Saldo de fichas</Text>
        <View style={styles.balanceRow}>
          <Chip size={30} />
          <Text style={styles.balance} testID="wallet-balance">{fmt(q.data?.balance)}</Text>
        </View>
        <Text style={styles.note} testID="wallet-note">Fichas fictícias. Fale com o seu promotor para receber fichas.</Text>
        <View style={styles.reqRow}>
          <Button testID="wallet-withdraw-open" label="Sacar" icon="arrow-up-right" onPress={() => { setErr(null); setOpen(true); }} />
        </View>
        {pending.length ? <Text style={styles.note} testID="wallet-req-pending">{pending.length} saque(s) aguardando o promotor · {pending.map((r) => `−${fmt(r.amount)}`).join(", ")}</Text> : null}
      </View>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)} supportedOrientations={["landscape", "portrait"]}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={styles.sheet} testID="wallet-withdraw-sheet">
            <Text style={styles.sheetTitle}>Sacar fichas</Text>
            <Text style={styles.note}>O pedido vai para o seu promotor. Saldo: {fmt(q.data?.balance)}</Text>
            <TextInput testID="wallet-withdraw-amount" value={amount} onChangeText={(v) => setAmount(v.replace(/\D/g, ""))} placeholder="Quantidade de fichas"
              keyboardType="number-pad" autoFocus placeholderTextColor={colors.muted} style={styles.reqInput} />
            <ErrorText message={err} testID="wallet-req-error" />
            <View style={styles.reqRow}>
              <Button testID="wallet-withdraw-cancel" label="Cancelar" variant="ghost" style={{ flex: 1 }} onPress={() => setOpen(false)} />
              <Button testID="wallet-withdraw-send" label="Confirmar saque" loading={busy} style={{ flex: 1 }} onPress={send} />
            </View>
          </Pressable>
        </Pressable>
      </Modal>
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
  backdrop: { flex: 1, backgroundColor: "rgba(0,0,0,0.6)", alignItems: "center", justifyContent: "center", padding: spacing.lg },
  sheet: { width: "100%", maxWidth: 420, backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, padding: spacing.lg, gap: spacing.sm, borderWidth: 1, borderColor: colors.border },
  sheetTitle: { color: colors.onSurface, fontSize: 18, fontWeight: "900" },
  reqInput: { minWidth: 0, height: 48, marginTop: spacing.sm, backgroundColor: colors.surface, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontWeight: "800", borderWidth: 1, borderColor: colors.border },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase", marginBottom: spacing.xs },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.xl },
  tx: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  txIcon: { width: 36, height: 36, borderRadius: 18, alignItems: "center", justifyContent: "center" },
  txTitle: { color: colors.onSurface, fontWeight: "700", fontSize: 14 },
  txSub: { color: colors.muted, fontSize: 12, marginTop: 2 },
  amount: { fontWeight: "900", fontSize: 16, fontVariant: ["tabular-nums"] },
});
