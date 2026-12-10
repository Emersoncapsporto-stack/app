import { usePathname, useRouter } from "expo-router";
import React, { useState } from "react";
import { Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { ChipBalance, Icon, tap } from "@/src/components/ui";
import { soundSettings, startMusic, stopMusic } from "@/src/sound";
import { colors, radius, spacing } from "@/src/theme";

const TABS = [
  { href: "/", label: "Jogar", icon: "cards-playing", id: "play" },
  { href: "/tournaments", label: "Torneios", icon: "trophy", id: "tournaments" },
  { href: "/wallet", label: "Carteira", icon: "wallet", id: "wallet" },
  { href: "/profile", label: "Perfil", icon: "account", id: "profile" },
] as const;

/** Main navigation at the top of the screen, with the chip balance and the sound switch (frees height on a phone lying down). */
export function TopBar() {
  const insets = useSafeAreaInsets();
  const path = usePathname();
  const router = useRouter();
  const { user } = useAuth();
  const { width } = useWindowDimensions();
  const [sfx, setSfx] = useState(soundSettings.get().sfxOn);
  const labels = width >= 600;
  const toggle = () => {
    tap();
    const on = !sfx;
    soundSettings.setSfx(on); soundSettings.setMusic(on); setSfx(on);
    if (on) startMusic(); else stopMusic();
  };
  return (
    <View style={[styles.bar, { paddingTop: insets.top + 4, paddingLeft: insets.left + spacing.sm, paddingRight: insets.right + spacing.sm }]} testID="top-bar">
      <View style={styles.tabs}>
        {TABS.map((t) => {
          const on = t.href === "/" ? path === "/" : path.startsWith(t.href);
          return (
            <Pressable key={t.id} testID={`tab-${t.id}`} accessibilityRole="tab" accessibilityLabel={t.label} accessibilityState={{ selected: on }}
              onPress={() => { tap(); router.navigate(t.href); }} style={[styles.tab, on && styles.tabOn]}>
              <Icon name={t.icon} size={20} color={on ? colors.onBrand : colors.onSurfaceTertiary} />
              {labels || on ? <Text style={[styles.tabText, on && { color: colors.onBrand }]} numberOfLines={1}>{t.label}</Text> : null}
            </Pressable>
          );
        })}
      </View>
      <View style={styles.right}>
        <ChipBalance value={fmt(user?.balance ?? 0)} testID="lobby-balance" />
        <Pressable testID="lobby-sound-toggle" accessibilityLabel="Som" hitSlop={6} style={styles.icon} onPress={toggle}>
          <Icon name={sfx ? "volume-high" : "volume-off"} size={22} color={sfx ? colors.neonCyan : colors.muted} />
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  bar: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: spacing.sm, paddingBottom: 4,
    backgroundColor: colors.surfaceSecondary, borderBottomWidth: 1, borderBottomColor: colors.border },
  tabs: { flexDirection: "row", alignItems: "center", gap: 4, flexShrink: 1 },
  tab: { minHeight: 44, minWidth: 44, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, paddingHorizontal: spacing.sm, borderRadius: radius.pill },
  tabOn: { backgroundColor: colors.brand },
  tabText: { color: colors.onSurfaceTertiary, fontWeight: "800", fontSize: 13 },
  right: { flexDirection: "row", alignItems: "center", gap: 4 },
  icon: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
});
