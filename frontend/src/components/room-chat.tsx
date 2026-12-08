import React, { useEffect, useRef, useState } from "react";
import { FlatList, Modal, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { Icon, tap } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

const EMOJIS = ["😂", "😎", "😡", "😱", "👏", "🔥", "🙏", "😭", "🤔", "💪", "🃏", "🍀", "😏", "🤡"];
const PHRASES: Record<string, string[]> = {
  truco: ["Truco, seu malandro!", "Vai tu!", "Não tenho nada", "Beleza", "Melhor jogo", "Pato!", "Bom!", "Ufa", "Tô com zap!", "Corre!"],
  poker: ["Boa mão!", "Você é tão sortudo!", "Trapacear bem!", "Essa foi por pouco!", "Vem pro All In!", "Blefe!", "GG", "Tô de olho..."],
};

type Msg = { id: string; seat: number; user_id: string; name: string; kind: "text" | "emoji"; text: string; ts: number };

/** Header button + chat sheet. `onRoom` receives the updated room after sending. */
export function RoomChatButton({ room, code, onRoom }: { room: any; code: string; onRoom: (r: any) => void }) {
  const insets = useSafeAreaInsets();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const chat: Msg[] = room.chat ?? [];
  const lastId = chat.length ? chat[chat.length - 1].id : null;
  const [seenId, setSeenId] = useState<string | null>(lastId);
  const seenIdx = chat.findIndex((m) => m.id === seenId);
  const unread = open ? 0 : chat.slice(seenIdx + 1).filter((m) => m.user_id !== room.my_user_id).length;
  const canSend = room.my_seat !== null && room.my_seat !== undefined;

  useEffect(() => {
    if (open) setSeenId(lastId);
  }, [open, lastId]);

  const send = async (kind: "text" | "emoji", value: string) => {
    const v = value.trim();
    if (!v || sending) return;
    tap();
    setSending(true);
    setErr(null);
    try {
      const r = await api(`/rooms/${code}/chat`, { body: { kind, text: v } });
      onRoom(r);
      if (kind === "text") setText("");
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <Pressable testID="room-chat-button" accessibilityLabel="Abrir chat" hitSlop={10} style={styles.iconBtn} onPress={() => setOpen(true)}>
        <Icon name="chat-processing" size={22} color={colors.onSurface} />
        {unread > 0 ? (
          <View style={styles.badge} testID="room-chat-unread"><Text style={styles.badgeText}>{unread > 9 ? "9+" : unread}</Text></View>
        ) : null}
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <View style={styles.backdrop}>
          <Pressable style={{ flex: 1 }} onPress={() => setOpen(false)} testID="room-chat-backdrop" />
          <KeyboardAvoidingView behavior="padding" style={styles.sheetWrap}>
            <View style={[styles.sheet, { paddingBottom: insets.bottom + spacing.md }]} testID="room-chat-sheet">
              <View style={styles.sheetHead}>
                <Text style={styles.title}>Chat da mesa</Text>
                <Pressable testID="room-chat-close" hitSlop={10} onPress={() => setOpen(false)} style={styles.iconBtn}>
                  <Icon name="close" size={22} color={colors.onSurface} />
                </Pressable>
              </View>
              <FlatList
                testID="room-chat-list"
                data={[...chat].reverse()}
                inverted
                keyExtractor={(m) => m.id}
                style={styles.list}
                contentContainerStyle={{ gap: spacing.sm, paddingVertical: spacing.sm }}
                ListEmptyComponent={<Text style={styles.empty}>Nenhuma mensagem ainda. Mande um emoji!</Text>}
                renderItem={({ item }) => {
                  const mine = item.user_id === room.my_user_id;
                  return (
                    <View style={[styles.msg, mine ? styles.msgMine : styles.msgOther]}>
                      {!mine ? <Text style={styles.msgName}>{item.name}</Text> : null}
                      <Text style={item.kind === "emoji" ? styles.msgEmoji : styles.msgText}>{item.text}</Text>
                    </View>
                  );
                }}
              />
              {canSend ? (
                <>
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row} keyboardShouldPersistTaps="handled">
                    {EMOJIS.map((e, i) => (
                      <Pressable key={e} testID={`chat-emoji-${i}`} style={styles.emojiBtn} onPress={() => send("emoji", e)}>
                        <Text style={styles.emoji}>{e}</Text>
                      </Pressable>
                    ))}
                  </ScrollView>
                  <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.row} keyboardShouldPersistTaps="handled">
                    {(PHRASES[room.game] ?? []).map((p, i) => (
                      <Pressable key={p} testID={`chat-phrase-${i}`} style={styles.chip} onPress={() => send("text", p)}>
                        <Text style={styles.chipText}>{p}</Text>
                      </Pressable>
                    ))}
                  </ScrollView>
                  {err ? <Text style={styles.err} testID="room-chat-error">{err}</Text> : null}
                  <View style={styles.inputRow}>
                    <TextInput
                      testID="room-chat-input"
                      value={text}
                      onChangeText={(t) => { setErr(null); setText(t); }}
                      placeholder="Escreva uma mensagem..."
                      placeholderTextColor={colors.muted}
                      maxLength={120}
                      style={styles.input}
                      returnKeyType="send"
                      onSubmitEditing={() => send("text", text)}
                    />
                    <Pressable testID="room-chat-send" style={[styles.sendBtn, (!text.trim() || sending) && { opacity: 0.5 }]}
                      disabled={!text.trim() || sending} onPress={() => send("text", text)}>
                      <Icon name="send" size={20} color={colors.onBrand} />
                    </Pressable>
                  </View>
                  <Text style={styles.hint}>Palavras ofensivas são bloqueadas automaticamente.</Text>
                </>
              ) : (
                <Text style={styles.empty}>Só quem está sentado à mesa pode conversar.</Text>
              )}
            </View>
          </KeyboardAvoidingView>
        </View>
      </Modal>
    </>
  );
}

