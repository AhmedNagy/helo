// What the server sends. See helo/app/server.py.
import type { Lang } from "./i18n";

export interface Me {
  household: string;
  user: { name: string; language: Lang; explain_in: Lang[]; is_admin: boolean };
  model_ready: boolean | null;
  signed_in: boolean;
  versions: { pipeline: string; prompt: string };
  actions: Record<string, string>;
}

export interface Job {
  id: number;
  document_id: string;
  kind: "read" | "detail";
  languages: Lang[];
  state: "waiting" | "running";
  step: string;
  created_at: string;
}

export interface DateSummary {
  key: string;
  action: string;
  date: string | null;
  certain: boolean;
  critical: boolean;
  answer: string | null;
}

export interface Summary {
  id: string;
  number: number;
  title: string;
  language: Lang;
  arrival_date: string | null;
  served_date: string | null;
  added_at: string;
  done: boolean;
  concerns: string | null;
  result: null | {
    type: string | null;
    error: string | null;
    old: boolean;
    reader: string;
    sender: string | null;
    warnings: number;
    headline: string | null;
    asks: string | null;
    deadlines: DateSummary[];
  };
}

export interface Overview {
  documents: Summary[];
  jobs: Job[];
  model_ready: boolean | null;
  calendars: Calendar[];
}

/** A calendar subscription of the person (R15-R17). */
export interface Calendar {
  id: string;
  name: string;
  person_id: string | null;
  created_at: string;
  last_fetched_at: string | null;
  stale: boolean;
}

/** A place in the letter: page number and boxes from 0 to 1 as [x, y, width, height]. */
export interface Place {
  page: number | null;
  boxes: number[][];
}

export interface Fact extends Place {
  id: number;
  kind: string;
  value: string | null;
  detail: string;
  source_text: string;
  certain: boolean;
  reasons: string[];
}

export interface Deadline {
  key: string;
  action: string;
  date: string | null;
  certain: boolean;
  critical: boolean;
  rule: string | null;
  facts: number[];
  steps: string[];
  reasons: string[];
  questions: string[];
  possible: string[];
}

export interface Point extends Place {
  kind: string;
  text: string;
  doubts: string[];
}

export interface Explanation {
  summary?: string;
  request?: string;
  missing?: string;
  problems?: string[];
  important?: { points: Point[]; left_out: number[] };
}

export interface Question {
  question: string;
  state: string;
  points: number[];
  quotes: (Place & { source_text: string })[];
}

export interface Detail {
  error?: string;
  sections: { title: string; points: Point[] }[];
  questions?: Question[];
  missed: (Place & { text: string })[];
  left_out: number[];
}

export interface Reading {
  id: string;
  error: string | null;
  type?: string;
  reader: { id: string; name: string };
  facts: Fact[];
  deadlines: Deadline[];
  help_reasons: string[];
  explanations: Record<string, Explanation>;
  explained?: { left_out: number[] };
  detailed: Record<string, Detail>;
  old: boolean;
  usual: boolean;
  also_found: { action: string; date: string }[];
  /** R4: the first page whose photo is too poor to read. Missing in readings from before 19 December 2026. */
  poor_photo?: { page: number; kind: "empty" | "unclear" } | null;
  /** R10: accounts in this letter that the same sender's other letters do not name. */
  bank_changed?: { here: string[]; before: string[]; letters: number[] } | null;
}

export interface Letter {
  id: string;
  number: number;
  title: string;
  language: Lang;
  arrival_date: string | null;
  served_date: string | null;
  added_at: string;
  done: boolean;
  invented: boolean;
  concerns: string | null;
  history: Change[];
  pages: { number: number; width: number; height: number; text_from: string }[];
  answers: Record<string, string>;
  files: { position: number; kind: string; name: string; size: number }[];
  jobs: Job[];
  reading: Reading | null;
}

export interface Device {
  id: string;
  device: string;
  created_at: string;
  last_seen_at: string;
  this: boolean;
}

export interface Person {
  id: string;
  name: string;
  letters: number;
}

export interface Change {
  field: "title" | "arrival_date" | "served_date" | "done" | "answer" | "concerns";
  key: string;
  old_value: string | null;
  new_value: string | null;
  at: string;
  by: string | null;
}

export interface Found {
  id: string;
  number: number;
  title: string;
  type: string | null;
  sender: string | null;
  arrival_date: string | null;
  added_at: string;
  done: boolean;
  passage: { page: number; text: string } | null;
}
