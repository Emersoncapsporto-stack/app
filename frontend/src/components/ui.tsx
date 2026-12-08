import { MaterialDesignIcons } from "@react-native-vector-icons/material-design-icons";
import * as Haptics from "expo-haptics";
import { Image } from "expo-image";
import React from "react";
import { ActivityIndicator, Platform, Pressable, StyleSheet, Text, View, ViewStyle } from "react-native";

import { API_ORIGIN } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";

export const Icon = MaterialDesignIcons;

export const tap = () => {
  if (Platform.OS !== "web") Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light);
};

type BtnProps = {
  label: string;
  onPress: () => void;
  variant?: "primary" | "secondary" | "ghost" | "danger";
  icon?: string;
  loading?: boolean;
  disabled?: boolean;
  style?: ViewStyle;
  testID: string;
};

export function Button({ label, onPress, variant = "primary", icon, loading, disabled, style, testID }: BtnProps) {
  const bg = {
    primary: colors.brand,
    secondary: colors.brandSecondary,
    ghost: colors.surfaceTertiary,
    danger: colors.error,
  }[variant];
  const fg = {
    primary: colors.onBrand,
    secondary: colors.onBrandSecondary,
    ghost: colors.onSurface,
    danger: colors.onError,
  }[variant];
  return (
    <Pressable
      testID={testID}
      disabled={disabled || loading}
      onPress={() => {
        tap();
        onPress();
      }}
      style={({ pressed }) => [
        styles.btn,
        { backgroundColor: bg, opacity: disabled ? 0.4 : pressed ? 0.8 : 1, transform: [{ scale: pressed ? 0.97 : 1 }] },
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator color={fg} />
      ) : (
        <>
          {icon ? <Icon name={icon as any} size={20} color={fg} /> : null}
          <Text style={[styles.btnText, { color: fg }]}>{label}</Text>
        </>
      )}
    </Pressable>
  );
}

export const AVATAR_ICONS: Record<string, string> = {
  cat: "cat", dog: "dog", robot: "robot-happy", ninja: "ninja", crown: "crown", cowboy: "account-cowboy-hat",
  alien: "alien", skull: "skull", fox: "owl", panda: "panda", rocket: "rocket-launch", star: "star-face",
};

export function Avatar({ name, picture, size = 40 }: { name?: string | null; picture?: string | null; size?: number }) {
  const s = { width: size, height: size, borderRadius: size / 2 };
  if (picture?.startsWith("icon:")) {
    return (
      <View style={[s, styles.avatar, { backgroundColor: colors.gold }]}>
        <Icon name={AVATAR_ICONS[picture.split(":")[1]] ?? "account"} size={size * 0.62} color={colors.onSurfaceInverse} />
      </View>
    );
  }
  if (picture) return <PhotoAvatar name={name} picture={picture} size={size} />;
  return (
    <View style={[s, styles.avatar]}>
      <Text style={[styles.avatarText, { fontSize: size * 0.42 }]}>{(name ?? "?").charAt(0).toUpperCase()}</Text>
    </View>
  );
}

function PhotoAvatar({ name, picture, size }: { name?: string | null; picture: string; size: number }) {
  const [failed, setFailed] = React.useState(false);
  const s = { width: size, height: size, borderRadius: size / 2 };
  if (failed) return <Avatar name={name} size={size} />;  // broken photo -> initial letter
  const uri = picture.startsWith("/") ? `${API_ORIGIN}${picture}` : picture;
  return <Image source={{ uri }} style={[s, styles.avatarBorder]} onError={() => setFailed(true)} />;
}

export function ChipBalance({ value, testID }: { value: string; testID: string }) {
  return (
    <View style={styles.balance} testID={testID}>
      <Icon name="poker-chip" size={18} color={colors.brand} />
      <Text style={styles.balanceText}>{value}</Text>
    </View>
  );
}

export function ErrorText({ message, testID }: { message?: string | null; testID: string }) {
  if (!message) return null;
  return (
    <View style={styles.error} testID={testID}>
      <Icon name="alert-circle" size={16} color={colors.error} />
      <Text style={styles.errorText}>{message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  btn: {
    minHeight: 48,
    borderRadius: radius.md,
    paddingHorizontal: spacing.lg,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: spacing.sm,
  },
  btnText: { fontSize: 15, fontWeight: "800", letterSpacing: 0.5, textTransform: "uppercase" },
  avatar: { backgroundColor: colors.brandTertiary, alignItems: "center", justifyContent: "center" },
  avatarBorder: { borderWidth: 1, borderColor: colors.borderStrong },
  avatarText: { color: colors.brand, fontWeight: "800" },
  balance: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.xs,
    backgroundColor: colors.brandTertiary,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.pill,
  },
  balanceText: { color: colors.brand, fontWeight: "800", fontSize: 16, fontVariant: ["tabular-nums"] },
  error: {
    flexDirection: "row",
    gap: spacing.sm,
    alignItems: "center",
    backgroundColor: "rgba(239,68,68,0.12)",
    padding: spacing.md,
    borderRadius: radius.md,
  },
  errorText: { color: colors.error, flex: 1, fontSize: 14 },
});
