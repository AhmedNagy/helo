// The screens with a stand-in server: what a person sees, and what is sent.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App, makeClient } from "./App";
import { addDays, isoToday } from "./logic";
import type { Letter, Me, Overview, Person, SignIn, Summary, ToPay } from "./types";

const ME: Me = { household: "Home", user: { name: "Sam", language: "en", explain_in: ["en"], is_admin: true }, model_ready: true, signed_in: true,
  versions: { pipeline: "14", prompt: "1" }, actions: { pay: "pay (zahlen)" } };

const LETTER: Letter = {
  id: "l1", number: 1, title: "", language: "de", arrival_date: "2026-12-10", served_date: null, added_at: "2026-12-10", done: false, invented: false, concerns: null, history: [], look_alikes: [],
  pages: [{ number: 1, width: 800, height: 1100, text_from: "file" }], answers: {}, files: [], jobs: [],
  reading: {
    id: "r1", error: null, type: "invoice", reader: { id: "m", name: "Qwen" }, help_reasons: [], old: false, usual: true, also_found: [], detailed: {},
    facts: [{ id: 0, kind: "sender", value: "Muster GmbH", detail: "", page: 1, boxes: [[0.1, 0.1, 0.2, 0.02]], source_text: "Muster GmbH", certain: true, reasons: [] }],
    deadlines: [{ key: "pay:2099-01-15", action: "pay", date: "2099-01-15", certain: true, critical: true, rule: null, facts: [0], steps: [], reasons: [], questions: [], possible: [] }],
    explanations: { en: { summary: "A bill.", request: "Pay it.", important: { points: [], left_out: [] } } },
  },
};

const TO_PAY: ToPay = {
  start: null, end: null, totals: [{ currency: "EUR", amount: "462.40" }],
  items: [
    { document: "l1", number: 4, title: "", type: "invoice", sender: "Stadtwerke", amount: "312.40 EUR", page: 1, source_text: "Bitte zahlen Sie 312,40 €",
      date: "2099-01-15", date_certain: false, counted: true, not_counted: null },
    { document: "l2", number: 5, title: "", type: "payment_reminder", sender: "Gebührenstelle", amount: "89.90 EUR", page: 1, source_text: "89,90 €",
      date: "2099-01-02", date_certain: true, counted: false, not_counted: "careful" },
  ],
};

const ASKED = [
  { id: "q1", text: "What does the tax office want?", language: "en", asked_at: "2026-12-20", state: "answered", answer: {
    kind: "find", sender: null, sender_not_found: null, dropped: 1,
    sentences: [{ text: "The tax office has set the income tax for 2025.", sources: [1] }],
    sources: [{ n: 1, document: "l1", number: 4, title: "", type: "tax_notice", sender: "Finanzamt", page: 1, text: "Bescheid für 2025 über Einkommensteuer" }],
    dates: [{ document: "l1", number: 4, title: "", type: "tax_notice", action: "pay", date: "2099-01-14", confirmed: false, careful: false }] } },
  { id: "q3", text: "What was the net pay?", language: "en", asked_at: "2026-12-20", state: "answered", answer: {
    kind: "find", sentences: [], dates: [],
    values: [{ name: "Net pay", term: "Netto-Verdienst", value: "2.345,67", amount: "2345.67", currency: "EUR", source: 1, rows: ["9010 Netto-Verdienst 2.345,67"] }],
    sources: [{ n: 1, document: "l3", number: 6, title: "", type: "payslip", sender: "Beispiel Handel GmbH", page: 1, text: "Lohnsteuer 222,22\n9010 Netto-Verdienst 2.345,67" }] } },
  { id: "q2", text: "What about child benefit?", language: "en", asked_at: "2026-12-19", state: "answered", answer: { kind: "find", sources: [], sentences: [] } },
];

let overview: Overview;
let people: Person[];
let uploaded: FormData | null;
let signedIn: boolean;
let setup: { needed: boolean; here: boolean };
let signIns: SignIn[];
let changes: boolean;
let sent: { url: string; method: string; body: unknown; helo: string | null }[];

