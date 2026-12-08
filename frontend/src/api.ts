import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

// Web build served by our own backend (published link) uses same-origin; native/preview use the env URL.
const ORIGIN = process.env.EXPO_PUBLIC_BACKEND_URL || (Platform.OS === "web" ? window.location.origin : "");
const BASE = `${ORIGIN}/api`;
const KEY = "session_token";
let token: string | null = null;
let onUnauthorized: (() => void) | null = null;

export const tokenStore = {
  async load() {
    token = Platform.OS === "web" ? localStorage.getItem(KEY) : await SecureStore.getItemAsync(KEY);
    return token;
  },
  async set(t: string) {
    token = t;
    if (Platform.OS === "web") localStorage.setItem(KEY, t);
    else await SecureStore.setItemAsync(KEY, t);
  },
  async clear() {
    token = null;
    if (Platform.OS === "web") localStorage.removeItem(KEY);
    else await SecureStore.deleteItemAsync(KEY);
  },
};

export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn;
}

export const API_ORIGIN = ORIGIN;
export const authHeader = (): Record<string, string> => (token ? { Authorization: `Bearer ${token}` } : {});

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any } = {}): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: opts.method ?? (opts.body ? "POST" : "GET"),
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401 && token) {
    await tokenStore.clear();
    onUnauthorized?.();
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data?.detail;
    const msg = typeof d === "string" ? d : Array.isArray(d) && d[0]?.msg ? "Valor inválido: verifique os campos" : null;
    throw new ApiError(res.status, msg ?? "Algo deu errado. Tente novamente.");
  }
  return data as T;
}

export type User = {
  user_id: string;
  email: string;
  name: string | null;
  picture: string | null;
  balance: number;
  role: "player" | "promoter";
  friend_code?: string;
  referred_by?: boolean;
};

export const fmt = (n: number | null | undefined) => (n ?? 0).toLocaleString("pt-BR");
