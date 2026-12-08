import { Platform, Share } from "react-native";

// Main published address: opens the game in the browser with Google sign-in (no install needed).
const ORIGIN = process.env.EXPO_PUBLIC_BACKEND_URL || (Platform.OS === "web" ? window.location.origin : "");
const APP_URL = `${ORIGIN}/`;
let inviteCode: string | null = null;
export const setInviteCode = (c: string | null | undefined) => { inviteCode = c ?? null; };

export async function shareApp(message = "Bora jogar Truco e Poker comigo no app Truco/Poker!") {
  const link = inviteCode ? `${APP_URL}?ref=${inviteCode}` : APP_URL;
  const code = inviteCode ? `\nMeu código de convite: ${inviteCode}` : "";
  const text = `${message}${code}\n\nEntre com sua conta Google e jogue: ${link}`;
  if (Platform.OS === "web") {
    const nav: any = typeof navigator !== "undefined" ? navigator : null;
    if (nav?.share) return nav.share({ text }).catch(() => undefined);
    if (nav?.clipboard) {
      await nav.clipboard.writeText(text).catch(() => undefined);
      window.alert("Convite copiado! Cole no WhatsApp para enviar.");
    }
    return;
  }
  return Share.share({ message: text }).catch(() => undefined);
}
