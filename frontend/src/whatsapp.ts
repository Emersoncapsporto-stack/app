import { Linking } from "react-native";

const PHONE = process.env.EXPO_PUBLIC_PROMOTER_WHATSAPP;

/** Opens WhatsApp with the promoter (questions / buying fictitious chips). */
export function openPromoterWhatsApp(name?: string | null) {
  const msg = `Olá! Sou ${name ?? "jogador"} do app Truco/Poker. Quero tirar uma dúvida / adicionar fichas.`;
  return Linking.openURL(`https://wa.me/${PHONE}?text=${encodeURIComponent(msg)}`).catch(() => undefined);
}

export const PROMOTER_PHONE_LABEL = PHONE ? `(${PHONE.slice(2, 4)}) ${PHONE.slice(4, 9)}-${PHONE.slice(9)}` : "";
