import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useLocalSearchParams, useRouter } from "expo-router";
import React, { useEffect, useState } from "react";
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, fmt, fmtUnit } from "@/src/api";
import { useAuth } from "@/src/auth";
import { useGameSounds } from "@/src/hooks/use-game-sounds";
import { InviteButton } from "@/src/components/invite-modal";
import { PlayerCardHost } from "@/src/components/player-card";
import { PokerTable } from "@/src/components/poker-table";
import { RoomChatButton } from "@/src/components/room-chat";
import { TrucoTable } from "@/src/components/truco-table";
import { Avatar, Button, ErrorText, Icon, tap } from "@/src/components/ui";
import { shareApp } from "@/src/share";
import { colors, radius, spacing } from "@/src/theme";

const LABEL: Record<string, string> = { paulista: "Truco Paulista", mineiro: "Truco Mineiro", holdem: "Texas Hold'em", omaha: "Omaha PL" };

export default function RoomScreen() {
  const { code } = useLocalSearchParams<{ code: string }>();
  const insets = useSafeAreaInsets();
  const { width: winW, height: winH } = useWindowDimensions();
  const land = winW > winH;
  const router = useRouter();
  const qc = useQueryClient();
  const { user, refresh } = useAuth();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [confirmLeave, setConfirmLeave] = useState(false);
  const [buyIn, setBuyIn] = useState("");
  const key = ["room", code];
  const q = useQuery({ queryKey: key, queryFn: () => api(`/rooms/${code}`), refetchInterval: 1000 });
  const room = q.data;
  useGameSounds(room);

  // multi-table tournaments: follow the player when they are moved to another table
  const tq = useQuery({
    queryKey: ["tournament", room?.tournament], queryFn: () => api<any>(`/tournaments/${room?.tournament}`),
    enabled: !!room?.tournament && room?.game === "poker" && room?.my_seat === null, refetchInterval: 3000,
  });
  const nextTable = tq.data?.my_room;
  useEffect(() => {
    if (nextTable && nextTable !== code && room?.my_seat === null) router.replace(`/room/${nextTable}`);
  }, [nextTable, code, room?.my_seat, router]);

  // room-only chat (messages live in this room's document), opened from the bottom of the table
  const chatBtn = room ? <RoomChatButton room={{ ...room, my_user_id: user?.user_id }} code={code} onRoom={(r) => r?.code && qc.setQueryData(key, r)} large={room.game === "truco"} /> : null;

  const call = async (path: string, body: any = {}) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await api(`/rooms/${code}${path}`, { body });
      if (r?.code) qc.setQueryData(key, r);
      return r;
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  const act = (action: string, extra: any = {}) => {
    tap();
    call("/action", { action, ...extra });
  };
  const leave = async () => {
    setConfirmLeave(false);
    await call("/leave");
    refresh();
    goBack();
  };
  const goBack = () => (router.canGoBack() ? router.back() : router.replace("/"));

  if (!room) {
    return (
      <View style={[styles.root, styles.centered]}>
        {q.error ? <ErrorText message={(q.error as Error).message} testID="room-load-error" /> : <ActivityIndicator color={colors.brand} size="large" />}
        {q.error ? <Button testID="room-back-button" label="Voltar" variant="ghost" onPress={goBack} style={{ marginTop: spacing.lg }} /> : null}
      </View>
    );
  }
  const seated = room.my_seat !== null;
  const isHost = room.host_id === user?.user_id;
  const showLobby = room.status === "waiting" || (!seated && !room.tournament && room.game === "poker" && room.seats.some((s: any) => !s));
  const backToTournament = () => router.replace(`/tournament/${room.tournament}`);
  // landscape poker: the table takes the whole screen; back / leave / share move to the table's side rail
  // a finished table without state (everyone left) keeps the header so the player can go back
  const ended = !showLobby && !room.state;
  const fullTable = land && !showLobby && !ended;
  const share = () => shareApp(`Venha jogar ${LABEL[room.variant]} comigo! Código da mesa: ${room.code}`);
  const menu = (
    <>
      <Pressable testID="room-back" onPress={goBack} hitSlop={6} style={styles.railBtn}><Icon name="arrow-left" size={22} color={colors.onSurface} /></Pressable>
      {seated ? <Pressable testID="room-leave" hitSlop={6} style={styles.railBtn} onPress={() => setConfirmLeave(true)}><Icon name="exit-run" size={20} color={colors.error} /></Pressable> : null}
      <Pressable testID="room-share" hitSlop={6} style={styles.railBtn} onPress={share}><Icon name="share-variant" size={20} color={colors.onSurface} /></Pressable>
      {seated && room.status !== "finished" && !room.tournament && room.seats.some((s: any) => !s) ? <InviteButton code={room.code} style={styles.railBtn} /> : null}
    </>
  );

  return (
    <View style={[styles.root, fullTable && { paddingTop: insets.top, paddingLeft: insets.left, paddingRight: insets.right }]} testID="room-screen">
      {fullTable ? null : <View style={[styles.header, land && styles.headerLand, { paddingTop: insets.top + spacing.xs, paddingLeft: spacing.md + insets.left, paddingRight: spacing.md + insets.right }]}>
        <Pressable testID="room-back" onPress={goBack} hitSlop={10} style={styles.iconBtn}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <View style={{ flex: 1 }}>
          <Text style={styles.title}>{LABEL[room.variant]}</Text>
          <Text style={styles.sub} testID="room-code">
            Mesa {room.code} · {room.tournament ? `Torneio ${room.tinfo?.name ?? ""}` : room.game === "truco" ? `aposta ${fmt(room.stake)}` : `blinds ${fmtUnit(room.state?.sb, room.cents)}/${fmtUnit(room.stake, room.cents)}`}
          </Text>
        </View>
        <Pressable testID="room-share" hitSlop={10} style={styles.iconBtn}
          onPress={share}>
          <Icon name="share-variant" size={22} color={colors.onSurface} />
        </Pressable>

        {seated ? (
          <Pressable testID="room-leave" hitSlop={10} style={styles.iconBtn} onPress={() => setConfirmLeave(true)}>
            <Icon name="exit-run" size={22} color={colors.error} />
          </Pressable>
        ) : null}
      </View>}
      {err ? <View style={{ paddingHorizontal: spacing.lg }}><ErrorText message={err} testID="room-error" /></View> : null}

      {showLobby ? (
        <ScrollView contentContainerStyle={[styles.lobby, { paddingBottom: insets.bottom + spacing.xl }]}>
          {room.you_disconnected ? (
            <View style={styles.dcBanner} testID="poker-disconnected-banner">
              <Icon name="wifi-off" size={20} color={colors.gold} />
              <Text style={styles.dcText}>Você ficou offline e saiu da mesa. Sua mão foi encerrada e suas fichas voltaram para a carteira. Sente-se de novo para continuar.</Text>
            </View>
          ) : null}
          <View style={styles.codeCard}>
            <Text style={styles.codeLabel}>Código da mesa</Text>
            <Text style={styles.code} selectable testID="room-code-big">{room.code}</Text>
            <Text style={styles.sub}>Compartilhe com amigos e família para entrarem.</Text>
          </View>
          <Text style={styles.section}>Jogadores ({room.seats.filter(Boolean).length}/{room.max_players})</Text>
          {room.seats.map((s: any, i: number) => (
            <View key={i} style={styles.seatRow} testID={`lobby-seat-${i}`}>
              <Avatar name={s?.name ?? "?"} picture={s?.picture} size={36} />
              <Text style={[styles.seatName, !s && { color: colors.muted }]}>
                {s ? s.name : "Aguardando jogador..."}{s?.user_id === room.host_id ? " (anfitrião)" : ""}
              </Text>
              {room.game === "truco" && room.max_players === 4 ? (
                <Text style={styles.team}>{i % 2 === 0 ? "Dupla A" : "Dupla B"}</Text>
              ) : s?.stack !== undefined && s?.stack !== null ? (
                <Text style={styles.team}>{fmtUnit(s.stack, room.cents)}</Text>
              ) : null}
            </View>
          ))}
          {!seated ? (
            room.game === "poker" ? (
              <View style={{ gap: spacing.sm }}>
                <Text style={styles.section}>Buy-in ({fmtUnit(room.min_buy_in, room.cents)} – {fmtUnit(room.max_buy_in, room.cents)}) · saldo {fmt(user?.balance)}</Text>
                <TextInput testID="room-buyin-input" value={buyIn} onChangeText={(t) => setBuyIn(room.cents ? t.replace(".", ",").replace(/[^\d,]/g, "").replace(/(,\d*),/g, "$1").replace(/(,\d{2})\d+/, "$1") : t.replace(/\D/g, ""))}
                  placeholder={fmtUnit(room.min_buy_in, room.cents)} placeholderTextColor={colors.muted} keyboardType={room.cents ? "decimal-pad" : "number-pad"} style={styles.input} />
                <Button testID="room-join-button" label="Sentar à mesa" icon="seat" loading={busy}
                  onPress={async () => { await call("/join", { buy_in: Number(buyIn.replace(",", ".")) || (room.cents ? room.min_buy_in / 100 : room.min_buy_in) }); refresh(); }} />
              </View>
            ) : (
              <Button testID="room-join-button" label="Entrar na mesa" icon="login" loading={busy} onPress={() => call("/join")} />
            )
          ) : isHost ? (
            <Button testID="room-start-button" label={room.game === "truco" ? "Iniciar partida" : "Iniciar mesa"} icon="play" loading={busy}
              disabled={room.game === "truco" ? room.seats.some((s: any) => !s) : room.seats.filter(Boolean).length < 2}
              onPress={async () => { await call("/start"); refresh(); }} />
          ) : (
            <Text style={styles.waitText} testID="room-waiting-host">Aguardando o anfitrião iniciar...</Text>
          )}
          {seated && room.seats.some((s: any) => !s) ? <InviteButton code={room.code} label="Convidar amigos ou o salão" /> : null}
          <View style={styles.secure}>
            <Icon name="shield-lock" size={16} color={colors.success} />
            <Text style={styles.secureText}>Dealer automático no servidor · embaralhamento criptográfico · cartas ocultas</Text>
          </View>
        </ScrollView>
      ) : ended ? (
        <View style={[styles.centered, { flex: 1 }]} testID="room-ended">
          <Text style={styles.waitText}>Esta mesa foi encerrada.</Text>
          <Button testID="room-ended-back" label="Voltar" variant="ghost" onPress={goBack} style={{ marginTop: spacing.lg }} />
        </View>
      ) : room.game === "truco" ? (
        <TrucoTable room={room} act={act} busy={busy} bottomInset={insets.bottom} onResume={() => call("/resume")} chat={chatBtn} menu={fullTable ? menu : undefined}
          onRematch={room.tournament ? backToTournament : () => call("/rematch")} />
      ) : (
        <PokerTable room={room} act={act} busy={busy} bottomInset={insets.bottom} chat={chatBtn} menu={fullTable ? menu : undefined}
          onRebuy={() => call("/rebuy")} onAddon={() => call("/addon")} onTopup={() => call("/topup")} onBackToTournament={backToTournament} />
      )}
      <PlayerCardHost />


      <Modal visible={confirmLeave} transparent animationType="fade" onRequestClose={() => setConfirmLeave(false)}>
        <View style={styles.backdrop}>
          <View style={styles.dialog} testID="leave-dialog">
            <Text style={styles.dialogTitle}>Sair da mesa?</Text>
            <Text style={styles.waitText}>
              {room.tournament && room.status === "playing"
                ? "Sair agora conta como desistência do torneio: você será eliminado."
                : room.game === "truco" && room.status === "playing"
                ? "Sair agora conta como abandono: sua dupla perde a aposta."
                : room.game === "poker" ? "Suas fichas da mesa voltam para sua carteira. Se estiver numa mão, você desiste dela." : "Você sairá da sala."}
            </Text>
            <View style={{ flexDirection: "row", gap: spacing.sm }}>
              <Button testID="leave-cancel" label="Ficar" variant="ghost" onPress={() => setConfirmLeave(false)} style={{ flex: 1 }} />
              <Button testID="leave-confirm" label="Sair" variant="danger" onPress={leave} style={{ flex: 1 }} />
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  dcBanner: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, padding: spacing.md, borderWidth: 1, borderColor: colors.gold },
  dcText: { flex: 1, color: colors.onSurface, fontWeight: "700", fontSize: 13 },
  root: { flex: 1, backgroundColor: colors.surface },
  centered: { alignItems: "center", justifyContent: "center", padding: spacing.xl },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.xs, paddingHorizontal: spacing.sm, paddingBottom: spacing.sm, borderBottomWidth: 1, borderBottomColor: colors.border },
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  headerLand: { paddingBottom: 2 },
  railBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.glass, borderWidth: 1, borderColor: colors.hudNavyBorder, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 17, fontWeight: "900" },
  sub: { color: colors.muted, fontSize: 12 },
  lobby: { padding: spacing.lg, gap: spacing.md },
  codeCard: { backgroundColor: colors.tableFelt, borderRadius: radius.lg, padding: spacing.xl, alignItems: "center", gap: 4, borderWidth: 1, borderColor: colors.brandSecondary },
  codeLabel: { color: colors.onSurfaceTertiary, fontSize: 12, fontWeight: "800", letterSpacing: 1.5, textTransform: "uppercase" },
  code: { color: colors.brand, fontSize: 44, fontWeight: "900", letterSpacing: 8 },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase" },
  seatRow: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.surfaceSecondary, padding: spacing.md, borderRadius: radius.md },
  seatName: { flex: 1, color: colors.onSurface, fontWeight: "700" },
  team: { color: colors.brand, fontWeight: "800", fontSize: 12 },
  input: { height: 48, backgroundColor: colors.surfaceSecondary, borderRadius: radius.md, paddingHorizontal: spacing.lg, color: colors.onSurface, fontSize: 18, fontWeight: "700", borderWidth: 1, borderColor: colors.border },
  waitText: { color: colors.onSurfaceTertiary, textAlign: "center", fontSize: 14 },
  secure: { flexDirection: "row", gap: spacing.sm, alignItems: "center", justifyContent: "center", marginTop: spacing.sm },
  secureText: { color: colors.muted, fontSize: 12, flexShrink: 1 },
  backdrop: { flex: 1, backgroundColor: colors.overlay, justifyContent: "center", padding: spacing.xl },
  dialog: { backgroundColor: colors.surfaceSecondary, borderRadius: radius.lg, padding: spacing.xl, gap: spacing.lg },
  dialogTitle: { color: colors.onSurface, fontSize: 20, fontWeight: "900" },
});
