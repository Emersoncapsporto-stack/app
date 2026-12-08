import React, { useState } from "react";
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Button, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

/** 000.000.000-00 while typing */
const mask = (v: string) => {
  const d = v.replace(/\D/g, "").slice(0, 11);
  return d.replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
};

/** same check-digit rule as the server */
export const validCpf = (v: string) => {
  const d = v.replace(/\D/g, "");
  if (d.length !== 11 || /^(\d)\1{10}$/.test(d)) return false;
  for (const n of [9, 10]) {
    let tot = 0;
    for (let i = 0; i < n; i++) tot += Number(d[i]) * (n + 1 - i);
    if (Number(d[n]) !== ((tot * 10) % 11) % 10) return false;
  }
  return true;
};

/** Required once per account: one account per CPF. */
export default function CpfScreen() {
  const insets = useSafeAreaInsets();
  const { refresh, logout } = useAuth();
  const [cpf, setCpf] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ok = validCpf(cpf);

  const save = async () => {
    if (!ok) return setErr("CPF inválido. Confira os números digitados.");
    setBusy(true);
    setErr(null);
    try {
      await api("/me/cpf", { body: { cpf } });
      await refresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={[styles.wrap, { paddingTop: insets.top + spacing.xl, paddingBottom: insets.bottom + spacing.lg }]}
      behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <View style={styles.card}>
        <Icon name="card-account-details" size={40} color={colors.gold} />
        <Text style={styles.title}>Confirme seu CPF</Text>
        <Text style={styles.sub}>Cada CPF pode ter apenas uma conta. Ele não aparece para outros jogadores.</Text>
        <TextInput testID="cpf-input" value={cpf} onChangeText={(t) => { setErr(null); setCpf(mask(t)); }} placeholder="000.000.000-00"
          placeholderTextColor={colors.muted} keyboardType="number-pad" maxLength={14} style={[styles.input, cpf.length === 14 && !ok && styles.bad]} />
        {err || (cpf.length === 14 && !ok) ? <Text style={styles.err} testID="cpf-error">{err ?? "CPF inválido. Confira os números digitados."}</Text> : null}
        <Button testID="cpf-save" label="Confirmar CPF" icon="check" loading={busy} disabled={!ok} onPress={save} style={{ alignSelf: "stretch" }} />
        <Pressable testID="cpf-logout" onPress={logout} hitSlop={8} style={styles.link}>
          <Text style={styles.linkText}>Sair da conta</Text>
        </Pressable>
      </View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  wrap: { flex: 1, backgroundColor: colors.surface, justifyContent: "center", padding: spacing.lg },
  card: { width: "100%", maxWidth: 440, alignSelf: "center", backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, padding: spacing.xl, gap: spacing.md, alignItems: "center", borderWidth: 1, borderColor: colors.gold },
  title: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  sub: { color: colors.muted, fontSize: 14, textAlign: "center" },
  input: { alignSelf: "stretch", height: 52, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, color: colors.onSurface,
    fontSize: 20, fontWeight: "800", textAlign: "center", letterSpacing: 1, backgroundColor: colors.surface },
  bad: { borderColor: colors.error },
  err: { color: colors.error, fontWeight: "700", textAlign: "center" },
  link: { minHeight: 44, justifyContent: "center" },
  linkText: { color: colors.muted, fontWeight: "700", textDecorationLine: "underline" },
});
