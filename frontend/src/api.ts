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

// Admin elevation (PIN-verified, 15 min) — kept only in memory, never persisted
export const adminSession = { token: "", exp: 0, pin: "", confirm: "" };

export async function api<T = any>(path: string, opts: { method?: string; body?: any } = {}): Promise<T> {
  const admin = path.startsWith("/admin") || path.startsWith("/agent") || path.startsWith("/staff") || path.startsWith("/promoter") || path.startsWith("/tournaments");
  const res = await fetch(`${BASE}${path}`, {
    method: opts.method ?? (opts.body ? "POST" : "GET"),
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(admin && adminSession.token && adminSession.exp > Date.now() ? { "X-Admin-Elevation": adminSession.token } : {}),
      ...(admin && adminSession.pin ? { "X-Admin-Pin": adminSession.pin } : {}),
      ...(admin && adminSession.confirm ? { "X-Admin-Confirm": adminSession.confirm } : {}),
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
  /** official public ID (#1, #2, ...) — #1 is the platform owner */
  player_number?: number | null;
  /** one account per CPF — required before playing */
  cpf_set?: boolean;
  cpf_mask?: string | null;
  friend_code?: string;
  referred_by?: boolean;
  admin_role?: "owner" | "moderator" | "agent" | "player";
  agent_code?: string | null;
  agent_id?: string | null;
  status?: string;
};

export const fmt = (n: number | null | undefined) => {
  const v = n ?? 0;
  // whole chips stay integers; wallets holding centavos always show 2 decimals ("3.391,50")
  return v.toLocaleString("pt-BR", Number.isInteger(v) ? { maximumFractionDigits: 0 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
};
/** table amounts: micro-stakes tables count in centavos (engine units) -> "1,50" */
export const fmtUnit = (n: number | null | undefined, cents?: boolean) =>
  cents ? ((n ?? 0) / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : fmt(n);
