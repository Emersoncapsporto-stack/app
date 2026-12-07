import { Share } from "react-native";

// Public download page served by our backend (works in preview and in the published app).
const APP_URL = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api/baixar`;

export function shareApp(message = "Bora jogar Truco e Poker comigo no app Truco/Poker!") {
  return Share.share({ message: `${message}\n\nBaixe o app: ${APP_URL}` }).catch(() => undefined);
}
