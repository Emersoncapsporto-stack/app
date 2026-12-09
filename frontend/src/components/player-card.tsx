import * as Clipboard from "expo-clipboard";
import React, { useEffect, useState } from "react";
import { Modal, Pressable, StyleSheet, Text, View } from "react-native";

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
          <Pressable testID="player-card-close" style={styles.close} onPress={() => setP(null)}><Text style={styles.closeText}>Fechar</Text></Pressable>
        </Pressable>
      </Pressable>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.md },
  card: { width: 260, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.md, alignItems: "center", gap: spacing.xs },
  name: { color: colors.onSurface, fontSize: 18, fontWeight: "900", maxWidth: "100%" },
  idRow: { flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.navyBottom },
  idText: { color: colors.gold, fontWeight: "900", fontSize: 15, letterSpacing: 1 },
  copied: { color: colors.success, fontWeight: "800", fontSize: 12 },
  close: { minHeight: 44, justifyContent: "center", paddingHorizontal: spacing.lg },
  closeText: { color: colors.muted, fontWeight: "800" },
});