/** Floating bubbles for messages from the last few seconds, shown over the table. */
export function ChatBubbles({ room, top }: { room: any; top: number }) {
  const chat: Msg[] = room.chat ?? [];
  const offset = useRef(0);
  offset.current = (room.server_time ?? Date.now() / 1000) - Date.now() / 1000;
  const [, force] = useState(0);
  useEffect(() => {
    const t = setInterval(() => force((x) => x + 1), 1000);
    return () => clearInterval(t);
  }, []);
  const now = Date.now() / 1000 + offset.current;
  const recent = chat.filter((m) => now - m.ts < 4).slice(-3);
  if (!recent.length) return null;
  return (
    <View pointerEvents="none" style={[styles.bubbles, { top }]} testID="chat-bubbles">
      {recent.map((m) => (
        <View key={m.id} style={styles.bubble}>
          <Text style={styles.bubbleName} numberOfLines={1}>{m.user_id === room.my_user_id ? "Você" : m.name}</Text>
          <Text style={m.kind === "emoji" ? styles.bubbleEmoji : styles.bubbleText} numberOfLines={2}>{m.text}</Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  iconBtn: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  badge: { position: "absolute", top: 6, right: 4, minWidth: 18, height: 18, borderRadius: 9, backgroundColor: colors.error, alignItems: "center", justifyContent: "center", paddingHorizontal: 4 },
  badgeText: { color: colors.onError, fontSize: 10, fontWeight: "900" },
  backdrop: { flex: 1, backgroundColor: colors.overlay },
  sheetWrap: { maxHeight: "80%" },
  sheet: { backgroundColor: colors.surfaceSecondary, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, paddingHorizontal: spacing.lg, paddingTop: spacing.sm, gap: spacing.sm },
  sheetHead: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  title: { color: colors.onSurface, fontSize: 18, fontWeight: "900" },
  list: { height: 260, flexGrow: 0 },
  empty: { color: colors.muted, textAlign: "center", padding: spacing.md, fontSize: 14 },
  msg: { maxWidth: "80%", paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.md },
  msgMine: { alignSelf: "flex-end", backgroundColor: colors.brandTertiary },
  msgOther: { alignSelf: "flex-start", backgroundColor: colors.surfaceTertiary },
  msgName: { color: colors.brand, fontSize: 11, fontWeight: "800", marginBottom: 2 },
  msgText: { color: colors.onSurface, fontSize: 15 },
  msgEmoji: { fontSize: 30 },
  row: { gap: spacing.sm, alignItems: "center", height: 52 },
  emojiBtn: { width: 44, height: 44, borderRadius: 22, backgroundColor: colors.surfaceTertiary, alignItems: "center", justifyContent: "center", flexShrink: 0 },
  emoji: { fontSize: 24 },
  chip: { height: 36, paddingHorizontal: spacing.md, borderRadius: radius.pill, borderWidth: 1, borderColor: colors.brand, justifyContent: "center", flexShrink: 0 },
  chipText: { color: colors.brand, fontWeight: "700", fontSize: 13 },
  err: { color: colors.error, fontSize: 13, fontWeight: "700" },
  inputRow: { flexDirection: "row", gap: spacing.sm, alignItems: "center" },
  input: { flex: 1, height: 48, backgroundColor: colors.surfaceTertiary, borderRadius: radius.pill, paddingHorizontal: spacing.lg, color: colors.onSurface, fontSize: 15 },
  sendBtn: { width: 48, height: 48, borderRadius: 24, backgroundColor: colors.brand, alignItems: "center", justifyContent: "center" },
  hint: { color: colors.muted, fontSize: 11, textAlign: "center" },
  bubbles: { position: "absolute", left: spacing.lg, right: spacing.lg, alignItems: "flex-end", gap: spacing.xs },
  bubble: { backgroundColor: colors.surfaceInverse, borderRadius: radius.md, paddingHorizontal: spacing.md, paddingVertical: spacing.xs, maxWidth: "75%", flexDirection: "row", alignItems: "center", gap: spacing.sm },
  bubbleName: { color: colors.brandSecondary, fontSize: 12, fontWeight: "900", maxWidth: 90 },
  bubbleText: { color: colors.onSurfaceInverse, fontSize: 14, fontWeight: "600", flexShrink: 1 },
  bubbleEmoji: { fontSize: 28 },
});
