import React, { useEffect, useRef, useState } from "react";
import { Animated, StyleSheet, Text, View } from "react-native";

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

/** Latest chat message per seat from the last few seconds (shown as a bubble above the seat). */
export function seatBubbles(room: any): Record<number, string> {
  const now = room?.server_time ?? Date.now() / 1000;
  const out: Record<number, string> = {};
  for (const m of room?.chat ?? []) if (now - m.ts < 4) out[m.seat] = m.text;
  return out;
}

export function SeatTag({ seat, active, sub, badge, testID, timeLeft, winner, bubble }: {
  seat: { name: string; picture?: string | null } | null; active?: boolean; sub?: string; badge?: string; testID: string;
  timeLeft?: number; winner?: boolean; bubble?: string;
}) {
  const pulse = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (!winner) return;
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(pulse, { toValue: 1.12, duration: 380, useNativeDriver: true }),
      Animated.timing(pulse, { toValue: 1, duration: 380, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [winner, pulse]);
  const low = !!active && !!timeLeft && timeLeft <= 10;
  return (
    <View style={styles.wrap}>
      {bubble ? (
        <View style={styles.bubble} testID={`${testID}-bubble`}>
          <Text style={styles.bubbleText} numberOfLines={2}>{bubble}</Text>
        </View>
      ) : null}
      <Animated.View style={[styles.tag, active && styles.tagActive, low && styles.tagLow, winner && styles.tagWin,
        { transform: [{ scale: winner ? pulse : 1 }] }]} testID={testID}>
        <View style={[styles.ring, active && { borderColor: low ? colors.error : colors.success }]}>
          <Avatar name={seat?.name ?? "?"} picture={seat?.picture} size={30} />
        </View>
        <View style={{ flexShrink: 1 }}>
          <Text style={styles.name} numberOfLines={1}>{seat?.name ?? "Vazio"}</Text>
          {sub ? <Text style={styles.sub} numberOfLines={1}>{sub}</Text> : null}
        </View>
        {active && timeLeft ? (
          <View style={[styles.timer, low && { backgroundColor: colors.error }]} testID={`${testID}-timer`}>
            <Text style={styles.timerText}>{timeLeft}</Text>
          </View>
        ) : null}
        {badge ? <View style={styles.badge}><Text style={styles.badgeText}>{badge}</Text></View> : null}
      </Animated.View>
      {winner ? <Text style={styles.win} testID={`${testID}-win`}>WIN</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: "center" },
  ring: { borderWidth: 2, borderColor: colors.gold, borderRadius: 20, padding: 1 },
  tag: {
    flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: "rgba(10,4,25,0.85)",
    paddingVertical: 4, paddingLeft: 4, paddingRight: spacing.sm, borderRadius: radius.pill,
    borderWidth: 2, borderColor: "transparent", maxWidth: 150,
  },
  tagActive: { borderColor: colors.success },
  tagLow: { borderColor: colors.error },
  tagWin: { borderColor: colors.gold, backgroundColor: "rgba(60,40,0,0.9)" },
  name: { color: colors.onSurface, fontSize: 12, fontWeight: "800" },
  sub: { color: colors.brand, fontSize: 11, fontWeight: "700", fontVariant: ["tabular-nums"] },
  timer: { backgroundColor: colors.success, borderRadius: 11, minWidth: 22, height: 22, alignItems: "center", justifyContent: "center", paddingHorizontal: 4 },
  timerText: { color: colors.onSurfaceInverse, fontSize: 11, fontWeight: "900", fontVariant: ["tabular-nums"] },
  badge: { backgroundColor: colors.surfaceInverse, borderRadius: 10, width: 20, height: 20, alignItems: "center", justifyContent: "center" },
  badgeText: { color: colors.onSurfaceInverse, fontSize: 10, fontWeight: "900" },
  win: { position: "absolute", top: "100%", color: colors.gold, fontSize: 16, fontWeight: "900", letterSpacing: 2, marginTop: 2, textShadowColor: "rgba(0,0,0,0.8)", textShadowRadius: 4 },
  bubble: { position: "absolute", bottom: "100%", backgroundColor: colors.surfaceInverse, borderRadius: radius.md, paddingHorizontal: spacing.sm, paddingVertical: 4, marginBottom: 4, maxWidth: 150 },
  bubbleText: { color: colors.onSurfaceInverse, fontSize: 12, fontWeight: "700" },
});
