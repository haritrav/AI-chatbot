"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiRequest, registerAuthExpiredListener, setAuthTokens } from "@/services/api";
import type { AuthResponse, User } from "@/types";

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string, rememberMe: boolean) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<User | null>;
  clearAuth: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const clearAuth = useCallback(() => {
    setAuthTokens(null, null);
    setUser(null);
  }, []);

  useEffect(() => {
    registerAuthExpiredListener(() => {
      setUser(null);
    });
    return () => registerAuthExpiredListener(null);
  }, []);

  const refreshUser = useCallback(async (): Promise<User | null> => {
    try {
      const me = await apiRequest<User>("/api/auth/me");
      setUser(me);
      return me;
    } catch {
      setUser(null);
      return null;
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const me = await apiRequest<User>("/api/auth/me");
        if (active) setUser(me);
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(
    async (email: string, password: string, rememberMe: boolean): Promise<User> => {
      const data = await apiRequest<AuthResponse>("/api/auth/login", {
        method: "POST",
        skipAuthRefresh: true,
        dedupeKey: "auth:login",
        body: JSON.stringify({
          email,
          password,
          remember_me: rememberMe,
        }),
      });
      setAuthTokens(data.access_token, data.csrf_token);
      setUser(data.user);
      return data.user;
    },
    []
  );

  const logout = useCallback(async () => {
    try {
      await apiRequest("/api/auth/logout", {
        method: "POST",
        skipAuthRefresh: true,
        dedupeKey: "auth:logout",
      });
    } catch {
      // Clear local state regardless
    } finally {
      clearAuth();
      router.push("/login");
    }
  }, [clearAuth, router]);

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshUser, clearAuth }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
