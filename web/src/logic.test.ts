import { describe, expect, it } from "vitest";
import { ar } from "./i18n/ar";
import { de } from "./i18n/de";
import { en } from "./i18n/en";
import { words } from "./i18n";
import { addDays, plan, status } from "./logic";
import type { DateSummary, Summary } from "./types";

const due = (action: string, date: string | null, answer: string | null = null): DateSummary =>
  ({ key: `${action}:${date ?? ""}`, action, date, certain: true, critical: true, answer });

function letter(id: string, deadlines: DateSummary[], more: Partial<Summary> = {}, result: Partial<NonNullable<Summary["result"]>> = {}): Summary {
  return {
    id, number: 1, title: "", language: "de", arrival_date: null, served_date: null, added_at: "2026-12-18", done: false, concerns: null,
    result: { type: "invoice", error: null, old: false, reader: "m", sender: "Muster", warnings: 0, headline: null, asks: null, deadlines, ...result },
    ...more,
  };
}

describe("the overview", () => {
  const today = "2027-01-10";

  it("puts the next four months first, and keeps later and past dates reachable (R36)", () => {
    const p = plan([letter("a", [due("pay", "2027-01-20"), due("expire", "2031-05-01"), due("reply", "2027-01-05")])], today);
    expect(p.next.map((t) => t.date)).toEqual(["2027-01-20"]);
    expect(p.later.map((t) => t.date)).toEqual(["2031-05-01"]);
    expect(p.past.map((t) => t.date)).toEqual(["2027-01-05"]);
  });

  it("uses the date the person confirmed instead of Helo's", () => {
    const p = plan([letter("a", [due("pay", "2027-01-20", "2027-01-12")])], today);
    expect(p.next[0]!.date).toBe("2027-01-12");
  });

  it("keeps a date Helo could not read among the next things", () => {
    expect(plan([letter("a", [due("pay", null)])], today).unclear).toHaveLength(1);
  });

  it("lists a request without a date, unless the letter is suspicious (R37)", () => {
    const asks = letter("a", [], {}, { asks: "Send the form." });
    const careful = letter("b", [], {}, { asks: "Send money.", warnings: 1 });
    expect(plan([asks, careful], today).asked.map((d) => d.id)).toEqual(["a"]);
  });

  it("leaves out letters marked as done and letters Helo could not read", () => {
    const p = plan([letter("a", [due("pay", "2027-01-20")], { done: true }), letter("b", [due("pay", "2027-01-21")], {}, { error: "No text" })], today);
    expect(p.next).toEqual([]);
    expect(p.open.map((d) => d.id)).toEqual(["b"]);
  });

  it("asks to check a letter until every date is confirmed", () => {
    expect(status(letter("a", [due("pay", "2027-01-20")]), undefined)).toBe("pleaseCheck");
    expect(status(letter("a", [due("pay", "2027-01-20", "2027-01-20")]), undefined)).toBe("read");
    expect(status(letter("a", [], {}, { warnings: 1 }), undefined)).toBe("suspicious");
  });

  it("counts days across a month end", () => {
    expect(addDays("2027-01-31", 1)).toBe("2027-02-01");
    expect(addDays("2027-03-01", -1)).toBe("2027-02-28");
  });
});

describe("the words", () => {
  const keys = (o: object, path = ""): string[] =>
    Object.entries(o).flatMap(([k, v]) => (v && typeof v === "object" ? keys(v, `${path}${k}.`) : [`${path}${k}`])).sort();

  it("exist in German and Arabic for every English one", () => {
    expect(keys(de)).toEqual(keys(en));
    expect(keys(ar)).toEqual(keys(en));
  });

  it("show dates with Latin digits in Arabic, to compare them with the letter", () => {
    expect(words("ar").day("2027-01-15")).toMatch(/15/);
    expect(words("de").day("2027-01-15")).toBe("15. Januar 2027");
  });

  it("use Arabic plural forms", () => {
    expect(ar.home.later(1)).toContain("تاريخ واحد");
    expect(ar.home.later(2)).toContain("تاريخان");
    expect(ar.home.later(5)).toBe("5 تواريخ بعد أكثر من أربعة أشهر");
  });
});
