import { useQuery } from "@tanstack/react-query";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { FlatList, Modal, Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { Avatar, Button, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

/** "Chamar amigos" button + sheet that sends an in-app invite for this table. */
export function InviteFriendsButton({ code }: { code: string }) {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState<Record<string, boolean>>({});
  const q = useQuery({ queryKey: ["friends"], queryFn: () => api<any>("/friends"), enabled: open });

  const invite = async (id: string) => {
    try {
      await api("/invites", { body: { room_code: code, friend_id: id } });
      setSent((s) => ({ ...s, [id]: true }));
    } catch {
      // rate limit / full table: leave the button enabled
    }
  };

  return (
    <>
      <Button testID="invite-friends-button" variant="ghost" icon="account-multiple-plus" label="Chamar amigos" onPress={() => setOpen(true)} />
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)} />
        <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing.lg }]} testID="invite-friends-sheet">
          <Text style={styles.title}>Chamar amigos para a mesa</Text>
          <FlatList
            data={q.data?.friends ?? []}
            keyExtractor={(f) => f.user_id}
            style={{ maxHeight: 360 }}
            contentContainerStyle={{ gap: spacing.sm }}
            ListEmptyComponent={
              <View style={{ gap: spacing.md }}>
                <Text style={styles.empty}>Você ainda não tem amigos adicionados.</Text>
                <Button testID="invite-go-friends" variant="secondary" label="Adicionar amigos" onPress={() => { setOpen(false); router.push("/friends"); }} />
              </View>
            }
            renderItem={({ item }) => (
              <View style={styles.row}>
                <Avatar name={item.name} picture={item.picture} />
                <Text style={styles.name} numberOfLines={1}>{item.name}</Text>
                <Button testID={`invite-${item.code}`} label={sent[item.user_id] ? "Convidado" : "Convidar"} icon={sent[item.user_id] ? "check" : "send"}
                  variant={sent[item.user_id] ? "ghost" : "primary"} disabled={sent[item.user_id]} onPress={() => invite(item.user_id)} />
              </View>
            )}
          />
          <Pressable testID="invite-close" style={styles.close} onPress={() => setOpen(false)}>
            <Icon name="close" size={20} color={colors.muted} />
            <Text style={styles.closeText}>Fechar</Text>
          </Pressable>
        </View>
      </Modal>
    </>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay },
  sheet: { backgroundColor: colors.surfaceSecondary, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, padding: spacing.lg, gap: spacing.md },
  title: { color: colors.onSurface, fontSize: 18, fontWeight: "900" },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  name: { flex: 1, color: colors.onSurface, fontWeight: "700", fontSize: 15 },
  empty: { color: colors.muted, textAlign: "center" },
  close: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, height: 44 },
  closeText: { color: colors.muted, fontWeight: "700" },
});