beforeEach(() => {
  overview = { documents: [], jobs: [], model_ready: true, calendars: [] };
  people = [];
  uploaded = null;
  signedIn = true;
  setup = { needed: false, here: true };
  signIns = [];
  changes = false;
  sent = [];
  // Uploads go through XMLHttpRequest, for their progress. This one answers like the server would.
  class Upload {
    status = 0; response: unknown = null; responseType = ""; upload = { onprogress: null as null | ((e: ProgressEvent) => void) };
    onload: null | (() => void) = null; onerror: null | (() => void) = null;
    open() {}
    setRequestHeader() {}
    send(form: FormData) {
      uploaded = form;
      this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 2 } as ProgressEvent);
      this.status = 409;
      this.response = { detail: "You already added this letter, as number 3.", id: "l1" };
      setTimeout(() => this.onload?.(), 0);
    }
  }
  vi.stubGlobal("XMLHttpRequest", Upload);
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? "GET";
    sent.push({ url, method, body: typeof init.body === "string" ? JSON.parse(init.body) : init.body, helo: new Headers(init.headers).get("X-Helo") });
    const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
    if (url === "/api/sign-in") {
      const body = JSON.parse(String(init.body));
      signedIn = body.password === "a long invented password";
      return signedIn ? reply({ name: "Sam" }) : reply({ detail: "The name or the password is not right." }, 400);
    }
    if (url === "/api/setup" && method === "GET") return reply(setup);
    if (url === "/api/setup") {
      if (JSON.parse(String(init.body)).login === "taken") return reply({ detail: "x", code: "login_taken", params: { login: "taken" } }, 409);
      signedIn = true;
      setup.needed = false;
      return reply({ name: "Sam" });
    }
    if (!signedIn) return reply({ detail: "Please sign in." }, 401);
    if (url === "/api/sign-ins" && method === "GET") return reply(signIns);
    if (url.startsWith("/api/sign-ins")) return reply({ id: "u2", ok: true });
    if (url === "/api/me") return reply(ME);
    if (url === "/api/documents" && method === "GET") return reply(overview);
    if (url === "/api/people") return reply(people);
    if (url === "/api/calendars") return reply([]);
    if (url === "/api/read-again") return reply(method === "POST" ? { queued: 0 } : { letters: 0 });
    if (url.startsWith("/api/search?")) return reply([{ id: "l1", number: 4, title: "", type: "invoice", sender: "Stadtwerke", arrival_date: "2026-12-01",
      added_at: "2026-12-02", done: false, passage: { page: 2, text: "… Jahresabrechnung Strom 2026 …" }, by: "words" },
      { id: "l7", number: 7, title: "", type: "tax_notice", sender: "Finanzamt", arrival_date: "2026-12-08", added_at: "2026-12-08", done: false,
        passage: { page: 1, text: "Gegen diesen Bescheid ist der Einspruch gegeben." }, by: "meaning" }]);
    if (url.startsWith("/api/ask/to-pay?")) return reply(TO_PAY);
    if (url === "/api/questions" && method === "POST") return reply({ id: "q9", text: "Kindergeld?", language: "en", asked_at: "2026-12-20", state: "waiting", answer: null });
    if (url === "/api/questions") return reply(ASKED);
    if (url === "/api/ask/senders") return reply([{ name: "Stadtwerke", open: 1, newest: "2026-12-01",
      letters: [{ id: "l1", number: 4, title: "", type: "invoice", date: "2026-12-01", done: false }] }]);
    if (url === "/api/me/devices") return reply([]);
    if (url === "/api/household" && method === "DELETE") return reply({ ok: true });
    if (url === "/api/documents/l1" && method === "PATCH" && changes) return reply({ ok: true });
    if (url === "/api/documents/l1" && method === "GET") return reply(LETTER);
    if (url === "/api/documents/l1/answers") return reply({ ok: true });
    return reply({ detail: "Unknown address." }, 404);
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.pushState({}, "", "/");
});

const show = (path: string) => {
  window.history.pushState({}, "", path);
  return render(<App client={makeClient()} />);
};

