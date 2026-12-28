"use client";

import type { AuthResponse } from "@/types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const ACCESS_STORAGE_KEY = "supportiq_access_token_mem";
const CSRF_STORAGE_KEY = "supportiq_csrf_token_mem";

let inMemoryAccessToken: string | null =
  typeof window !== "undefined" ? window.sessionStorage.getItem(ACCESS_STORAGE_KEY) : null;
let inMemoryCsrfToken: string | null =
  typeof window !== "undefined" ? window.sessionStorage.getItem(CSRF_STORAGE_KEY) : null;

export function setAuthTokens(accessToken: string | null, csrfToken?: string | null) {
  inMemoryAccessToken = accessToken;
  if (typeof window !== "undefined") {
    if (accessToken) {
      window.sessionStorage.setItem(ACCESS_STORAGE_KEY, accessToken);
    } else {
      window.sessionStorage.removeItem(ACCESS_STORAGE_KEY);
    }
  }
  if (csrfToken !== undefined) {
    inMemoryCsrfToken = csrfToken;
    if (typeof window !== "undefined") {
      if (csrfToken) {
        window.sessionStorage.setItem(CSRF_STORAGE_KEY, csrfToken);
      } else {
        window.sessionStorage.removeItem(CSRF_STORAGE_KEY);
      }
    }
  }
}

export function getCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : null;
}

export class ApiError extends Error {
  status: number;
  errorCode?: string;

  constructor(message: string, status: number, errorCode?: string) {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
  }
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const data = await res.json();
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail.map((d: { msg?: string }) => d.msg).join(" ")
          : "Request failed. Please try again.";
    return new ApiError(detail, res.status, data?.error_code);
  } catch {
    return new ApiError(`Request failed with status ${res.status}`, res.status);
  }
}

async function tryRefreshSession(): Promise<boolean> {
  try {
    const csrf = getCookie("supportiq_csrf_token") || inMemoryCsrfToken;
    const headers: Record<string, string> = {};
    if (csrf) headers["X-CSRF-Token"] = csrf;
    const res = await fetch(`${API_BASE}/api/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers,
    });
    if (!res.ok) return false;
    const data: AuthResponse = await res.json();
    setAuthTokens(data.access_token, data.csrf_token);
    return true;
  } catch {
    return false;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipAuthRefresh?: boolean } = {}
): Promise<T> {
  const { skipAuthRefresh, headers: customHeaders, ...rest } = options;
  const headers = new Headers(customHeaders || {});

  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  const method = (rest.method || "GET").toUpperCase();
  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCookie("supportiq_csrf_token") || inMemoryCsrfToken;
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
    if (!(rest.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...rest,
      headers,
      credentials: "include",
    });
  } catch {
    const isBrowserNonLocal =
      typeof window !== "undefined" &&
      !["localhost", "127.0.0.1"].includes(window.location.hostname);
    if (isBrowserNonLocal && API_BASE.includes("localhost")) {
      throw new ApiError(
        "Backend API URL is not configured. Set NEXT_PUBLIC_API_URL in your Vercel Environment Variables to your deployed FastAPI backend URL and redeploy.",
        0,
        "BACKEND_URL_NOT_CONFIGURED"
      );
    }
    throw new ApiError(
      `Unable to reach the SupportIQ backend at ${API_BASE}. Check that the FastAPI server is running and CORS_ORIGINS allows this site.`,
      0,
      "NETWORK_ERROR"
    );
  }

  if (res.status === 401 && !skipAuthRefresh && path !== "/api/auth/login") {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, skipAuthRefresh: true });
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export function getApiBaseUrl(): string {
  return API_BASE;
}
