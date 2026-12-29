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

let refreshPromise: Promise<boolean> | null = null;
let csrfPromise: Promise<string | null> | null = null;
const inFlightRequests = new Map<string, Promise<unknown>>();
let authExpiredListener: (() => void) | null = null;

export function registerAuthExpiredListener(listener: (() => void) | null) {
  authExpiredListener = listener;
}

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

function buildNetworkError(): ApiError {
  const isBrowserNonLocal =
    typeof window !== "undefined" &&
    !["localhost", "127.0.0.1"].includes(window.location.hostname);
  if (isBrowserNonLocal && API_BASE.includes("localhost")) {
    return new ApiError(
      "Backend API URL is not configured. Set NEXT_PUBLIC_API_URL in your deployment Environment Variables to your deployed FastAPI backend URL and redeploy.",
      0,
      "BACKEND_URL_NOT_CONFIGURED"
    );
  }
  return new ApiError(
    `Unable to reach the SupportIQ backend at ${API_BASE}. Check that the FastAPI server is running, CORS_ORIGINS allows this site, and the request did not fail on the server.`,
    0,
    "NETWORK_ERROR"
  );
}

function extractDetail(data: unknown, fallbackStatus: number): { detail: string; errorCode?: string } {
  if (data && typeof data === "object") {
    const obj = data as { detail?: unknown; error_code?: string };
    const detail =
      typeof obj.detail === "string"
        ? obj.detail
        : Array.isArray(obj.detail)
          ? obj.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(" ")
          : `Request failed with status ${fallbackStatus}`;
    return { detail: detail || "Request failed. Please try again.", errorCode: obj.error_code };
  }
  return { detail: `Request failed with status ${fallbackStatus}` };
}

async function parseError(res: Response): Promise<ApiError> {
  try {
    const data = await res.json();
    const { detail, errorCode } = extractDetail(data, res.status);
    return new ApiError(detail, res.status, errorCode);
  } catch {
    return new ApiError(`Request failed with status ${res.status}`, res.status);
  }
}

function notifyAuthExpired() {
  setAuthTokens(null, null);
  if (authExpiredListener) {
    authExpiredListener();
  }
}

