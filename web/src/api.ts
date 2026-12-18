// The one way to talk to Helo's server. Every change carries X-Helo, which other websites cannot send.
import type { Lang } from "./i18n";
import type { Device, Letter, Me, Overview } from "./types";

/** Sent when the server says nobody is signed in, so the app shows the sign-in screen. */
export const SIGNED_OUT = "helo:signed-out";

export class ApiError extends Error {
  /** status 0: the server could not be reached. */
  constructor(message: string, readonly status: number, readonly body: Record<string, unknown> = {}) {
    super(message);
  }
}

async function call<T>(path: string, init: { method?: string; json?: unknown; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = { "X-Helo": "1" };
  if (init.json !== undefined) headers["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: init.method ?? "GET",
      headers,
      body: init.form ?? (init.json !== undefined ? JSON.stringify(init.json) : undefined),
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError("", 0);
  }
  const body = (await response.json().catch(() => ({}))) as Record<string, unknown>;
  if (response.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
  if (!response.ok) throw new ApiError(typeof body.detail === "string" ? body.detail : "", response.status, body);
  return body as T;
}

export const api = {
  signIn: (login: string, password: string) => call<{ name: string }>("/sign-in", { method: "POST", json: { login, password } }),
  signOut: () => call<{ ok: true }>("/sign-out", { method: "POST" }),
  devices: () => call<Device[]>("/me/devices"),
  forgetDevice: (id: string) => call<{ ok: true }>(`/me/devices/${encodeURIComponent(id)}`, { method: "DELETE" }),
  password: (current: string, next: string) => call<{ ok: true }>("/me/password", { method: "PUT", json: { current, new: next } }),
  me: () => call<Me>("/me"),
  setMe: (change: { language?: Lang; explain_in?: Lang[] }) => call<{ ok: true }>("/me", { method: "PATCH", json: change }),
  overview: () => call<Overview>("/documents"),
  letter: (id: string) => call<Letter>(`/documents/${encodeURIComponent(id)}`),
  add: (form: FormData) => call<{ id: string; number: number }>("/documents", { method: "POST", form }),
  change: (id: string, change: { title?: string; arrival_date?: string | null; served_date?: string | null; done?: boolean }) =>
    call<{ changed: string[]; reading_again: boolean }>(`/documents/${encodeURIComponent(id)}`, { method: "PATCH", json: change }),
  answer: (id: string, key: string, date: string | null) =>
    call<{ ok: true }>(`/documents/${encodeURIComponent(id)}/answers`, { method: "PUT", json: { key, date } }),
  readAgain: (id: string) => call<{ queued: boolean }>(`/documents/${encodeURIComponent(id)}/read`, { method: "POST" }),
  detail: (id: string, language: Lang) => call<{ queued: boolean }>(`/documents/${encodeURIComponent(id)}/detail`, { method: "POST", json: { language } }),
  remove: (id: string) => call<{ ok: true }>(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const pageUrl = (id: string, page: number) => `/api/documents/${encodeURIComponent(id)}/pages/${page}`;
