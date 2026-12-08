import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Platform } from "react-native";

import { api, setUnauthorizedHandler, tokenStore, User } from "./api";

WebBrowser.maybeCompleteAuthSession();

type Ctx = {
  user: User | null;
  loading: boolean;
  error: string | null;
  login: () => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};

const AuthContext = createContext<Ctx>(null as any);
export const useAuth = () => useContext(AuthContext);

const extractSessionId = (url?: string | null) => {
  const m = url?.match(/[?#&]session_id=([^&#]+)/);
  return m ? decodeURIComponent(m[1]) : null;
};

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const used = useRef(new Set<string>());

  const exchange = useCallback(async (sid: string) => {
    if (used.current.has(sid)) return false;
    used.current.add(sid);
    try {
      const res = await api<{ session_token: string; user: User }>("/auth/session", { body: { session_id: sid } });
      await tokenStore.set(res.session_token);
      setUser(res.user);
      setError(null);
      return true;
    } catch (e: any) {
      setError(e.message ?? "Falha no login com Google");
      return false;
    }
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    (async () => {
      try {
        if (Platform.OS === "web") {
          const sid = extractSessionId(window.location.hash) ?? extractSessionId(window.location.search);
          if (sid && (await exchange(sid))) {
            const url = new URL(window.location.href);
            url.searchParams.delete("session_id");
            const hash = url.hash.replace(/^#/, "").split("&").filter((p) => !p.startsWith("session_id=")).join("&");
            url.hash = hash;
            window.history.replaceState(window.history.state, "", url.toString());
            return;
          }
        } else {
          const sid = extractSessionId(await Linking.getInitialURL());
          if (sid && (await exchange(sid))) return;
        }
        if (await tokenStore.load()) {
          try {
            setUser(await api<User>("/auth/me"));
          } catch (e: any) {
            // only a rejected session logs out; a network hiccup keeps the saved login
            if (e?.status === 401) {
              await tokenStore.clear();
              setUser(null);
            }
          }
        }
      } finally {
        setLoading(false);
      }
    })();
    if (Platform.OS === "web") return;
    const sub = Linking.addEventListener("url", ({ url }) => {
      const sid = extractSessionId(url);
      if (sid) exchange(sid);
    });
    return () => sub.remove();
  }, [exchange]);

  const login = useCallback(async () => {
    setError(null);
    const redirectUrl = Platform.OS === "web" ? window.location.origin + "/" : Linking.createURL("");
    const authUrl = `https://auth.emergentagent.com/?redirect=${encodeURIComponent(redirectUrl)}`;
    if (Platform.OS === "web") {
      window.location.href = authUrl;
      return;
    }
    let captured: string | null = null;
    const sub = Linking.addEventListener("url", ({ url }) => {
      captured = url;
    });
    try {
      const res = await WebBrowser.openAuthSessionAsync(authUrl, redirectUrl);
      const url = (res.type === "success" ? res.url : null) ?? captured ?? (await Linking.getInitialURL());
      const sid = extractSessionId(url);
      if (sid) await exchange(sid);
    } finally {
      sub.remove();
    }
  }, [exchange]);

  const logout = useCallback(async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {}
    await tokenStore.clear();
    setUser(null);
  }, []);

  const refresh = useCallback(async () => {
    try {
      setUser(await api<User>("/auth/me"));
    } catch {}
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, error, login, logout, refresh }}>{children}</AuthContext.Provider>
  );
}