async function ensureCsrfToken(forceRefresh = false): Promise<string | null> {
  if (!forceRefresh) {
    const existing = getCookie("supportiq_csrf_token") || inMemoryCsrfToken;
    if (existing) {
      return existing;
    }
  }
  if (csrfPromise) {
    return csrfPromise;
  }

  csrfPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE}/api/auth/csrf`, {
        method: "GET",
        credentials: "include",
      });
      if (!res.ok) {
        return null;
      }
      const data = (await res.json()) as { csrf_token?: string };
      const token = data.csrf_token || res.headers.get("X-CSRF-Token") || null;
      if (token) {
        setAuthTokens(inMemoryAccessToken, token);
      }
      return token;
    } catch {
      return null;
    } finally {
      csrfPromise = null;
    }
  })();

  return csrfPromise;
}

async function tryRefreshSession(): Promise<boolean> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const csrf = await ensureCsrfToken();
      const sendRefresh = (token: string | null) => {
        const headers: Record<string, string> = {};
        if (token) headers["X-CSRF-Token"] = token;
        return fetch(`${API_BASE}/api/auth/refresh`, {
          method: "POST",
          credentials: "include",
          headers,
        });
      };
      let res = await sendRefresh(csrf);
      if (res.status === 403) {
        const freshCsrf = await ensureCsrfToken(true);
        if (freshCsrf) {
          res = await sendRefresh(freshCsrf);
        }
      }
      if (!res.ok) {
        return false;
      }
      const data: AuthResponse = await res.json();
      setAuthTokens(data.access_token, data.csrf_token);
      return true;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

function buildAuthHeaders(method: string, body: BodyInit | null | undefined, customHeaders?: HeadersInit): Headers {
  const headers = new Headers(customHeaders || {});

  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
    const csrf = getCookie("supportiq_csrf_token") || inMemoryCsrfToken;
    if (csrf && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", csrf);
    }
    if (!(body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
  }

  return headers;
}

const DEFAULT_REQUEST_TIMEOUT_MS = 30000;
const DEFAULT_UPLOAD_TIMEOUT_MS = 120000;

export async function apiRequest<T>(
  path: string,
  options: RequestInit & { skipAuthRefresh?: boolean; dedupeKey?: string; timeoutMs?: number } = {}
): Promise<T> {
  const { skipAuthRefresh, dedupeKey, timeoutMs = DEFAULT_REQUEST_TIMEOUT_MS, headers: customHeaders, ...rest } = options;
  const method = (rest.method || "GET").toUpperCase();

  // Prevent duplicate concurrent GET requests or explicitly keyed mutations
  const effectiveKey =
    dedupeKey || (method === "GET" ? `GET:${path}` : null);

  if (effectiveKey && !skipAuthRefresh && inFlightRequests.has(effectiveKey)) {
    return inFlightRequests.get(effectiveKey) as Promise<T>;
  }

  const execute = async (csrfRetried = false): Promise<T> => {
    if (
      !["GET", "HEAD", "OPTIONS"].includes(method) &&
      !inMemoryAccessToken &&
      !getCookie("supportiq_csrf_token") &&
      !inMemoryCsrfToken
    ) {
      await ensureCsrfToken();
    }
    const headers = buildAuthHeaders(method, rest.body, customHeaders);
    const controller = !rest.signal ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), timeoutMs) : null;

    let res: Response;
    try {
      res = await fetch(`${API_BASE}${path}`, {
        ...rest,
        method,
        headers,
        credentials: "include",
        signal: rest.signal || controller?.signal,
      });
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        throw new ApiError(
          "Request timed out while waiting for the SupportIQ backend. Please try again.",
          408,
          "REQUEST_TIMEOUT"
        );
      }
      throw buildNetworkError();
    } finally {
      if (timer) clearTimeout(timer);
    }

    const headerCsrf = res.headers.get("X-CSRF-Token");
    if (headerCsrf) {
      setAuthTokens(inMemoryAccessToken, headerCsrf);
    }

    if (res.status === 401 && !skipAuthRefresh && path !== "/api/auth/login") {
      const refreshed = await tryRefreshSession();
      if (refreshed) {
        return apiRequest<T>(path, { ...options, skipAuthRefresh: true });
      }
      notifyAuthExpired();
    }

    if (!res.ok) {
      const apiErr = await parseError(res);
      if (
        res.status === 403 &&
        !csrfRetried &&
        !["GET", "HEAD", "OPTIONS"].includes(method) &&
        apiErr.message.toLowerCase().includes("csrf")
      ) {
        const freshCsrf = await ensureCsrfToken(true);
        if (freshCsrf) {
          return execute(true);
        }
      }
      throw apiErr;
    }

    if (res.status === 204) {
      return undefined as T;
    }
    return res.json() as Promise<T>;
  };

  if (effectiveKey && !skipAuthRefresh) {
    const promise = execute().finally(() => {
      inFlightRequests.delete(effectiveKey);
    });
    inFlightRequests.set(effectiveKey, promise);
    return promise;
  }

  return execute();
}

export async function uploadWithProgress<T>(
  path: string,
  formData: FormData,
  options: {
    method?: "POST" | "PUT";
    onProgress?: (percent: number) => void;
    skipAuthRefresh?: boolean;
  } = {}
): Promise<T> {
  const { method = "POST", onProgress, skipAuthRefresh = false } = options;

  const attemptUpload = () =>
    new Promise<{ status: number; bodyText: string }>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(method, `${API_BASE}${path}`, true);
      xhr.withCredentials = true;
      xhr.timeout = DEFAULT_UPLOAD_TIMEOUT_MS;

      if (inMemoryAccessToken) {
        xhr.setRequestHeader("Authorization", `Bearer ${inMemoryAccessToken}`);
      }
      const csrf = getCookie("supportiq_csrf_token") || inMemoryCsrfToken;
      if (csrf) {
        xhr.setRequestHeader("X-CSRF-Token", csrf);
      }

      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && onProgress) {
          // Reserve 90-100% for backend extraction & ChromaDB indexing completion
          const uploadPct = Math.min(90, Math.round((event.loaded / event.total) * 90));
          onProgress(uploadPct);
        }
      };

      xhr.onload = () => {
        resolve({ status: xhr.status, bodyText: xhr.responseText || "" });
      };
      xhr.onerror = () => {
        reject(buildNetworkError());
      };
      xhr.ontimeout = () => {
        reject(
          new ApiError(
            "Dataset upload timed out while waiting for the SupportIQ backend.",
            408,
            "REQUEST_TIMEOUT"
          )
        );
      };

      xhr.send(formData);
    });

  if (!inMemoryAccessToken && !inMemoryCsrfToken && !getCookie("supportiq_csrf_token")) {
    await ensureCsrfToken();
  }

  let response = await attemptUpload();

  if (response.status === 403) {
    try {
      const parsed = JSON.parse(response.bodyText) as { detail?: string };
      if ((parsed.detail || "").toLowerCase().includes("csrf")) {
        const freshCsrf = await ensureCsrfToken(true);
        if (freshCsrf) {
          response = await attemptUpload();
        }
      }
    } catch {
      // Ignore parse failures and fall through to standard error handling
    }
  }

  if (response.status === 401 && !skipAuthRefresh) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      response = await attemptUpload();
    } else {
      notifyAuthExpired();
    }
  }

  if (response.status < 200 || response.status >= 300) {
    try {
      const parsed = JSON.parse(response.bodyText);
      const { detail, errorCode } = extractDetail(parsed, response.status);
      throw new ApiError(detail, response.status, errorCode);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      throw new ApiError(`Upload failed with status ${response.status}`, response.status);
    }
  }

  if (onProgress) onProgress(100);
  return JSON.parse(response.bodyText) as T;
}

export async function downloadAuthenticatedFile(path: string, filename: string): Promise<void> {
  const doFetch = async (): Promise<Response> => {
    const headers = buildAuthHeaders("GET", undefined);
    try {
      return await fetch(`${API_BASE}${path}`, {
        method: "GET",
        headers,
        credentials: "include",
      });
    } catch {
      throw buildNetworkError();
    }
  };

  let res = await doFetch();
  if (res.status === 401) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      res = await doFetch();
    } else {
      notifyAuthExpired();
    }
  }

  if (!res.ok) {
    throw await parseError(res);
  }

  const blob = await res.blob();
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
}

export function getApiBaseUrl(): string {
  return API_BASE;
}
