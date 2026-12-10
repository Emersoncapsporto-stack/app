import { useQuery } from "@tanstack/react-query";
import { Image } from "expo-image";
import { LinearGradient } from "expo-linear-gradient";
import { useFocusEffect, useRouter } from "expo-router";
import React, { useCallback, useEffect, useState } from "react";
import { Platform, Pressable, RefreshControl, StyleSheet, Text, TextInput, useWindowDimensions, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt } from "@/src/api";
import { useAuth } from "@/src/auth";
import { CreateRoomModal } from "@/src/components/create-room-modal";
import { SLOT_THEMES } from "@/src/components/slot-fx";
import { InstallAppButton } from "@/src/components/install-app";
import { InstallNag } from "@/src/components/install-nag";
import { Wallpaper } from "@/src/components/loading-screen";
import { Avatar, Button, ErrorText, Icon, tap } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { setInviteCode, shareApp } from "@/src/share";
import { storage } from "@/src/utils/storage";
import { play, startMusic, stopMusic } from "@/src/sound";
import { openPromoterWhatsApp } from "@/src/whatsapp";
import { colors, radius, spacing } from "@/src/theme";

const LABEL: Record<string, string> = { paulista: "Paulista", mineiro: "Mineiro", holdem: "Hold'em", omaha: "Omaha" };

