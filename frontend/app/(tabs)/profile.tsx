import { useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { useQuery } from "@tanstack/react-query";

import { api, fmt } from "@/src/api";
import { InstallAppButton } from "@/src/components/install-app";
import { useAuth } from "@/src/auth";
import { Avatar, Button, Icon } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { shareApp } from "@/src/share";
import { initSound, soundSettings } from "@/src/sound";
import * as Clipboard from "expo-clipboard";
import { openPromoterWhatsApp, PROMOTER_PHONE_LABEL } from "@/src/whatsapp";
import { colors, radius, spacing } from "@/src/theme";

export default function Profile() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user, logout } = useAuth();
  const [snd, setSnd] = useState(soundSettings.get());
  const [copied, setCopied] = useState(false);
  const stats = useQuery({ queryKey: ["my-stats"], queryFn: () => api<any>("/me/stats") });
  const [agentCode, setAgentCode] = useState("");
  const [agentMsg, setAgentMsg] = useState<string | null>(null);
  const staff = user?.admin_role && user.admin_role !== "player";
  useEffect(() => { initSound().then(() => setSnd(soundSettings.get())); }, []);
  if (!user) return null;
  return (
    <ScrollView
      style={styles.root}
      contentContainerStyle={{ padding: spacing.lg, paddingTop: insets.top + spacing.lg, gap: spacing.md, paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }}
    >
      <View style={styles.card}>
        <Avatar name={user.name} picture={user.picture} size={72} />
        <Text style={styles.name} testID="profile-name">{user.name}</Text>
        {user.player_number ? (
          <View style={styles.idRow}>
            <Text style={styles.idText} testID="profile-player-id">ID #{user.player_number}</Text>
            <Pressable testID="profile-copy-id" accessibilityLabel="Copiar ID" hitSlop={8} style={styles.copyBtn}
              onPress={async () => { await Clipboard.setStringAsync(String(user.player_number)); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
              <Icon name={copied ? "check" : "content-copy"} size={16} color={colors.onSurfaceInverse} />
              <Text style={styles.copyText}>{copied ? "Copiado!" : "Copiar ID"}</Text>
            </Pressable>
          </View>
        ) : null}
        <Text style={styles.email}>{user.email}</Text>
        {user.role === "promoter" ? (
          <View style={styles.badge} testID="promoter-badge">
            <Icon name="shield-crown" size={14} color={colors.onBrandTertiary} />
            <Text style={styles.badgeText}>PROMOTOR</Text>
          </View>
        ) : null}
      </View>
      {staff ? (
        <Button testID="profile-admin" label={user.admin_role === "agent" ? "Painel do promotor" : "Console de governança"} icon="shield-crown"
          onPress={() => router.push(user.admin_role === "agent" ? "/agent" : "/painel-gestao-7x")} />
      ) : null}
      <InstallAppButton testID="profile-install-app" />
      <View style={styles.statsRow} testID="profile-stats">
        <View style={styles.statBox}><Text style={styles.infoLabel}>Truco</Text><Text style={styles.statVal}>{stats.data?.truco_rate ?? 0}%</Text>
          <Text style={styles.infoHint}>{stats.data?.truco_wins ?? 0} vitórias / {stats.data?.truco_games ?? 0} partidas</Text></View>
        <View style={styles.statBox}><Text style={styles.infoLabel}>Poker torneios</Text><Text style={styles.statVal}>{stats.data?.poker_rate ?? 0}%</Text>
          <Text style={styles.infoHint}>{stats.data?.poker_itm ?? 0} prêmios / {stats.data?.poker_tournaments ?? 0}</Text></View>
        <View style={styles.statBox}><Text style={styles.infoLabel}>Poker cash</Text>
          <Text style={[styles.statVal, { color: (stats.data?.poker_cash_net ?? 0) >= 0 ? colors.success : colors.error }]}>{fmt(stats.data?.poker_cash_net ?? 0)}</Text>
          <Text style={styles.infoHint}>saldo das mesas</Text></View>
      </View>
      <View style={styles.infoRow} testID="profile-agent">
        <Text style={styles.infoLabel}>Seu promotor</Text>
        {stats.data?.agent ? (
          <Text style={styles.infoValue}>{stats.data.agent.name} · código {stats.data.agent.code}</Text>
        ) : (
          <>
            <Text style={styles.infoHint}>Tem um código de promotor? Vincule para pedir fichas a ele.</Text>
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              <TextInput testID="profile-agent-code" value={agentCode} onChangeText={(t) => setAgentCode(t.toUpperCase())} placeholder="CÓDIGO"
                placeholderTextColor={colors.muted} style={styles.codeInput} autoCapitalize="characters" maxLength={12} />
              <Button testID="profile-agent-link" label="Vincular" onPress={async () => {
                try { const r = await api<any>("/agent/link", { body: { code: agentCode } }); setAgentMsg(`Vinculado a ${r.agent}`); stats.refetch(); }
                catch (e: any) { setAgentMsg(e.message); }
              }} />
            </View>
          </>
        )}
        {user.agent_code ? <Text style={styles.infoHint}>Seu código de promotor: {user.agent_code}</Text> : null}
        {agentMsg ? <Text style={styles.infoHint} testID="profile-agent-msg">{agentMsg}</Text> : null}
      </View>
      <View style={styles.infoRow}>
        <Text style={styles.infoLabel}>Seu ID de jogador</Text>
        <Text style={styles.infoValue} selectable testID="profile-user-id">#{user.player_number ?? "-"}</Text>
        <Text style={styles.infoHint}>Informe este número ao promotor para receber ou retirar fichas.</Text>
      </View>
      <View style={styles.infoRow}>
        <Text style={styles.infoLabel}>Saldo</Text>
        <Text style={styles.infoValue}>{fmt(user.balance)} fichas</Text>
      </View>
      <Button testID="profile-edit" label="Editar nome e foto" icon="account-edit" variant="secondary" onPress={() => router.push("/edit-profile")} />
      <Button testID="profile-share-app" label="Compartilhar o app" icon="share-variant" variant="secondary" onPress={() => shareApp()} />
      <Button testID="profile-whatsapp-promoter" label={`WhatsApp do promotor ${PROMOTER_PHONE_LABEL}`} icon="whatsapp" variant="ghost"
        onPress={() => openPromoterWhatsApp(user.name)} />
      <View style={styles.toggleRow}>
        <Pressable testID="toggle-sfx" style={styles.toggle} onPress={async () => { await soundSettings.setSfx(!snd.sfxOn); setSnd(soundSettings.get()); }}>
          <Icon name={snd.sfxOn ? "volume-high" : "volume-off"} size={22} color={snd.sfxOn ? colors.brand : colors.muted} />
          <Text style={styles.toggleText}>Sons {snd.sfxOn ? "ligados" : "desligados"}</Text>
        </Pressable>
        <Pressable testID="toggle-music" style={styles.toggle} onPress={async () => { await soundSettings.setMusic(!snd.musicOn); setSnd(soundSettings.get()); }}>
          <Icon name={snd.musicOn ? "music" : "music-off"} size={22} color={snd.musicOn ? colors.brand : colors.muted} />
          <Text style={styles.toggleText}>Música {snd.musicOn ? "ligada" : "desligada"}</Text>
        </Pressable>
      </View>
      <Pressable testID="toggle-banter" style={[styles.toggle, styles.toggleSolo]} onPress={async () => { await soundSettings.setBanter(!snd.banterOn); setSnd(soundSettings.get()); }}>
        <Icon name={snd.banterOn ? "chat-processing" : "chat-remove"} size={22} color={snd.banterOn ? colors.brand : colors.muted} />
        <Text style={styles.toggleText}>Falas automáticas na mesa {snd.banterOn ? "ligadas" : "desligadas"}</Text>
      </Pressable>
      <Button testID="profile-friends" label="Meus amigos" icon="account-group" variant="ghost" onPress={() => router.push("/friends")} />
      {user.role === "promoter" ? (
        <Button testID="open-promoter-panel" label="Painel do promotor" icon="shield-crown" onPress={() => router.push("/promoter")} />
      ) : null}
      <Button testID="logout-button" label="Sair" icon="logout" variant="ghost" onPress={logout} />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  idRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: 4 },
  idText: { color: colors.gold, fontSize: 18, fontWeight: "900", fontVariant: ["tabular-nums"] },
  copyBtn: { flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.md, height: 32 },
  copyText: { color: colors.onSurfaceInverse, fontWeight: "900", fontSize: 12 },
  toggleRow: { flexDirection: "row", gap: spacing.sm },
  toggleSolo: { flex: 0, flexGrow: 0, flexShrink: 0, flexBasis: "auto", alignSelf: "stretch" },
  toggle: { flex: 1, flexDirection: "row", alignItems: "center", gap: spacing.sm, height: 48, paddingHorizontal: spacing.md, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary },
  toggleText: { color: colors.onSurface, fontWeight: "700", fontSize: 13 },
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
  statsRow: { flexDirection: "row", gap: spacing.sm },
  statBox: { flex: 1, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, gap: 2 },
  statVal: { color: colors.gold, fontSize: 22, fontWeight: "900", fontVariant: ["tabular-nums"] },
  codeInput: { flex: 1, minWidth: 0, height: 48, backgroundColor: colors.surface, borderRadius: radius.md, paddingHorizontal: spacing.md, color: colors.onSurface, fontWeight: "800", borderWidth: 1, borderColor: colors.border },
});
