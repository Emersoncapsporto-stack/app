import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import React, { useState } from "react";
import { StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useAuth } from "@/src/auth";
import { Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const HERO =
  "https://images.unsplash.com/photo-1617783919078-b4d1cffde0b5?crop=entropy&cs=srgb&fm=jpg&q=85&w=1200";

export default function Login() {
  const insets = useSafeAreaInsets();
  const { login, error } = useAuth();
  const [busy, setBusy] = useState(false);

  return (
    <View style={styles.root} testID="login-screen">
      <Image source={{ uri: HERO }} style={StyleSheet.absoluteFill} contentFit="cover" />
      <LinearGradient colors={["rgba(18,18,18,0.2)", colors.surface]} locations={[0, 0.65]} style={StyleSheet.absoluteFill} />
      <View style={[styles.content, { paddingTop: insets.top + spacing.xxxl, paddingBottom: insets.bottom + spacing.xl }]}>
        <View>
          <View style={styles.badge}>
            <Icon name="cards-playing-spade" size={28} color={colors.onBrand} />
          </View>
          <Text style={styles.title}>TRUCO &{"\n"}POKER VIP</Text>
          <Text style={styles.subtitle}>Mesas privadas para jogar com amigos e família. Fichas fictícias, dealer automático.</Text>
        </View>
        <View style={{ gap: spacing.md }}>
          <View style={styles.feature}>
            <Icon name="shield-check" size={18} color={colors.success} />
            <Text style={styles.featureText}>Embaralhamento criptográfico no servidor</Text>
          </View>
          <View style={styles.feature}>
            <Icon name="eye-off" size={18} color={colors.success} />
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
            style={{ marginTop: spacing.sm }}
          />
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  content: { flex: 1, paddingHorizontal: spacing.xl, justifyContent: "space-between" },
  badge: {
    width: 56,
    height: 56,
    borderRadius: radius.md,
    backgroundColor: colors.brand,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: spacing.xl,
  },
  title: { color: colors.onSurface, fontSize: 44, fontWeight: "900", lineHeight: 46, letterSpacing: -0.5 },
  subtitle: { color: colors.onSurfaceTertiary, fontSize: 16, marginTop: spacing.md, lineHeight: 22, maxWidth: 320 },
  feature: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  featureText: { color: colors.onSurfaceSecondary, fontSize: 14 },
});
