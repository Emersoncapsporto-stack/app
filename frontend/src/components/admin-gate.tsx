import React, { useEffect, useState } from "react";
import { Modal, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { adminSession, api } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";
import { Button, ErrorText, Icon } from "./ui";

/** Step 1 summary of a high-value manual chip movement (Passo 1 -> Passo 2 + PIN). */
export type MoveSummary = { target: string; action: "Adicionar" | "Remover"; amount: number; current: number };

let pinResolver: ((ok: boolean) => void) | null = null;
let showPin: ((v: boolean) => void) | null = null;
let setSummary: ((s: MoveSummary | null) => void) | null = null;

/** Ask the Master PIN again for a critical action; resolves false if cancelled. */
export function requirePin(summary?: MoveSummary): Promise<boolean> {
  return new Promise((resolve) => {
    pinResolver = resolve;
    setSummary?.(summary ?? null);
    showPin?.(true);
  });
}

/** Runs `fn` with the freshly typed PIN attached (X-Admin-Pin), then forgets it.
 *  With a `summary` (amount >= threshold) the two-step confirmation is shown and the amount is confirmed server-side. */
export async function withPin<T>(fn: () => Promise<T>, summary?: MoveSummary): Promise<T | undefined> {
  if (!(await requirePin(summary))) return undefined;
  adminSession.confirm = summary ? String(summary.amount) : "";
  try {
    return await fn();
  } finally {
    adminSession.pin = "";
    adminSession.confirm = "";
  }
}

/** Server-verified gate: Master PIN (+ optional authenticator code) unlocks staff screens for 15 minutes. */
export function AdminGate({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<any>(null);
  const [pin, setPin] = useState("");
  const [pin2, setPin2] = useState("");
  const [totp, setTotp] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [unlocked, setUnlocked] = useState(adminSession.exp > Date.now());
  const [ask, setAsk] = useState(false);
  const [critPin, setCritPin] = useState("");
  const [summary, setSum] = useState<MoveSummary | null>(null);
  const [step, setStep] = useState(1);

  useEffect(() => {
    showPin = (v) => { setStep(1); setAsk(v); };
    setSummary = setSum;
    api<any>("/admin/security/status").then(setStatus).catch((e) => setErr(e.message));
    const id = setInterval(() => { if (adminSession.exp && adminSession.exp <= Date.now()) setUnlocked(false); }, 5000);
    return () => { clearInterval(id); showPin = null; setSummary = null; };
  }, []);

  const go = async (fn: () => Promise<void>) => {
    setErr(null);
    setBusy(true);
    try { await fn(); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  const unlock = () => go(async () => {
    const r = await api<any>("/admin/elevate", { body: { pin, totp: totp || undefined } });
    adminSession.token = r.token;
    adminSession.exp = Date.now() + r.expires_in * 1000;
    setPin("");
    setTotp("");
    setUnlocked(true);
  });
  const [resetOpen, setResetOpen] = useState(false);
  const [resetCode, setResetCode] = useState("");
  const [ok, setOk] = useState<string | null>(null);
  const resetPin = async () => {
    setBusy(true);
    setErr(null);
    setOk(null);
    try {
      await api("/admin/pin/reset", { body: { reset_code: resetCode, pin } });
      setResetOpen(false);
      setResetCode("");
      setPin2("");
      setOk("PIN redefinido. Toque em Desbloquear com o novo PIN.");
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  const create = () => go(async () => {
    if (!/^\d{6}$/.test(pin)) throw new Error("O PIN deve ter 6 números");
    if (pin !== pin2) throw new Error("Os PINs não conferem");
    await api("/admin/pin", { body: { pin } });
    setStatus({ ...status, pin_set: true });
    setPin2("");
    await unlock();
  });
  const finishAsk = (ok: boolean) => {
    adminSession.pin = ok ? critPin : "";
    setCritPin("");
    setAsk(false);
    pinResolver?.(ok);
    pinResolver = null;
  };

  const modal = (
    <Modal visible={ask} transparent animationType="fade" onRequestClose={() => finishAsk(false)} supportedOrientations={["landscape", "portrait"]}>
      <ScrollView style={{ flex: 1, backgroundColor: colors.overlay }} contentContainerStyle={styles.backdrop} keyboardShouldPersistTaps="handled">
        {summary && step === 1 ? (
          <View style={styles.box} testID="move-summary-modal">
            <Icon name="cash-check" size={32} color={colors.gold} />
            <Text style={styles.title}>Passo 1 de 2 · Revise a movimentação</Text>
            {([["Jogador", summary.target], ["Ação", summary.action], ["Fichas", summary.amount.toLocaleString("pt-BR")],
              ["Saldo atual", summary.current.toLocaleString("pt-BR")],
              ["Novo saldo previsto", (summary.current + (summary.action === "Adicionar" ? summary.amount : -summary.amount)).toLocaleString("pt-BR")]] as const).map(([k, v]) => (
              <View key={k} style={styles.sumRow}>
                <Text style={styles.sumKey}>{k}</Text>
                <Text style={[styles.sumVal, k === "Ação" && { color: summary.action === "Adicionar" ? colors.success : colors.error }]} testID={`move-summary-${k}`}>{v}</Text>
              </View>
            ))}
            <View style={styles.row}>
              <Button testID="move-summary-cancel" label="Cancelar" variant="ghost" style={{ flex: 1 }} onPress={() => finishAsk(false)} />
              <Button testID="move-summary-continue" label="Continuar para Confirmação" style={{ flex: 2 }} onPress={() => setStep(2)} />
            </View>
          </View>
        ) : (
        <View style={styles.box} testID="pin-confirm-modal">
          <Icon name="shield-key" size={32} color={colors.gold} />
          <Text style={styles.title}>{summary ? "Passo 2 de 2 · PIN mestre" : "Confirme seu PIN mestre"}</Text>
          <Text style={styles.sub}>{summary ? `${summary.action} ${summary.amount.toLocaleString("pt-BR")} fichas · ${summary.target}` : "Ação crítica: o PIN é verificado no servidor e registrado na auditoria."}</Text>
          <TextInput testID="pin-confirm-input" value={critPin} onChangeText={(v) => setCritPin(v.replace(/\D/g, ""))} maxLength={6}
            secureTextEntry keyboardType="number-pad" style={styles.input} placeholder="••••••" placeholderTextColor={colors.muted} autoFocus
            onSubmitEditing={() => { if (critPin.length === 6) finishAsk(true); }} />
          <View style={styles.row}>
            <Button testID="pin-confirm-cancel" label="Cancelar" variant="ghost" style={{ flex: 1 }} onPress={() => finishAsk(false)} />
            <Button testID="pin-confirm-ok" label={summary ? "Confirmar Movimentação" : "Confirmar"} style={{ flex: summary ? 2 : 1 }} disabled={critPin.length !== 6} onPress={() => finishAsk(true)} />
          </View>
        </View>
        )}
      </ScrollView>
    </Modal>
  );

  if (unlocked) return <>{children}{modal}</>;
  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={styles.gate} testID="admin-gate" keyboardShouldPersistTaps="handled">
      <View style={styles.box}>
        <Icon name="shield-lock" size={40} color={colors.gold} />
        <Text style={styles.title}>{status && !status.pin_set ? "Crie seu PIN mestre" : "Console protegido"}</Text>
        <Text style={styles.sub}>{status && !status.pin_set ? "6 números. Ele será pedido para abrir o console e confirmar ações críticas." : "Digite seu PIN mestre para desbloquear por 15 minutos."}</Text>
        <TextInput testID="admin-pin-input" value={pin} onChangeText={(v) => setPin(v.replace(/\D/g, ""))} maxLength={6} secureTextEntry
          keyboardType="number-pad" style={styles.input} placeholder="PIN (6 números)" placeholderTextColor={colors.muted}
          onSubmitEditing={() => { if (status?.pin_set && pin.length === 6 && !resetOpen) unlock(); }} />
        {(status && !status.pin_set) || resetOpen ? (
          <TextInput testID="admin-pin-confirm" value={pin2} onChangeText={(v) => setPin2(v.replace(/\D/g, ""))} maxLength={6} secureTextEntry
            keyboardType="number-pad" style={styles.input} placeholder="Repita o PIN" placeholderTextColor={colors.muted} />
        ) : null}
        {status?.totp_enabled ? (
          <TextInput testID="admin-totp-input" value={totp} onChangeText={(v) => setTotp(v.replace(/\D/g, ""))} maxLength={6}
            keyboardType="number-pad" style={styles.input} placeholder="Código do autenticador" placeholderTextColor={colors.muted} />
        ) : null}
        {status?.pin_set && status?.role === "owner" ? (
          resetOpen ? (
            <>
              <Text style={styles.sub}>Esqueceu o PIN? Digite o código de recuperação (o segredo ADMIN_PIN_RESET_CODE que você definiu) e o novo PIN (6 números) duas vezes acima.</Text>
              <TextInput testID="admin-reset-code" value={resetCode} onChangeText={setResetCode} secureTextEntry autoCapitalize="none"
                style={[styles.input, { fontSize: 15, letterSpacing: 1 }]} placeholder="Código de recuperação" placeholderTextColor={colors.muted} />
              <Button testID="admin-reset-confirm" label="Redefinir PIN" icon="lock-reset" loading={busy} disabled={pin.length !== 6 || pin2 !== pin || resetCode.length < 8}
                onPress={resetPin} style={{ alignSelf: "stretch" }} />
              <Text testID="admin-reset-cancel" style={[styles.sub, styles.link]} onPress={() => { setResetOpen(false); setPin(""); setPin2(""); setResetCode(""); setErr(null); }}>Cancelar redefinição</Text>
            </>
          ) : (
            <Text testID="admin-forgot-pin" style={[styles.sub, styles.link]} onPress={() => setResetOpen(true)}>Esqueci meu PIN</Text>
          )
        ) : null}
        <ErrorText message={err} testID="admin-gate-error" />
        {ok ? <Text style={[styles.sub, { color: colors.success, fontWeight: "800" }]} testID="admin-reset-ok">{ok}</Text> : null}
        <Button testID="admin-unlock" label={status && !status.pin_set ? "Criar PIN e entrar" : "Desbloquear"} icon="lock-open" loading={busy}
          disabled={!status || pin.length !== 6 || resetOpen} onPress={status && !status.pin_set ? create : unlock} style={{ alignSelf: "stretch" }} />
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  link: { color: colors.gold, textDecorationLine: "underline", paddingVertical: 14, paddingHorizontal: spacing.md },
  gate: { flexGrow: 1, alignItems: "center", justifyContent: "center", padding: spacing.md },
  backdrop: { flexGrow: 1, alignItems: "center", justifyContent: "center", padding: spacing.md },
  box: { width: "100%", maxWidth: 380, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.md, gap: spacing.sm, alignItems: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900", textAlign: "center" },
  sub: { color: colors.onSurfaceTertiary, fontSize: 13, textAlign: "center" },
  input: { alignSelf: "stretch", height: 48, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontSize: 20, fontWeight: "900", letterSpacing: 4, textAlign: "center", borderWidth: 1, borderColor: colors.border },
  row: { flexDirection: "row", gap: spacing.sm, alignSelf: "stretch" },
  sumRow: { flexDirection: "row", justifyContent: "space-between", alignSelf: "stretch", paddingVertical: 4, borderBottomWidth: 1, borderBottomColor: colors.border },
  sumKey: { color: colors.onSurfaceTertiary, fontSize: 14 },
  sumVal: { color: colors.onSurface, fontSize: 15, fontWeight: "900", flexShrink: 1, textAlign: "right" },
});
