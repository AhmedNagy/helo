// The screens with a stand-in server: what a person sees, and what is sent.
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App, makeClient } from "./App";
import type { Letter, Me, Overview, Person, Summary } from "./types";

const ME: Me = { household: "Home", user: { name: "Sam", language: "en", explain_in: ["en"], is_admin: true }, model_ready: true, signed_in: true,
  versions: { pipeline: "14", prompt: "1" }, actions: { pay: "pay (zahlen)" } };

const LETTER: Letter = {
  id: "l1", number: 1, title: "", language: "de", arrival_date: "2026-12-10", served_date: null, added_at: "2026-12-10", done: false, invented: false, concerns: null, history: [],
  pages: [{ number: 1, width: 800, height: 1100, text_from: "file" }], answers: {}, files: [], jobs: [],
  reading: {
    id: "r1", error: null, type: "invoice", reader: { id: "m", name: "Qwen" }, help_reasons: [], old: false, usual: true, also_found: [], detailed: {},
    facts: [{ id: 0, kind: "sender", value: "Muster GmbH", detail: "", page: 1, boxes: [[0.1, 0.1, 0.2, 0.02]], source_text: "Muster GmbH", certain: true, reasons: [] }],
    deadlines: [{ key: "pay:2099-01-15", action: "pay", date: "2099-01-15", certain: true, critical: true, rule: null, facts: [0], steps: [], reasons: [], questions: [], possible: [] }],
    explanations: { en: { summary: "A bill.", request: "Pay it.", important: { points: [], left_out: [] } } },
  },
};

let overview: Overview;
let people: Person[];
let uploaded: FormData | null;
let signedIn: boolean;
let sent: { url: string; method: string; body: unknown; helo: string | null }[];

beforeEach(() => {
  overview = { documents: [], jobs: [], model_ready: true, calendars: [] };
  people = [];
  uploaded = null;
  signedIn = true;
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
    if (!signedIn) return reply({ detail: "Please sign in." }, 401);
    if (url === "/api/me") return reply(ME);
    if (url === "/api/documents" && method === "GET") return reply(overview);
    if (url === "/api/people") return reply(people);
    if (url === "/api/calendars") return reply([]);
    if (url === "/api/read-again") return reply(method === "POST" ? { queued: 0 } : { letters: 0 });
    if (url.startsWith("/api/search?")) return reply([{ id: "l1", number: 4, title: "", type: "invoice", sender: "Stadtwerke", arrival_date: "2026-12-01",
      added_at: "2026-12-02", done: false, passage: { page: 2, text: "… Jahresabrechnung Strom 2026 …" } }]);
    if (url === "/api/me/devices") return reply([]);
    if (url === "/api/household" && method === "DELETE") return reply({ ok: true });
    if (url === "/api/documents/l1") return reply(LETTER);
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
    const group = screen.getByRole("group", { name: "When the letter arrived" });
    for (const button of group.querySelectorAll("button")) expect(button).toHaveAttribute("aria-pressed", "false");
    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, new File(["%PDF-1.4"], "letter.pdf", { type: "application/pdf" }));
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
    await user.clear(screen.getByLabelText("Password"));
    await user.type(screen.getByLabelText("Password"), "a long invented password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("heading", { name: "Understand your letters" })).toBeInTheDocument();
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
    show("/");
    await screen.findByText("For Kim");
    await user.click(within(screen.getByRole("group", { name: "Show letters for" })).getByRole("button", { name: "Sam" }));
    expect(screen.queryByText("For Kim")).toBeNull();
    expect(screen.getByText("For Sam")).toBeInTheDocument();
    expect(screen.getByText("For everybody")).toBeInTheDocument();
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
});
