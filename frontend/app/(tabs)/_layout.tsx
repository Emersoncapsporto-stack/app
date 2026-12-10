import { Tabs } from "expo-router";
import { NativeTabs } from "expo-router/native-tabs";
import React from "react";
import { View } from "react-native";
import { SafeAreaInsetsContext, useSafeAreaInsets } from "react-native-safe-area-context";

import { TopBar } from "@/src/components/top-bar";
import { Icon } from "@/src/components/ui";
import { usesNativeTabs } from "@/src/navigation";
import { colors } from "@/src/theme";

export default function TabsLayout() {
  const insets = useSafeAreaInsets();
  if (usesNativeTabs) {
    return (
      <NativeTabs tintColor={colors.brand}>
        <NativeTabs.Trigger name="index">
          <NativeTabs.Trigger.Icon sf="suit.spade.fill" />
          <NativeTabs.Trigger.Label>Jogar</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="tournaments">
          <NativeTabs.Trigger.Icon sf="trophy.fill" />
          <NativeTabs.Trigger.Label>Torneios</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="wallet">
          <NativeTabs.Trigger.Icon sf="creditcard.fill" />
          <NativeTabs.Trigger.Label>Carteira</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
        <NativeTabs.Trigger name="profile">
          <NativeTabs.Trigger.Icon sf="person.fill" />
          <NativeTabs.Trigger.Label>Perfil</NativeTabs.Trigger.Label>
        </NativeTabs.Trigger>
      </NativeTabs>
    );
  }
  // Android / web: the tab bar lives at the top together with the chip balance and the sound switch
  return (
    <View style={{ flex: 1, backgroundColor: colors.surface }}>
      <TopBar />
      <SafeAreaInsetsContext.Provider value={{ ...insets, top: 0 }}>
    <Tabs
      tabBar={() => null}
      screenOptions={{
        headerShown: false,
      }}
    >
      <Tabs.Screen name="index" options={{ title: "Jogar" }} />
      <Tabs.Screen name="tournaments" options={{ title: "Torneios" }} />
      <Tabs.Screen name="wallet" options={{ title: "Carteira" }} />
      <Tabs.Screen name="profile" options={{ title: "Perfil" }} />
    </Tabs>
      </SafeAreaInsetsContext.Provider>
    </View>
  );
}