export default function Lobby() {
  const insets = useSafeAreaInsets();
  const { width: winW, height: winH } = useWindowDimensions();
  const land = winW > winH;  // phone lying down: everything smaller so more fits at once
  const router = useRouter();
  const { user, refresh } = useAuth();
  const [createGame, setCreateGame] = useState<"truco" | "poker" | null>(null);
  const [code, setCode] = useState("");
  const [joinErr, setJoinErr] = useState<string | null>(null);
  const [joining, setJoining] = useState(false);
  const rooms = useQuery({ queryKey: ["my-rooms"], queryFn: () => api<any[]>("/rooms/mine"), refetchInterval: 5000 });
  const invites = useQuery({ queryKey: ["invites"], queryFn: () => api<any[]>("/invites"), refetchInterval: 5000 });
  const openRooms = useQuery({ queryKey: ["open-rooms"], queryFn: () => api<any[]>("/rooms/open"), refetchInterval: 5000 });
  const [quick, setQuick] = useState<string | null>(null);
  const staff = user?.admin_role && user.admin_role !== "player";
  useEffect(() => {
    setInviteCode(user?.friend_code);
    (async () => {
      // invite link (?ref=CODE) opened on the web: remember it, then apply once the player is logged in
      if (Platform.OS === "web") {
        const ref = new URLSearchParams(window.location.search).get("ref");
        if (ref) await storage.setItem("ref_code", ref.toUpperCase());
      }
      const saved = await storage.getItem("ref_code", "");
      if (saved && user && !user.referred_by) {
        await api("/referral", { body: { code: saved } }).catch(() => undefined);
        await storage.removeItem("ref_code");
      }
    })();
  }, [user?.user_id]); // eslint-disable-line react-hooks/exhaustive-deps
  const [quickErr, setQuickErr] = useState<string | null>(null);

  useFocusEffect(
    useCallback(() => {
      refresh();
      rooms.refetch();
      startMusic();
      return () => stopMusic();
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []),
  );

  const quickMatch = async (key: string, body: any) => {
    tap();
    setQuick(key);
    setQuickErr(null);
    try {
      const r = await api<any>("/quickmatch", { body });
      play("deal");
      router.push(`/room/${r.code}`);
    } catch (e: any) {
      setQuickErr(e.message);
    } finally {
      setQuick(null);
    }
  };
  const freeMatch = async (key: string, players: number) => {
    tap();
    setQuick(key);
    setQuickErr(null);
    try {
      const r = await api<any>("/rooms/free", { body: { players } });
      play("deal");
      router.push(`/room/${r.code}`);
    } catch (e: any) {
      setQuickErr(e.message);
    } finally {
      setQuick(null);
    }
  };
  const acceptInvite = async (inv: any) => {
    if (inv.invite_id) await api(`/invites/${inv.invite_id}/dismiss`, { body: {} }).catch(() => undefined);
    invites.refetch();
    try {
      const room = await api<any>(`/rooms/${inv.code}`);
      if (room.my_seat === null && room.game === "truco") await api(`/rooms/${inv.code}/join`, { body: {} });
      router.push(`/room/${inv.code}`);
    } catch (e: any) {
      setJoinErr(e.message);
    }
  };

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
      <Wallpaper dim={0.62} />
      <View style={[styles.header, { paddingTop: insets.top + (land ? spacing.xs : spacing.md) }, land && L.header]}>
        <View style={[styles.row, { flexShrink: 1, minWidth: 0 }]}>
          <Avatar name={user?.name} picture={user?.picture} />
          <View style={{ flexShrink: 1, minWidth: 0 }}>
            <Text style={styles.hello}>Olá,</Text>
            <Text style={styles.name} numberOfLines={1} testID="lobby-user-name">{user?.name?.split(" ")[0]}</Text>
          </View>
        </View>
        <View style={[styles.row, { gap: 4, flexShrink: 0 }]}>
          <Pressable testID="lobby-daily-gift" accessibilityLabel="Tarefas e bônus" hitSlop={6} style={styles.shareBtn} onPress={() => { tap(); router.push("/rewards"); }}>
            <Icon name="gift" size={22} color={colors.gold} />
          </Pressable>
          <Pressable testID="lobby-whatsapp-chips" accessibilityLabel="Fichas pelo WhatsApp" hitSlop={6} style={styles.waBtn} onPress={() => { tap(); openPromoterWhatsApp(user?.name); }}>
            <Icon name="whatsapp" size={20} color="#FFFFFF" />
            <Text style={styles.waText}>Fichas</Text>
          </Pressable>
          <Pressable testID="lobby-friends" accessibilityLabel="Amigos" hitSlop={6} style={styles.shareBtn} onPress={() => { tap(); router.push("/friends"); }}>
            <Icon name="account-group" size={22} color={colors.info} />
          </Pressable>
          {staff ? (
            <Pressable testID="lobby-admin" accessibilityLabel="Governança" hitSlop={6} style={styles.shareBtn}
              onPress={() => { tap(); router.push(user?.admin_role === "agent" ? "/agent" : "/painel-gestao-7x"); }}>
              <Icon name={user?.admin_role === "agent" ? "account-tie" : "shield-crown"} size={22} color={colors.gold} />
            </Pressable>
          ) : null}
          <Pressable testID="lobby-share-app" accessibilityLabel="Compartilhar app" hitSlop={8} onPress={() => { tap(); shareApp(); }}
            style={styles.shareBtn}>
            <Icon name="share-variant" size={22} color={colors.brand} />
          </Pressable>
        </View>
      </View>
      <KeyboardAwareScrollView
        bottomOffset={24}
        contentContainerStyle={[styles.content, land && L.content, { paddingBottom: (usesNativeTabs ? insets.bottom : 0) + (land ? 64 : 96) }]}
        refreshControl={<RefreshControl refreshing={false} tintColor={colors.brand} onRefresh={() => { refresh(); rooms.refetch(); }} />}
        keyboardShouldPersistTaps="handled"
      >
        {(invites.data ?? []).map((inv) => (
          <View key={inv.invite_id} style={styles.invite} testID={`invite-banner-${inv.code}`}>
            <Icon name="email-fast" size={24} color={colors.onBrand} />
            <Text style={styles.inviteText} numberOfLines={2}>{inv.from_name} te chamou para {inv.game === "truco" ? "o truco" : "o poker"}!</Text>
            <Pressable testID={`invite-accept-${inv.code}`} style={styles.inviteBtn} onPress={() => acceptInvite(inv)}>
              <Text style={styles.inviteBtnText}>Entrar</Text>
            </Pressable>
            <Pressable testID={`invite-dismiss-${inv.code}`} hitSlop={8} onPress={async () => { await api(`/invites/${inv.invite_id}/dismiss`, { body: {} }); invites.refetch(); }}>
              <Icon name="close" size={20} color={colors.onBrand} />
            </Pressable>
          </View>
        ))}

        <Text style={[styles.section, land && L.section]}>Partida rápida</Text>
        <View style={[styles.games, land && L.games]}>
          {[
            { key: "qt", label: "Truco 1v1", sub: "Paulista · aposta 10", body: { game: "truco", variant: "paulista", stake: 10, players: 2 } },
            { key: "qt4", label: "Truco 2v2", sub: "Paulista · duplas", body: { game: "truco", variant: "paulista", stake: 10, players: 4 } },
          ].map((q) => (
            <Pressable key={q.key} testID={`quick-${q.key}`} disabled={!!quick} onPress={() => quickMatch(q.key, q.body)}
              style={({ pressed }) => [{ flex: 1 }, pressed && { transform: [{ scale: 0.97 }] }]}>
              <LinearGradient colors={[colors.quickA, colors.quickB]} style={[styles.quick, land && L.quick]}>
                <Icon name={quick === q.key ? "timer-sand" : "lightning-bolt"} size={26} color={colors.onBrand} />
                <View style={{ flex: 1 }}>
                  <Text style={[styles.quickTitle, land && L.quickTitle]}>{q.label}</Text>
                  <Text style={styles.quickSub}>{quick === q.key ? "Procurando mesa..." : q.sub}</Text>
                </View>
              </LinearGradient>
            </Pressable>
          ))}
        </View>
        <View style={[styles.games, land && L.games]}>
          {[
            { key: "qp", label: "Poker Cash", sub: "Hold'em · blinds 5/10", icon: "poker-chip", onPress: () => quickMatch("qp", { game: "poker", variant: "holdem", stake: 10 }) },
            { key: "qtour", label: "Torneios", sub: "Hora, rebuy e add-on", icon: "trophy", onPress: () => router.push("/tournaments") },
          ].map((q) => (
            <Pressable key={q.key} testID={`quick-${q.key}`} disabled={!!quick} onPress={() => { tap(); q.onPress(); }}
              style={({ pressed }) => [{ flex: 1 }, pressed && { transform: [{ scale: 0.97 }] }]}>
              <LinearGradient colors={q.key === "qp" ? [colors.pokerA, colors.pokerB] : [colors.arcadePurple, colors.arcadePurpleDark]} style={[styles.quick, land && L.quick]}>
                <Icon name={quick === q.key ? "timer-sand" : (q.icon as any)} size={26} color={colors.gold} />
                <View style={{ flex: 1 }}>
                  <Text style={[styles.quickTitle, { color: colors.onSurface }]}>{q.label}</Text>
                  <Text style={[styles.quickSub, { color: colors.onSurfaceTertiary }]}>{quick === q.key ? "Procurando mesa..." : q.sub}</Text>
                </View>
              </LinearGradient>
            </Pressable>
          ))}
        </View>
        <Text style={[styles.section, land && L.section]}>Truco grátis · sem fichas</Text>
        <View style={[styles.games, land && L.games]}>
          {[
            { key: "f2", label: "Grátis 1x1", sub: "Treino · sem custo e sem prêmio", players: 2 },
            { key: "f4", label: "Grátis 2x2", sub: "Duplas · sem custo e sem prêmio", players: 4 },
          ].map((q) => (
            <Pressable key={q.key} testID={`free-${q.key}`} disabled={!!quick} onPress={() => freeMatch(q.key, q.players)}
              style={({ pressed }) => [{ flex: 1 }, pressed && { transform: [{ scale: 0.97 }] }]}>
              <LinearGradient colors={[colors.arcadeGreen, colors.arcadeGreenDark]} style={[styles.quick, land && L.quick]}>
                <Icon name={quick === q.key ? "timer-sand" : "cards-playing-outline"} size={26} color={colors.onSurface} />
                <View style={{ flex: 1 }}>
                  <Text style={[styles.quickTitle, { color: colors.onSurface }, land && L.quickTitle]}>{q.label}</Text>
                  <Text style={[styles.quickSub, { color: colors.onSurface }]}>{quick === q.key ? "Montando a mesa..." : q.sub}</Text>
                </View>
              </LinearGradient>
            </Pressable>
          ))}
        </View>
        {land ? null : <InstallAppButton testID="lobby-install-app" />}
        <ErrorText message={quickErr} testID="quick-error" />

        {land && !openRooms.data?.length ? null : <Text style={[styles.section, land && L.section]}>Mesas livres</Text>}
        {openRooms.data?.length ? (
          openRooms.data.map((r) => (
            <Pressable key={r.code} testID={`open-room-${r.code}`} style={styles.roomRow} onPress={() => acceptInvite({ code: r.code, invite_id: "" })}>
              <Icon name={r.game === "truco" ? "cards-playing-club" : "poker-chip"} size={24} color={colors.gold} />
              <View style={{ flex: 1 }}>
                <Text style={styles.roomTitle}>{r.game === "truco" ? "Truco" : "Poker"} {LABEL[r.variant]} · {r.host ?? ""}</Text>
                <Text style={styles.roomSub}>{r.players}/{r.max_players} jogadores · {r.game === "truco" ? `aposta ${fmt(r.stake)}` : r.micro ? `micro ${r.micro.replace(/\./g, ",")}` : `BB ${fmt(r.stake)}`}</Text>
              </View>
              <View style={styles.joinPill}><Text style={styles.joinPillText}>Entrar</Text></View>
            </Pressable>
          ))
        ) : land ? null : (
          <Text style={styles.roomSub} testID="open-rooms-empty">Nenhuma mesa livre agora. Use a Partida rápida ou crie uma mesa livre.</Text>
        )}

        <Text style={[styles.section, land && L.section]}>Escolha o jogo</Text>
        <View style={[styles.games, land && L.games]}>
          {(["truco", "poker"] as const).map((g) => (
            <Pressable
              key={g}
              testID={`game-card-${g}`}
              onPress={() => { tap(); setCreateGame(g); }}
              style={({ pressed }) => [{ flex: 1 }, pressed && { transform: [{ scale: 0.97 }] }]}
            >
              <LinearGradient colors={g === "truco" ? [colors.trucoA, colors.trucoB] : [colors.pokerA, colors.pokerB]} style={[styles.gameCard, land && L.gameCard]}>
              <View style={[styles.gameIcon, land && L.gameIcon]}>
                <Icon name={g === "truco" ? "cards-playing-club-multiple" : "poker-chip"} size={land ? 20 : 30} color={colors.gold} />
              </View>
              <Text style={[styles.gameTitle, land && L.gameTitle]}>{g === "truco" ? "TRUCO" : "POKER"}</Text>
              {land ? <View style={{ flex: 1 }} /> : <Text style={styles.gameSub}>{g === "truco" ? "Paulista · Mineiro\n1x1 ou 2x2" : "Hold'em · Omaha\naté 9 jogadores"}</Text>}
              <View style={styles.gameCta}>
                <Icon name="plus" size={16} color={colors.onBrand} />
                <Text style={styles.gameCtaText}>Criar mesa</Text>
              </View>
              </LinearGradient>
            </Pressable>
          ))}
        </View>
        <Text style={[styles.section, land && L.section]}>Slots</Text>
        <View style={styles.slotRow}>
          {([["tiger", "🐯", "TIGRE DA SORTE", "Re-giro do Tigre", colors.slotTop, colors.slotBottom],
            ["dragon", "🐲", "DRAGÃO DOURADO", "Multiplica até 10x", colors.dragonTop, colors.dragonBottom],
            ["carnaval", "🦜", "CARNAVAL DA SORTE", "Bloco de re-giros", colors.carnavalTop, colors.carnavalBottom]] as const).map(([id, emo, name, sub, a, b]) => (
            <Pressable key={id} testID={id === "tiger" ? "game-card-slot" : `game-card-slot-${id}`} onPress={() => { tap(); router.push(id === "tiger" ? "/slot" : `/slot?game=${id}`); }}
              style={({ pressed }) => [{ flex: 1 }, pressed && { transform: [{ scale: 0.97 }] }]}>
              <LinearGradient colors={[a, b]} start={{ x: 0, y: 0 }} end={{ x: 1, y: 1 }} style={[styles.slotCard, land && L.slotCard]}>
                <Image source={SLOT_THEMES[id].art.mascot} style={[styles.slotArt, land && L.slotArt]} contentFit="contain" accessibilityLabel={emo} />
                <Text style={styles.slotTitle} numberOfLines={2}>{name}</Text>
                <Text style={styles.gameSub}>{sub}</Text>
                <View style={styles.gameCta}>
                  <Icon name="play" size={16} color={colors.onBrand} />
                  <Text style={styles.gameCtaText}>Jogar</Text>
                </View>
              </LinearGradient>
            </Pressable>
          ))}
        </View>

        <Text style={[styles.section, land && L.section]}>Entrar com código</Text>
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

        <Text style={[styles.section, land && L.section]}>Minhas mesas</Text>
        {rooms.data?.length ? (
          rooms.data.map((r) => (
            <Pressable key={r.code} testID={`my-room-${r.code}`} style={styles.roomRow} onPress={() => router.push(`/room/${r.code}`)}>
              <Icon name={r.game === "truco" ? "cards-playing-club" : "poker-chip"} size={24} color={colors.brand} />
              <View style={{ flex: 1 }}>
                <Text style={styles.roomTitle}>{r.game === "truco" ? "Truco" : "Poker"} {LABEL[r.variant]} · {r.code}</Text>
                <Text style={styles.roomSub}>
                  {r.players}/{r.max_players} jogadores · {r.game === "truco" ? `aposta ${fmt(r.stake)}` : r.micro ? `micro ${r.micro.replace(/\./g, ",")}` : `BB ${fmt(r.stake)}`} · {r.status === "playing" ? "em jogo" : "aguardando"}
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
            Sem fichas? Toque em Fichas para falar com o promotor no WhatsApp.
          </Text>
        ) : null}
      </KeyboardAwareScrollView>
      <CreateRoomModal game={createGame} onClose={() => setCreateGame(null)} />
      <InstallNag />
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.lobbyBottom },
  invite: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.brand, borderRadius: radius.md, padding: spacing.md },
  inviteText: { flex: 1, color: colors.onBrand, fontWeight: "800", fontSize: 14 },
  inviteBtn: { backgroundColor: colors.onBrand, paddingHorizontal: spacing.md, height: 36, borderRadius: radius.pill, justifyContent: "center" },
  inviteBtnText: { color: colors.brand, fontWeight: "900" },
  joinPill: { backgroundColor: colors.brand, paddingHorizontal: spacing.md, height: 36, borderRadius: radius.pill, justifyContent: "center" },
  joinPillText: { color: colors.onBrand, fontWeight: "900" },
  shortcuts: { flexDirection: "row", justifyContent: "space-between" },
  shortcut: { alignItems: "center", gap: 6, width: 72 },
  shortcutIcon: { width: 56, height: 56, borderRadius: 18, alignItems: "center", justifyContent: "center" },
  shortcutText: { color: colors.onSurface, fontSize: 12, fontWeight: "800" },
  quick: { flexDirection: "row", alignItems: "center", gap: spacing.sm, padding: spacing.md, borderRadius: radius.lg, minHeight: 72 },
  quickTitle: { color: colors.onBrand, fontWeight: "900", fontSize: 16 },
  quickSub: { color: colors.onBrand, fontSize: 11, fontWeight: "600" },
  shareBtn: { width: 44, height: 44, borderRadius: radius.pill, alignItems: "center", justifyContent: "center", backgroundColor: colors.surfaceSecondary },
  waBtn: { height: 44, minWidth: 44, paddingHorizontal: 12, borderRadius: radius.pill, flexDirection: "row", gap: 6, alignItems: "center", justifyContent: "center", backgroundColor: "#25D366" },
  waText: { color: "#FFFFFF", fontWeight: "900", fontSize: 13 },
  header: {
    paddingHorizontal: spacing.lg,
    paddingBottom: spacing.md,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
  },
  row: { flexDirection: "row", alignItems: "center", gap: spacing.md, flexShrink: 1 },
  hello: { color: colors.muted, fontSize: 12 },
  name: { color: colors.onSurface, fontSize: 18, fontWeight: "800" },
  content: { padding: spacing.lg, gap: spacing.md },
  section: { color: colors.gold, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase", marginTop: spacing.sm },
  games: { flexDirection: "row", gap: spacing.md },
  slotRow: { flexDirection: "row", gap: spacing.sm },
  freeBadge: { position: "absolute", top: 8, right: 8, backgroundColor: colors.arcadeGreen, borderRadius: radius.pill, paddingHorizontal: 8, paddingVertical: 2, borderWidth: 1, borderColor: colors.gold, zIndex: 2 },
  freeBadgeText: { color: colors.onSurface, fontSize: 9, fontWeight: "900", letterSpacing: 0.5 },
  slotCard: { alignItems: "center", gap: 4, borderRadius: radius.lg, padding: spacing.sm, paddingTop: spacing.lg, borderWidth: 2, borderColor: colors.gold },
  slotArt: { width: 76, height: 76 },
  slotTitle: { color: colors.gold, fontWeight: "900", fontSize: 12, textAlign: "center", minHeight: 30 },
  gameCard: {
    flex: 1,
    borderRadius: radius.lg,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.gold,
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
    flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: "rgba(255,255,255,0.08)",
    padding: spacing.lg, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border,
  },
  roomTitle: { color: colors.onSurface, fontWeight: "800", fontSize: 15 },
  roomSub: { color: colors.muted, fontSize: 12, marginTop: 2 },
  empty: { alignItems: "center", gap: spacing.sm, padding: spacing.xl, backgroundColor: "rgba(255,255,255,0.08)", borderRadius: radius.md },
  emptyText: { color: colors.muted, textAlign: "center", fontSize: 14 },
  hint: { color: colors.warning, fontSize: 13, textAlign: "center" },
});

// landscape overrides: ~35% smaller so several game cards are visible without scrolling
const L = StyleSheet.create({
  header: { paddingBottom: spacing.xs },
  content: { paddingVertical: spacing.xs, paddingHorizontal: spacing.md, gap: 6 },
  shortcuts: { justifyContent: "flex-start", gap: spacing.md },
  shortcut: { width: "auto", flexDirection: "row", alignItems: "center", gap: 6, minHeight: 44 },
  shortcutIcon: { width: 28, height: 28, borderRadius: 8 },
  shortcutText: { marginTop: 0, fontSize: 11 },
  quick: { minHeight: 44, paddingVertical: 0, paddingHorizontal: spacing.sm },
  quickTitle: { fontSize: 13 },
  games: { gap: 6 },
  gameCard: { padding: 6, minHeight: 44, flexDirection: "row", alignItems: "center", gap: spacing.sm },
  gameIcon: { width: 32, height: 32 },
  gameTitle: { fontSize: 15 },
  section: { fontSize: 10, marginTop: 0 },
  slotCard: { paddingTop: 4, padding: 4, gap: 0 },
  slotArt: { width: 40, height: 40 },
});
