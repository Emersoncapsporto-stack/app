import { useQuery } from "@tanstack/react-query";
import React, { useEffect, useState } from "react";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { api } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";
import { Avatar, Icon } from "./ui";

/** At the table: invite a friend, or everyone in the lobby, to this table. */
export function InviteButton({ code, style, label }: { code: string; style?: any; label?: string }) {
  const [open, setOpen] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [sent, setSent] = useState<Record<string, number>>({});  // friend -> time sent; "Convidar" again after 2 min
  const [, setTick] = useState(0);
  useEffect(() => { if (!open) return; const t = setInterval(() => setTick((x) => x + 1), 5000); return () => clearInterval(t); }, [open]);
  const q = useQuery({ queryKey: ["friends"], queryFn: () => api<any>("/friends"), enabled: open, refetchInterval: open ? 8000 : false });
  const isSent = (id: string) => !!sent[id] && Date.now() - sent[id] < 120_000;
  const send = async (friend_id?: string) => {
    setMsg(null);
    try {
      await api("/invites", { body: { room_code: code, friend_id } });
      if (friend_id) setSent((s) => ({ ...s, [friend_id]: Date.now() }));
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
                <View key={f.user_id} style={styles.row} testID={`invite-row-${f.user_id}`}>
                  <View>
                    <Avatar name={f.name} picture={f.picture} size={32} />
                    <View style={[styles.dot, { backgroundColor: f.online ? colors.success : colors.muted }]} testID={f.online ? `online-${f.user_id}` : `offline-${f.user_id}`} />
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.name} numberOfLines={1}>{f.name}</Text>
                    <Text style={[styles.status, { color: f.online ? colors.success : colors.muted }]}>{f.online ? "Online" : "Offline"}</Text>
                  </View>
                  {f.online ? (
                    <Pressable testID={`invite-friend-${f.user_id}`} disabled={isSent(f.user_id)} onPress={() => send(f.user_id)}
                      style={[styles.inv, isSent(f.user_id) && { opacity: 0.5 }]}>
                      <Text style={styles.invText}>{isSent(f.user_id) ? "Enviado" : "Convidar"}</Text>
                    </Pressable>
                  ) : null}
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
  dot: { position: "absolute", right: -1, bottom: -1, width: 12, height: 12, borderRadius: 6, borderWidth: 2, borderColor: colors.hudNavy },
  status: { fontSize: 11, fontWeight: "700" },
  btnLabel: { color: colors.gold, fontWeight: "800", fontSize: 14 },
  labelBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, minHeight: 44, paddingHorizontal: spacing.lg, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold },
  lobbyBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, alignSelf: "stretch", minHeight: 44, borderRadius: radius.pill, backgroundColor: colors.gold },
  lobbyText: { color: colors.onBrand, fontWeight: "900" },
  msg: { color: colors.onSurfaceSecondary, fontSize: 12, textAlign: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  name: { color: colors.onSurface, fontWeight: "700" },
  inv: { minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.gold, justifyContent: "center" },
  invText: { color: colors.gold, fontWeight: "800", fontSize: 12 },
  close: { minHeight: 40, justifyContent: "center", paddingHorizontal: spacing.lg },
  closeText: { color: colors.muted, fontWeight: "800" },
});
