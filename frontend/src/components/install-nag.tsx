import AsyncStorage from "@react-native-async-storage/async-storage";
import React, { useEffect, useState } from "react";
import { Modal, Platform, Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing } from "@/src/theme";
import { Icon, tap } from "./ui";

const KEY = "install_nag_last";
const EVERY_MS = 5 * 60 * 1000; // reminder again 5 minutes after it was dismissed

function webEnv(): "standalone" | "ios" | "android" | "other" {
  if (Platform.OS !== "web" || typeof window === "undefined") return "standalone";
  if (window.matchMedia?.("(display-mode: standalone)").matches || (navigator as any).standalone) return "standalone";
  const ua = navigator.userAgent || "";
  if (/iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  if (/android/i.test(ua)) return "android";
  return "other";
}

/** Insistent "install the app" reminder for the web version: on entry and again every few minutes; never once installed. */
export function InstallNag() {
  const [env] = useState(webEnv);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (env === "standalone") return;
    const check = async () => {
      const last = Number((await AsyncStorage.getItem(KEY)) || 0);
      if (Date.now() - last >= EVERY_MS) setOpen(true);
    };
    const first = setTimeout(check, 2500);
    const iv = setInterval(check, 60_000);
    return () => { clearTimeout(first); clearInterval(iv); };
  }, [env]);
  if (env === "standalone") return null;
  const close = () => { setOpen(false); AsyncStorage.setItem(KEY, String(Date.now())); };
  const prompt = typeof window !== "undefined" ? (window as any).__installPrompt : null;
  const install = async () => {
    tap();
    if (!prompt) return;
    prompt.prompt();
    await prompt.userChoice.catch(() => undefined);
    (window as any).__installPrompt = null;
    close();
  };
  const steps: [string, string][] = env === "ios"
    ? [["export-variant", "No Safari, toque em Compartilhar (quadrado com seta)"], ["plus-box-outline", "Toque em \"Adicionar à Tela de Início\" > Adicionar"]]
    : [["dots-vertical", "Toque no menu ⋮ do navegador"], ["cellphone-arrow-down", "Escolha \"Instalar aplicativo\" ou \"Adicionar à tela inicial\""]];
  return (
    <Modal visible={open} transparent animationType="fade" onRequestClose={close}>
      <View style={styles.backdrop}>
        <View style={styles.card} testID="install-nag">
          <Icon name="cellphone-arrow-down" size={36} color={colors.gold} />
          <Text style={styles.title}>Instale o app no seu celular!</Text>
          <Text style={styles.sub}>Abre em tela cheia, mais rápido e direto pelo ícone — sem navegador.</Text>
          {prompt ? (
            <Pressable testID="install-nag-install" onPress={install} style={styles.primary}>
              <Icon name="download" size={20} color={colors.onBrand} /><Text style={styles.primaryText}>Instalar agora</Text>
            </Pressable>
          ) : (
            <View style={{ gap: spacing.xs, alignSelf: "stretch" }} testID="install-nag-steps">
              {steps.map(([icon, text], i) => (
                <View key={i} style={styles.step}>
                  <Text style={styles.num}>{i + 1}</Text>
                  <Icon name={icon as any} size={20} color={colors.neonCyan} />
                  <Text style={styles.stepText}>{text}</Text>
                </View>
              ))}
            </View>
          )}
          <Pressable testID="install-nag-later" onPress={close} style={styles.later}><Text style={styles.laterText}>Agora não</Text></Pressable>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { flex: 1, backgroundColor: colors.overlay, alignItems: "center", justifyContent: "center", padding: spacing.lg },
  card: { width: "100%", maxWidth: 420, backgroundColor: colors.hudNavy, borderRadius: radius.lg, borderWidth: 2, borderColor: colors.gold, padding: spacing.lg, gap: spacing.sm, alignItems: "center" },
  title: { color: colors.onSurface, fontSize: 18, fontWeight: "900", textAlign: "center" },
  sub: { color: colors.onSurfaceTertiary, fontSize: 13, textAlign: "center" },
  primary: { flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 8, alignSelf: "stretch", height: 48, borderRadius: radius.md, backgroundColor: colors.gold },
  primaryText: { color: colors.onBrand, fontWeight: "900", fontSize: 16 },
  step: { flexDirection: "row", alignItems: "center", gap: spacing.sm, backgroundColor: colors.navyBottom, borderRadius: radius.md, padding: spacing.sm },
  num: { color: colors.gold, fontWeight: "900", width: 16 },
  stepText: { color: colors.onSurface, fontWeight: "700", flex: 1, fontSize: 13 },
  later: { height: 44, justifyContent: "center", paddingHorizontal: spacing.lg },
  laterText: { color: colors.muted, fontWeight: "800" },
});
