import { useQuery } from "@tanstack/react-query";
import { usePathname, useRouter } from "expo-router";
import React, { useEffect, useRef, useState } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import Animated, { FadeInUp, FadeOutUp } from "react-native-reanimated";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt, fmtUnit } from "@/src/api";
import { useAuth } from "@/src/auth";
import { colors, radius, spacing } from "@/src/theme";
import { Icon } from "./ui";

/** Small toast at the top with table invites (friends or open lobby invites). The server only sends them
 * to players who are not seated in a game; it hides itself after a few seconds. */
const VARIANT: Record<string, string> = { paulista: "Paulista", mineiro: "Mineiro", holdem: "Hold'em", omaha: "Omaha" };
const gameName = (c: any) => `${c.game === "truco" ? `Truco${c.players === 4 ? " 2x2" : " 1x1"}` : "Poker"}${c.variant && VARIANT[c.variant] ? ` ${VARIANT[c.variant]}` : ""}`;

const stakeText = (c: any) => {
  const v = c.cents ? fmtUnit(c.stake, true) : fmt(c.stake);
  if (c.game === "poker") {
    // the server's small blind (whole-chip tables floor it; micro tables use fixed pairs like 0,02/0,05)
    const sb = c.sb ?? Math.max(1, Math.floor(c.stake / 2));
    return `blinds ${fmtUnit(sb, !!c.cents)}/${v}`;
  }
  return `mesa de ${v} ${c.stake === 1 && !c.cents ? "ficha" : "fichas"}`;
};

export function InviteBanner() {
  const { user } = useAuth();
  const path = usePathname();
  const router = useRouter();
  const insets = useSafeAreaInsets();
  const onTable = path.startsWith("/room/");
  const q = useQuery({ queryKey: ["invite-feed"], queryFn: () => api<any>("/invites/feed"), enabled: !!user?.gender && !onTable, refetchInterval: 8000 });
  const seen = useRef<Set<string>>(new Set());
  const [cur, setCur] = useState<any>(null);
  useEffect(() => {
    if (onTable) return setCur(null);
    const next = (q.data?.invites ?? []).find((i: any) => !seen.current.has(i.iid));
    if (next && !cur) {
      seen.current.add(next.iid);
      setCur(next);
    }
  }, [q.data, onTable, cur]);
  useEffect(() => {
    if (!cur) return;
    const t = setTimeout(() => setCur(null), 7000);
    return () => clearTimeout(t);
  }, [cur]);
  if (!cur || onTable) return null;
  const join = () => { const c = cur.room_code; setCur(null); router.push(`/room/${c}`); };
  return (
    <Animated.View entering={FadeInUp} exiting={FadeOutUp} style={[styles.wrap, { top: insets.top + 4 }]} pointerEvents="box-none">
      <Pressable testID="invite-banner" onPress={join} style={styles.toast}>
        <Icon name={cur.game === "truco" ? "cards-playing-club-multiple" : "poker-chip"} size={18} color={colors.gold} />
        <Text style={styles.text} numberOfLines={2}>
          {cur.to_id ? `${cur.from_name} te chamou` : `${cur.from_name} chama todo mundo`} · {gameName(cur)} · {stakeText(cur)}{cur.free ? ` · ${cur.free} lugar${cur.free > 1 ? "es" : ""}` : ""}
        </Text>
        <Text style={styles.join}>Entrar</Text>
        <Pressable testID="invite-banner-close" hitSlop={14} style={{ minWidth: 44, minHeight: 44, alignItems: "center", justifyContent: "center" }} onPress={() => setCur(null)}><Icon name="close" size={16} color={colors.muted} /></Pressable>
      </Pressable>
    </Animated.View>
  );
}

const styles = StyleSheet.create({
  wrap: { position: "absolute", left: 0, right: 0, alignItems: "center", zIndex: 999 },
  toast: { flexDirection: "row", alignItems: "center", gap: spacing.sm, maxWidth: 460, minHeight: 40, paddingHorizontal: spacing.md, borderRadius: radius.pill, backgroundColor: colors.hudNavy, borderWidth: 1.5, borderColor: colors.gold },
  text: { color: colors.onSurface, fontWeight: "800", fontSize: 13, flexShrink: 1 },
  join: { color: colors.gold, fontWeight: "900", fontSize: 13 },
});
