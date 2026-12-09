import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { FlatList, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Avatar, Button, ErrorText, Icon } from "@/src/components/ui";
import { shareApp } from "@/src/share";
import { colors, radius, spacing } from "@/src/theme";

export default function Friends() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["friends"], queryFn: () => api<any>("/friends") });
  const [code, setCode] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { user, refresh } = useAuth();
  const [ref, setRef] = useState("");
  const [addMsg, setAddMsg] = useState<string | null>(null);
  const answer = async (rid: string, action: "accept" | "decline") => {
    await api(`/friends/requests/${rid}/${action}`, { method: "POST" }).catch(() => undefined);
    qc.invalidateQueries({ queryKey: ["friends"] });
  };
  const [refMsg, setRefMsg] = useState<string | null>(null);
  const sendRef = async () => {
    setRefMsg(null);
    try {
      const r = await api<any>("/referral", { body: { code: ref.trim() } });
      setRefMsg(`Pronto! ${r.inviter} ganha 1 ficha quando você fizer seu primeiro depósito.`);
      refresh();
      qc.invalidateQueries({ queryKey: ["friends"] });
    } catch (e: any) {
      setRefMsg(e.message);
    }
  };

  const add = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api<any>("/friends", { body: { code: code.trim() } });
      setCode("");
      setAddMsg(r.status === "friends" ? `Você e ${r.name} agora são amigos!` : `Pedido enviado para ${r.name}. Aguarde a resposta.`);
      qc.invalidateQueries({ queryKey: ["friends"] });
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  const remove = async (id: string) => {
    await api(`/friends/${id}`, { method: "DELETE" }).catch(() => undefined);
    qc.invalidateQueries({ queryKey: ["friends"] });
  };

  return (
    <KeyboardAvoidingView behavior="padding" style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="friends-back" hitSlop={8} style={styles.back} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Amigos</Text>
      </View>
      <FlatList
        data={q.data?.friends ?? []}
        keyExtractor={(f) => f.user_id}
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl }}
        keyboardShouldPersistTaps="handled"
        ListHeaderComponent={
          <View style={{ gap: spacing.md, marginBottom: spacing.sm }}>
            <View style={styles.codeCard} testID="my-friend-code-card">
              <Text style={styles.small}>Seu código de amigo</Text>
              <Text style={styles.code} testID="my-friend-code">{q.data?.my_code ?? "..."}</Text>
              <Button testID="share-friend-code" variant="ghost" icon="share-variant" label="Enviar meu código"
                onPress={() => shareApp(`Me adiciona no Truco/Poker! Meu código de amigo: ${q.data?.my_code}`)} />
            </View>
            <Text style={styles.small}>Convide amigos: quando o amigo se cadastrar com seu código e fizer o primeiro depósito, você ganha 1 ficha.</Text>
            {!user?.referred_by ? (
              <>
                <Text style={styles.section}>Quem te convidou?</Text>
                <View style={styles.row}>
                  <TextInput testID="referral-code-input" value={ref} onChangeText={(t) => setRef(t.toUpperCase())} placeholder="CÓDIGO DE CONVITE"
                    placeholderTextColor={colors.muted} autoCapitalize="characters" maxLength={12} style={styles.input} />
                  <Button testID="referral-submit" label="Enviar" disabled={ref.trim().length < 5} onPress={sendRef} />
                </View>
                {refMsg ? <Text style={styles.small} testID="referral-message">{refMsg}</Text> : null}
              </>
            ) : null}
            <Text style={styles.section}>Adicionar amigo</Text>
            <View style={styles.row}>
              <TextInput testID="friend-code-input" value={code} onChangeText={(t) => { setErr(null); setCode(t.toUpperCase()); }}
                placeholder="CÓDIGO DO AMIGO" placeholderTextColor={colors.muted} autoCapitalize="characters" maxLength={12}
                style={styles.input} returnKeyType="done" onSubmitEditing={add} />
              <Button testID="add-friend-button" label="Adicionar" loading={busy} disabled={code.trim().length < 4} onPress={add} />
            </View>
            <ErrorText message={err} testID="add-friend-error" />
            {addMsg ? <Text style={styles.small} testID="add-friend-message">{addMsg}</Text> : null}
            {q.data?.incoming?.length ? <Text style={styles.section}>Pedidos de amizade</Text> : null}
            {(q.data?.incoming ?? []).map((r: any) => (
              <View key={r.rid} style={styles.reqRow} testID={`friend-request-${r.rid}`}>
                <Text style={styles.reqName} numberOfLines={1}>{r.name}</Text>
                <Button testID={`friend-accept-${r.rid}`} label="Aceitar" icon="check" onPress={() => answer(r.rid, "accept")} />
                <Button testID={`friend-decline-${r.rid}`} variant="ghost" label="Recusar" onPress={() => answer(r.rid, "decline")} />
              </View>
            ))}
            {q.data?.outgoing?.length ? (
              <Text style={styles.small} testID="friend-outgoing">Aguardando resposta: {q.data.outgoing.map((r: any) => r.name).join(", ")}</Text>
            ) : null}
            <Text style={styles.section}>Seus amigos</Text>
          </View>
        }
        ListEmptyComponent={<Text style={styles.empty} testID="friends-empty">Nenhum amigo ainda. Troque códigos com a família!</Text>}
        renderItem={({ item }) => (
          <View style={styles.friend} testID={`friend-${item.code}`}>
            <Avatar name={item.name} picture={item.picture} />
            <View style={{ flex: 1 }}>
              <Text style={styles.name}>{item.name}</Text>
              <Text style={styles.small}>Código {item.code}</Text>
            </View>
            <Pressable testID={`remove-friend-${item.code}`} hitSlop={8} style={styles.back} onPress={() => remove(item.user_id)}>
              <Icon name="account-remove" size={22} color={colors.muted} />
            </Pressable>
          </View>
        )}
      />
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  reqRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.hudNavy, borderRadius: radius.md, padding: spacing.sm },
  reqName: { flex: 1, color: colors.onSurface, fontWeight: "800", fontSize: 15 },
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.md, paddingHorizontal: spacing.lg, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  back: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  codeCard: { backgroundColor: colors.brandTertiary, borderRadius: radius.lg, padding: spacing.lg, gap: spacing.sm, borderWidth: 1, borderColor: colors.brand },
  code: { color: colors.brand, fontSize: 34, fontWeight: "900", letterSpacing: 4 },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase" },
  row: { flexDirection: "row", gap: spacing.sm },
  input: { flex: 1, minWidth: 0, height: 48, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, color: colors.onSurface, paddingHorizontal: spacing.lg, fontSize: 16, fontWeight: "800" },
  friend: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  name: { color: colors.onSurface, fontWeight: "800", fontSize: 15 },
  small: { color: colors.muted, fontSize: 12 },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.xl },
});
