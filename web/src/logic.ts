// What the overview shows, worked out from the letters. No React here, so it is easy to test.
import type { Messages } from "./i18n/en";
import type { DateSummary, Job, Summary } from "./types";

/** The date that counts: the person's answer if they gave one (R13), else what Helo read. */
export const dateOf = (x: { date: string | null; answer?: string | null }) => x.answer ?? x.date;

export const isoToday = (now = new Date()) =>
  `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;

export function addDays(iso: string, days: number): string {
  const d = new Date(`${iso}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

export interface Task {
  letter: Summary;
  deadline: DateSummary;
  date: string | null;
}

export interface Plan {
  open: Summary[];
  unclear: Task[];
  next: Task[];
  later: Task[];
  /** Passed not long ago, and the letter is not marked as done. The dates that cost a right stand first. */
  overdue: Task[];
  past: Task[];
  asked: Summary[];
  /** Letters whose dates Helo does not know: not read, not readable, or suspicious without a date. Never left out silently. */
  look: Summary[];
}

const RECENT = 60; // days
const RIGHTS = ["object", "sue", "defend"];

/** R36: a card valid for years must not bury next month's bill. R37: a request without a date still counts. */
export function plan(letters: Summary[], today = isoToday(), working: ReadonlySet<string> = new Set()): Plan {
  const open = letters.filter((d) => !d.done);
  const dates: Task[] = open.flatMap((d) =>
    d.result && !d.result.error ? d.result.deadlines.map((x) => ({ letter: d, deadline: x, date: dateOf(x) })) : [],
  );
  const limit = addDays(today, 120);
  const past = dates.filter((t) => t.date && t.date < today).sort((a, b) => b.date!.localeCompare(a.date!));
  const since = addDays(today, -RECENT);
  const recent = (t: Task) => t.date! >= since && t.deadline.action !== "appear";
  const right = (t: Task) => Number(RIGHTS.includes(t.deadline.action));
  const soon = dates.filter((t) => t.date && t.date >= today).sort((a, b) => a.date!.localeCompare(b.date!));
  return {
    open,
    unclear: dates.filter((t) => !t.date),
    next: soon.filter((t) => t.date! <= limit),
    later: soon.filter((t) => t.date! > limit),
    overdue: past.filter(recent).sort((a, b) => right(b) - right(a)),
    past: past.filter((t) => !recent(t)),
    asked: open.filter((d) => d.result && !d.result.error && d.result.asks && !d.result.warnings && !d.result.deadlines.some((x) => x.action !== "expire")),
    look: open.filter((d) => (!d.result || d.result.error ? !working.has(d.id) : d.result.warnings > 0 && !d.result.deadlines.length)),
  };
}

export type Status = "beingRead" | "done" | "notRead" | "couldNotRead" | "suspicious" | "pleaseCheck" | "read";

export function status(letter: Summary, job: Job | undefined): Status {
  const r = letter.result;
  if (job && (!r || r.error)) return "beingRead";
  if (letter.done) return "done";
  if (!r) return "notRead";
  if (r.error) return "couldNotRead";
  if (r.warnings) return "suspicious";
  if (r.deadlines.some((x) => !x.answer)) return "pleaseCheck";
  return "read";
}

export const TONE: Record<Status, "good" | "check" | "bad" | "off"> = {
  beingRead: "off", done: "good", notRead: "off", couldNotRead: "bad", suspicious: "bad", pleaseCheck: "check", read: "good",
};

export function name(letter: { title?: string; result?: Summary["result"] }, t: Messages, type?: string | null): string {
  if (letter.title) return letter.title;
  const r = letter.result;
  if (r?.error) return t.unreadable;
  const kind = type ?? r?.type;
  return r || type ? t.kind[kind ?? "other"] ?? t.letter : t.newLetter;
}

/** "By 15 January 2027", "On …" for an appointment, the bare day for an end date. */
export function when(action: string, day: string, t: Messages): string {
  return action === "appear" ? t.date.on(day) : action === "expire" ? day : t.date.by(day);
}

/** Helo's own messages about a job name its step in English. */
export function stepText(job: Job, t: Messages): string {
  if (job.state === "waiting") return t.read.waiting;
  const found = Object.entries(t.read.steps).find(([k]) => job.step.startsWith(k));
  return found ? found[1] : t.read.working;
}

/** What a letter is about, in six groups. Each has one picture and one colour on every screen. */
export type Family = "money" | "office" | "contract" | "visit" | "paper" | "plain" | "alert";

const FAMILIES: Record<string, Family> = {
  invoice: "money", payment_reminder: "money", payslip: "money",
  tax_notice: "office", official_decision: "office", court_payment_order: "office", enforcement_order: "office",
  contract: "contract", rent_increase: "contract", insurance_increase: "contract",
  appointment: "visit", identity_document: "paper", certificate: "paper",
};
/** A suspicious letter looks like a warning, whatever it says it is. */
export const family = (type: string | null | undefined, careful = false): Family => (careful ? "alert" : FAMILIES[type ?? ""] ?? "plain");

/** Letters under the month they arrived in, the newest first. */
export function byMonth(letters: Summary[]): [string, Summary[]][] {
  const came = (d: Summary) => (d.arrival_date ?? d.added_at).slice(0, 10);
  const months = new Map<string, Summary[]>();
  for (const d of [...letters].sort((a, b) => came(b).localeCompare(came(a)) || b.number - a.number)) {
    const month = came(d).slice(0, 7);
    months.set(month, [...(months.get(month) ?? []), d]);
  }
  return [...months];
}

/** The next date of a letter that has not passed. */
export function nextDate(letter: Summary, today = isoToday()): DateSummary | undefined {
  return (letter.result?.deadlines ?? []).filter((x) => x.action !== "expire" && (dateOf(x) ?? "") >= today)
    .sort((a, b) => dateOf(a)!.localeCompare(dateOf(b)!))[0];
}

const NUMBER = String.raw`\d(?:[\d.,]*\d)?`;
const MONTH = "Jan(?:uary|uar)?|Feb(?:ruary|ruar)?|March|März|Apr(?:il)?|May|Mai|June|Juni|July|Juli|Aug(?:ust)?|Sept?(?:ember)?|O[ck]t(?:ober)?|Nov(?:ember)?|De[cz](?:ember)?"
  + "|يناير|فبراير|مارس|أبريل|إبريل|مايو|يونيو|يوليو|أغسطس|سبتمبر|أكتوبر|نوفمبر|ديسمبر";
const STANDS_OUT = new RegExp(String.raw`((?:€\s?${NUMBER})|(?:${NUMBER}\s?(?:€|EUR\b|[Ee]uros?\b|يورو))|(?:\b\d{1,2}\.?\s(?:${MONTH})\s\d{4})|(?:\b\d{1,2}\.\d{1,2}\.\d{4}))`, "g");
/** A text cut at its sums and dates, which stand at the odd places. Only for showing them stronger: nothing is read from this. */
export const standsOut = (text: string): string[] => text.split(STANDS_OUT);

/** A sign-in name to start from: "Jörg Müller" becomes "joerg". Empty for a name without Latin letters: the person types one. */
export function loginFrom(name: string): string {
  const german: Record<string, string> = { ä: "ae", ö: "oe", ü: "ue", ß: "ss" };
  const first = name.trim().toLowerCase().split(/\s+/)[0] ?? "";
  return first.replace(/[äöüß]/g, (c) => german[c]!).normalize("NFD").replace(/[^a-z0-9._-]/g, "").replace(/^[._-]+/, "").slice(0, 40);
}
