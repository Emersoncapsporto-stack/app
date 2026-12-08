import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const HERO =
  "https://images.unsplash.com/photo-1617783919078-b4d1cffde0b5?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200";

export default function Login() {
  const insets = useSafeAreaInsets();
  const { width, height } = useWindowDimensions();
  const land = width > height;
  const { login, error } = useAuth();
  const [busy, setBusy] = useState(false);

  const brand = (
    <View style={land && styles.colL}>
      <View style={[styles.badge, land && styles.badgeL]}>
        <Icon name="cards-playing-spade" size={land ? 20 : 26} color={colors.onBrand} />
      </View>
      <Text style={[styles.title, land && styles.titleL]} testID="login-title">TRUCO {"&"} POKER VIP</Text>
      <Text style={[styles.subtitle, land && styles.subtitleL]}>Mesas privadas para jogar com amigos e família. Fichas fictícias, dealer automático.</Text>
    </View>
  );
  const actions = (
    <View style={[{ gap: spacing.sm }, land && styles.colR]}>
      <View style={styles.feature}>
        <Icon name="shield-check" size={16} color={colors.success} />
        <Text style={styles.featureText}>Embaralhamento criptográfico no servidor</Text>
      </View>
      <View style={styles.feature}>
        <Icon name="eye-off" size={16} color={colors.success} />
        <Text style={styles.featureText}>Suas cartas só aparecem para você</Text>
      </View>
      <ErrorText message={error} testID="login-error" />
      <Button
        testID="google-login-button"
        label="Entrar com Google"
        icon="google"
        loading={busy}
        onPress={async () => {
          setBusy(true);
          try {
            await login();
          } finally {
            setBusy(false);
          }
        }}
        style={{ marginTop: spacing.xs }}
      />
    </View>
  );

  return (
    <View style={styles.root} testID="login-screen">
      <Image source={{ uri: HERO }} style={StyleSheet.absoluteFill} contentFit="cover" />
      <LinearGradient colors={["rgba(18,18,18,0.35)", colors.surface]} locations={[0, land ? 0.9 : 0.65]} style={StyleSheet.absoluteFill} />
      <ScrollView
        contentContainerStyle={[
          styles.content,
          land && styles.contentL,
          { paddingTop: insets.top + (land ? spacing.md : spacing.xxl), paddingBottom: insets.bottom + spacing.lg, paddingLeft: insets.left + spacing.xl, paddingRight: insets.right + spacing.xl },
        ]}
        keyboardShouldPersistTaps="handled"
      >
        {brand}
        {actions}
      </ScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  content: { flexGrow: 1, justifyContent: "space-between", gap: spacing.xl },
  contentL: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: spacing.xxl },
  colL: { flex: 1, maxWidth: 380 },
  colR: { flex: 1, maxWidth: 360 },
  badge: { width: 48, height: 48, borderRadius: radius.md, backgroundColor: colors.brand, alignItems: "center", justifyContent: "center", marginBottom: spacing.md },
  badgeL: { width: 36, height: 36, marginBottom: spacing.sm },
  title: { color: colors.onSurface, fontSize: 30, fontWeight: "900", lineHeight: 34, letterSpacing: -0.5 },
  titleL: { fontSize: 24, lineHeight: 28 },
  subtitle: { color: colors.onSurfaceTertiary, fontSize: 14, marginTop: spacing.sm, lineHeight: 20, maxWidth: 320 },
  subtitleL: { fontSize: 13, lineHeight: 18 },
  feature: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  featureText: { color: colors.onSurfaceSecondary, fontSize: 13, flexShrink: 1 },
});
