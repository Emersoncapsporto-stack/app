import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Redirect, useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { SlotGamesAdmin } from "@/src/components/admin-slot-games";
import { AdminGate, MoveSummary, withPin } from "@/src/components/admin-gate";
import { colors, radius, spacing } from "@/src/theme";

const TABS = [
  ["monitor", "Painel", "monitor-dashboard"], ["gain", "Ganho %", "percent"], ["limits", "Limites", "speedometer"], ["slot", "Slots", "cat"],
  ["agents", "Promotores", "account-tie"], ["users", "Moderação", "shield-account"], ["requests", "Pedidos", "inbox-arrow-down"],
  ["audit", "Auditoria", "file-document-outline"], ["security", "Segurança", "shield-key"],
] as const;
type Tab = (typeof TABS)[number][0];

export default function Admin() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user } = useAuth();
  const role = user?.admin_role;
  const [tab, setTab] = useState<Tab>("monitor");
  if (!role || role === "player") return <Redirect href="/" />;
  if (role === "agent") return <Redirect href="/agent" />;
  const owner = role === "owner";
  const tabs = TABS.filter(([id]) => owner || ["monitor", "users", "audit"].includes(id));
  const wrap = (node: React.ReactNode) => <AdminGate>{node}</AdminGate>;
  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="admin-back" hitSlop={10} style={styles.iconBtn} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Icon name="shield-crown" size={22} color={colors.gold} />
        <Text style={styles.title}>Governança</Text>
        <Text style={styles.role} testID="admin-role">{owner ? "DONO" : "MODERADOR"}</Text>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} style={{ flexGrow: 0, flexShrink: 0 }} contentContainerStyle={styles.tabs}>
        {tabs.map(([id, label, icon]) => (
          <Pressable key={id} testID={`admin-tab-${id}`} onPress={() => setTab(id)} style={[styles.tab, tab === id && styles.tabOn]}>
            <Icon name={icon} size={16} color={tab === id ? colors.onBrand : colors.onSurfaceTertiary} />
            <Text style={[styles.tabText, tab === id && { color: colors.onBrand }]}>{label}</Text>
          </Pressable>
        ))}
      </ScrollView>
      {wrap(
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xxl }}>
        {tab === "monitor" ? <Monitor owner={owner} /> : null}
        {tab === "gain" || tab === "limits" || tab === "slot" ? <SettingsForm part={tab} /> : null}
        {tab === "slot" && owner ? <SlotGamesAdmin /> : null}
        {tab === "slot" ? <SlotStats /> : null}
        {tab === "agents" ? <Agents /> : null}
        {tab === "users" ? <Users owner={owner} /> : null}
        {tab === "requests" ? <Requests /> : null}
        {tab === "audit" ? <Audit /> : null}
        {tab === "security" ? <Security /> : null}
      </KeyboardAwareScrollView>)}
    </View>
  );
}

function Card({ children, testID }: { children: React.ReactNode; testID?: string }) {
  return <View style={styles.card} testID={testID}>{children}</View>;
}

function Kpi({ label, value, id }: { label: string; value: string; id: string }) {
  return (
    <View style={styles.kpi} testID={`kpi-${id}`}>
      <Text style={styles.kpiLabel}>{label}</Text>
      <Text style={styles.kpiValue}>{value}</Text>
    </View>
  );
}

