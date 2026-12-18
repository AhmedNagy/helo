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
  past: Task[];
  asked: Summary[];
}

/** R36: a card valid for years must not bury next month's bill. R37: a request without a date still counts. */
export function plan(letters: Summary[], today = isoToday()): Plan {
  const open = letters.filter((d) => !d.done);
  const dates: Task[] = open.flatMap((d) =>
    d.result && !d.result.error ? d.result.deadlines.map((x) => ({ letter: d, deadline: x, date: dateOf(x) })) : [],
  );
  const limit = addDays(today, 120);
  const soon = dates.filter((t) => t.date && t.date >= today).sort((a, b) => a.date!.localeCompare(b.date!));
  return {
    open,
    unclear: dates.filter((t) => !t.date),
    next: soon.filter((t) => t.date! <= limit),
    later: soon.filter((t) => t.date! > limit),
    past: dates.filter((t) => t.date && t.date < today).sort((a, b) => b.date!.localeCompare(a.date!)),
    asked: open.filter((d) => d.result && !d.result.error && d.result.asks && !d.result.warnings && !d.result.deadlines.some((x) => x.action !== "expire")),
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
