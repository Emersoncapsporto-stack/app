import React from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing } from "@/src/theme";
import { Icon } from "./ui";

/** Homem / Mulher: only picks the voice of your truco shouts; never shown to other players */
export function GenderPicker({ value, onChange }: { value?: string | null; onChange: (g: "m" | "f") => void }) {
  return (
    <View style={styles.row}>
      {([["m", "Homem", "face-man"], ["f", "Mulher", "face-woman"]] as const).map(([g, label, icon]) => (
        <Pressable key={g} testID={`gender-${g}`} onPress={() => onChange(g)}
          style={[styles.opt, value === g && styles.optOn]} accessibilityState={{ selected: value === g }}>
          <Icon name={icon} size={26} color={value === g ? colors.onBrand : colors.gold} />
          <Text style={[styles.text, value === g && styles.textOn]}>{label}</Text>
        </Pressable>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: "row", gap: spacing.sm, alignSelf: "stretch" },
  opt: { flex: 1, minHeight: 56, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.sm, borderRadius: radius.md, borderWidth: 2, borderColor: colors.gold, backgroundColor: colors.glass },
  optOn: { backgroundColor: colors.gold },
  text: { color: colors.gold, fontWeight: "900", fontSize: 16 },
  textOn: { color: colors.onBrand },
});
