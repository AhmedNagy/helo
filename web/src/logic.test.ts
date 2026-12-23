import { describe, expect, it } from "vitest";
import { ar } from "./i18n/ar";
import { de } from "./i18n/de";
import { en } from "./i18n/en";
import { words } from "./i18n";
import { addDays, byMonth, family, loginFrom, nextDate, plan, standsOut, status } from "./logic";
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
    const p = plan([letter("a", [due("pay", "2027-01-20"), due("expire", "2031-05-01"), due("reply", "2026-10-05"), due("appear", "2027-01-09")])], today);
    expect(p.next.map((t) => t.date)).toEqual(["2027-01-20"]);
    expect(p.later.map((t) => t.date)).toEqual(["2031-05-01"]);
    expect(p.past.map((t) => t.date)).toEqual(["2027-01-09", "2026-10-05"]);
    expect(p.overdue).toEqual([]);
  });

  it("keeps a date that passed not long ago in sight, first the ones that cost a right", () => {
    const p = plan([letter("a", [due("pay", "2027-01-09"), due("object", "2027-01-06")]), letter("b", [due("defend", "2027-01-02")]),
      letter("c", [due("pay", "2027-01-08")], { done: true })], today);
    expect(p.overdue.map((t) => t.deadline.action)).toEqual(["object", "defend", "pay"]);
    expect(p.past).toEqual([]);
  });

  it("never leaves out a letter silently: unread, unreadable, or suspicious without a date", () => {
    const letters = [letter("unread", [], { result: null }), letter("failed", [], {}, { error: "No text" }), letter("scam", [], {}, { warnings: 1 }),
      letter("scam with a date", [due("pay", "2027-01-20")], {}, { warnings: 1 }), letter("being read", [], { result: null }),
      letter("done", [], { result: null, done: true }), letter("nothing asked", [])];
    expect(plan(letters, today, new Set(["being read"])).look.map((d) => d.id)).toEqual(["unread", "failed", "scam"]);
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

describe("the list of letters", () => {
  it("stands under the month of arrival, the newest first", () => {
    const came = (id: string, arrival_date: string | null) => letter(id, [], { arrival_date });
    expect(byMonth([came("a", "2026-11-03"), came("b", null), came("c", "2026-12-20")]).map(([m, of]) => [m, of.map((d) => d.id)]))
      .toEqual([["2026-12", ["c", "b"]], ["2026-11", ["a"]]]);  // b: added on 18 December, arrival not known
  });

  it("shows a suspicious letter as a warning, whatever it says it is", () => {
    expect(family("invoice")).toBe("money");
    expect(family("invoice", true)).toBe("alert");
    expect(family("something new")).toBe("plain");
  });

  it("names the next date that has not passed, the person's own first", () => {
    const d = letter("a", [due("pay", "2027-01-05"), due("reply", "2027-02-01"), due("object", "2027-03-01", "2027-01-20"), due("expire", "2027-01-11")]);
    expect(nextDate(d, "2027-01-10")?.action).toBe("object");
    expect(nextDate(letter("b", [due("pay", null)]), "2027-01-10")).toBeUndefined();
  });

  it("makes sums and dates stand out in every language, and changes no character", () => {
    for (const [text, found] of [
      ["Set at 2,312.40 EUR, of which €2,000.00. Pay by 14 January 2027.", ["2,312.40 EUR", "€2,000.00", "14 January 2027"]],
      ["Zahlen Sie 312,40 € bis zum 14. Januar 2027.", ["312,40 €", "14. Januar 2027"]],
      ["ادفع 312.40 يورو حتى 14 يناير 2027.", ["312.40 يورو", "14 يناير 2027"]],
      ["The amount due is 85.00 euros.", ["85.00 euros"]],
      ["Page 12 of 2026", []],
    ] as [string, string[]][]) {
      const parts = standsOut(text);
      expect(parts.filter((_, i) => i % 2)).toEqual(found);
      expect(parts.join("")).toBe(text);
    }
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

describe("refusals from the server (R25)", () => {
  it("are said in the app's language, with their values, and fall back to the server's words", async () => {
    const { ApiError } = await import("./api");
    const { problem } = await import("./ui");
    expect(problem(new ApiError("You already added this letter, as number 3.", 409, { code: "duplicate", params: { number: 3 } }), de))
      .toBe("Diesen Brief haben Sie schon hinzugefügt, als Nummer 3.");
    expect(problem(new ApiError("The arrival date cannot be in the future.", 400, { code: "date_future", params: { field: "arrival" } }), ar))
      .toBe("تاريخ الوصول لا يمكن أن يكون في المستقبل.");
    expect(problem(new ApiError("Something new.", 400, { code: "not_known_yet" }), de)).toBe("Something new.");
    expect(problem(new ApiError("", 0), de)).toBe(de.offline);
  });
});

describe("the months of the questions page", () => {
  it("knows the first and last day, also over the turn of the year and in February", async () => {
    const { month } = await import("./pages/Ask");
    expect(month("this", "2026-12-20")).toEqual(["2026-12-01", "2026-12-31"]);
    expect(month("next", "2026-12-20")).toEqual(["2027-01-01", "2027-01-31"]);
    expect(month("next", "2028-01-31")).toEqual(["2028-02-01", "2028-02-29"]);
    expect(month("", "2026-12-20")).toEqual(["", ""]);
  });
});

describe("a suggested sign-in name", () => {
  it("is the first name in plain letters, and empty where there are none", () => {
    expect(["Jörg Müller", " Zoé ", "Anne-Marie", "لينا", ".x", ""].map(loginFrom)).toEqual(["joerg", "zoe", "anne-marie", "", "x", ""]);
  });
});
