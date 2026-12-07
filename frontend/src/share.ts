import { Share } from "react-native";

// Short public link: opens the Android install file directly when available, otherwise the download page.
const APP_URL = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api/app`;

export function shareApp(message = "Bora jogar Truco e Poker comigo no app Truco/Poker!") {
  return Share.share({ message: `${message}\n\nBaixe o app: ${APP_URL}` }).catch(() => undefined);
}
