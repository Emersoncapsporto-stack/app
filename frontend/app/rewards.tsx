import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { play } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

export default function Rewards() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { refresh } = useAuth();
  const q = useQuery({ queryKey: ["rewards"], queryFn: () => api<any>("/rewards") });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const claim = async (task: string) => {
    setBusy(task);
    setErr(null);
    try {
      await api("/rewards/claim", { body: { task } });
      play("chips");
      qc.invalidateQueries({ queryKey: ["rewards"] });
      refresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="rewards-back" hitSlop={8} style={styles.back} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Tarefas do dia</Text>
      </View>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl }}>
        <Text style={styles.sub}>Complete as tarefas e ganhe fichas fictícias. Renova todo dia à meia-noite.</Text>
        <ErrorText message={err} testID="rewards-error" />
        {(q.data?.tasks ?? []).map((t: any) => {
          const done = t.progress >= t.goal;
          return (
            <View key={t.id} style={[styles.task, done && !t.claimed && { borderColor: colors.brand }]} testID={`task-${t.id}`}>
              <View style={styles.taskIcon}>
                <Icon name={t.id === "login" ? "calendar-check" : t.id === "play3" ? "cards-playing" : "trophy"} size={26} color={colors.brand} />
              </View>
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={styles.taskTitle}>{t.label}</Text>
                <View style={styles.bar}><View style={[styles.fill, { width: `${(t.progress / t.goal) * 100}%` }]} /></View>
                <Text style={styles.small}>{t.progress}/{t.goal} · +{fmt(t.reward)} fichas</Text>
              </View>
              {t.claimed ? (
                <Text style={styles.claimed} testID={`task-claimed-${t.id}`}>Resgatado</Text>
              ) : (
                <Button testID={`claim-${t.id}`} label="Resgatar" disabled={!done} loading={busy === t.id} onPress={() => claim(t.id)} />
              )}
            </View>
          );
        })}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.md, paddingHorizontal: spacing.lg, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  back: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  sub: { color: colors.onSurfaceTertiary, fontSize: 14 },
  task: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.lg, borderWidth: 1, borderColor: colors.border },
  taskIcon: { width: 48, height: 48, borderRadius: radius.md, backgroundColor: colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  taskTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 14 },
  bar: { height: 6, borderRadius: 3, backgroundColor: colors.surfaceTertiary, overflow: "hidden" },
  fill: { height: 6, backgroundColor: colors.brand },
  small: { color: colors.muted, fontSize: 12 },
  claimed: { color: colors.success, fontWeight: "800", fontSize: 13 },
});
