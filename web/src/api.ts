// The one way to talk to Helo's server. Every change carries X-Helo, which other websites cannot send.
import type { Lang } from "./i18n";
import type { Calendar, Device, Found, Letter, Me, AskedQuestion, Overview, Person, Sender, SignIn, ToPay } from "./types";

/** Sent when the server says nobody is signed in, so the app shows the sign-in screen. */
export const SIGNED_OUT = "helo:signed-out";

export class ApiError extends Error {
  /** status 0: the server could not be reached. `code` and `params` let the app say it in its own words (R25). */
  constructor(message: string, readonly status: number, readonly body: Record<string, unknown> = {}) {
    super(message);
  }

  get code(): string | undefined {
    return typeof this.body.code === "string" ? this.body.code : undefined;
  }

  get params(): Record<string, unknown> {
    return (this.body.params && typeof this.body.params === "object" ? this.body.params : {}) as Record<string, unknown>;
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

/** Photos from a phone are large, and Wi-Fi can be slow: an upload reports how far it got. fetch cannot. */
function upload<T>(path: string, form: FormData, progress?: (part: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `/api${path}`);
    request.setRequestHeader("X-Helo", "1");
    request.responseType = "json";
    request.upload.onprogress = (e) => { if (e.lengthComputable && progress) progress(e.loaded / e.total); };
    request.onerror = () => reject(new ApiError("", 0));
    request.onload = () => {
      const body = (request.response ?? {}) as Record<string, unknown>;
      if (request.status === 401) window.dispatchEvent(new Event(SIGNED_OUT));
      if (request.status >= 200 && request.status < 300) resolve(body as T);
      else reject(new ApiError(typeof body.detail === "string" ? body.detail : "", request.status, body));
    };
    request.send(form);
  });
}

export const api = {
  signIn: (login: string, password: string) => call<{ name: string }>("/sign-in", { method: "POST", json: { login, password } }),
  setupState: () => call<{ needed: boolean; here: boolean }>("/setup"),
  firstSetup: (entries: { household: string; name: string; login: string; password: string; language: Lang }) =>
    call<{ name: string }>("/setup", { method: "POST", json: entries }),
  signIns: () => call<SignIn[]>("/sign-ins"),
  addSignIn: (entries: { person: string; login: string; password: string; language: Lang }) => call<{ id: string }>("/sign-ins", { method: "POST", json: entries }),
  signInPassword: (id: string, password: string) => call<{ ok: true }>(`/sign-ins/${encodeURIComponent(id)}/password`, { method: "PUT", json: { password } }),
  stopSignIn: (id: string, stopped: boolean) => call<{ ok: true }>(`/sign-ins/${encodeURIComponent(id)}`, { method: "PATCH", json: { stopped } }),
  signOut: () => call<{ ok: true }>("/sign-out", { method: "POST" }),
  devices: () => call<Device[]>("/me/devices"),
  forgetDevice: (id: string) => call<{ ok: true }>(`/me/devices/${encodeURIComponent(id)}`, { method: "DELETE" }),
  password: (current: string, next: string) => call<{ ok: true }>("/me/password", { method: "PUT", json: { current, new: next } }),
  me: () => call<Me>("/me"),
  oldReadings: () => call<{ letters: number }>("/read-again"),
  readOldAgain: () => call<{ queued: number }>("/read-again", { method: "POST" }),
  search: (q: string, type: string, start: string, end: string) =>
    call<Found[]>(`/search?${new URLSearchParams({ q, type, start, end })}`),
  toPay: (start: string, end: string, person: string) => call<ToPay>(`/ask/to-pay?${new URLSearchParams({ start, end, person_id: person })}`),
  senders: () => call<Sender[]>("/ask/senders"),
  questions: () => call<AskedQuestion[]>("/questions"),
  askQuestion: (text: string) => call<AskedQuestion>("/questions", { method: "POST", json: { text } }),
  forgetQuestion: (id: string) => call<{ ok: true }>(`/questions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  deleteHousehold: (confirm: string, password: string) => call<{ ok: true }>("/household", { method: "DELETE", json: { confirm, password } }),
  calendars: () => call<Calendar[]>("/calendars"),
  addCalendar: (name: string, person: string | null) => call<{ id: string; url: string; webcal: string }>("/calendars", { method: "POST", json: { name, person } }),
  removeCalendar: (id: string) => call<{ ok: true }>(`/calendars/${encodeURIComponent(id)}`, { method: "DELETE" }),
  setMe: (change: { language?: Lang; explain_in?: Lang[] }) => call<{ ok: true }>("/me", { method: "PATCH", json: change }),
  overview: () => call<Overview>("/documents"),
  letter: (id: string) => call<Letter>(`/documents/${encodeURIComponent(id)}`),
  add: (form: FormData, progress?: (part: number) => void) => upload<{ id: string; number: number }>("/documents", form, progress),
  people: () => call<Person[]>("/people"),
  addPerson: (name: string) => call<Person>("/people", { method: "POST", json: { name } }),
  renamePerson: (id: string, name: string) => call<{ ok: true }>(`/people/${encodeURIComponent(id)}`, { method: "PATCH", json: { name } }),
  removePerson: (id: string) => call<{ ok: true }>(`/people/${encodeURIComponent(id)}`, { method: "DELETE" }),
  change: (id: string, change: { title?: string; arrival_date?: string | null; served_date?: string | null; done?: boolean; concerns?: string | null }) =>
    call<{ changed: string[]; reading_again: boolean }>(`/documents/${encodeURIComponent(id)}`, { method: "PATCH", json: change }),
  answer: (id: string, key: string, date: string | null) =>
    call<{ ok: true }>(`/documents/${encodeURIComponent(id)}/answers`, { method: "PUT", json: { key, date } }),
  readAgain: (id: string) => call<{ queued: boolean }>(`/documents/${encodeURIComponent(id)}/read`, { method: "POST" }),
  detail: (id: string, language: Lang) => call<{ queued: boolean }>(`/documents/${encodeURIComponent(id)}/detail`, { method: "POST", json: { language } }),
  remove: (id: string) => call<{ ok: true }>(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

export const fileUrl = (id: string, position: number) => `/api/documents/${encodeURIComponent(id)}/files/${position}`;
export const pageUrl = (id: string, page: number) => `/api/documents/${encodeURIComponent(id)}/pages/${page}`;
