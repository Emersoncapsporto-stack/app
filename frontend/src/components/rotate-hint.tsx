import React, { useEffect } from "react";
import { usePathname } from "expo-router";
import { StyleSheet, Text, useWindowDimensions, View } from "react-native";
import Animated, { useAnimatedStyle, useSharedValue, withRepeat, withSequence, withTiming } from "react-native-reanimated";

import { Icon } from "@/src/components/ui";
import { colors, spacing } from "@/src/theme";

/** Full-screen "turn your phone" notice while the device is upright: the app is designed to be played lying down. */
export function RotateHint() {
  const { width, height } = useWindowDimensions();
  const r = useSharedValue(0);
  const path = usePathname();
  // login stays usable upright so nobody gets stuck before signing in
  const portrait = height > width && width < 900 && !path.startsWith("/login");
  useEffect(() => {
    if (portrait) r.value = withRepeat(withSequence(withTiming(-90, { duration: 900 }), withTiming(-90, { duration: 500 }), withTiming(0, { duration: 600 })), -1);
  }, [portrait, r]);
  const st = useAnimatedStyle(() => ({ transform: [{ rotate: `${r.value}deg` }] }));
  if (!portrait) return null;
  return (
    <View style={[StyleSheet.absoluteFill, styles.root]} testID="rotate-hint">
      <Animated.View style={st}>
        <Icon name="cellphone" size={96} color={colors.gold} />
      </Animated.View>
      <Text style={styles.title}>Gire o celular</Text>
      <Text style={styles.sub}>O jogo foi feito para jogar com o celular deitado (na horizontal). Desative o bloqueio de rotação se a tela não girar.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { zIndex: 9999, backgroundColor: colors.surface, alignItems: "center", justifyContent: "center", padding: spacing.xl, gap: spacing.lg },
  title: { color: colors.gold, fontSize: 26, fontWeight: "900", textAlign: "center" },
  sub: { color: colors.onSurfaceSecondary, fontSize: 15, textAlign: "center", maxWidth: 320, lineHeight: 21 },
});
