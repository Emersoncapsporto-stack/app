import React, { useState } from "react";
import { ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { api } from "@/src/api";
import { useAuth } from "@/src/auth";
import { GenderPicker } from "@/src/components/gender-picker";
import { Wallpaper } from "@/src/components/loading-screen";
import { Button, ErrorText } from "@/src/components/ui";
import { colors, radius, spacing } from "@/src/theme";

/** Asked once at signup (and on the next visit for older accounts): picks the truco voice. */
export default function GenderScreen() {
  const { refresh } = useAuth();
  const [g, setG] = useState<"m" | "f" | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const save = async () => {
    setBusy(true);
    setErr(null);
    try {
      await api("/me", { method: "PATCH", body: { gender: g } });
      await refresh();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <View style={styles.root}>
      <Wallpaper dim={0.6} />
      <SafeAreaView style={{ flex: 1 }}>
        <ScrollView contentContainerStyle={styles.wrap}>
          <View style={styles.card} testID="gender-screen">
            <Text style={styles.title}>Qual é o seu gênero?</Text>
            <Text style={styles.sub}>Usamos só para escolher a voz das suas falas no truco (voz de homem ou de mulher). Os outros jogadores não veem essa informação. Dá para mudar depois no perfil.</Text>
            <GenderPicker value={g} onChange={setG} />
            <ErrorText message={err} testID="gender-error" />
            <Button testID="gender-save" label="Continuar" icon="check" loading={busy} disabled={!g} onPress={save} />
          </View>
        </ScrollView>
      </SafeAreaView>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
  wrap: { flexGrow: 1, alignItems: "center", justifyContent: "center", padding: spacing.md },
  card: { width: "100%", maxWidth: 440, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.lg, gap: spacing.md, alignItems: "center" },
  title: { color: colors.gold, fontSize: 22, fontWeight: "900", textAlign: "center" },
  sub: { color: colors.onSurfaceSecondary, fontSize: 13, textAlign: "center" },
});
