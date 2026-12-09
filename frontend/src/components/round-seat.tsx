import React, { useEffect, useRef } from "react";
import { Animated, Pressable, StyleSheet, Text, View } from "react-native";
import Reanimated, { BounceIn, ZoomIn } from "react-native-reanimated";
import Svg, { Circle } from "react-native-svg";

import { colors, radius, spacing } from "@/src/theme";
import { openPlayerCard } from "./player-card";
import { Avatar, Icon } from "./ui";

export type SeatStatus = { text: string; tone: "call" | "fold" | "allin" | "win" | "info" };

type Props = {
  seat: { name: string; picture?: string | null; user_id?: string } | null;
  testID: string;
  size?: number;
  active?: boolean;
  timeLeft?: number;
  total?: number;
  /** chip/coin line under the name */
  coins?: string;
  dealer?: boolean;
  blind?: "SB" | "BB";
  status?: SeatStatus;
  winner?: boolean;
  bubble?: string;
  /** render the chat bubble under the seat (seats at the top edge of the screen) */
  bubbleBelow?: boolean;
  /** metallic frame colour */
  frame?: "gold" | "blue";
  compact?: boolean;
  /** seat is being played by the bot */
  bot?: boolean;
};

const TONE: Record<SeatStatus["tone"], [string, string]> = {
  call: [colors.arcadeRed, colors.onError],
  fold: [colors.muted, colors.onSurface],
  allin: [colors.gold, colors.onSurfaceInverse],
  win: [colors.gold, colors.onSurfaceInverse],
  info: [colors.hudNavy, colors.onSurface],
};

