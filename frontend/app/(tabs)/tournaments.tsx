import { useQuery } from "@tanstack/react-query";
import { useFocusEffect, useRouter } from "expo-router";
import React, { useCallback, useEffect, useState } from "react";
import { FlatList, Pressable, RefreshControl, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Icon } from "@/src/components/ui";
import { T_LABEL, T_STATUS } from "@/src/labels";
import { usesNativeTabs } from "@/src/navigation";
import { colors, radius, spacing } from "@/src/theme";

export default function Tournaments() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user } = useAuth();
  const q = useQuery({ queryKey: ["tournaments"], queryFn: () => api<any[]>("/tournaments"), refetchInterval: 5000 });
  useFocusEffect(useCallback(() => { q.refetch(); }, [])); // eslint-disable-line react-hooks/exhaustive-deps
  const isPromoter = user?.role === "promoter";
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(id); }, []);
  const countdown = (iso: string) => {
    const ms = new Date(iso).getTime() - now;
    if (ms <= 0) return "começando...";
    const h = Math.floor(ms / 3600000), m = Math.floor((ms % 3600000) / 60000), sec = Math.floor((ms % 60000) / 1000);
    return `${h ? `${h}h ` : ""}${m}m ${sec}s`;
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.md }]}>
        <Text style={styles.title}>Torneios</Text>
        {isPromoter ? (
          <Pressable testID="new-tournament-button" style={styles.newBtn} onPress={() => router.push("/tournament/new")}>
            <Icon name="plus" size={18} color={colors.onBrand} />
            <Text style={styles.newText}>Criar Torneio</Text>
          </Pressable>
        ) : null}
      </View>
      <FlatList
        data={q.data ?? []}
        keyExtractor={(t) => t.tid}
        refreshControl={<RefreshControl refreshing={q.isRefetching} onRefresh={q.refetch} tintColor={colors.brand} />}
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }}
        ListEmptyComponent={
          <View style={styles.empty} testID="tournaments-empty">
            <Icon name="trophy-outline" size={36} color={colors.muted} />
            <Text style={styles.emptyText}>{q.isLoading ? "Carregando..." : "Nenhum torneio no momento. Fique de olho!"}</Text>
          </View>
        }
        renderItem={({ item }) => {
          const s = T_STATUS[item.status] ?? T_STATUS.finished;
          return (
            <Pressable testID={`tournament-card-${item.tid}`} style={({ pressed }) => [styles.card, pressed && { opacity: 0.85 }]}
              onPress={() => router.push(`/tournament/${item.tid}`)}>
              <View style={styles.cardTop}>
                <View style={[styles.status, { borderColor: s.color }]}>
                  <Text style={[styles.statusText, { color: s.color }]}>{s.label}</Text>
                </View>
                {item.registered ? <Text style={styles.reg}>Inscrito</Text> : null}
              </View>
              <Text style={styles.name}>{item.name}</Text>
              {item.start_at ? (
                <Text style={styles.when} testID={`tournament-start-${item.tid}`}>
                  Hora: {new Date(item.start_at).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
                  {item.status === "registering" ? ` · começa em ${countdown(item.start_at)}` : ""}
                </Text>
              ) : null}
              <Text style={styles.sub}>
                {T_LABEL[item.variant]}{item.game === "truco" ? (item.team_size === 2 ? " · duplas" : " · 1x1") : ""} · {item.players.length}/{item.max_players} inscritos
              </Text>
              <View style={styles.row}>
                <View style={styles.stat}>
                  <Text style={styles.statLabel}>Prêmio</Text>
                  <Text style={styles.statVal}>{fmt(item.prize_pool)}</Text>
                </View>
                <View style={styles.stat}>
                  <Text style={styles.statLabel}>Inscrição</Text>
                  <Text style={styles.statValSm}>{item.entry_fee ? fmt(item.entry_fee) : "Grátis"}</Text>
                  {item.entry_fee && item.fee_percent ? (
                    <Text style={styles.feeText}>{fmt(item.entry_fee - Math.floor((item.entry_fee * (item.cents ? 100 : 1) * item.fee_percent) / 100) / (item.cents ? 100 : 1))} prêmio + {fmt(Math.floor((item.entry_fee * (item.cents ? 100 : 1) * item.fee_percent) / 100) / (item.cents ? 100 : 1))} taxa</Text>
                  ) : null}
                </View>
                {item.game === "poker" ? (
                  <View style={styles.stat}>
                    <Text style={styles.statLabel}>Extras</Text>
                    <Text style={styles.statValSm}>{[item.rebuy_enabled && "Rebuy", item.addon_enabled && "Add-on"].filter(Boolean).join(" · ") || "—"}</Text>
                  </View>
                ) : null}
              </View>
            </Pressable>
          );
        }}
      />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", paddingHorizontal: spacing.lg, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  title: { color: colors.onSurface, fontSize: 28, fontWeight: "900" },
  newBtn: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.brand, paddingHorizontal: spacing.lg, height: 40, borderRadius: radius.pill },
  newText: { color: colors.onBrand, fontWeight: "800" },
  empty: { alignItems: "center", gap: spacing.sm, padding: spacing.xxl },
  emptyText: { color: colors.muted, textAlign: "center" },
  card: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, padding: spacing.lg, gap: 4, borderWidth: 1, borderColor: colors.border },
  cardTop: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", marginBottom: 4 },
  status: { borderWidth: 1, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2 },
  statusText: { fontSize: 11, fontWeight: "800" },
  reg: { color: colors.success, fontWeight: "800", fontSize: 12 },
  name: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  sub: { color: colors.muted, fontSize: 13 },
  row: { flexDirection: "row", gap: spacing.lg, marginTop: spacing.sm },
  stat: { gap: 2 },
  statLabel: { color: colors.muted, fontSize: 11, fontWeight: "700", textTransform: "uppercase" },
  statVal: { color: colors.brand, fontSize: 20, fontWeight: "900", fontVariant: ["tabular-nums"] },
  when: { color: colors.neonCyan, fontSize: 13, fontWeight: "800" },
  feeText: { color: colors.muted, fontSize: 10 },
  statValSm: { color: colors.onSurface, fontSize: 15, fontWeight: "800", marginTop: 3 },
});
