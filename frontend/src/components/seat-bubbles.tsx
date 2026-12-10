import React, { useEffect, useRef, useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import Animated, { BounceIn, FadeOut } from "react-native-reanimated";

import { colors, radius, spacing } from "@/src/theme";

type El = React.ComponentRef<typeof View>;
type Box = { x: number; y: number; w: number; h: number };
const W = 140;

/** Seat anchors + a top layer: chat/emoji bubbles render above everything (cards, avatars, felt) next to the sender. */
export function useSeatAnchors() {
  const root = useRef<El>(null);
  const anchors = useRef<Record<number, El | null>>({});
  const anchor = (s: number) => (r: El | null) => { anchors.current[s] = r; };
  return { root, anchors, anchor };
}

export function SeatBubbleLayer({ root, anchors, bubbles }: {
  root: React.RefObject<El | null>; anchors: React.MutableRefObject<Record<number, El | null>>; bubbles: Record<number, string>;
}) {
  const [boxes, setBoxes] = useState<Record<string, Box>>({});
  const [size, setSize] = useState({ w: 0, h: 0 });
  const key = Object.entries(bubbles).map(([s, t]) => `${s}:${t}`).join("|");
  useEffect(() => {
    const r = root.current;
    if (!r || !key) return;
    r.measureInWindow((rx, ry, rw, rh) => {
      setSize({ w: rw, h: rh });
      Object.keys(bubbles).forEach((s) => {
        anchors.current[Number(s)]?.measureInWindow((x, y, w, h) => setBoxes((b) => ({ ...b, [s]: { x: x - rx, y: y - ry, w, h } })));
      });
    });
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <View pointerEvents="none" style={styles.layer} testID="seat-bubble-layer">
      {Object.entries(bubbles).map(([s, text]) => {
        const b = boxes[s];
        if (!b || !size.w) return null;
        const below = b.y < size.h * 0.35;  // seats in the top part of the table: bubble goes under the avatar (keeps the score bar clear)
        const left = Math.max(4, Math.min(size.w - W - 4, b.x + b.w / 2 - W / 2));
        const emoji = !/[\p{L}\p{N}]/u.test(text);  // emoji only: shown on its own, no speech balloon
        return (
          <Animated.View key={`${s}-${text}`} entering={BounceIn.duration(420)} exiting={FadeOut}
            style={[emoji ? styles.emojiOnly : styles.bubble, { left }, below ? { top: b.y + b.h + 6 } : { bottom: size.h - b.y + 6 }]} testID={`seat-bubble-${s}`}>
            <Text style={[styles.text, emoji && styles.emoji]} numberOfLines={2}>{text}</Text>
          </Animated.View>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  layer: { ...StyleSheet.absoluteFill, zIndex: 80, elevation: 80 },
  bubble: { position: "absolute", width: W, alignItems: "center", backgroundColor: colors.surfaceInverse, borderRadius: radius.md,
    paddingHorizontal: spacing.sm, paddingVertical: 4, borderWidth: 2, borderColor: colors.gold,
    shadowColor: colors.cardBlack, shadowOpacity: 0.5, shadowRadius: 6, shadowOffset: { width: 0, height: 2 }, elevation: 12 },
  emojiOnly: { position: "absolute", width: W, alignItems: "center" },
  text: { color: colors.onSurfaceInverse, fontSize: 13, fontWeight: "800", textAlign: "center" },
  emoji: { fontSize: 38, lineHeight: 46, textShadowColor: "rgba(0,0,0,0.55)", textShadowRadius: 6, textShadowOffset: { width: 0, height: 2 } },
});