function useAct() {
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<any>, critical = false, summary?: MoveSummary) => {
    setErr(null);
    setBusy(true);
    try { if (critical) await withPin(fn, summary); else await fn(); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  return { err, busy, run };
}

function Monitor({ owner }: { owner: boolean }) {
  const q = useQuery({ queryKey: ["admin-monitor"], queryFn: () => api<any>("/admin/monitor"), refetchInterval: 5000 });
  const s = useQuery({ queryKey: ["admin-settings"], queryFn: () => api<any>("/admin/settings") });
  const { err, run } = useAct();
  const d = q.data;
  if (!d) return <Text style={styles.muted}>Carregando...</Text>;
  return (
    <>
      <View style={styles.kpis}>
        <Kpi id="rake24" label="Receita 24h" value={fmt(d.rake_24h)} />
        <Kpi id="rakeall" label="Receita total" value={fmt(d.rake_total)} />
        <Kpi id="wallets" label="Fichas em carteiras" value={fmt(d.chips_wallets)} />
        <Kpi id="tables" label="Fichas em mesas" value={fmt(d.chips_tables)} />
      </View>
      <Card testID="admin-revenue">
        <Text style={styles.cardTitle}>Receita da plataforma</Text>
        <Text style={styles.muted}>
          Poker cash: {s.data?.rake_percent ?? 1}% por mão{s.data?.rake_cap ? ` (teto ${fmt(s.data.rake_cap)})` : ""}{s.data?.no_flop_no_drop ? " · sem flop, sem taxa" : ""} · Truco: {s.data?.truco_fee_percent ?? 1}% ao fechar 12 pontos · Torneios: {s.data?.tournament_fee_percent ?? 0}%
        </Text>
        <Text style={styles.muted}>Divisão: Dono {fmt(d.split.owner)} · Promotores {fmt(d.split.agents)} · Promoções {fmt(d.split.promo)}</Text>
      </Card>
      <ErrorText message={err} testID="admin-monitor-error" />
      <Text style={styles.section}>Mesas ativas ({d.rooms.length})</Text>
      {d.rooms.map((r: any) => (
        <Card key={r.code} testID={`admin-room-${r.code}`}>
          <Text style={styles.cardTitle}>{r.game === "truco" ? "Truco" : "Poker"} · {r.code} {r.paused ? "· PAUSADA" : ""}</Text>
          <Text style={styles.muted}>{r.status === "playing" ? "Em jogo" : "Aguardando"} · {r.game === "truco" ? "aposta" : "BB"} {fmt(r.stake)} · {r.players.map((p: any) => p.name).join(", ")}</Text>
          <View style={styles.row}>
            <Button testID={`admin-pause-${r.code}`} label={r.paused ? "Retomar" : "Pausar"} variant="ghost" style={{ flex: 1 }}
              onPress={() => run(async () => { await api(`/admin/rooms/${r.code}/pause`, { body: { paused: !r.paused } }); q.refetch(); })} />
            {owner && !r.tournament ? (
              <Button testID={`admin-cancel-${r.code}`} label="Cancelar" variant="danger" style={{ flex: 1 }}
                onPress={() => run(async () => { await api(`/admin/rooms/${r.code}/cancel`, { body: {} }); q.refetch(); })} />
            ) : null}
          </View>
          {r.players.map((p: any) => (
            <Pressable key={p.user_id} testID={`admin-kick-${r.code}-${p.user_id}`} style={styles.kick}
              onPress={() => run(async () => { await api(`/admin/rooms/${r.code}/kick`, { body: { user_id: p.user_id, reason: "Removido pela moderação" } }); q.refetch(); })}>
              <Icon name="account-remove" size={16} color={colors.error} />
              <Text style={styles.kickText}>Remover {p.name}</Text>
            </Pressable>
          ))}
        </Card>
      ))}
      <Text style={styles.section}>Torneios ({d.tournaments.length})</Text>
      {d.tournaments.map((t: any) => (
        <Card key={t.tid} testID={`admin-t-${t.tid}`}>
          <Text style={styles.cardTitle}>{t.name} {t.paused ? "· PAUSADO" : ""}</Text>
          <Text style={styles.muted}>{t.status === "running" ? "Em andamento" : "Inscrições"} · {t.players} jogadores · prêmio {fmt(t.prize_pool)}</Text>
          {owner ? (
            <View style={styles.row}>
              <Button testID={`admin-t-pause-${t.tid}`} label={t.paused ? "Retomar" : "Pausar"} variant="ghost" style={{ flex: 1 }}
                onPress={() => run(async () => { await api(`/admin/tournaments/${t.tid}/pause`, { body: { paused: !t.paused } }); q.refetch(); })} />
              <Button testID={`admin-t-cancel-${t.tid}`} label="Cancelar" variant="danger" style={{ flex: 1 }}
                onPress={() => run(async () => { await api(`/admin/tournaments/${t.tid}/cancel`, { body: {} }); q.refetch(); })} />
            </View>
          ) : null}
        </Card>
      ))}
    </>
  );
}

const GAIN = [
  ["rake_percent", "Poker cash — taxa por mão (%)", "0 a 10"], ["rake_cap", "Teto da taxa por mão (0 = sem teto)", "fichas"],
  ["truco_fee_percent", "Truco — taxa ao fechar 12 pontos (%)", "0 a 10"], ["tournament_fee_percent", "Torneios — taxa sobre inscrição/rebuy/add-on (%)", "0 a 20"],
  ["split_owner", "Divisão: Dono (%)", ""], ["split_agents", "Divisão: Promotores (%)", ""], ["split_promo", "Divisão: Promoções/prêmios (%)", ""],
] as const;
const LIMITS = [
  ["max_stake", "Aposta / big blind máximo"], ["max_buy_in", "Buy-in máximo"], ["max_rebuys", "Recompras máximas por torneio"],
  ["max_addons", "Add-ons por jogador"], ["max_tables_per_player", "Mesas simultâneas por jogador"],
  ["max_daily_transfer", "Fichas recebidas por dia (por jogador)"], ["max_balance", "Saldo máximo por jogador"],
] as const;
const FEATURES = [["cash_poker", "Mesas de poker cash"], ["truco", "Truco"], ["tournaments", "Torneios"], ["rebuys", "Recompras e add-ons"], ["maintenance", "Modo manutenção"]] as const;

const SLOT_FIELDS = [
  ["rtp", "RTP alvo (%) — retorno ao jogador", "92 a 96 recomendado"], ["min_bet", "Aposta mínima por giro", "fichas"],
  ["max_bet", "Aposta máxima por giro", "fichas"], ["max_win", "Pagamento máximo por giro (0 = sem teto)", "fichas"],
  ["daily_win_cap", "Limite de ganho diário por jogador (0 = ilimitado)", "fichas/dia (horário de Brasília)"],
  ["respin_chance", "Chance do bônus 'Tigre Soltou a Carta' (%)", "0 a 20"],
] as const;

function SlotStats() {
  const q = useQuery({ queryKey: ["admin-slot"], queryFn: () => api<any>("/admin/slot/stats"), refetchInterval: 10000 });
  const d = q.data;
  if (!d) return null;
  return (
    <>
      <Text style={styles.section}>Receita dos Slots</Text>
      {([["today", "Hoje"], ["total", "Total"]] as const).map(([k, label]) => (
        <Card key={k} testID={`slot-stats-${k}`}>
          <Text style={styles.cardTitle}>{label} · {fmt(d[k].spins)} giros · RTP real {d[k].rtp_real ?? "-"}%</Text>
          <Text style={styles.muted}>Apostas {fmt(d[k].bets)} · Pagos {fmt(d[k].paid)} · Lucro da casa {fmt(d[k].house)} · Retido por limites {fmt(d[k].capped)}</Text>
        </Card>
      ))}
      <Text style={styles.muted} testID="slot-split">Divisão do lucro: Dono {fmt(d.split.owner)} · Promotores {fmt(d.split.agents)} · Promoções {fmt(d.split.promo)}</Text>
    </>
  );
}

function SettingsForm({ part }: { part: "gain" | "limits" | "slot" }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-settings"], queryFn: () => api<any>("/admin/settings") });
  const [s, setS] = useState<any>(null);
  const [ok, setOk] = useState(false);
  const { err, busy, run } = useAct();
  useEffect(() => { if (q.data) setS(JSON.parse(JSON.stringify(q.data))); }, [q.data]);
  if (!s) return <Text style={styles.muted}>Carregando...</Text>;
  const num = (v: string) => (v === "" ? 0 : Number(v.replace(",", ".")) || 0);
  const save = () => run(async () => {
    setOk(false);
    const slot = Object.fromEntries(Object.entries(s.slot ?? {}).map(([k, v]) => [k, Number(v) || 0]));
    const r = await api("/admin/settings", { method: "PUT", body: { ...s, slot } });
    qc.setQueryData(["admin-settings"], r);
    setOk(true);
  }, true);
  return (
    <>
      {part === "slot" ? (
        <>
          <Toggle id="feature-slot" label="Slots ativados (Tigre, Dragão e Carnaval)" value={s.features.slot !== false} onChange={(v) => setS({ ...s, features: { ...s.features, slot: v } })} />
          {SLOT_FIELDS.map(([k, label, hint]) => (
            <Field key={k} id={`slot-${k}`} label={label} hint={hint} value={String(s.slot?.[k] ?? "")} onChange={(v) => setS({ ...s, slot: { ...s.slot, [k]: v.replace(",", ".").replace(/[^\d.]/g, "") } })} />
          ))}
          <Stepper id="slot-win_freq" label="Frequência de ganhos (%)" hint="100 = normal · menor = ganha menos vezes" min={10} max={100}
            value={Number(s.slot?.win_freq ?? 100)} onChange={(v) => setS({ ...s, slot: { ...s.slot, win_freq: v } })} />
          <Stepper id="slot-prize_size" label="Tamanho dos prêmios (%)" hint="100 = normal · menor = prêmios menores" min={30} max={100}
            value={Number(s.slot?.prize_size ?? 100)} onChange={(v) => setS({ ...s, slot: { ...s.slot, prize_size: v } })} />
          <Text style={[styles.label, { color: colors.gold }]} testID="slot-est-return">
            Retorno estimado ao jogador: {(Number(s.slot?.rtp || 0) * Number(s.slot?.win_freq ?? 100) * Number(s.slot?.prize_size ?? 100) / 10000).toFixed(1)}%
          </Text>
          <Text style={styles.muted}>Os resultados são sorteados no servidor. O lucro da casa entra na receita da plataforma e segue a divisão Dono/Promotores/Promoções.</Text>
        </>
      ) : part === "gain" ? (
        <>
          <Field id="high_value_threshold" label="Limite para Confirmação Dupla de Fichas" hint="fichas (0 = desativado)" value={String(s.high_value_threshold ?? 1000)} onChange={(v) => setS({ ...s, high_value_threshold: num(v) })} />
          {GAIN.map(([k, label, hint]) => (
            <Field key={k} id={k} label={label} hint={hint} value={String(s[k])} onChange={(v) => setS({ ...s, [k]: num(v) })} />
          ))}
          <Toggle id="no_flop_no_drop" label="Sem flop, sem taxa (no flop, no drop)" value={s.no_flop_no_drop} onChange={(v) => setS({ ...s, no_flop_no_drop: v })} />
          <View style={{ gap: 4 }}>
            <Text style={styles.label}>Link de Download APK (Android) — opcional</Text>
            <TextInput testID="admin-field-apk_url" value={s.apk_url ?? ""} onChangeText={(v) => setS({ ...s, apk_url: v.trim() })} autoCapitalize="none"
              placeholder="https://.../app.apk (vazio = instalação direta do app web)" placeholderTextColor={colors.muted} style={styles.input} />
          </View>
          <Text style={styles.muted}>A divisão Dono + Promotores + Promoções deve somar 100%. A comissão de cada promotor é aplicada sobre a taxa gerada pelos seus jogadores.</Text>
        </>
      ) : (
        <>
          {LIMITS.map(([k, label]) => (
            <Field key={k} id={k} label={label} value={String(s.limits[k])} onChange={(v) => setS({ ...s, limits: { ...s.limits, [k]: num(v) } })} />
          ))}
          <Text style={styles.section}>Recursos (liga/desliga imediato)</Text>
          {FEATURES.map(([k, label]) => (
            <Toggle key={k} id={`feature-${k}`} label={label} value={s.features[k]} danger={k === "maintenance"}
              onChange={(v) => setS({ ...s, features: { ...s.features, [k]: v } })} />
          ))}
        </>
      )}
      <ErrorText message={err} testID="admin-settings-error" />
      {ok ? <Text style={[styles.muted, { color: colors.success }]} testID="admin-settings-saved">Salvo e registrado na auditoria.</Text> : null}
      <Button testID="admin-settings-save" label="Salvar" icon="content-save" loading={busy} onPress={save} />
    </>
  );
}

function Stepper({ id, label, hint, value, min, max, onChange }: { id: string; label: string; hint: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  const set = (v: number) => onChange(Math.max(min, Math.min(max, v)));
  const pct = (value - min) / (max - min);
  return (
    <View style={{ gap: 4 }} testID={`admin-stepper-${id}`}>
      <Text style={styles.label}>{label}: <Text style={{ color: colors.gold }} testID={`admin-stepper-${id}-value`}>{value}%</Text></Text>
      <View style={{ flexDirection: "row", alignItems: "center", gap: spacing.sm }}>
        <Pressable testID={`admin-stepper-${id}-minus`} onPress={() => set(value - 5)} style={stepS.btn}><Text style={stepS.btnText}>−</Text></Pressable>
        <View style={stepS.track}><View style={[stepS.fill, { width: `${Math.round(pct * 100)}%` }]} /></View>
        <Pressable testID={`admin-stepper-${id}-plus`} onPress={() => set(value + 5)} style={stepS.btn}><Text style={stepS.btnText}>+</Text></Pressable>
      </View>
      <Text style={styles.muted}>{hint}</Text>
    </View>
  );
}

const stepS = StyleSheet.create({
  btn: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.gold, alignItems: "center", justifyContent: "center" },
  btnText: { color: colors.onBrand, fontSize: 22, fontWeight: "900" },
  track: { flex: 1, height: 10, borderRadius: 5, backgroundColor: colors.surfaceSecondary, overflow: "hidden" },
  fill: { height: "100%", backgroundColor: colors.gold },
});

function Field({ id, label, hint, value, onChange }: { id: string; label: string; hint?: string; value: string; onChange: (v: string) => void }) {
  return (
    <View style={{ gap: 4 }}>
      <Text style={styles.label}>{label}</Text>
      <TextInput testID={`admin-field-${id}`} value={value} onChangeText={onChange} keyboardType="decimal-pad" placeholder={hint}
        placeholderTextColor={colors.muted} style={styles.input} />
    </View>
  );
}

function Toggle({ id, label, value, onChange, danger }: { id: string; label: string; value: boolean; onChange: (v: boolean) => void; danger?: boolean }) {
  return (
    <View style={styles.toggle}>
      <Text style={[styles.toggleText, danger && value && { color: colors.error }]}>{label}</Text>
      <Switch testID={`admin-toggle-${id}`} value={value} onValueChange={onChange} trackColor={{ true: danger ? colors.error : colors.brandPrimary, false: colors.surfaceTertiary }} thumbColor={colors.onSurface} />
    </View>
  );
}

function Agents() {
  const q = useQuery({ queryKey: ["admin-agents"], queryFn: () => api<any[]>("/admin/agents") });
  const [f, setF] = useState({ user_id: "", code: "", commission_pct: "10", credit_limit: "1000" });
  const { err, busy, run } = useAct();
  return (
    <>
      <Card testID="admin-agent-form">
        <Text style={styles.cardTitle}>Adicionar / editar promotor</Text>
        <TextInput testID="agent-user-id" value={f.user_id} onChangeText={(v) => setF({ ...f, user_id: v.trim() })} placeholder="ID do jogador (Perfil → ID)" placeholderTextColor={colors.muted} style={styles.input} autoCapitalize="none" />
        <View style={styles.row}>
          <TextInput testID="agent-code" value={f.code} onChangeText={(v) => setF({ ...f, code: v.toUpperCase().replace(/[^A-Z0-9]/g, "") })} placeholder="Código" placeholderTextColor={colors.muted} style={[styles.input, { flex: 1 }]} maxLength={12} />
          <TextInput testID="agent-commission" value={f.commission_pct} onChangeText={(v) => setF({ ...f, commission_pct: v.replace(/[^\d.]/g, "") })} placeholder="Comissão %" placeholderTextColor={colors.muted} keyboardType="decimal-pad" style={[styles.input, { flex: 1 }]} />
          <TextInput testID="agent-credit" value={f.credit_limit} onChangeText={(v) => setF({ ...f, credit_limit: v.replace(/\D/g, "") })} placeholder="Limite crédito" placeholderTextColor={colors.muted} keyboardType="number-pad" style={[styles.input, { flex: 1 }]} />
        </View>
        <ErrorText message={err} testID="agent-error" />
        <Button testID="agent-save" label="Salvar promotor" icon="account-plus" loading={busy}
          onPress={() => run(async () => { await api("/admin/agents", { body: { ...f, commission_pct: Number(f.commission_pct), credit_limit: Number(f.credit_limit) } }); q.refetch(); }, true)} />
      </Card>
      {(q.data ?? []).map((a: any) => (
        <Card key={a.user_id} testID={`agent-${a.code}`}>
          <Text style={styles.cardTitle}>{a.name} · {a.code} {a.active ? "" : "· SUSPENSO"}</Text>
          <Text style={styles.muted}>Comissão {a.commission_pct}% · limite de crédito {fmt(a.credit_limit)} (usado {fmt(a.metrics.credit_used)})</Text>
          <Text style={styles.muted}>Jogadores {a.metrics.players} (ativos 7d: {a.metrics.active_players}) · volume {fmt(a.metrics.volume)} · taxa gerada {fmt(a.metrics.rake_generated)}</Text>
          <Text style={styles.muted}>Comissão {fmt(a.metrics.commission)} · paga {fmt(a.metrics.settled)} · pendente {fmt(a.metrics.pending)}</Text>
          <View style={styles.row}>
            <Button testID={`agent-settle-${a.code}`} label="Acertar" variant="secondary" style={{ flex: 1 }} disabled={!a.metrics.pending}
              onPress={() => run(async () => { await api(`/admin/agents/${a.user_id}/settle`, { body: {} }); q.refetch(); }, true)} />
            <Button testID={`agent-toggle-${a.code}`} label={a.active ? "Suspender" : "Ativar"} variant="ghost" style={{ flex: 1 }}
              onPress={() => run(async () => { await api(`/admin/agents/${a.user_id}/active`, { body: { active: !a.active } }); q.refetch(); }, true)} />
            <Button testID={`agent-remove-${a.code}`} label="Remover" variant="danger" style={{ flex: 1 }}
              onPress={() => run(async () => { await api(`/admin/agents/${a.user_id}`, { method: "DELETE" }); q.refetch(); }, true)} />
          </View>
        </Card>
      ))}
    </>
  );
}

function Users({ owner }: { owner: boolean }) {
  const [term, setTerm] = useState("");
  const q = useQuery({ queryKey: ["admin-users", term], queryFn: () => api<any[]>(`/admin/users?q=${encodeURIComponent(term)}`) });
  const [reason, setReason] = useState("");
  const [amount, setAmount] = useState("");
  const { err, run } = useAct();
  const st = useQuery({ queryKey: ["admin-settings"], queryFn: () => api<any>("/admin/settings") });
  const thr = st.data?.high_value_threshold ?? 1000;
  const why = reason.trim() || "Ação da moderação";
  const sum = (u: any, type: "credit" | "debit"): MoveSummary | undefined => {
    const amt = Number(amount);
    return thr && amt >= thr ? { target: `#${u.player_number ?? "?"} · ${u.name}`, action: type === "credit" ? "Adicionar" : "Remover", amount: amt, current: u.balance } : undefined;
  };
  return (
    <>
      <TextInput testID="admin-user-search" value={term} onChangeText={setTerm} placeholder="Buscar por ID (#15), nome ou e-mail" placeholderTextColor={colors.muted} style={styles.input} autoCapitalize="none" />
      <View style={styles.row}>
        <TextInput testID="admin-reason" value={reason} onChangeText={setReason} placeholder="Motivo (obrigatório p/ auditoria)" placeholderTextColor={colors.muted} style={[styles.input, { flex: 2, minWidth: 0 }]} />
        {owner ? <TextInput testID="admin-amount" value={amount} onChangeText={(v) => setAmount(v.replace(/\D/g, ""))} placeholder="Fichas" keyboardType="number-pad" placeholderTextColor={colors.muted} style={[styles.input, { flex: 1, minWidth: 0 }]} /> : null}
      </View>
      <ErrorText message={err} testID="admin-users-error" />
      {(q.data ?? []).map((u: any) => (
        <Card key={u.user_id} testID={`admin-user-${u.user_id}`}>
          <Text style={styles.cardTitle}><Text style={{ color: colors.gold }}>#{u.player_number ?? "?"}</Text> {u.name} · {fmt(u.balance)} fichas</Text>
          <Text style={styles.muted}>{u.email} · {u.role} · status {u.status}{u.muted ? " · silenciado" : ""}</Text>
          {u.role !== "owner" ? (
            <View style={styles.wrapRow}>
              <Mini id={`mute-${u.user_id}`} label={u.muted ? "Dessilenciar" : "Silenciar"} onPress={() => run(async () => { await api(`/admin/users/${u.user_id}/mute`, { body: { muted: !u.muted, reason: why } }); q.refetch(); })} />
              {(["active", "frozen", "suspended", ...(owner ? ["banned"] : [])] as const).filter((s) => s !== u.status).map((s) => (
                <Mini key={s} id={`status-${s}-${u.user_id}`} label={{ active: "Reativar", frozen: "Congelar", suspended: "Suspender", banned: "Banir" }[s]} danger={s !== "active"}
                  onPress={() => run(async () => { await api(`/admin/users/${u.user_id}/status`, { body: { status: s, reason: why } }); q.refetch(); }, true)} />
              ))}
              {owner ? (
                <>
                  <Mini id={`credit-${u.user_id}`} label="+ Fichas" onPress={() => run(async () => { await api(`/admin/users/${u.user_id}/adjust`, { body: { amount: Number(amount), type: "credit", reason: why } }); q.refetch(); }, true, sum(u, "credit"))} />
                  <Mini id={`debit-${u.user_id}`} label="− Fichas" danger onPress={() => run(async () => { await api(`/admin/users/${u.user_id}/adjust`, { body: { amount: Number(amount), type: "debit", reason: why } }); q.refetch(); }, true, sum(u, "debit"))} />
                  <Mini id={`mod-${u.user_id}`} label={u.role === "moderator" ? "Tirar moderador" : "Tornar moderador"} onPress={() => run(async () => { await api(`/admin/moderators/${u.user_id}`, { body: { enable: u.role !== "moderator" } }); q.refetch(); }, true)} />
                </>
              ) : null}
            </View>
          ) : null}
        </Card>
      ))}
    </>
  );
}

function Mini({ id, label, onPress, danger }: { id: string; label: string; onPress: () => void; danger?: boolean }) {
  return (
    <Pressable testID={`admin-${id}`} onPress={onPress} style={[styles.mini, danger && { borderColor: colors.error }]}>
      <Text style={[styles.miniText, danger && { color: colors.error }]}>{label}</Text>
    </Pressable>
  );
}

export function Requests() {
  const q = useQuery({ queryKey: ["staff-requests"], queryFn: () => api<any[]>("/staff/requests"), refetchInterval: 8000 });
  const { err, run } = useAct();
  return (
    <>
      <ErrorText message={err} testID="requests-error" />
      {!q.data?.length ? <Text style={styles.muted} testID="requests-empty">Nenhum pedido de fichas pendente.</Text> : null}
      {(q.data ?? []).map((r: any) => (
        <Card key={r.req_id} testID={`request-${r.req_id}`}>
          <Text style={styles.cardTitle}>{r.name} · {r.type === "deposit" ? "quer receber" : "quer sacar"} {fmt(r.amount)}</Text>
          {r.note ? <Text style={styles.muted}>{r.note}</Text> : null}
          <View style={styles.row}>
            <Button testID={`request-approve-${r.req_id}`} label="Aprovar" variant="secondary" style={{ flex: 1 }} onPress={() => run(async () => { await api(`/staff/requests/${r.req_id}`, { body: { approve: true } }); q.refetch(); })} />
            <Button testID={`request-reject-${r.req_id}`} label="Recusar" variant="ghost" style={{ flex: 1 }} onPress={() => run(async () => { await api(`/staff/requests/${r.req_id}`, { body: { approve: false } }); q.refetch(); })} />
          </View>
        </Card>
      ))}
    </>
  );
}

function Security() {
  const q = useQuery({ queryKey: ["admin-security"], queryFn: () => api<any[]>("/admin/security"), refetchInterval: 10000 });
  const [totp, setTotp] = useState<any>(null);
  const [code, setCode] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const { err, run } = useAct();
  return (
    <>
      <Card testID="admin-totp">
        <Text style={styles.cardTitle}>Autenticador (2FA, opcional)</Text>
        <Text style={styles.muted}>Use Google Authenticator: depois de ativar, o código será pedido junto com o PIN ao abrir o console.</Text>
        {totp ? (
          <>
            <Text style={styles.cardTitle} selectable testID="admin-totp-secret">{totp.secret}</Text>
            <Text style={styles.muted} selectable>{totp.uri}</Text>
            <TextInput testID="admin-totp-code" value={code} onChangeText={(v) => setCode(v.replace(/\D/g, ""))} maxLength={6} keyboardType="number-pad"
              placeholder="Código de 6 números" placeholderTextColor={colors.muted} style={styles.input} />
            <Button testID="admin-totp-enable" label="Ativar 2FA" onPress={() => run(async () => { await api("/admin/totp/enable", { body: { code } }); setMsg("2FA ativado"); setTotp(null); })} />
          </>
        ) : (
          <Button testID="admin-totp-setup" label="Configurar autenticador" variant="secondary" onPress={() => run(async () => { setTotp(await api("/admin/totp/setup", { body: {} })); }, true)} />
        )}
        <ErrorText message={err} testID="admin-totp-error" />
        {msg ? <Text style={[styles.muted, { color: colors.success }]}>{msg}</Text> : null}
      </Card>
      <Text style={styles.section}>Log de segurança</Text>
      {(q.data ?? []).map((a: any, i: number) => (
        <View key={i} style={styles.audit} testID={`security-${i}`}>
          <Text style={styles.auditTitle}>{a.action.replace("security.", "")} · {a.actor}</Text>
          <Text style={styles.muted}>{new Date(a.at).toLocaleString("pt-BR")} · IP {a.details?.ip} · {a.details?.user_agent?.slice(0, 60)}</Text>
        </View>
      ))}
      {!q.data?.length ? <Text style={styles.muted}>Sem eventos.</Text> : null}
    </>
  );
}

function Audit() {
  const q = useQuery({ queryKey: ["admin-audit"], queryFn: () => api<any[]>("/admin/audit"), refetchInterval: 10000 });
  return (
    <>
      {(q.data ?? []).map((a: any, i: number) => (
        <View key={i} style={styles.audit} testID={`audit-${i}`}>
          <Text style={styles.auditTitle}>{a.action} {a.target_num ? `· #${a.target_num}` : a.target ? `· ${a.target}` : ""}</Text>
          <Text style={styles.muted}>{new Date(a.at).toLocaleString("pt-BR")} · {a.actor_num ? `#${a.actor_num} ` : ""}{a.actor} ({a.role})</Text>
          {a.details && Object.keys(a.details).length ? <Text style={styles.auditDetails} numberOfLines={3}>{JSON.stringify(a.details)}</Text> : null}
        </View>
      ))}
      {!q.data?.length ? <Text style={styles.muted}>Sem registros ainda.</Text> : null}
    </>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.navyBottom },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.sm, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, backgroundColor: colors.hudNavy, borderBottomWidth: 1, borderBottomColor: colors.hudNavyBorder },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900", flex: 1 },
  role: { color: colors.gold, fontWeight: "900", fontSize: 11, borderWidth: 1, borderColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.sm, paddingVertical: 2, marginRight: spacing.sm },
  tabs: { gap: spacing.sm, padding: spacing.sm },
  tab: { flexDirection: "row", alignItems: "center", gap: 4, height: 40, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.hudNavy, borderWidth: 1, borderColor: colors.hudNavyBorder },
  tabOn: { backgroundColor: colors.brand, borderColor: colors.brand },
  tabText: { color: colors.onSurfaceTertiary, fontWeight: "800", fontSize: 13 },
  kpis: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm },
  kpi: { flexGrow: 1, flexBasis: "45%", backgroundColor: colors.hudNavy, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.hudNavyBorder },
  kpiLabel: { color: colors.muted, fontSize: 11, fontWeight: "800", textTransform: "uppercase" },
  kpiValue: { color: colors.gold, fontSize: 22, fontWeight: "900", fontVariant: ["tabular-nums"] },
  card: { backgroundColor: colors.hudNavy, borderRadius: radius.md, padding: spacing.md, gap: spacing.sm, borderWidth: 1, borderColor: colors.hudNavyBorder },
  cardTitle: { color: colors.onSurface, fontWeight: "900", fontSize: 15 },
  muted: { color: colors.onSurfaceTertiary, fontSize: 12 },
  section: { color: colors.neonCyan, fontSize: 12, fontWeight: "900", textTransform: "uppercase", letterSpacing: 1 },
  row: { flexDirection: "row", gap: spacing.sm },
  wrapRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.xs },
  label: { color: colors.muted, fontSize: 12, fontWeight: "800" },
  input: { height: 48, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontSize: 15, fontWeight: "700", borderWidth: 1, borderColor: colors.border },
  toggle: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", backgroundColor: colors.hudNavy, borderRadius: radius.md, paddingHorizontal: spacing.md, minHeight: 52 },
  toggleText: { color: colors.onSurface, fontWeight: "800", flex: 1 },
  kick: { flexDirection: "row", alignItems: "center", gap: 4, minHeight: 32 },
  kickText: { color: colors.error, fontWeight: "700", fontSize: 12 },
  mini: { minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.neonCyan, justifyContent: "center" },
  miniText: { color: colors.neonCyan, fontWeight: "800", fontSize: 12 },
  audit: { borderLeftWidth: 3, borderLeftColor: colors.gold, paddingLeft: spacing.sm, gap: 2 },
  auditTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 13 },
  auditDetails: { color: colors.muted, fontSize: 11 },
});
