import { useQuery } from "@tanstack/react-query";
import React, { useEffect, useState } from "react";
import { Pressable, StyleSheet, Text, TextInput, View } from "react-native";

import { api, fmtBR } from "@/src/api";
import { withPin } from "@/src/components/admin-gate";
import { Button, ErrorText } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const PROFILE_NAME: Record<string, string> = { solto: "Solto", normal: "Normal", apertado: "Apertado" };
const num = (v: string) => v.replace(",", ".").replace(/[^\d.]/g, "");

/** Owner-only detailed slot payment control (fictitious chips): per slot, paytable, profiles, daily caps, estimated return, log. */
export function SlotGamesAdmin() {
  const q = useQuery({ queryKey: ["admin-slot-games"], queryFn: () => api<any>("/admin/slot/games") });
  const [gid, setGid] = useState("tiger");
  const [form, setForm] = useState<any>(null);
  const [lim, setLim] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const g = q.data?.games?.find((x: any) => x.game === gid);
  useEffect(() => {
    if (!g) return;
    setForm({ rtp: String(g.rtp), win_freq: String(g.win_freq), prize_size: String(g.prize_size), pays: Object.fromEntries(g.symbols.map((s: any) => [s.id, String(s.pay)])) });
  }, [g?.game, g?.estimate, g?.rtp, g?.win_freq, g?.prize_size]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (q.data?.limits && !lim) setLim({ daily_win_cap: String(q.data.limits.daily_win_cap), daily_total_cap: String(q.data.limits.daily_total_cap) });
  }, [q.data]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!q.data || !g || !form) return <Text style={styles.muted}>Carregando controle dos slots...</Text>;

  const run = async (fn: () => Promise<any>, done: string) => {
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const r = await withPin(fn);
      if (r !== undefined) { await q.refetch(); setMsg(done); }
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  const save = () => run(() => api(`/admin/slot/games/${gid}`, { method: "PUT", body: {
    rtp: Number(form.rtp), win_freq: Number(form.win_freq), prize_size: Number(form.prize_size),
    pays: Object.fromEntries(Object.entries(form.pays).map(([k, v]) => [k, Math.round(Number(v) || 0)])),
  } }), "Slot atualizado");

  return (
    <View style={styles.wrap} testID="slot-games-admin">
      <Text style={styles.section}>Controle detalhado por slot</Text>
      <View style={styles.row}>
        {q.data.games.map((x: any) => (
          <Pressable key={x.game} testID={`slot-admin-tab-${x.game}`} onPress={() => setGid(x.game)} style={[styles.tab, gid === x.game && styles.tabOn]}>
            <Text style={[styles.tabText, gid === x.game && { color: colors.onBrand }]}>{x.name}</Text>
          </Pressable>
        ))}
      </View>
      <Text style={styles.estimate} testID="slot-admin-estimate">Retorno médio estimado: {g.estimate}% (a cada 100 fichas apostadas, ~{g.estimate} voltam)</Text>
      <Text style={styles.label}>Perfis rápidos</Text>
      <View style={styles.row}>
        {Object.keys(g.profiles).map((p) => (
          <Pressable key={p} testID={`slot-admin-profile-${p}`} disabled={busy} onPress={() => run(() => api(`/admin/slot/games/${gid}/profile/${p}`, { method: "POST" }), `Perfil ${PROFILE_NAME[p]} aplicado`)} style={styles.chip}>
            <Text style={styles.chipText}>{PROFILE_NAME[p] ?? p}</Text>
          </Pressable>
        ))}
      </View>
      <View style={styles.row}>
        {([["rtp", "RTP alvo %"], ["win_freq", "Frequência de ganhos %"], ["prize_size", "Tamanho dos prêmios %"]] as const).map(([k, l]) => (
          <View key={k} style={{ flex: 1, gap: 2 }}>
            <Text style={styles.label}>{l}</Text>
            <TextInput testID={`slot-admin-${k}`} value={form[k]} onChangeText={(v) => setForm({ ...form, [k]: num(v) })} keyboardType="decimal-pad" style={styles.input} />
          </View>
        ))}
      </View>
      <Text style={styles.label}>Tabela de pagamento (3 iguais na linha = x aposta)</Text>
      <View style={styles.grid}>
        {g.symbols.map((s: any) => (
          <View key={s.id} style={styles.payRow}>
            <Text style={styles.payName} numberOfLines={1}>{s.name}</Text>
            <TextInput testID={`slot-admin-pay-${s.id}`} value={form.pays[s.id]} onChangeText={(v) => setForm({ ...form, pays: { ...form.pays, [s.id]: v.replace(/\D/g, "") } })}
              keyboardType="number-pad" style={[styles.input, styles.payInput]} />
            <Text style={styles.muted}>padrão {s.default}x</Text>
          </View>
        ))}
      </View>
      <View style={styles.row}>
        <Button testID="slot-admin-save" label="Salvar este slot" icon="content-save" loading={busy} onPress={save} style={{ flex: 2 }} />
        <Button testID="slot-admin-reset" label="Restaurar padrão" variant="ghost" disabled={busy} onPress={() => run(() => api(`/admin/slot/games/${gid}/reset`, { method: "POST" }), "Padrão restaurado")} style={{ flex: 1 }} />
      </View>
      {lim ? (
        <>
          <Text style={styles.label}>Limite de pagamento por dia (horário de Brasília, 0 = sem limite)</Text>
          <View style={styles.row}>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={styles.muted}>Por jogador</Text>
              <TextInput testID="slot-admin-cap-player" value={lim.daily_win_cap} onChangeText={(v) => setLim({ ...lim, daily_win_cap: v.replace(/\D/g, "") })} keyboardType="number-pad" style={styles.input} />
            </View>
            <View style={{ flex: 1, gap: 2 }}>
              <Text style={styles.muted}>Total (todos os jogadores)</Text>
              <TextInput testID="slot-admin-cap-total" value={lim.daily_total_cap} onChangeText={(v) => setLim({ ...lim, daily_total_cap: v.replace(/\D/g, "") })} keyboardType="number-pad" style={styles.input} />
            </View>
            <Button testID="slot-admin-caps-save" label="Salvar limites" disabled={busy} style={{ alignSelf: "flex-end" }}
              onPress={() => run(() => api("/admin/slot/limits", { method: "PUT", body: { daily_win_cap: Number(lim.daily_win_cap || 0), daily_total_cap: Number(lim.daily_total_cap || 0) } }), "Limites salvos")} />
          </View>
        </>
      ) : null}
      <ErrorText message={err} testID="slot-admin-error" />
      {msg ? <Text style={styles.ok} testID="slot-admin-ok">{msg}</Text> : null}
      <Text style={styles.label}>Últimas mudanças</Text>
      {q.data.log.length ? q.data.log.map((l: any, i: number) => (
        <Text key={i} style={styles.muted} testID={`slot-admin-log-${i}`}>{l.at ? fmtBR(l.at) : ""} · {l.by} · {l.action} · {l.target}</Text>
      )) : <Text style={styles.muted}>Nenhuma mudança ainda.</Text>}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: spacing.sm, backgroundColor: colors.hudNavy, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.gold },
  section: { color: colors.neonCyan, fontSize: 12, fontWeight: "900", textTransform: "uppercase", letterSpacing: 1 },
  row: { flexDirection: "row", gap: spacing.sm, flexWrap: "wrap" },
  tab: { minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold, justifyContent: "center" },
  tabOn: { backgroundColor: colors.gold },
  tabText: { color: colors.gold, fontWeight: "900" },
  estimate: { color: colors.gold, fontWeight: "900", fontSize: 15 },
  label: { color: colors.muted, fontSize: 12, fontWeight: "800" },
  muted: { color: colors.onSurfaceTertiary, fontSize: 12 },
  chip: { minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radius.pill, backgroundColor: colors.navyBottom, borderWidth: 1, borderColor: colors.neonCyan, justifyContent: "center" },
  chipText: { color: colors.neonCyan, fontWeight: "900" },
  input: { height: 44, minWidth: 80, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontSize: 15, fontWeight: "700", borderWidth: 1, borderColor: colors.border },
  grid: { gap: 4 },
  payRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  payName: { color: colors.onSurface, fontWeight: "700", width: 160 },
  payInput: { width: 90 },
  ok: { color: colors.success, fontWeight: "800" },
});