describe("the family app", () => {
  it("welcomes a household without letters and never says that nothing is due", async () => {
    show("/");
    expect(await screen.findByRole("heading", { name: "Understand your letters" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add your first letter" })).toHaveAttribute("href", "/add");
    expect(document.body.textContent).not.toMatch(/nothing is due/i);
  });

  it("says when the reading model is missing", async () => {
    overview.model_ready = false;
    show("/");
    expect(await screen.findByText(/reading model was not found/)).toBeInTheDocument();
  });

  it("shows a letter's date and sends the person's confirmation with the Helo header", async () => {
    show("/letters/l1");
    expect(await screen.findByText("By Thursday, 15 January 2099")).toBeInTheDocument();
    expect(screen.getByText("(zahlen)")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Yes, it is right" }));
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/answers"))).toBe(true));
    const answer = sent.find((s) => s.url.endsWith("/answers"))!;
    expect(answer).toMatchObject({ method: "PUT", body: { key: "pay:2099-01-15", date: "2099-01-15" }, helo: "1" });
  });

  it("chooses no arrival day beforehand (R33), and opens the letter already added", async () => {
    const user = userEvent.setup();
    show("/add");
    await screen.findByRole("heading", { name: "Add a letter" });
    expect(screen.queryByRole("group", { name: "When the letter arrived" })).toBeNull();  // first the pages, then this question
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, new File(["%PDF-1.4"], "letter.pdf", { type: "application/pdf" }));
    const group = screen.getByRole("group", { name: "When the letter arrived" });
    for (const button of group.querySelectorAll("button")) expect(button).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("Written in").closest("summary")).toHaveTextContent("Deutsch");  // what is assumed stays in sight
    await user.click(screen.getByRole("button", { name: "Explain this letter" }));
    expect(await screen.findByText("You already added this letter. Here it is.")).toBeInTheDocument();
    await waitFor(() => expect(window.location.pathname).toBe("/letters/l1"));
  });

  it("turns to the right for Arabic", async () => {
    ME.user.language = "ar";
    try {
      show("/");
      expect(await screen.findByRole("heading", { name: "افهم رسائلك" })).toBeInTheDocument();
      expect(document.documentElement.dir).toBe("rtl");
    } finally {
      ME.user.language = "en";
    }
  });

  it("asks to sign in, and shows the letters once signed in (R24)", async () => {
    signedIn = false;
    const user = userEvent.setup();
    show("/");
    expect(await screen.findByRole("heading", { name: "Sign in to Helo" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Settings" })).toBeNull();
    await user.type(screen.getByLabelText("Sign-in name"), "sam");
    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("The name or the password is not right.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show" }));
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "text");
    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), "a long invented password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Understand your letters" })).toBeInTheDocument();
  });

  it("asks to sign in when a session ends while the app is open, without asking the server on and on", async () => {
    show("/");
    await screen.findByRole("heading", { name: "Understand your letters" });
    signedIn = false;
    sent.length = 0;
    window.dispatchEvent(new Event("helo:signed-out"));
    expect(await screen.findByRole("heading", { name: "Sign in to Helo" })).toBeInTheDocument();
    await new Promise((r) => setTimeout(r, 100));
    expect(sent.filter((r) => r.url === "/api/me").length).toBeLessThanOrEqual(2);
  });

  it("sets up a new Helo in the browser, in the language chosen there (D82)", async () => {
    signedIn = false;
    setup.needed = true;
    const user = userEvent.setup();
    show("/");
    expect(await screen.findByRole("heading", { name: "Set up Helo" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Deutsch" }));
    expect(screen.getByRole("heading", { name: "Helo einrichten" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "English" }));
    await user.type(screen.getByLabelText("Name of the household"), "Our family");
    await user.type(screen.getByLabelText("Your name"), "Jörg Müller");
    expect(screen.getByLabelText("Sign-in name")).toHaveValue("joerg");
    await user.clear(screen.getByLabelText("Sign-in name"));
    await user.type(screen.getByLabelText("Sign-in name"), "taken");
    await user.type(screen.getByLabelText("Password"), "a long invented password");
    await user.type(screen.getByLabelText("Password once more"), "another");
    await user.click(screen.getByRole("button", { name: "Set up Helo" }));
    expect(screen.getByText("The two passwords differ.")).toBeInTheDocument();
    expect(sent.some((r) => r.method === "POST")).toBe(false);
    await user.clear(screen.getByLabelText("Password once more"));
    await user.type(screen.getByLabelText("Password once more"), "a long invented password");
    await user.click(screen.getByRole("button", { name: "Set up Helo" }));
    expect(await screen.findByText("The sign-in name taken is taken. Choose another one.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Sign-in name"));
    await user.type(screen.getByLabelText("Sign-in name"), "sam");
    await user.click(screen.getByRole("button", { name: "Set up Helo" }));
    expect(await screen.findByRole("heading", { name: "Understand your letters" })).toBeInTheDocument();
    expect(sent.filter((r) => r.url === "/api/setup" && r.method === "POST").at(-1)!.body).toEqual(
      { household: "Our family", name: "Jörg Müller", login: "sam", password: "a long invented password", language: "en" });
  });

  it("sends a phone to the computer when Helo is not set up yet", async () => {
    signedIn = false;
    setup = { needed: true, here: false };
    show("/");
    expect(await screen.findByRole("heading", { name: "Helo is not set up yet" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Password")).toBeNull();
  });

  it("lets whoever manages the household decide who can sign in", async () => {
    people = [{ id: "p1", name: "Sam", letters: 0 }, { id: "p2", name: "Lina", letters: 2 }, { id: "p3", name: "Max", letters: 0 }];
    const person = { manages: false, stopped: false, has_password: true, you: false };
    signIns = [{ ...person, id: "u1", login: "sam", name: "Sam", person: "p1", manages: true, you: true }, { ...person, id: "u3", login: "max", name: "Max", person: "p3" }];
    const user = userEvent.setup();
    show("/settings#people");
    await user.click(await screen.findByRole("button", { name: "Let them sign in" }));
    expect(screen.getByText("This is you. You sign in as sam")).toBeInTheDocument();
    expect(screen.getByLabelText("Sign-in name")).toHaveValue("lina");
    await user.type(screen.getByLabelText("Password for Lina"), "a long invented password");
    await user.click(screen.getByRole("button", { name: "Let them sign in" }));
    await vi.waitFor(() => expect(sent.find((r) => r.url === "/api/sign-ins" && r.method === "POST")?.body).toEqual(
      { person: "p2", login: "lina", password: "a long invented password", language: "en" }));
    await user.click(screen.getByRole("button", { name: "Stop sign-in" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Stop sign-in" }));
    await vi.waitFor(() => expect(sent.find((r) => r.method === "PATCH")?.url).toBe("/api/sign-ins/u3"));
  });

  it("sends the pages in the order the person put them (R2)", async () => {
    const user = userEvent.setup();
    show("/add");
    await screen.findByRole("heading", { name: "Add a letter" });
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, [new File(["%PDF-1.4 a"], "first.pdf", { type: "application/pdf" }), new File(["%PDF-1.4 b"], "second.pdf", { type: "application/pdf" })]);
    await user.click(screen.getByRole("button", { name: "Move page 2 earlier" }));
    await user.click(screen.getByRole("button", { name: "Explain this letter" }));
    await waitFor(() => expect(uploaded).not.toBeNull());
    expect((uploaded!.getAll("files") as File[]).map((f) => f.name)).toEqual(["second.pdf", "first.pdf"]);
  });

  it("shows one person's letters together with those for the whole household (R6)", async () => {
    people = [{ id: "p1", name: "Sam", letters: 1 }, { id: "p2", name: "Kim", letters: 1 }];
    const letter = (id: string, title: string, concerns: string | null): Summary => ({
      id, number: 1, title, language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18", done: false, concerns, result: null });
    overview.documents = [letter("a", "For Sam", "p1"), letter("b", "For Kim", "p2"), letter("c", "For everybody", null)];
    const user = userEvent.setup();
    show("/letters");
    await screen.findByText("For Kim", { selector: ".what *" });
    await user.click(within(screen.getByRole("group", { name: "Show letters for" })).getByRole("button", { name: "Sam" }));
    expect(screen.queryByText("For Kim")).toBeNull();
    expect(screen.getByText("For Sam", { selector: ".what *" })).toBeInTheDocument();
    expect(screen.getByText("For everybody")).toBeInTheDocument();
  });

  it("starts with what to do next, says which dates nobody confirmed, and leaves the letters to their own page (R32, R13)", async () => {
    const day = (n: number) => { const d = new Date(); d.setDate(d.getDate() + n); return isoToday(d); };
    const due = (id: string, sender: string, days: number, answer = false, warnings = 0): Summary => ({
      id, number: 1, title: "", language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18", done: false, concerns: null,
      result: { type: "invoice", error: null, old: false, reader: "m", sender, warnings, headline: `Headline of ${sender}`, asks: null,
        deadlines: [{ key: `pay:${day(days)}`, action: "pay", date: day(days), certain: id !== "l20", critical: true, answer: answer ? day(days) : null }] } });
    overview.documents = [due("a", "Stadtwerke", 3), due("b", "Finanzamt", 5, true), due("c", "Gebührenstelle", 6, false, 1),
      ...[20, 21, 22, 23, 24, 25, 26].map((n) => due(`l${n}`, `Sender ${n}`, n))];
    show("/");
    const first = await screen.findByRole("heading", { level: 1 });
    expect(first).toHaveTextContent("What to do next: Pay");  // no amount from this letter that code could confirm
    const top = first.parentElement!;
    expect(top).toHaveTextContent("Stadtwerke");
    expect(top).toHaveTextContent("Not confirmed yet");
    expect(top).not.toHaveTextContent("not sure");  // the yellow sign is only for dates Helo doubts itself
    expect(top).toHaveTextContent(new RegExp(`By .*${day(3).slice(0, 4)}`));
    const rows = within(screen.getByRole("heading", { name: "After that" }).parentElement!).getAllByRole("link");
    expect(rows).toHaveLength(5);
    expect(rows[0]).toHaveTextContent("Finanzamt");
    expect(rows[0]).not.toHaveTextContent("Not confirmed yet");
    expect(rows[1]).toHaveTextContent("Suspicious letter");
    expect(rows[1]).not.toHaveTextContent("Pay");
    expect(rows[2]).toHaveTextContent("Helo is not sure about this date");
    expect(screen.getByText("4 more dates")).toBeInTheDocument();  // what is folded is counted, never left out silently
    expect(screen.getByText(/Based on the 10 letters Helo has read/)).toBeInTheDocument();
    expect(top).toHaveTextContent("Headline of Stadtwerke");  // only the first letter says more, the others are one line
    expect(screen.queryByText("Headline of Finanzamt")).toBeNull();
    expect(screen.getByRole("link", { name: "Letters" })).toHaveAttribute("href", "/letters");
  });

  it("explains itself in three steps before there is a letter", async () => {
    overview.documents = [];
    show("/");
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Understand your letters");
    expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Take a photo", "Helo reads it", "You see what matters"]);
    expect(document.body.textContent).toMatch(/not sent anywhere/);
  });

  it("puts a suggested question into the field, and sends nothing by itself", async () => {
    show("/ask");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Which dates are coming up?" }));
    expect(screen.getByRole("textbox")).toHaveValue("Which dates are coming up?");
    expect(screen.queryByRole("button", { name: "Which dates are coming up?" })).toBeNull();
  });

  it("shows passed dates, and letters it could not read, instead of leaving them out", async () => {
    const letter = (id: string, more: Partial<NonNullable<Summary["result"]>> | null): Summary => ({
      id, number: 1, title: "", language: "de", arrival_date: "2026-12-10", served_date: null, added_at: "2026-12-18", done: false, concerns: null,
      result: more && { type: "invoice", error: null, old: false, reader: "m", sender: null, warnings: 0, headline: null, asks: null, deadlines: [], ...more } });
    const passed = addDays(isoToday(), -4);
    overview.documents = [letter("a", null), letter("b", { error: "No text could be read." }),
      letter("c", { type: "court_payment_order", sender: "Amtsgericht", deadlines: [{ key: `object:${passed}`, action: "object", date: passed, certain: true, critical: true, answer: null }] })];
    show("/");
    const late = (await screen.findByRole("heading", { name: "The date has passed" })).parentElement!;
    expect(within(late).getByRole("link")).toHaveTextContent("Amtsgericht");
    const look = screen.getByRole("heading", { name: "Look at these letters yourself" }).parentElement!;
    expect(within(look).getAllByRole("link").map((x) => x.getAttribute("href"))).toEqual(["/letters/a", "/letters/b"]);
    expect(look).toHaveTextContent("Not read yet");
    expect(look).toHaveTextContent("Could not be read");
    expect(screen.getByText(/Based on the 1 letter Helo has read .* 2 more letters are not included/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/nothing is due/i);
  });

  it.each(["/", "/letters", "/letters/l1"])("says when %s cannot be loaded, and tries again", async (path) => {
    const real = fetch;
    let down = true;
    vi.stubGlobal("fetch", vi.fn((url: string, init?: RequestInit) => (down && url.startsWith("/api/documents") ? Promise.reject(new TypeError("offline")) : real(url, init))));
    show(path);
    expect(await screen.findByText(/Helo cannot be reached/, {}, { timeout: 4000 })).toBeInTheDocument();
    down = false;
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.queryByText(/Helo cannot be reached/)).toBeNull());
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
  });

  it("says what a letter asks for with the amount code confirmed, and never names a sum from a suspicious letter", async () => {
    const letter = (id: string, date: string, warnings: number): Summary => ({
      id, number: 1, title: "", language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18", done: false, concerns: null,
      result: { type: "invoice", error: null, old: false, reader: "m", sender: id === "l1" ? "Stadtwerke" : "Gebührenstelle", warnings, headline: null, asks: null,
        deadlines: [{ key: `pay:${date}`, action: "pay", date, certain: true, critical: true, answer: null }] } });
    overview.documents = [letter("l1", addDays(isoToday(), 2), 0), letter("l2", addDays(isoToday(), 3), 1)];
    show("/");
    expect(await screen.findByRole("heading", { level: 1, name: /Stadtwerke.* asks for €312\.40/ })).toBeInTheDocument();
    expect(document.body.textContent).not.toContain("89.90");
    expect(document.body.textContent).not.toMatch(/you (should|must)|nothing is due/i);
  });

  it("puts the letter's own words beside the question whether a date is right (rule 6)", async () => {
    show("/letters/l1");
    expect(await screen.findByRole("button", { name: /Muster GmbH.*Show in the letter/ })).toBeInTheDocument();
  });

  it("keeps an error until it is closed, and offers to undo what can be undone", async () => {
    const user = userEvent.setup();
    show("/letters/l1");
    await user.click(await screen.findByRole("button", { name: "I am done with this letter" }));  // the stand-in server refuses it
    const alert = (await screen.findByText("Unknown address.")).closest('[role="alert"]');
    expect(alert).not.toBeNull();
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByText("Unknown address.")).toBeNull();
    changes = true;
    await user.click(screen.getByRole("button", { name: "I am done with this letter" }));
    await user.click(await screen.findByRole("button", { name: "Undo" }));
    await waitFor(() => expect(sent.filter((s) => s.method === "PATCH").map((s) => s.body)).toEqual([{ done: true }, { done: true }, { done: false }]));
  });

  it("keeps photos already taken when the person looks at another screen in between", async () => {
    const user = userEvent.setup();
    show("/add");
    await screen.findByRole("heading", { name: "Add a letter" });
    await user.upload(document.querySelector<HTMLInputElement>('input[type="file"]')!, new File(["%PDF-1.4"], "kept.pdf", { type: "application/pdf" }));
    await user.click(screen.getByRole("link", { name: "Ask" }));
    await screen.findByRole("heading", { name: "Ask about your letters" });
    await user.click(screen.getByRole("link", { name: "Add" }));
    expect(await screen.findByText("kept.pdf")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Another day" }));
    await user.click(screen.getByRole("button", { name: "Explain this letter" }));
    expect(await screen.findByText("Choose a date.")).toBeInTheDocument();  // beside the field, and nothing was sent
    expect(screen.getByLabelText("Date the letter arrived")).toHaveAttribute("aria-invalid", "true");
    expect(uploaded).toBeNull();
    await user.click(screen.getByRole("button", { name: "Remove page 1" }));
  });

  it("returns to the same place in the list after a letter", async () => {
    const user = userEvent.setup();
    const scroll = vi.spyOn(window, "scrollTo");
    overview.documents = [{ id: "l1", number: 1, title: "Bill", language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18", done: false, concerns: null, result: null }];
    show("/letters");
    const link = await screen.findByRole("link", { name: /Bill/ });
    vi.stubGlobal("scrollY", 640);
    window.dispatchEvent(new Event("scroll"));
    await user.click(link);
    await screen.findByText("By Thursday, 15 January 2099");
    expect(scroll).toHaveBeenLastCalledWith({ top: 0 });
    await user.click(screen.getByRole("link", { name: "Back" }));
    await screen.findByRole("link", { name: /Bill/ });
    expect(scroll).toHaveBeenLastCalledWith({ top: 640 });
  });

  it("says that an AI wrote the text", async () => {
    show("/letters/l1");
    expect(await screen.findByText(/An AI wrote this text. It can be wrong/)).toBeInTheDocument();
  });

  it("folds points that can wait, but never what is asked or dangerous", async () => {
    const point = (kind: string, text: string) => ({ kind, text, doubts: [], page: 1, boxes: [] });
    LETTER.reading!.explanations.en!.important = { left_out: [], points: [point("money", "One"), point("other", "Two"), point("other", "Three"),
      point("other", "Can wait"), point("danger", "Unplug the device")] };
    try {
      show("/letters/l1");
      expect((await screen.findByText("Can wait")).closest("details")).not.toBeNull();
      expect(screen.getByText("Unplug the device").closest("details")).toBeNull();
      expect(screen.getByText("1 more point")).toBeInTheDocument();
      expect(screen.getAllByRole("button", { name: "Page 1: Show in the letter" }).length).toBeGreaterThan(3);  // rule 6
    } finally {
      LETTER.reading!.explanations.en!.important = { points: [], left_out: [] };
    }
  });

  it("opens the setting an address names", async () => {
    show("/settings#reminders");
    expect((await screen.findByText("Reminders in your calendar")).closest("details")).toHaveAttribute("open");
    expect(screen.getByText("Delete the household").closest("details")).not.toHaveAttribute("open");
  });

  it("warns when a calendar stopped fetching the dates, so reminders never fail silently (R17)", async () => {
    overview.documents = [{ id: "a", number: 1, title: "Bill", language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18",
      done: false, concerns: null, result: null }];
    overview.calendars = [{ id: "c", name: "Sam's iPhone", person_id: null, created_at: "2026-12-01T10:00:00Z", last_fetched_at: "2026-12-10T08:00:00Z", stale: true }];
    show("/");
    expect(await screen.findByText(/Your calendar “Sam's iPhone” has not fetched Helo's dates since 10 December 2026/)).toBeInTheDocument();
  });

  it("deletes the household only once its name is typed, and sends the password along (R23)", async () => {
    const user = userEvent.setup();
    show("/settings");
    const button = await screen.findByRole("button", { name: "Delete the household and everything in it" });
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText("Type the household's name to confirm: Home"), "home");
    await user.type(screen.getByLabelText("Your password"), "an invented password");
    expect(button).toBeEnabled();
    await user.click(button);
    await waitFor(() => expect(sent.find((s) => s.url === "/api/household")).toMatchObject({
      method: "DELETE", body: { confirm: "home", password: "an invented password" }, helo: "1" }));
  });

  it("finds letters by a word and marks it in the passage (R18)", async () => {
    const user = userEvent.setup();
    show("/search?q=strom&type=invoice");
    expect(await screen.findByText("Strom", { selector: "mark" })).toBeInTheDocument();
    expect(screen.getByText("Stadtwerke")).toBeInTheDocument();
    expect(sent.find((s) => s.url.startsWith("/api/search?"))!.url).toContain("q=strom&type=invoice");
    expect(screen.getByText("Close in meaning")).toBeInTheDocument();
    expect(screen.getByText("Gegen diesen Bescheid ist der Einspruch gegeben.")).toBeInTheDocument();
    expect(screen.getByText("1 letter")).toBeInTheDocument();  // the count is of letters with the words
    await user.click(screen.getByRole("link", { name: /Bill/ }));
    await waitFor(() => expect(window.location.pathname).toBe("/letters/l1"));
  });

  it("points out a bank account the sender did not use before, without calling the letter fake (R10)", async () => {
    LETTER.reading!.bank_changed = { here: ["DE02 1203 0000 0000 2020 51"], before: ["DE89 3704 0044 0532 0130 00"], letters: [3] };
    try {
      show("/letters/l1");
      expect(await screen.findByText("This letter names a different bank account than other letters from the same sender")).toBeInTheDocument();
      expect(screen.getByText("DE89 3704 0044 0532 0130 00")).toBeInTheDocument();
      expect(document.body.textContent).not.toMatch(/\bfake\b|forged letter\b/i);
    } finally {
      LETTER.reading!.bank_changed = null;
    }
  });

  it("adds up only what code can vouch for, and says why an amount is left out (R19)", async () => {
    const user = userEvent.setup();
    show("/ask");
    expect(await screen.findByText("€462.40")).toBeInTheDocument();
    expect(screen.getByText("Not added to the total")).toBeInTheDocument();
    expect(screen.getByText("This letter shows signs of a scam.")).toBeInTheDocument();
    expect(screen.getAllByText("Helo is not sure about this date").length).toBeGreaterThan(0);
    expect(screen.getByText("Bitte zahlen Sie 312,40 €")).toBeInTheDocument();  // rule 6: where the amount was read
    expect(document.body.textContent).not.toMatch(/nothing (is )?(due|to pay)|you (should|must) pay/i);
    await user.click(screen.getByRole("button", { name: "Next month" }));
    await waitFor(() => expect(sent.some((s) => /\/api\/ask\/to-pay\?start=\d{4}-\d{2}-01&end=\d{4}-\d{2}-\d{2}/.test(s.url))).toBe(true));
    expect(screen.getByText("Stadtwerke", { selector: ".what" })).toBeInTheDocument();
  });

  it("points out a letter that looks like one already added, and deletes nothing itself", async () => {
    LETTER.look_alikes = [{ id: "l9", number: 9, title: "", done: false }];
    try {
      show("/letters/l1");
      expect(await screen.findByText(/This looks like Letter 9/)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Letter 9" })).toHaveAttribute("href", "/letters/l9");
      expect(sent.some((s) => s.method === "DELETE")).toBe(false);
    } finally {
      LETTER.look_alikes = [];
    }
  });

  it("answers a question with its sources and the letter's dates beside it, and says when it found nothing (R19)", async () => {
    const user = userEvent.setup();
    show("/ask");
    expect(await screen.findByText("The tax office has set the income tax for 2025.")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "1" })[0]).toHaveAttribute("href", "#q1-1");
    expect(screen.getByText("Bescheid für 2025 über Einkommensteuer")).toBeInTheDocument();
    expect(screen.getByText("Helo left out one sentence it could not find in your letters.")).toBeInTheDocument();
    expect(screen.getByText("Dates in these letters")).toBeInTheDocument();
    expect(screen.getByText("Helo found nothing about this in the letters it has. It only knows the letters it was given.")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/nothing is due|you should/i);
    // A figure asked for stands alone, with its own row beside it. The page it is from is folded
    expect(screen.getByText("€2,345.67")).toBeInTheDocument();
    expect(screen.getByText("9010 Netto-Verdienst 2.345,67").closest("details")).toBe(screen.getByText("What was the net pay?").closest("details"));
    // Only the newest question stands open
    expect(screen.getByText("What does the tax office want?").closest("details")).toHaveAttribute("open");
    expect(screen.getByText("What was the net pay?").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByText(/Lohnsteuer 222,22/).closest("details")).not.toHaveAttribute("open");
    await user.type(screen.getByRole("textbox", { name: "Ask about your letters" }), "Kindergeld?");
    await user.click(screen.getByRole("button", { name: "Ask" }));
    await waitFor(() => expect(sent.find((x) => x.url === "/api/questions" && x.method === "POST")?.body).toEqual({ text: "Kindergeld?" }));
  });
});
