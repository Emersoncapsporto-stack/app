import { useQuery } from "@tanstack/react-query";
import { useFocusEffect, useRouter } from "expo-router";
import React, { useCallback, useState } from "react";
import { Pressable, RefreshControl, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { CreateRoomModal } from "@/src/components/create-room-modal";
import { Avatar, Button, ChipBalance, ErrorText, Icon, tap } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { shareApp } from "@/src/share";
import { colors, radius, spacing } from "@/src/theme";

const LABEL: Record<string, string> = { paulista: "Paulista", mineiro: "Mineiro", holdem: "Hold'em", omaha: "Omaha" };

export default function Lobby() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user, refresh } = useAuth();
  const [createGame, setCreateGame] = useState<"truco" | "poker" | null>(null);
  const [code, setCode] = useState("");
  const [joinErr, setJoinErr] = useState<string | null>(null);
  const [joining, setJoining] = useState(false);
  const rooms = useQuery({ queryKey: ["my-rooms"], queryFn: () => api<any[]>("/rooms/mine"), refetchInterval: 5000 });

  useFocusEffect(
    useCallback(() => {
      refresh();
      rooms.refetch();
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []),
  );

  const join = async () => {
    const c = code.trim().toUpperCase();
    if (c.length !== 6) return setJoinErr("O código tem 6 caracteres");
    setJoining(true);
    setJoinErr(null);
    try {
      const room = await api(`/rooms/${c}`);
      if (room.my_seat === null && room.game === "truco") await api(`/rooms/${c}/join`, { body: {} });
      setCode("");
      router.push(`/room/${c}`);
    } catch (e: any) {
      setJoinErr(e.message);
    } finally {
      setJoining(false);
    }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.md }]}>
        <View style={styles.row}>
          <Avatar name={user?.name} picture={user?.picture} />
          <View>
            <Text style={styles.hello}>Olá,</Text>
            <Text style={styles.name} numberOfLines={1} testID="lobby-user-name">{user?.name?.split(" ")[0]}</Text>
          </View>
        </View>
        <View style={styles.row}>
          <ChipBalance value={fmt(user?.balance)} testID="lobby-balance" />
          <Pressable testID="lobby-share-app" accessibilityLabel="Compartilhar app" hitSlop={8} onPress={() => { tap(); shareApp(); }}
            style={styles.shareBtn}>
            <Icon name="share-variant" size={22} color={colors.brand} />
          </Pressable>
        </View>
      </View>
      <KeyboardAwareScrollView
        bottomOffset={24}
        contentContainerStyle={[styles.content, { paddingBottom: (usesNativeTabs ? insets.bottom : 0) + spacing.xl }]}
        refreshControl={<RefreshControl refreshing={false} tintColor={colors.brand} onRefresh={() => { refresh(); rooms.refetch(); }} />}
        keyboardShouldPersistTaps="handled"
      >
        <Text style={styles.section}>Escolha o jogo</Text>
        <View style={styles.games}>
          {(["truco", "poker"] as const).map((g) => (
            <Pressable
              key={g}
              testID={`game-card-${g}`}
              onPress={() => { tap(); setCreateGame(g); }}
              style={({ pressed }) => [styles.gameCard, pressed && { transform: [{ scale: 0.97 }] }]}
            >
              <View style={styles.gameIcon}>
                <Icon name={g === "truco" ? "cards-playing-club-multiple" : "poker-chip"} size={30} color={colors.brand} />
              </View>
              <Text style={styles.gameTitle}>{g === "truco" ? "TRUCO" : "POKER"}</Text>
              <Text style={styles.gameSub}>{g === "truco" ? "Paulista · Mineiro\n1x1 ou 2x2" : "Hold'em · Omaha\naté 6 jogadores"}</Text>
              <View style={styles.gameCta}>
                <Icon name="plus" size={16} color={colors.onBrand} />
                <Text style={styles.gameCtaText}>Criar mesa</Text>
              </View>
            </Pressable>
          ))}
        </View>

        <Text style={styles.section}>Entrar com código</Text>
        <View style={styles.joinRow}>
          <TextInput
            testID="join-code-input"
            value={code}
            onChangeText={(t) => setCode(t.toUpperCase())}
            placeholder="EX: K7P2QX"
            placeholderTextColor={colors.muted}
            autoCapitalize="characters"
            maxLength={6}
            style={styles.codeInput}
            returnKeyType="go"
            onSubmitEditing={join}
          />
          <Button testID="join-room-button" label="Entrar" onPress={join} loading={joining} style={{ paddingHorizontal: spacing.xl }} />
        </View>
        <ErrorText message={joinErr} testID="join-room-error" />

        <Text style={styles.section}>Minhas mesas</Text>
        {rooms.data?.length ? (
          rooms.data.map((r) => (
            <Pressable key={r.code} testID={`my-room-${r.code}`} style={styles.roomRow} onPress={() => router.push(`/room/${r.code}`)}>
              <Icon name={r.game === "truco" ? "cards-playing-club" : "poker-chip"} size={24} color={colors.brand} />
              <View style={{ flex: 1 }}>
                <Text style={styles.roomTitle}>{r.game === "truco" ? "Truco" : "Poker"} {LABEL[r.variant]} · {r.code}</Text>
                <Text style={styles.roomSub}>
                  {r.players}/{r.max_players} jogadores · {r.game === "truco" ? "aposta" : "BB"} {fmt(r.stake)} · {r.status === "playing" ? "em jogo" : "aguardando"}
                </Text>
              </View>
              <Icon name="chevron-right" size={22} color={colors.muted} />
            </Pressable>
          ))
        ) : (
          <View style={styles.empty} testID="my-rooms-empty">
            <Icon name="table-furniture" size={28} color={colors.muted} />
            <Text style={styles.emptyText}>Nenhuma mesa ativa. Crie uma e compartilhe o código com seus amigos.</Text>
          </View>
        )}
        {user?.balance === 0 ? (
          <Text style={styles.hint} testID="zero-balance-hint">
            Sem fichas? Peça ao promotor para adicionar fichas na sua conta.
          </Text>
        ) : null}
      </KeyboardAwareScrollView>
      <CreateRoomModal game={createGame} onClose={() => setCreateGame(null)} />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  shareBtn: { width: 44, height: 44, borderRadius: radius.pill, alignItems: "center", justifyContent: "center", backgroundColor: colors.surfaceSecondary },
  header: {
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.md,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.md, flexShrink: 1 },
  hello: { color: colors.muted, fontSize: 12 },
  name: { color: colors.onSurface, fontSize: 18, fontWeight: "800" },
  content: { padding: spacing.lg, gap: spacing.md },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase", marginTop: spacing.sm },
  games: { flexDirection: "row", gap: spacing.md },
  gameCard: {
    flex: 1,
    backgroundColor: colors.tableFelt,
    borderRadius: radius.lg,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.brandSecondary,
    gap: spacing.xs,
  },
  gameIcon: {
    width: 48, height: 48, borderRadius: radius.md, backgroundColor: "rgba(0,0,0,0.3)",
    alignItems: "center", justifyContent: "center", marginBottom: spacing.sm,
  },
  gameTitle: { color: colors.onSurface, fontSize: 26, fontWeight: "900", letterSpacing: 1 },
  gameSub: { color: colors.onSurfaceTertiary, fontSize: 12, lineHeight: 17 },
  gameCta: {
    flexDirection: "row", alignItems: "center", gap: 4, backgroundColor: colors.brand, alignSelf: "flex-start",
    paddingHorizontal: spacing.md, paddingVertical: 6, borderRadius: radius.pill, marginTop: spacing.md,
  },
  gameCtaText: { color: colors.onBrand, fontWeight: "800", fontSize: 12 },
  joinRow: { flexDirection: "row", gap: spacing.sm },
  codeInput: {
    flex: 1, minWidth: 0, width: 0, height: 48, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1,
    borderColor: colors.border, color: colors.onSurface, paddingHorizontal: spacing.lg, fontSize: 18,
    fontWeight: "800", letterSpacing: 4,
  },
  roomRow: {
    flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary,
    padding: spacing.lg, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border,
  },
  roomTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 15 },
  roomSub: { color: colors.muted, fontSize: 12, marginTop: 2 },
  empty: { alignItems: "center", gap: spacing.sm, padding: spacing.xl, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md },
  emptyText: { color: colors.muted, textAlign: "center", fontSize: 14 },
  hint: { color: colors.warning, fontSize: 13, textAlign: "center" },
});
