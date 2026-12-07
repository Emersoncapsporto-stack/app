import { useRouter } from "expo-router";
import React from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { Avatar, Button, Icon } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { shareApp } from "@/src/share";
import { colors, radius, spacing } from "@/src/theme";

export default function Profile() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user, logout } = useAuth();
  if (!user) return null;
  return (
    <ScrollView
      style={styles.root}
      contentContainerStyle={{ padding: spacing.lg, paddingTop: insets.top + spacing.lg, gap: spacing.md, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }}
    >
      <View style={styles.card}>
        <Avatar name={user.name} picture={user.picture} size={72} />
        <Text style={styles.name} testID="profile-name">{user.name}</Text>
        <Text style={styles.email}>{user.email}</Text>
        {user.role === "promoter" ? (
          <View style={styles.badge} testID="promoter-badge">
            <Icon name="shield-crown" size={14} color={colors.onBrandTertiary} />
            <Text style={styles.badgeText}>PROMOTOR</Text>
          </View>
        ) : null}
      </View>
      <View style={styles.infoRow}>
        <Text style={styles.infoLabel}>Seu ID de jogador</Text>
        <Text style={styles.infoValue} selectable testID="profile-user-id">{user.user_id}</Text>
        <Text style={styles.infoHint}>Informe este ID ao promotor para receber ou retirar fichas.</Text>
      </View>
      <View style={styles.infoRow}>
        <Text style={styles.infoLabel}>Saldo</Text>
        <Text style={styles.infoValue}>{fmt(user.balance)} fichas</Text>
      </View>
      <Button testID="profile-share-app" label="Compartilhar o app" icon="share-variant" variant="secondary" onPress={() => shareApp()} />
      {user.role === "promoter" ? (
        <Button testID="open-promoter-panel" label="Painel do promotor" icon="shield-crown" onPress={() => router.push("/promoter")} />
      ) : null}
      <Button testID="logout-button" label="Sair" icon="logout" variant="ghost" onPress={logout} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  card: { alignItems: "center", backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, padding: spacing.xl, gap: spacing.xs },
  name: { color: colors.onSurface, fontSize: 22, fontWeight: "900", marginTop: spacing.sm },
  email: { color: colors.muted, fontSize: 14 },
  badge: { flexDirection: "row", gap: 4, alignItems: "center", backgroundColor: colors.brandTertiary, paddingHorizontal: spacing.md, paddingVertical: 4, borderRadius: radius.pill, marginTop: spacing.sm },
  badgeText: { color: colors.onBrandTertiary, fontWeight: "800", fontSize: 12, letterSpacing: 1 },
  infoRow: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.lg, gap: 4 },
  infoLabel: { color: colors.muted, fontSize: 12, fontWeight: "800", textTransform: "uppercase", letterSpacing: 1 },
  infoValue: { color: colors.onSurface, fontSize: 17, fontWeight: "800" },
  infoHint: { color: colors.muted, fontSize: 12 },
});
