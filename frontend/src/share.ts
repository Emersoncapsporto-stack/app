import { Share } from "react-native";

// Link where friends get the app (page with the install QR code; replace with store links once published).
const APP_URL = process.env.EXPO_PUBLIC_SHARE_URL;

export function shareApp(message = "Bora jogar Truco e Poker comigo no app Truco/Poker!") {
  return Share.share({ message: `${message}\n\nBaixe o app: ${APP_URL}` }).catch(() => undefined);
}
