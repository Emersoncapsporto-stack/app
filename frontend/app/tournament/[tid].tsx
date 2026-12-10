import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import React, { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, BR_TZ_LABEL, fmt, fmtBR, fmtUnit } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Avatar, Button, ErrorText, Icon } from "@/src/components/ui";
import { shareApp } from "@/src/share";
import { colors, radius, spacing } from "@/src/theme";
import { T_LABEL, T_STATUS } from "@/src/labels";

/** named by how many teams/players are still in the round (odd rounds include the solo waiting) */
const roundName = (i: number, rnd: any[]) => {
  const units = rnd.reduce((n, m) => n + m.units.filter(Boolean).length, 0);
  return units <= 2 ? "Final" : units <= 4 ? "Semifinal" : units <= 8 ? "Quartas" : `Rodada ${i + 1}`;
};

export default function TournamentDetail() {
  const { tid } = useLocalSearchParams<{ tid: string }>();
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const { user, refresh } = useAuth();
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({ queryKey: ["tournament", tid], queryFn: () => api(`/tournaments/${tid}`), refetchInterval: 3000 });
  const t = q.data;
  const isPromoter = user?.role === "promoter";
  const goBack = () => (router.canGoBack() ? router.back() : router.replace("/tournaments"));

  const call = async (path: string) => {
    setBusy(path);
    setErr(null);
    try {
      const r = await api(`/tournaments/${tid}${path}`, { method: "POST" });
      if (r?.tid) qc.setQueryData(["tournament", tid], r);
      qc.invalidateQueries({ queryKey: ["tournaments"] });
      refresh();
      if (path === "/cancel") goBack();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(null);
    }
  };

  if (!t) {
    return (
      <View style={[styles.root, { alignItems: "center", justifyContent: "center" }]}>
        {q.error ? <ErrorText message={(q.error as Error).message} testID="tournament-load-error" /> : <ActivityIndicator color={colors.brand} />}
      </View>
    );
  }
  const status = T_STATUS[t.status] ?? T_STATUS.finished;
  const places = t.prize_split.map((p: number, i: number) => ({ place: i + 1, pct: p, amount: t.cents ? Math.floor((Math.round(t.prize_pool * 100) * p) / 100) / 100 : Math.floor((t.prize_pool * p) / 100) }));

  return (
    <View style={styles.root} testID="tournament-detail">
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="tournament-back" onPress={goBack} hitSlop={12} style={styles.iconBtn}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={[styles.title, { flex: 1 }]} numberOfLines={1}>{t.name}</Text>
        <Pressable testID="tournament-share" hitSlop={12} style={styles.iconBtn}
          onPress={() => shareApp(`Participe do torneio "${t.name}" (${T_LABEL[t.variant]}) no Truco/Poker! Prêmio: ${fmt(t.prize_pool)} fichas.`)}>
          <Icon name="share-variant" size={22} color={colors.onSurface} />
        </Pressable>
      </View>
      <ScrollView contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl }}>
        <View style={styles.hero}>
          <Text style={[styles.status, { color: status.color }]} testID="tournament-status">{status.label}</Text>
          <Text style={styles.heroLabel}>Prêmio total</Text>
          <Text style={styles.pool} testID="tournament-prize-pool">{t.cents ? fmtUnit(Math.round(t.prize_pool * 100), true) : fmt(t.prize_pool)}</Text>
          <Text style={styles.heroSub}>
            {T_LABEL[t.variant]}{t.game === "truco" ? (t.team_size === 2 ? " · duplas" : " · 1x1") : ""} · inscrição {t.entry_fee ? fmt(t.entry_fee) : "grátis"}
            {t.bonus ? ` · bônus ${fmt(t.bonus)}` : ""}
          </Text>
        </View>

        <ErrorText message={err} testID="tournament-error" />

        {t.my_move ? (
          <View style={styles.notice} testID="tournament-move-notice">
            <Icon name="swap-horizontal" size={18} color={colors.gold} />
            <Text style={styles.noticeText}>Mudança de mesa: você agora está na mesa {t.my_move.to}</Text>
          </View>
        ) : null}
        {t.waiting_seat ? (
          <View style={styles.notice} testID="tournament-waiting-seat">
            <ActivityIndicator color={colors.gold} size="small" />
            <Text style={styles.noticeText}>Aguardando lugar em uma mesa... você entra na próxima pausa entre mãos.</Text>
          </View>
        ) : null}
        {t.live && t.game === "poker" && t.status === "running" ? (
          <>
            <Text style={styles.section}>{t.live.final_table ? "Mesa final" : "Ao vivo"}</Text>
            <View style={styles.statsRow} testID="tournament-live-stats">
              {[["Mesas ativas", t.live.active_tables, "live-tables"], ["Restantes", t.live.remaining, "live-remaining"],
                ["Média de fichas", fmt(t.live.avg_stack), "live-avg"], [`Nível ${t.live.level}`, `${fmt(t.live.sb)}/${fmt(t.live.bb)}`, "live-level"]].map(([l, v, id]) => (
                <View key={String(id)} style={styles.statBox} testID={String(id)}>
                  <Text style={styles.statVal}>{v}</Text>
                  <Text style={styles.statLabel}>{l}</Text>
                </View>
              ))}
            </View>
            {t.live.tables.map((tb: any) => (
              <Pressable key={tb.code} testID={`tournament-table-${tb.no}`} onPress={() => router.push(`/room/${tb.code}`)}
                style={[styles.match, t.my_room === tb.code && { borderColor: colors.brand }]}>
                <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
                  <Text style={[styles.matchSide, { flex: 1 }]}>Mesa {tb.no}{t.live.final_table ? " · FINAL" : ""}{t.my_room === tb.code ? " · sua mesa" : ""}</Text>
                  <Text style={styles.prize}>{tb.players}/{tb.seats}</Text>
                </View>
                <Text style={styles.infoText} numberOfLines={1}>{tb.names.join(", ")}</Text>
                <Text style={styles.live}>{tb.phase === "playing" ? `AO VIVO · mão #${tb.hand_no}` : "Entre mãos"}{tb.chip_leader ? ` · líder: ${tb.chip_leader}` : ""}</Text>
              </Pressable>
            ))}
          </>
        ) : null}
        {t.my_room ? (
          <Button testID="tournament-go-table" label="Ir para minha mesa" icon="cards-playing" onPress={() => router.push(`/room/${t.my_room}`)} />
        ) : null}
        {t.status === "registering" ? (
          t.registered ? (
            <Button testID="tournament-unregister" label="Cancelar inscrição" variant="ghost" loading={busy === "/unregister"} onPress={() => call("/unregister")} />
          ) : (
            <Button testID="tournament-register" label={`Inscrever-se${t.entry_fee ? ` · ${fmt(t.entry_fee)}` : ""}`} icon="account-plus"
              loading={busy === "/register"} disabled={!!t.max_players && t.players.length >= t.max_players} onPress={() => call("/register")} />
          )
        ) : t.status === "running" && t.game === "poker" && !t.registered && t.live?.level <= t.late_reg_levels ? (
          <Button testID="tournament-late-register" label={`Inscrição tardia${t.entry_fee ? ` · ${fmt(t.entry_fee)}` : ""}`} icon="account-clock"
            loading={busy === "/register"} onPress={() => call("/register")} />
        ) : null}
        {isPromoter && t.status === "registering" ? (
          <View style={{ flexDirection: "row", gap: spacing.sm }}>
            <Button testID="tournament-start" label="Iniciar" icon="play" variant="secondary" loading={busy === "/start"} onPress={() => call("/start")} style={{ flex: 1 }} />
            <Button testID="tournament-cancel" label="Cancelar" icon="close" variant="danger" loading={busy === "/cancel"} onPress={() => call("/cancel")} style={{ flex: 1 }} />
          </View>
        ) : null}

        {t.results ? (
          <>
            <Text style={styles.section}>Resultado</Text>
            {t.results.map((r: any) => (
              <View key={r.user_id} style={styles.row} testID={`tournament-result-${r.user_id}`}>
                <Text style={[styles.place, r.place === 1 && { color: colors.brand }]}>{r.place}º</Text>
                <Text style={styles.rowName}>{r.num ? `#${r.num} ` : ""}{r.name}</Text>
                <Text style={styles.prize}>{r.prize ? `+${fmt(r.prize)}` : "—"}</Text>
              </View>
            ))}
          </>
        ) : (
          <>
            <Text style={styles.section}>Premiação</Text>
            <View style={styles.prizes}>
              {places.map((p: any) => (
                <View key={p.place} style={styles.prizeBox}>
                  <Text style={styles.prizePlace}>{p.place}º · {p.pct}%</Text>
                  <Text style={styles.prizeAmt}>{fmt(p.amount)}</Text>
                </View>
              ))}
            </View>
          </>
        )}

        {t.start_at ? <Text style={styles.infoText} testID="t-start-info">Início: {fmtBR(t.start_at, true)} ({BR_TZ_LABEL})</Text> : null}
        {t.game === "poker" ? (
          <>
            <Text style={styles.section}>Estrutura</Text>
            <View style={styles.info}>
              <Text style={styles.infoText}>Fichas iniciais: {fmt(t.starting_stack)} · Blinds: {fmt(Math.floor(t.big_blind / 2))}/{fmt(t.big_blind)} · sobem a cada {t.level_minutes ? `${t.level_minutes} min` : `${t.hands_per_level} mãos`}</Text>
              <Text style={styles.infoText}>Até {t.seats_per_table ?? 9} jogadores por mesa · mesas abertas, balanceadas e unidas automaticamente até a mesa final</Text>
              {t.rebuy_enabled ? <Text style={styles.infoText}>Rebuy: {fmt(t.rebuy_fee)} por {fmt(t.rebuy_stack)} fichas · até o nível {t.rebuy_levels} · máx {t.max_rebuys} por jogador</Text> : null}
              {t.addon_enabled ? <Text style={styles.infoText} testID="t-addon-info">Add-on: {fmt(t.addon_fee)} por {fmt(t.addon_stack)} fichas · 1 por jogador · à venda por 1 minuto no início do nível {(t.late_reg_levels || (t.rebuy_enabled ? t.rebuy_levels : 1)) + 1} ({t.late_reg_levels ? "fim do registro tardio" : "fim do período de rebuy"})</Text> : null}
            </View>
          </>
        ) : null}

        {t.bracket ? (
          <>
            <Text style={styles.section}>Chave</Text>
            {t.bracket.map((rnd: any[], i: number) => (
              <View key={i} style={{ gap: spacing.sm }}>
                <Text style={styles.roundName}>{roundName(i, rnd)}</Text>
                {rnd.map((m: any, k: number) => (
                  <Pressable key={k} testID={`bracket-match-${i}-${k}`} disabled={!m.room}
                    onPress={() => m.room && router.push(`/room/${m.room}`)} style={[styles.match, m.mine && { borderColor: colors.brand }]}>
                    {[0, 1].map((side) => (
                      <Text key={side} style={[styles.matchSide, m.winner === side && { color: colors.success }, m.winner === 1 - side && m.units[side] && { color: colors.muted, textDecorationLine: "line-through" }, !m.units[side] && { color: colors.muted, fontStyle: "italic" }]}>
                        {m.units[side] ? m.units[side].join(" & ") : m.solo ? "Aguarda a próxima rodada" : "Passe direto"}
                      </Text>
                    ))}
                    {m.solo ? <Text style={styles.solo} testID={`bracket-solo-${i}`}>SOLO · não foi eliminado, entra na próxima rodada</Text> : null}
                    {m.winner === null && m.room ? <Text style={styles.live}>AO VIVO · toque para assistir</Text> : null}
                  </Pressable>
                ))}
              </View>
            ))}
          </>
        ) : null}

        <Text style={styles.section}>Inscritos ({t.players.length}/{t.max_players || "∞"})</Text>
        {t.players.length ? t.players.map((p: any) => (
          <View key={p.user_id} style={styles.row}>
            <Avatar name={p.name} picture={p.picture} size={32} />
            <Text style={styles.rowName}>{p.num ? `#${p.num} ` : ""}{p.name}</Text>
            {t.places?.[p.user_id] ? <Text style={styles.place}>{t.places[p.user_id]}º</Text> : null}
          </View>
        )) : <Text style={styles.empty}>Ninguém inscrito ainda.</Text>}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.xs, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.border },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
  hero: { backgroundColor: colors.tableFelt, borderRadius: radius.lg, padding: spacing.xl, alignItems: "center", gap: 2, borderWidth: 1, borderColor: colors.brandSecondary },
  status: { fontSize: 12, fontWeight: "800", textTransform: "uppercase", letterSpacing: 1, marginBottom: spacing.sm },
  heroLabel: { color: colors.onSurfaceTertiary, fontSize: 12, fontWeight: "700" },
  pool: { color: colors.brand, fontSize: 44, fontWeight: "900", fontVariant: ["tabular-nums"] },
  heroSub: { color: colors.onSurfaceTertiary, fontSize: 13, textAlign: "center" },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase", marginTop: spacing.sm },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  rowName: { flex: 1, color: colors.onSurface, fontWeight: "700" },
  place: { color: colors.onSurfaceTertiary, fontWeight: "900", fontSize: 16, minWidth: 28 },
  prize: { color: colors.success, fontWeight: "900", fontVariant: ["tabular-nums"] },
  prizes: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  prizeBox: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, minWidth: 96, flexGrow: 1 },
  prizePlace: { color: colors.muted, fontSize: 12, fontWeight: "800" },
  prizeAmt: { color: colors.brand, fontSize: 20, fontWeight: "900", fontVariant: ["tabular-nums"] },
  info: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, gap: 6 },
  infoText: { color: colors.onSurfaceSecondary, fontSize: 13 },
  solo: { color: colors.gold, fontSize: 11, fontWeight: "800" },
  roundName: { color: colors.brand, fontWeight: "900", fontSize: 14 },
  match: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, gap: 4, borderWidth: 1, borderColor: colors.border },
  matchSide: { color: colors.onSurface, fontWeight: "800" },
  live: { color: colors.error, fontSize: 11, fontWeight: "800" },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.md },
  notice: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.gold },
  noticeText: { flex: 1, color: colors.onSurface, fontWeight: "700", fontSize: 13 },
  statsRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  statBox: { flexGrow: 1, minWidth: 72, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.sm, alignItems: "center" },
  statVal: { color: colors.brand, fontSize: 18, fontWeight: "900", fontVariant: ["tabular-nums"] },
  statLabel: { color: colors.muted, fontSize: 11, fontWeight: "700" },
});
