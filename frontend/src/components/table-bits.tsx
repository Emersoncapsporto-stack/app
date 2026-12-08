import React, { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing } from "@/src/theme";
import { Avatar } from "./ui";

/** Seconds left on the turn clock, corrected for server/client clock offset. */
export function useCountdown(deadline?: number | null, serverTime?: number) {
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!deadline || !serverTime) return setLeft(0);
    const offset = serverTime - Date.now() / 1000;
    const tick = () => setLeft(Math.max(0, Math.ceil(deadline - (Date.now() / 1000 + offset))));
    tick();
    const id = setInterval(tick, 500);
    return () => clearInterval(id);
  }, [deadline, serverTime]);
  return left;
}

export function SeatTag({ seat, active, sub, badge, testID }: {
  seat: { name: string; picture?: string | null } | null; active?: boolean; sub?: string; badge?: string; testID: string;
}) {
  return (
    <View style={[styles.tag, active && styles.tagActive]} testID={testID}>
      <View style={styles.ring}><Avatar name={seat?.name ?? "?"} picture={seat?.picture} size={30} /></View>
      <View style={{ flexShrink: 1 }}>
        <Text style={styles.name} numberOfLines={1}>{seat?.name ?? "Vazio"}</Text>
        {sub ? <Text style={styles.sub} numberOfLines={1}>{sub}</Text> : null}
      </View>
      {badge ? <View style={styles.badge}><Text style={styles.badgeText}>{badge}</Text></View> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  ring: { borderWidth: 2, borderColor: colors.gold, borderRadius: 20, padding: 1 },
  tag: {
    flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: "rgba(10,4,25,0.85)",
    paddingVertical: 4, paddingLeft: 4, paddingRight: spacing.sm, borderRadius: radius.pill,
    borderWidth: 2, borderColor: "transparent", maxWidth: 140,
  },
  tagActive: { borderColor: colors.brand },
  name: { color: colors.onSurface, fontSize: 12, fontWeight: "800" },
  sub: { color: colors.brand, fontSize: 11, fontWeight: "700", fontVariant: ["tabular-nums"] },
  badge: { backgroundColor: colors.surfaceInverse, borderRadius: 10, width: 20, height: 20, alignItems: "center", justifyContent: "center" },
  badgeText: { color: colors.onSurfaceInverse, fontSize: 10, fontWeight: "900" },
});
