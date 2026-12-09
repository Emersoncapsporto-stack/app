import { QueryClientProvider } from "@tanstack/react-query";
import { Stack, useRootNavigationState, useRouter, useSegments } from "expo-router";
import React, { useEffect, useState } from "react";
import { StatusBar } from "expo-status-bar";
import * as ScreenOrientation from "expo-screen-orientation";
import { LogBox, Platform, StyleSheet, View } from "react-native";
import { InviteBanner } from "@/src/components/invite-banner";
import { LoadingScreen } from "@/src/components/loading-screen";
import { RotateHint } from "@/src/components/rotate-hint";
import { GestureHandlerRootView } from "react-native-gesture-handler";
import { KeyboardProvider } from "react-native-keyboard-controller";

import { AuthProvider, useAuth } from "@/src/auth";
import { ErrorBoundary } from "@/src/components/error-boundary";
import { queryClient } from "@/src/query-client";
import { colors } from "@/src/theme";

// The whole app plays lying down (landscape). On the web we can't lock it, so a "rotate your phone" hint shows in portrait.
if (Platform.OS !== "web") ScreenOrientation.lockAsync(ScreenOrientation.OrientationLock.LANDSCAPE).catch(() => undefined);

// Disable logbox errors etc so that users can see the app
// and agent works as expected.
LogBox.ignoreAllLogs(true);

// screens reachable without a CPF (governance needs only a staff role, checked inside each screen)
const NO_CPF_OK = ["cpf", "painel-gestao-7x", "agent"];

/** Where the current user must be sent, or null when the current route is allowed.
 * Explicit segment checks (instead of Stack.Protected fallbacks) so the router never ping-pongs
 * between routes: that loop hit Safari's "history.replaceState() more than 100 times" limit. */
function target(user: any, seg: string | undefined): string | null {
  if (!user) return seg === "login" ? null : "/login";
  if (!user.cpf_set) return NO_CPF_OK.includes(seg ?? "") ? null : "/cpf";
  if (!user.gender) return seg === "genero" || NO_CPF_OK.includes(seg ?? "") ? null : "/genero";
  return seg === "login" || seg === "cpf" || seg === "genero" ? "/" : null;
}

function Gate() {
  const { user, loading } = useAuth();
  const segments = useSegments();
  const router = useRouter();
  const navReady = !!useRootNavigationState()?.key;
  const to = loading ? null : target(user, segments[0]);
  useEffect(() => {
    if (navReady && to) router.replace(to as any);
  }, [navReady, to, router]);
  // screens must not mount (and fire API calls) before the saved session is loaded
  // keep the branded loading screen up briefly so it never just flashes
  const [minDone, setMinDone] = useState(false);
  useEffect(() => { const t = setTimeout(() => setMinDone(true), 1200); return () => clearTimeout(t); }, []);
  if (loading || !minDone) return <LoadingScreen />;
  return (
    <View style={styles.root}>
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: colors.surface } }} />
      {user && !to ? <InviteBanner /> : null}
      {to ? (
        <View style={StyleSheet.absoluteFill}><LoadingScreen /></View>
      ) : null}
    </View>
  );
}

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={styles.root}>
      <ErrorBoundary>
        <QueryClientProvider client={queryClient}>
          <KeyboardProvider>
            <AuthProvider>
              <StatusBar style="light" />
              <Gate />
              <RotateHint />
            </AuthProvider>
          </KeyboardProvider>
        </QueryClientProvider>
      </ErrorBoundary>
    </GestureHandlerRootView>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: colors.surface },
});
