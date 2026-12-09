import * as ImagePicker from "expo-image-picker";
import { useRouter } from "expo-router";
import React, { useState } from "react";
import { Linking, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { KeyboardAwareScrollView } from "react-native-keyboard-controller";
import { useSafeAreaInsets } from "react-native-safe-area-context";

import { api, API_ORIGIN, authHeader } from "@/src/api";
import { useAuth } from "@/src/auth";
import { GenderPicker } from "@/src/components/gender-picker";
import { Avatar, AVATAR_ICONS, Button, ErrorText, Icon } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";
import { uploadForm } from "@/src/utils/upload";

export default function EditProfile() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { user, refresh } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [gender, setGender] = useState<string | null>(user?.gender ?? null);
  const [picture, setPicture] = useState<string | null>(user?.picture ?? null);
  const [err, setErr] = useState<string | null>(null);
  const [blocked, setBlocked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);

  const pickPhoto = async () => {
    setErr(null);
    let perm = await ImagePicker.getMediaLibraryPermissionsAsync();
    if (!perm.granted && perm.canAskAgain) perm = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!perm.granted) {
      setBlocked(!perm.canAskAgain);
      return setErr("Precisamos de acesso às suas fotos para escolher a foto do perfil.");
    }
    setBlocked(false);
    const res = await ImagePicker.launchImageLibraryAsync({ mediaTypes: ["images"], allowsEditing: true, aspect: [1, 1], quality: 0.6 });
    if (res.canceled || !res.assets?.[0]) return;
    const a = res.assets[0];
    setUploading(true);
    try {
      const r = await uploadForm(`${API_ORIGIN}/api/me/avatar`, {
        headers: authHeader(),
        files: { file: { uri: a.uri, name: a.fileName ?? "foto.jpg", mimeType: a.mimeType ?? "image/jpeg" } },
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(data?.detail ?? "Falha ao enviar a foto");
      setPicture(data.picture);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setUploading(false);
    }
  };

  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api("/me", { method: "PATCH", body: { name: name.trim(), ...(gender ? { gender } : {}), ...(picture && picture !== user?.picture ? { picture } : {}) } });
      await refresh();
      router.back();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <View style={styles.root}>
      <View style={[styles.header, { paddingTop: insets.top + spacing.sm }]}>
        <Pressable testID="edit-profile-back" hitSlop={8} style={styles.back} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))}>
          <Icon name="arrow-left" size={24} color={colors.onSurface} />
        </Pressable>
        <Text style={styles.title}>Editar perfil</Text>
      </View>
      <KeyboardAwareScrollView bottomOffset={24} keyboardShouldPersistTaps="handled"
        contentContainerStyle={{ padding: spacing.lg, gap: spacing.md, paddingBottom: insets.bottom + spacing.xl }}>
        <View style={{ alignItems: "center", gap: spacing.sm }}>
          <Avatar name={name} picture={picture} size={96} />
          <Button testID="pick-photo-button" variant="secondary" icon="image" label={uploading ? "Enviando..." : "Foto da galeria"}
            loading={uploading} onPress={pickPhoto} />
          {blocked ? <Button testID="open-settings-button" variant="ghost" icon="cog" label="Abrir configurações" onPress={() => Linking.openSettings()} /> : null}
        </View>
        <Text style={styles.section}>Ou escolha um avatar</Text>
        <View style={styles.grid}>
          {Object.keys(AVATAR_ICONS).map((k) => {
            const v = `icon:${k}`;
            return (
              <Pressable key={k} testID={`avatar-${k}`} onPress={() => setPicture(v)}
                style={[styles.cell, picture === v && { borderColor: colors.brand }]}>
                <Avatar picture={v} size={52} />
              </Pressable>
            );
          })}
        </View>
        <Text style={styles.section}>Seu nome na mesa</Text>
        <TextInput testID="profile-name-input" value={name} onChangeText={(t) => { setErr(null); setName(t); }} maxLength={24}
          placeholder="Seu nome" placeholderTextColor={colors.muted} style={styles.input} returnKeyType="done" onSubmitEditing={save} />
        <Text style={styles.section}>Gênero (só para a voz do truco, ninguém vê)</Text>
        <GenderPicker value={gender} onChange={setGender} />
        <ErrorText message={err} testID="edit-profile-error" />
        <Button testID="save-profile-button" label="Salvar" icon="check" loading={busy} disabled={name.trim().length < 2 || uploading} onPress={save} />
      </KeyboardAwareScrollView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  header: { flexDirection: "row", alignItems: "center", gap: spacing.md, paddingHorizontal: spacing.lg, paddingBottom: spacing.md, borderBottomWidth: 1, borderBottomColor: colors.border },
  back: { width: 44, height: 44, alignItems: "center", justifyContent: "center" },
  title: { color: colors.onSurface, fontSize: 22, fontWeight: "900" },
  section: { color: colors.muted, fontSize: 12, fontWeight: "800", letterSpacing: 1.2, textTransform: "uppercase" },
  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.sm, justifyContent: "center" },
  cell: { padding: 4, borderRadius: radius.pill, borderWidth: 3, borderColor: "transparent" },
  input: { height: 52, borderRadius: radius.md, backgroundColor: colors.surfaceSecondary, borderWidth: 1, borderColor: colors.border, color: colors.onSurface, paddingHorizontal: spacing.lg, fontSize: 17, fontWeight: "700" },
});
