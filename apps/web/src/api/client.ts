const configuredApiUrl = import.meta.env.VITE_API_URL?.trim();

export const API_CONFIGURATION_ERROR = import.meta.env.PROD && !configuredApiUrl
  ? "Configuration API manquante : VITE_API_URL doit être définie pour cet environnement."
  : "";
export const API_BASE_URL = configuredApiUrl || "http://localhost:8001";

export type ApiRequestInit = RequestInit & { timeoutMs?: number };

export async function apiFetch(path: string, init?: ApiRequestInit): Promise<Response> {
  if (API_CONFIGURATION_ERROR) {
    throw new Error(API_CONFIGURATION_ERROR);
  }
  const url = path.startsWith("http://") || path.startsWith("https://")
    ? path
    : `${API_BASE_URL}${path}`;
  const { timeoutMs = 60_000, signal, ...requestInit } = init || {};
  const controller = new AbortController();
  const abort = () => controller.abort(signal?.reason);
  if (signal) {
    if (signal.aborted) abort();
    else signal.addEventListener("abort", abort, { once: true });
  }
  const timer = window.setTimeout(
    () => controller.abort(new DOMException("API request timed out", "TimeoutError")),
    timeoutMs,
  );
  try {
    return await fetch(url, { ...requestInit, signal: controller.signal });
  } finally {
    window.clearTimeout(timer);
    signal?.removeEventListener("abort", abort);
  }
}

export function bearerHeaders(token: string, organizationId?: string): Record<string, string> {
  return {
    Authorization: `Bearer ${token}`,
    ...(organizationId ? { "X-Organization-ID": organizationId } : {}),
  };
}
