import * as Clipboard from "expo-clipboard";
import { useQuery } from "@tanstack/react-query";
import React, { useEffect, useState } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";

import { api } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";
import { Avatar, Icon, tap } from "./ui";

type P = { user_id?: string; name: string; picture?: string | null };
let opener: ((p: P) => void) | null = null;

/** Open the public player card (photo, name, short ID). Never shows private data. */
export function openPlayerCard(p: P) {
  if (p?.user_id) opener?.(p);
}

export const shortId = (uid: string) => uid.replace(/^user_/, "").slice(-8).toUpperCase();

/** Mount once per screen (room). */
export function PlayerCardHost() {
  const [p, setP] = useState<P | null>(null);
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    opener = (x) => { setCopied(false); setP(x); };
    return () => { opener = null; };
  }, []);
  const id = p?.user_id ? shortId(p.user_id) : "";
  const stats = useQuery({ queryKey: ["player-stats", p?.user_id], queryFn: () => api<any>(`/players/${p?.user_id}/stats`), enabled: !!p?.user_id, staleTime: 30_000 });
  const d = stats.data;
  const [fBusy, setFBusy] = useState(false);
  const [fErr, setFErr] = useState<string | null>(null);
  const addFriend = async () => {
    tap();
    setFBusy(true);
    setFErr(null);
    try { await api("/friends/by-id", { body: { user_id: p?.user_id } }); await stats.refetch(); } catch (e: any) { setFErr(e.message); } finally { setFBusy(false); }
  };
  return (
    <Modal visible={!!p} transparent animationType="fade" onRequestClose={() => setP(null)} supportedOrientations={["landscape", "portrait"]}>
      <Pressable style={styles.backdrop} onPress={() => setP(null)} testID="player-card-backdrop">
        <Pressable style={styles.card} onPress={() => undefined} testID="player-card">
          <Avatar name={p?.name ?? "?"} picture={p?.picture} size={64} />
          <Text style={styles.name} numberOfLines={1} testID="player-card-name">{p?.name}</Text>
          <Pressable testID="player-card-copy" style={styles.idRow} onPress={async () => { tap(); await Clipboard.setStringAsync(id); setCopied(true); }}>
            <Text style={styles.idText} testID="player-card-id">ID: {id}</Text>
            <Icon name={copied ? "check" : "content-copy"} size={16} color={colors.gold} />
          </Pressable>
          {copied ? <Text style={styles.copied}>ID copiado!</Text> : null}
          <View style={styles.stats} testID="player-card-stats">
            {([["Truco", d ? `${d.truco_wins}/${d.truco_games}` : "…", "vitórias/partidas"], ["Poker", d ? String(d.poker_tables) : "…", "mesas jogadas"],
              ["Torneios", d ? `${d.tournament_prizes}/${d.tournaments}` : "…", "prêmios/jogados"]] as const).map(([l, v, sub]) => (
              <View key={l} style={styles.stat}>
                <Text style={styles.statVal} testID={`player-card-stat-${l}`}>{v}</Text>
                <Text style={styles.statLabel}>{l}</Text>
                <Text style={styles.statSub}>{sub}</Text>
              </View>
            ))}
          </View>
          {d && !d.me ? (
            d.requested ? (
              <View style={styles.friendOn} testID="player-card-requested"><Icon name="clock-outline" size={18} color={colors.gold} /><Text style={[styles.friendOnText, { color: colors.gold }]}>Pedido enviado</Text></View>
            ) : d.is_friend ? (
              <View style={styles.friendOn} testID="player-card-is-friend"><Icon name="account-check" size={18} color={colors.success} /><Text style={styles.friendOnText}>Vocês são amigos</Text></View>
            ) : (
              <Pressable testID="player-card-add-friend" disabled={fBusy} onPress={addFriend} style={({ pressed }) => [styles.friendBtn, (pressed || fBusy) && { opacity: 0.7 }]}>
                <Icon name="account-plus" size={18} color={colors.onBrand} /><Text style={styles.friendText}>Adicionar amigo</Text>
              </Pressable>
            )
          ) : null}
          {fErr ? <Text style={styles.err} testID="player-card-friend-error">{fErr}</Text> : null}
          <Pressable testID="player-card-close" style={styles.close} onPress={() => setP(null)}><Text style={styles.closeText}>Fechar</Text></Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.md },
  card: { width: 300, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.md, alignItems: "center", gap: spacing.xs },
  name: { color: colors.onSurface, fontSize: 18, fontWeight: "900", maxWidth: "100%" },
  idRow: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.navyBottom },
  idText: { color: colors.gold, fontWeight: "900", fontSize: 15, letterSpacing: 1 },
  stats: { flexDirection: "row", gap: spacing.xs, alignSelf: "stretch" },
  stat: { flex: 1, alignItems: "center", backgroundColor: colors.navyBottom, borderRadius: radius.md, paddingVertical: 6 },
  statVal: { color: colors.gold, fontSize: 16, fontWeight: "900" },
  statLabel: { color: colors.onSurface, fontSize: 11, fontWeight: "800" },
  statSub: { color: colors.muted, fontSize: 10 },
  friendBtn: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, alignSelf: "stretch", minHeight: 44, borderRadius: radius.pill, backgroundColor: colors.gold },
  friendText: { color: colors.onBrand, fontWeight: "900", fontSize: 14 },
  friendOn: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44 },
  friendOnText: { color: colors.success, fontWeight: "800" },
  err: { color: colors.error, fontSize: 12, fontWeight: "700", textAlign: "center" },
  copied: { color: colors.success, fontWeight: "800", fontSize: 12 },
  close: { minHeight: 44, justifyContent: "center", paddingHorizontal: spacing.lg },
  closeText: { color: colors.muted, fontWeight: "800" },
});