/** Circular avatar with metallic frame, radial turn timer, dealer/blind chips and floating status badge. */
export function RoundSeat({ seat, testID, size = 50, active, timeLeft = 0, total = 40, coins, dealer, blind, status, winner, bubble, bubbleBelow, frame = "gold", compact, bot }: Props) {
  const pulse = useRef(new Animated.Value(1)).current;
  useEffect(() => {
    if (!winner) return;
    const loop = Animated.loop(Animated.sequence([
      Animated.timing(pulse, { toValue: 1.1, duration: 380, useNativeDriver: true }),
      Animated.timing(pulse, { toValue: 1, duration: 380, useNativeDriver: true }),
    ]));
    loop.start();
    return () => loop.stop();
  }, [winner, pulse]);

  const ring = size + 10;
  const r = ring / 2 - 3;
  const circ = 2 * Math.PI * r;
  const frac = active && total ? Math.max(0, Math.min(1, timeLeft / total)) : 0;
  const low = active && timeLeft <= 10;
  const frameColor = winner ? colors.gold : frame === "gold" ? colors.gold : colors.neonCyan;
  const st = winner ? { text: "GANHOU", tone: "win" as const } : status;

  return (
    <View style={styles.wrap} testID={testID}>
      {bubble ? (
        <Reanimated.View key={bubble} entering={BounceIn.duration(420)} style={[styles.bubble, bubbleBelow && styles.bubbleBelow]} testID={`${testID}-bubble`}>
          <Text style={[styles.bubbleText, [...bubble].length <= 2 && styles.bubbleEmoji]} numberOfLines={2}>{bubble}</Text>
          <View style={[styles.bubbleTail, bubbleBelow && styles.bubbleTailUp]} />
        </Reanimated.View>
      ) : null}
      {winner ? (
        <Reanimated.View entering={ZoomIn.springify()} style={styles.crown} testID={`${testID}-crown`} pointerEvents="none">
          <Icon name="crown" size={22} color={colors.gold} />
          {[0, 1, 2, 3].map((i) => <Text key={i} style={[styles.spark, { left: [-14, 26, -6, 20][i], top: [2, 0, 16, 18][i] }]}>✦</Text>)}
        </Reanimated.View>
      ) : null}
      {bot ? <View style={styles.bot} testID={`${testID}-bot`}><Text style={styles.botText}>BOT</Text></View> : null}
      <Animated.View style={{ width: ring, height: ring, transform: [{ scale: winner ? pulse : 1 }] }}>
        <Pressable testID={`${testID}-avatar`} accessibilityLabel={`Ver jogador ${seat?.name ?? ""}`} disabled={!seat?.user_id}
          onPress={() => seat?.user_id && openPlayerCard({ user_id: seat.user_id, name: seat.name, picture: seat.picture })}
          style={[styles.frame, { width: size + 4, height: size + 4, borderRadius: (size + 4) / 2, borderColor: frameColor, top: 3, left: 3 }]}>
          <Avatar name={seat?.name ?? "?"} picture={seat?.picture} size={size - 2} />
        </Pressable>
        {active ? (
          <View style={StyleSheet.absoluteFill} pointerEvents="none">
            <Svg width={ring} height={ring} style={StyleSheet.absoluteFill} testID={`${testID}-timer`}>
              <Circle cx={ring / 2} cy={ring / 2} r={r} stroke={colors.glass} strokeWidth={5} fill="none" />
              <Circle cx={ring / 2} cy={ring / 2} r={r} stroke={low ? colors.error : colors.success} strokeWidth={5} fill="none"
                strokeDasharray={`${circ} ${circ}`} strokeDashoffset={circ * (1 - frac)} strokeLinecap="round"
                transform={`rotate(-90 ${ring / 2} ${ring / 2})`} />
            </Svg>
          </View>
        ) : null}
        {dealer ? <View style={[styles.chip, styles.dealer]} testID={`${testID}-dealer`}><Text style={styles.dealerText}>D</Text></View> : null}
        {blind ? (
          <View style={[styles.chip, styles.blind, { backgroundColor: blind === "BB" ? colors.arcadeOrange : colors.teamBlue }]} testID={`${testID}-${blind.toLowerCase()}`}>
            <Text style={styles.blindText}>{blind}</Text>
          </View>
        ) : null}
        {active && timeLeft ? (
          <View style={[styles.secs, low && { backgroundColor: colors.error }]}><Text style={styles.secsText}>{timeLeft}</Text></View>
        ) : null}
      </Animated.View>
      {st ? (
        <Reanimated.View key={st.text} entering={ZoomIn.springify().damping(10)}
          style={[styles.status, { backgroundColor: TONE[st.tone][0], shadowColor: TONE[st.tone][0] }]} testID={`${testID}-status`}>
          <Text style={[styles.statusText, { color: TONE[st.tone][1] }]} numberOfLines={1}>{st.text}</Text>
        </Reanimated.View>
      ) : null}
      <View style={[styles.plate, compact && { paddingVertical: 1 }]}>
        <Text style={styles.name} numberOfLines={1}>{seat?.name?.split(" ")[0] ?? "Vazio"}</Text>
        {coins ? (
          <View style={styles.coinRow}>
            <Icon name="poker-chip" size={11} color={colors.gold} />
            <Text style={styles.coins} numberOfLines={1}>{coins}</Text>
          </View>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: "center", maxWidth: 96 },
  frame: { position: "absolute", borderWidth: 3, alignItems: "center", justifyContent: "center", backgroundColor: colors.hudNavy,
    shadowColor: colors.gold, shadowOpacity: 0.5, shadowRadius: 6, shadowOffset: { width: 0, height: 0 }, elevation: 6 },
  chip: { position: "absolute", width: 20, height: 20, borderRadius: 10, alignItems: "center", justifyContent: "center", borderWidth: 2, borderColor: colors.cardFront },
  dealer: { right: -2, bottom: -2, backgroundColor: colors.cardFront, borderColor: colors.gold },
  dealerText: { color: colors.cardBlack, fontWeight: "900", fontSize: 10 },
  blind: { left: -2, bottom: -2, width: 24, height: 18, borderRadius: 9 },
  blindText: { color: colors.onInfo, fontWeight: "900", fontSize: 8 },
  secs: { position: "absolute", top: -4, right: -4, minWidth: 20, height: 20, borderRadius: 10, backgroundColor: colors.success, alignItems: "center", justifyContent: "center", paddingHorizontal: 3 },
  secsText: { color: colors.onSuccess, fontSize: 10, fontWeight: "900", fontVariant: ["tabular-nums"] },
  status: { position: "absolute", top: -12, paddingHorizontal: spacing.sm, paddingVertical: 1, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.cardFront, zIndex: 3, maxWidth: 96,
    shadowOpacity: 0.9, shadowRadius: 8, shadowOffset: { width: 0, height: 0 }, elevation: 6 },
  crown: { position: "absolute", top: -30, zIndex: 4, alignItems: "center" },
  spark: { position: "absolute", color: colors.gold, fontSize: 10, textShadowColor: colors.arcadeOrange, textShadowRadius: 4 },
  bot: { position: "absolute", top: 18, right: -6, zIndex: 4, backgroundColor: colors.neonCyan, borderRadius: radius.sm, paddingHorizontal: 4, borderWidth: 1, borderColor: colors.cardFront },
  botText: { color: colors.onSurfaceInverse, fontSize: 9, fontWeight: "900", letterSpacing: 0.5 },
  bubbleEmoji: { fontSize: 26, lineHeight: 30 },
  bubbleTail: { position: "absolute", bottom: -5, alignSelf: "center", width: 10, height: 10, backgroundColor: colors.surfaceInverse, transform: [{ rotate: "45deg" }] },
  statusText: { fontSize: 10, fontWeight: "900", letterSpacing: 0.5 },
  plate: { marginTop: 2, backgroundColor: colors.glass, borderRadius: radius.sm, paddingHorizontal: 6, paddingVertical: 2, alignItems: "center", borderWidth: 1, borderColor: colors.hudNavyBorder, maxWidth: 96 },
  name: { color: colors.onSurface, fontSize: 11, fontWeight: "800" },
  coinRow: { flexDirection: "row", alignItems: "center", gap: 2 },
  coins: { color: colors.gold, fontSize: 10, fontWeight: "800", fontVariant: ["tabular-nums"] },
  bubble: { position: "absolute", bottom: "100%", backgroundColor: colors.surfaceInverse, borderRadius: radius.md, paddingHorizontal: spacing.sm, paddingVertical: 4, marginBottom: 4, width: 130, zIndex: 5 },
  bubbleBelow: { bottom: "auto", top: "100%", marginBottom: 0, marginTop: 4 },
  bubbleTailUp: { bottom: "auto", top: -5 },
  bubbleText: { color: colors.onSurfaceInverse, fontSize: 12, fontWeight: "700", textAlign: "center" },
});
