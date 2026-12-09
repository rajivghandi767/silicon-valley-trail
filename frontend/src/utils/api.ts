import { API_TIMEOUT_MS } from "../constants";

const API_BASE_URL = String(import.meta.env.VITE_API_URL ?? "");
const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

function getCookie(name: string): string {
  if (!document.cookie) {
    return "";
  }
  const prefix = `${name}=`;
  for (const rawCookie of document.cookie.split(";")) {
    const cookie = rawCookie.trim();
    if (cookie.startsWith(prefix)) {
      return decodeURIComponent(cookie.slice(prefix.length));
    }
  }
  return "";
}

function buildRequestSignal(
  callerSignal: AbortSignal | null | undefined,
  timeoutMs: number,
): AbortSignal {
  const timeoutSignal = AbortSignal.timeout(timeoutMs);
  if (!callerSignal) {
    return timeoutSignal;
  }
  return AbortSignal.any([callerSignal, timeoutSignal]);
}

interface ApiOptions extends Omit<RequestInit, "body"> {
  body?: Record<string, unknown>;
  timeoutMs?: number;
}

export async function apiFetch<T>(
  endpoint: string,
  options: ApiOptions = {},
): Promise<T> {
  const { body, timeoutMs = API_TIMEOUT_MS, signal, headers: rawHeaders, ...rest } = options;
  const url = `${API_BASE_URL}${endpoint}`;
  const headers = new Headers(rawHeaders ?? {});

  if (body) {
    headers.set("Content-Type", "application/json");
  }

  const method = (rest.method ?? "GET").toUpperCase();
  if (STATE_CHANGING_METHODS.has(method)) {
    const csrfToken = getCookie("csrftoken");
    if (csrfToken) {
      headers.set("X-CSRFToken", csrfToken);
    }
  }

  const fetchOptions: RequestInit = {
    ...rest,
    body: body ? JSON.stringify(body) : undefined,
    headers,
    credentials: "include",
    signal: buildRequestSignal(signal, timeoutMs),
  };

  let response: Response;
  try {
    response = await fetch(url, fetchOptions);
  } catch (error: unknown) {
    if (error instanceof DOMException && error.name === "TimeoutError") {
      throw new Error("Request timed out. Please try again.", { cause: error });
    }
    throw error;
  }

  const isJson = response.headers.get("content-type")?.includes("application/json");
  let data: Record<string, unknown> = {};
  if (isJson) {
    try {
      data = (await response.json()) as Record<string, unknown>;
    } catch {
      data = {};
    }
  }

  if (!response.ok) {
    const errorVal = data.error;
    const errorMsg =
      typeof errorVal === "string" && errorVal
        ? errorVal
        : `HTTP error! status: ${response.status}`;
    throw new Error(errorMsg);
  }

  return data as T;
}