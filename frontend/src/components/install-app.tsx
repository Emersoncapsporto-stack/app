import { useQuery } from "@tanstack/react-query";
import React, { useEffect, useState } from "react";
import { Linking, Modal, Platform, Pressable, StyleSheet, Text, View } from "react-native";

import { api } from "@/src/api";
import { colors, radius, spacing } from "@/src/theme";
import { Icon, tap } from "./ui";

type Env = "standalone" | "android" | "ios" | "other";

function detect(): Env {
  if (Platform.OS !== "web" || typeof window === "undefined") return "standalone"; // native build: already an app
  const standalone = window.matchMedia?.("(display-mode: standalone)").matches || (navigator as any).standalone;
  if (standalone) return "standalone";
  const ua = navigator.userAgent || "";
  if (/iphone|ipad|ipod/i.test(ua) || (/macintosh/i.test(ua) && navigator.maxTouchPoints > 1)) return "ios";
  if (/android/i.test(ua)) return "android";
  return "other";
}

/** "Baixar App" pill: native install prompt / APK choice on Android, 2-step guide on iPhone and other browsers. */
export function InstallAppButton({ testID = "install-app-button", compact }: { testID?: string; compact?: boolean }) {
  const [env] = useState<Env>(detect);
  const [open, setOpen] = useState(false);
  const [, force] = useState(0);
  const status = useQuery({ queryKey: ["platform-status"], queryFn: () => api<any>("/platform/status"), enabled: env !== "standalone", staleTime: 60_000 });
  useEffect(() => {
    if (env === "standalone") return;
    const on = () => force((n) => n + 1);
    window.addEventListener("tp-installable", on);
    return () => window.removeEventListener("tp-installable", on);
  }, [env]);
  if (env === "standalone") return null;
  const apk: string = status.data?.apk_url || "";
  const prompt = typeof window !== "undefined" ? (window as any).__installPrompt : null;

  const nativeInstall = async () => {
    if (!prompt) return false;
    prompt.prompt();
    await prompt.userChoice.catch(() => undefined);
    (window as any).__installPrompt = null;
    return true;
  };
  const onPress = async () => {
    tap();
    if (env === "android" && apk) return setOpen(true);
    if (await nativeInstall()) return;
    setOpen(true);
  };

  return (
    <>
      <Pressable testID={testID} onPress={onPress} accessibilityLabel="Baixar App"
        style={({ pressed }) => [styles.pill, compact && styles.pillCompact, pressed && { opacity: 0.8 }]}>
        <Icon name="cellphone-arrow-down" size={compact ? 16 : 20} color={colors.onBrand} />
        <Text style={[styles.pillText, compact && { fontSize: 12 }]}>Baixar App</Text>
      </Pressable>
      <Modal visible={open} transparent animationType="slide" onRequestClose={() => setOpen(false)}>
        <Pressable style={styles.backdrop} onPress={() => setOpen(false)}>
          <Pressable style={styles.sheet} testID="install-sheet" onPress={() => undefined}>
            <View style={styles.handle} />
            <Text style={styles.title}>Instalar Truco & Poker</Text>
            {env === "android" && apk ? (
              <>
                <Option testID="install-pwa" icon="flash" title="Instalar Direto (Rápido / Sem Loja)" sub="Ícone na tela inicial, abre em tela cheia"
                  onPress={async () => { if (!(await nativeInstall())) setOpen(true); else setOpen(false); }} />
                <Option testID="install-apk" icon="android" title="Baixar APK Android" sub="Arquivo de instalação direta" onPress={() => { Linking.openURL(apk); setOpen(false); }} />
                {!prompt ? <Steps steps={[["dots-vertical", "Toque no menu ⋮ do navegador"], ["cellphone-arrow-down", "Escolha \"Instalar aplicativo\" ou \"Adicionar à tela inicial\""]]} /> : null}
              </>
            ) : env === "ios" ? (
              <Steps steps={[["export-variant", "Toque no ícone Compartilhar (quadrado com seta para cima) do Safari"], ["plus-box-outline", "Role e toque em \"Adicionar à Tela de Início\" e depois em \"Adicionar\""]]} />
            ) : (
              <Steps steps={[["dots-vertical", "Abra o menu do navegador (⋮ ou ⋯)"], ["cellphone-arrow-down", "Toque em \"Instalar aplicativo\" ou \"Adicionar à tela inicial\""]]} />
            )}
            <Pressable testID="install-close" style={styles.close} onPress={() => setOpen(false)}><Text style={styles.closeText}>Entendi</Text></Pressable>
          </Pressable>
        </Pressable>
      </Modal>
    </>
  );
}

function Option({ icon, title, sub, onPress, testID }: { icon: string; title: string; sub: string; onPress: () => void; testID: string }) {
  return (
    <Pressable testID={testID} onPress={onPress} style={styles.option}>
      <Icon name={icon as any} size={26} color={colors.gold} />
      <View style={{ flex: 1 }}><Text style={styles.optTitle}>{title}</Text><Text style={styles.optSub}>{sub}</Text></View>
      <Icon name="chevron-right" size={22} color={colors.muted} />
    </Pressable>
  );
}

function Steps({ steps }: { steps: [string, string][] }) {
  return (
    <View style={{ gap: spacing.sm }} testID="install-steps">
      {steps.map(([icon, text], i) => (
        <View key={i} style={styles.step}>
          <View style={styles.num}><Text style={styles.numText}>{i + 1}</Text></View>
          <Icon name={icon as any} size={24} color={colors.neonCyan} />
          <Text style={styles.stepText}>{text}</Text>
        </View>
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  pill: { flexDirection: "row", alignItems: "center", gap: 6, backgroundColor: colors.gold, borderRadius: radius.pill, paddingHorizontal: spacing.lg, height: 44, alignSelf: "flex-start" },
  pillCompact: { height: 36, paddingHorizontal: spacing.md },
  pillText: { color: colors.onBrand, fontWeight: "900", fontSize: 14 },
  backdrop: { flex: 1, backgroundColor: colors.overlay, justifyContent: "flex-end" },
  sheet: { backgroundColor: colors.hudNavy, borderTopLeftRadius: radius.lg, borderTopRightRadius: radius.lg, padding: spacing.xl, paddingBottom: spacing.xxl, gap: spacing.md, borderTopWidth: 2, borderColor: colors.gold },
  handle: { width: 44, height: 5, borderRadius: 3, backgroundColor: colors.muted, alignSelf: "center" },
  title: { color: colors.onSurface, fontSize: 20, fontWeight: "900", textAlign: "center" },
  option: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.navyBottom, borderRadius: radius.md, padding: spacing.md, minHeight: 64 },
  optTitle: { color: colors.onSurface, fontWeight: "900", fontSize: 15 },
  optSub: { color: colors.muted, fontSize: 12 },
  step: { flexDirection: "row", alignItems: "center", gap: spacing.md, backgroundColor: colors.navyBottom, borderRadius: radius.md, padding: spacing.md },
  num: { width: 28, height: 28, borderRadius: 14, backgroundColor: colors.gold, alignItems: "center", justifyContent: "center" },
  numText: { color: colors.onBrand, fontWeight: "900" },
  stepText: { color: colors.onSurface, fontWeight: "700", flex: 1, fontSize: 14 },
  close: { height: 48, borderRadius: radius.md, backgroundColor: colors.brand, alignItems: "center", justifyContent: "center" },
  closeText: { color: colors.onBrand, fontWeight: "900", fontSize: 16 },
});
