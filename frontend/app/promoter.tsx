import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useState } from "react";
import { FlatList, Modal, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt, User } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Avatar, Button, ErrorText, Icon } from "@/src/components/ui";
import { AdminGate, withPin } from "@/src/components/admin-gate";
import { colors, radius, spacing } from "@/src/theme";

export default function Promoter() {
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }}>
      <AdminGate><PromoterInner /></AdminGate>
    </View>
  );
}

function PromoterInner() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { user: me, refresh } = useAuth();
  const [q, setQ] = useState("");
  const [tab, setTab] = useState<"users" | "history">("users");
  const [sel, setSel] = useState<User | null>(null);
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const users = useQuery({ queryKey: ["p-users", q], queryFn: () => api<User[]>(`/promoter/users?q=${encodeURIComponent(q)}`), enabled: me?.role === "promoter" });
  const hist = useQuery({ queryKey: ["p-hist"], queryFn: () => api<any[]>("/promoter/transactions"), enabled: me?.role === "promoter" });

  const adjust = async (type: "credit" | "debit") => {
    if (!sel || !Number(amount)) return setErr("Informe um valor válido");
    setBusy(type);
    setErr(null);
    try {
      const amt = Number(amount);
      const thr = (await api<any>("/platform/status")).high_value_threshold ?? 1000;
      const u = await withPin(() => api<User>("/promoter/adjust", { body: { user_id: sel.user_id, amount: amt, type, note } }),
        thr && amt >= thr ? { target: `#${sel.player_number ?? "?"} · ${sel.name}`, action: type === "credit" ? "Adicionar" : "Remover", amount: amt, current: sel.balance } : undefined);
      if (!u) return;
      setSel(u);
      setAmount("");
      setNote("");
      qc.invalidateQueries({ queryKey: ["p-users"] });
      qc.invalidateQueries({ queryKey: ["p-hist"] });
      if (u.user_id === me?.user_id) refresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(null);
    }
  };

  if (me?.role !== "promoter") return <Redirect href="/" />;
  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="promoter-back" onPress={() => router.back()} hitSlop={12} style={styles.back}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={[styles.title, { flex: 1 }]}>Painel do promotor</Text>
        <Pressable testID="promoter-new-tournament" onPress={() => router.push("/tournament/new")} hitSlop={8} style={styles.back}>
          <Icon name="trophy-outline" size={24} color={colors.brand} />
        </Pressable>
      </View>
      <View style={styles.tabs}>
        {(["users", "history"] as const).map((t) => (
          <Pressable key={t} testID={`promoter-tab-${t}`} onPress={() => setTab(t)} style={[styles.tab, tab === t && styles.tabOn]}>
            <Text style={[styles.tabText, tab === t && styles.tabTextOn]}>{t === "users" ? "Jogadores" : "Histórico"}</Text>
          </Pressable>
        ))}
      </View>
      {tab === "users" ? (
        <>
          <View style={styles.search}>
            <Icon name="magnify" size={20} color={colors.muted} />
            <TextInput
              testID="promoter-search-input"
              value={q}
              onChangeText={setQ}
              placeholder="Buscar por ID (#15), nome ou e-mail"
              placeholderTextColor={colors.muted}
              style={styles.searchInput}
              autoCapitalize="none"
            />
          </View>
          <FlatList
            data={users.data ?? []}
            keyExtractor={(u) => u.user_id}
            keyboardShouldPersistTaps="handled"
            contentContainerStyle={{ padding: spacing.lg, gap: spacing.sm, paddingBottom: insets.bottom + spacing.xl }}
            ListEmptyComponent={<Text style={styles.empty}>{users.isLoading ? "Carregando..." : "Nenhum jogador encontrado"}</Text>}
            renderItem={({ item }) => (
              <Pressable testID={`promoter-user-${item.user_id}`} style={styles.row} onPress={() => { setErr(null); setSel(item); }}>
                <Avatar name={item.name} picture={item.picture} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.rowTitle}><Text style={{ color: colors.gold }}>#{item.player_number ?? "?"}</Text> {item.name}{item.role === "promoter" ? " · promotor" : ""}</Text>
                  <Text style={styles.rowSub} numberOfLines={1}>{item.email}</Text>
                </View>
                <Text style={styles.rowAmt}>{fmt(item.balance)}</Text>
              </Pressable>
            )}
          />
        </>
      ) : (
        <FlatList
          data={hist.data ?? []}
          keyExtractor={(t) => t.tx_id}
          refreshing={hist.isRefetching}
          onRefresh={hist.refetch}
          contentContainerStyle={{ padding: spacing.lg, gap: spacing.sm, paddingBottom: insets.bottom + spacing.xl }}
          ListEmptyComponent={<Text style={styles.empty} testID="promoter-history-empty">Nenhuma movimentação</Text>}
          renderItem={({ item }) => (
            <View style={styles.row} testID={`promoter-tx-${item.tx_id}`}>
              <Icon name={item.amount > 0 ? "plus-circle" : "minus-circle"} size={24} color={item.amount > 0 ? colors.success : colors.error} />
              <View style={{ flex: 1 }}>
                <Text style={styles.rowTitle}>{item.user_name}</Text>
                <Text style={styles.rowSub}>{new Date(item.created_at).toLocaleString("pt-BR")} · por {item.by}{item.note ? ` · ${item.note}` : ""}</Text>
              </View>
              <Text style={[styles.rowAmt, { color: item.amount > 0 ? colors.success : colors.error }]}>
                {item.amount > 0 ? "+" : ""}{fmt(item.amount)}
              </Text>
            </View>
          )}
        />
      )}

      <Modal visible={!!sel} transparent animationType="slide" onRequestClose={() => setSel(null)}>
        <KeyboardAvoidingView behavior="padding" style={styles.backdrop}>
          <Pressable style={StyleSheet.absoluteFill} onPress={() => setSel(null)} />
          <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing.lg }]} testID="adjust-sheet">
            <View style={styles.sheetHead}>
              <Avatar name={sel?.name} picture={sel?.picture} size={48} />
              <View style={{ flex: 1 }}>
                <Text style={styles.rowTitle} testID="adjust-target">#{sel?.player_number ?? "?"} · {sel?.name}</Text>
                <Text style={styles.rowSub}>Saldo atual: <Text style={{ color: colors.brand }} testID="adjust-current-balance">{fmt(sel?.balance)}</Text></Text>
              </View>
              <Pressable onPress={() => setSel(null)} testID="adjust-close" hitSlop={12}>
                <Icon name="close" size={24} color={colors.muted} />
              </Pressable>
            </View>
            <TextInput testID="adjust-amount-input" value={amount} onChangeText={(t) => setAmount(t.replace(/\D/g, ""))}
              placeholder="Quantidade de fichas" placeholderTextColor={colors.muted} keyboardType="number-pad" style={styles.input} />
            <TextInput testID="adjust-note-input" value={note} onChangeText={setNote} maxLength={140}
              placeholder="Observação (opcional)" placeholderTextColor={colors.muted} style={styles.input} />
            <ErrorText message={err} testID="adjust-error" />
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              <Button testID="adjust-credit-button" label="Adicionar" icon="plus" variant="secondary" loading={busy === "credit"} onPress={() => adjust("credit")} style={{ flex: 1 }} />
              <Button testID="adjust-debit-button" label="Retirar" icon="minus" variant="danger" loading={busy === "debit"} onPress={() => adjust("debit")} style={{ flex: 1 }} />
            </View>

          </View>
        </KeyboardAvoidingView>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm },
  back: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  tabs: { flexDirection: "row", marginHorizontal: spacing.lg, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: 4 },
  tab: { flex: 1, height: 40, alignItems: "center", justifyContent: "center", borderRadius: radius.sm },
  tabOn: { backgroundColor: colors.brandTertiary },
  tabText: { color: colors.muted, fontWeight: "700" },
  tabTextOn: { color: colors.brand },
  search: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginHorizontal: spacing.lg, marginTop: spacing.md, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, borderWidth: 1, borderColor: colors.border },
  searchInput: { flex: 1, height: 48, color: colors.onSurface, fontSize: 15 },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.xl },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  rowTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 15 },
  rowSub: { color: colors.muted, fontSize: 12, marginTop: 2 },
  rowAmt: { color: colors.brand, fontWeight: "900", fontSize: 16, fontVariant: ["tabular-nums"] },
  backdrop: { flex: 1, justifyContent: "flex-end", backgroundColor: colors.overlay },
  sheet: { backgroundColor: colors.surfaceSecondary, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, padding: spacing.lg, gap: spacing.md },
  sheetHead: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  input: { height: 48, backgroundColor: colors.surfaceTertiary, borderRadius: radius.md, paddingHorizontal: spacing.lg, color: colors.onSurface, fontSize: 16 },
});
