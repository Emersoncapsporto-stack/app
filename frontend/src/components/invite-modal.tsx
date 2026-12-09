import { useQuery } from "@tanstack/react-query";
import React, { useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { api } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";
import { Avatar, Icon } from "./ui";

/** At the table: invite a friend, or everyone in the lobby, to this table. */
export function InviteButton({ code, style, label }: { code: string; style?: any; label?: string }) {
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [sent, setSent] = useState<Record<string, boolean>>({});
  const q = useQuery({ queryKey: ["friends"], queryFn: () => api<any>("/friends"), enabled: open });
  const send = async (friend_id?: string) => {
    setMsg(null);
    try {
      await api("/invites", { body: { room_code: code, friend_id } });
      if (friend_id) setSent((s) => ({ ...s, [friend_id]: true }));
      setMsg(friend_id ? "Convite enviado!" : "Convite enviado para quem está no salão!");
    } catch (e: any) {
      setMsg(e.message);
    }
  };
  return (
    <>
      <Pressable testID="room-invite" accessibilityLabel="Convidar" hitSlop={6} style={style ?? styles.labelBtn} onPress={() => { setMsg(null); setOpen(true); }}>
        <Icon name="account-plus" size={20} color={colors.gold} />
        {label ? <Text style={styles.btnLabel}>{label}</Text> : null}
      </Pressable>
      <Modal visible={open} transparent animationType="fade" onRequestClose={() => setOpen(false)} supportedOrientations={["landscape", "portrait"]}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={styles.card} testID="invite-modal" onPress={() => undefined}>
            <Text style={styles.title}>Convidar para a mesa</Text>
            <Pressable testID="invite-lobby" onPress={() => send()} style={styles.lobbyBtn}>
              <Icon name="bullhorn" size={18} color={colors.onBrand} />
              <Text style={styles.lobbyText}>Chamar todo mundo do salão</Text>
            </Pressable>
            {msg ? <Text style={styles.msg} testID="invite-msg">{msg}</Text> : null}
            <ScrollView style={{ maxHeight: 180, alignSelf: "stretch" }} contentContainerStyle={{ gap: 6 }}>
              {(q.data?.friends ?? []).map((f: any) => (
                <View key={f.user_id} style={styles.row}>
                  <Avatar name={f.name} picture={f.picture} size={32} />
                  <Text style={styles.name} numberOfLines={1}>{f.name}</Text>
                  <Pressable testID={`invite-friend-${f.user_id}`} disabled={sent[f.user_id]} onPress={() => send(f.user_id)}
                    style={[styles.inv, sent[f.user_id] && { opacity: 0.5 }]}>
                    <Text style={styles.invText}>{sent[f.user_id] ? "Enviado" : "Convidar"}</Text>
                  </Pressable>
                </View>
              ))}
              {q.data && !q.data.friends?.length ? <Text style={styles.msg}>Você ainda não tem amigos. Adicione pelo perfil dos jogadores.</Text> : null}
            </ScrollView>
            <Pressable testID="invite-close" onPress={() => setOpen(false)} style={styles.close}><Text style={styles.closeText}>Fechar</Text></Pressable>
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.md },
  card: { width: "100%", maxWidth: 420, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.md, gap: spacing.sm, alignItems: "center" },
  title: { color: colors.gold, fontSize: 17, fontWeight: "900" },
  btnLabel: { color: colors.gold, fontWeight: "800", fontSize: 14 },
  labelBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold },
  lobbyBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, alignSelf: "stretch", minHeight: 44, borderRadius: radius.pill, backgroundColor: colors.gold },
  lobbyText: { color: colors.onBrand, fontWeight: "900" },
  msg: { color: colors.onSurfaceSecondary, fontSize: 12, textAlign: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  name: { flex: 1, color: colors.onSurface, fontWeight: "700" },
  inv: { minHeight: 36, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold, justifyContent: "center" },
  invText: { color: colors.gold, fontWeight: "800", fontSize: 12 },
  close: { minHeight: 40, justifyContent: "center", paddingHorizontal: spacing.lg },
  closeText: { color: colors.muted, fontWeight: "800" },
});
