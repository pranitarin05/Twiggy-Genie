import type { ApiError, HttpErrorEnvelope } from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";
const TOKEN_KEY = "twiggy_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}
export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}
export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

export class ApiClientError extends Error {
  code: string;
  next: string;
  status: number;
  constructor(status: number, payload: ApiError) {
    super(payload.message);
    this.code = payload.code;
    this.next = payload.next;
    this.status = status;
  }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    const err: ApiError | undefined = body?.code
      ? body
      : (body as HttpErrorEnvelope | null)?.detail;
    throw new ApiClientError(
      res.status,
      err ?? { code: "HTTP_ERROR", message: `Request failed (${res.status})`, next: "Try again." }
    );
  }
  return (await res.json()) as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiClientError) return `${err.code}: ${err.message} — ${err.next}`;
  return err instanceof Error ? err.message : "Something went wrong.";
}
