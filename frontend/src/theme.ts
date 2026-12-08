// Design tokens (dark casino theme). Keys match the "color" block of /app/design_guidelines.json.
import { useMemo } from "react";
import { Appearance, StyleSheet, useColorScheme } from "react-native";

export type ColorScheme = "light" | "dark";

const dark = {
  surface: "#121212",
  onSurface: "#F5F5F5",
  surfaceSecondary: "#1C1C1C",
  onSurfaceSecondary: "#E0E0E0",
  surfaceTertiary: "#262626",
  onSurfaceTertiary: "#CCCCCC",
  surfaceInverse: "#FFFFFF",
  onSurfaceInverse: "#121212",
  muted: "#8A8A8A",

  brand: "#F5A623",
  onBrand: "#121212",
  brandPrimary: "#D08600",
  onBrandPrimary: "#FFFFFF",
  brandSecondary: "#0E8345",
  onBrandSecondary: "#FFFFFF",
  brandTertiary: "#332410",
  onBrandTertiary: "#F5A623",

  success: "#22C55E",
  onSuccess: "#000000",
  warning: "#F5A623",
  onWarning: "#000000",
  error: "#EF4444",
  onError: "#FFFFFF",
  info: "#3B82F6",
  onInfo: "#FFFFFF",

  border: "#2C2C2C",
  borderStrong: "#404040",
  divider: "#262626",

  // Game-specific
  tableFelt: "#0E3B25",
  tableRim: "#3A2A14",
  cardBack: "#991B1B",
  cardFront: "#FFFFFF",
  cardRed: "#C81E1E",
  cardBlack: "#111111",
  overlay: "rgba(0,0,0,0.7)",
  // colorful casino lobby (Truco Vamos-inspired)
  lobbyTop: "#1A2C78",
  lobbyBottom: "#0C1236",
  gold: "#FFC93C",
  trucoA: "#22A85C",
  trucoB: "#0B5A2F",
  pokerA: "#D63A50",
  pokerB: "#6B1222",
  quickA: "#FFB020",
  quickB: "#E06A00",
  whatsapp: "#25D366",
  casinoTop: "#3A1466",
  casinoBottom: "#14062B",
  tableFeltBright: "#138A3E",
  // Truco table (portrait, neon rim)
  navyTop: "#0B1D4F",
  navyBottom: "#040A22",
  hudNavy: "#0A1433",
  hudNavyBorder: "#1E3270",
  neonCyan: "#22D3EE",
  neonCyanSoft: "rgba(34,211,238,0.35)",
  feltEmerald: "#119457",
  feltEmeraldDark: "#085A35",
  feltWatermark: "rgba(0,0,0,0.13)",
  teamBlue: "#2563EB",
  teamBlueDark: "#1E3A8A",
  teamRed: "#F0532D",
  teamRedDark: "#9A1E12",
  cardBackBlue: "#1D3E9E",
  cardBackBlueLight: "#4F7BEA",
  arcadeGreen: "#16A34A",
  arcadeGreenDark: "#0B5E2B",
  arcadeRed: "#E23B3B",
  arcadeRedDark: "#8C1515",
  arcadePurple: "#7C3AED",
  arcadePurpleDark: "#3F1A8C",
  arcadeOrange: "#FF8A00",
  glass: "rgba(4,10,34,0.82)",
  // Tigre da Sorte slot
  slotTop: "#7A0F1C",
  slotBottom: "#1C0407",
  slotCell: "#2A0A10",
  // modern slot cabinet (shared)
  slotGoldLight: "#FFF1B8",
  slotGoldDark: "#A8700C",
  slotTileTop: "#FFFFFF22",
  slotTileBottom: "#00000055",
  slotShine: "rgba(255,255,255,0.28)",
  slotDim: "rgba(0,0,0,0.55)",
  slotRay: "rgba(255,201,60,0.13)",
  // Dragão Dourado slot
  dragonTop: "#0D4F4A",
  dragonBottom: "#03110F",
  dragonCell: "#06302C",
  dragonAccent: "#2EE6C5",
  // Carnaval da Sorte slot
  carnavalTop: "#5B1E8C",
  carnavalBottom: "#160427",
  carnavalCell: "#2C0B4C",
  carnavalAccent: "#FFD23F",
};

export type ThemeColors = typeof dark;

export const defaultScheme = "dark" satisfies ColorScheme;

export const themes: { light?: ThemeColors; dark: ThemeColors } = { dark };
export const colors = dark;

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48 };
export const radius = { sm: 6, md: 12, lg: 20, pill: 999 };

export function setColorScheme(scheme: ColorScheme | null) {
  Appearance.setColorScheme?.(scheme ?? "unspecified");
}

setColorScheme?.(defaultScheme);

export function useTheme(): { scheme: ColorScheme; colors: ThemeColors } {
  useColorScheme();
  return { scheme: "dark", colors: dark };
}

export function makeStyles<T extends StyleSheet.NamedStyles<T> | StyleSheet.NamedStyles<any>>(
  factory: (colors: ThemeColors) => T & StyleSheet.NamedStyles<any>,
): () => T {
  return function useStyles(): T {
    const { colors } = useTheme();
    return useMemo(() => StyleSheet.create(factory(colors)), [colors]);
  };
}
