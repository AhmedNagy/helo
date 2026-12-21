import { createContext, useContext, useEffect, useMemo, type ReactNode } from "react";
import { ar } from "./ar";
import { de } from "./de";
import { en, type Messages } from "./en";

export type Lang = "de" | "en" | "ar";
export const LANGS: Lang[] = ["de", "en", "ar"];
const MESSAGES: Record<Lang, Messages> = { en, de, ar };
// Latin digits in Arabic too: dates must look like the ones printed in the letter, to compare them.
const LOCALE: Record<Lang, string> = { en: "en-GB", de: "de-DE", ar: "ar-u-nu-latn" };

export const direction = (lang: string) => (lang === "ar" ? "rtl" : "ltr");

export interface Words {
  lang: Lang;
  t: Messages;
  /** A calendar day such as 2027-01-15, without time zones getting in the way. */
  day: (iso: string | null | undefined, weekday?: boolean) => string;
  daysLeft: (iso: string) => string;
  /** A day in the narrow column of a list. */
  short: (iso: string) => { number: string; month: string; weekday: string; year: string; day: string };
  /** "December 2026", from "2026-12". */
  month: (yearMonth: string) => string;
  money: (value: string) => string;
  /** An amount whose currency the letter does not name. */
  number: (value: string) => string;
  list: (items: string[]) => string;
}

const Context = createContext<Words | null>(null);

export function words(lang: Lang): Words {
  const locale = LOCALE[lang];
  const days = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const weekdays = new Intl.DateTimeFormat(locale, { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const part = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(locale, { ...options, timeZone: "UTC" });
  const monthYear = part({ month: "long", year: "numeric" });
  const [dayOf, monthOf, weekdayOf, yearOf] = [part({ day: "numeric", month: "short" }), part({ month: "short" }), part({ weekday: "short" }), part({ year: "numeric" })] as const;
  const relative = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const lists = new Intl.ListFormat(locale, { type: "conjunction" });
  return {
    lang,
    t: MESSAGES[lang],
    day: (iso, weekday = false) => (iso ? (weekday ? weekdays : days).format(new Date(`${iso.slice(0, 10)}T12:00:00Z`)) : "–"),
    daysLeft: (iso) => {
      const today = new Date();
      const n = Math.round((Date.parse(`${iso}T12:00:00Z`) - Date.UTC(today.getFullYear(), today.getMonth(), today.getDate(), 12)) / 864e5);
      if (Math.abs(n) > 700) return relative.format(Math.round(n / 365), "year");
      if (Math.abs(n) > 100) return relative.format(Math.round(n / 30.4), "month");
      return relative.format(n, "day");
    },
    short: (iso) => {
      const at = new Date(`${iso.slice(0, 10)}T12:00:00Z`);
      return { number: String(at.getUTCDate()), month: monthOf.format(at).replace(".", ""), day: dayOf.format(at), weekday: weekdayOf.format(at).replace(".", ""), year: yearOf.format(at) };
    },
    month: (yearMonth) => monthYear.format(new Date(`${yearMonth}-01T12:00:00Z`)),
    money: (value) => {
      const [amount = "", currency] = value.split(" ");
      const number = Number(amount);
      if (Number.isNaN(number)) return value;
      try {
        return new Intl.NumberFormat(locale, { style: "currency", currency: currency || "EUR" }).format(number);
      } catch {
        return `${new Intl.NumberFormat(locale, { minimumFractionDigits: 2 }).format(number)} ${currency ?? ""}`.trim();
      }
    },
    number: (value) => new Intl.NumberFormat(locale, { minimumFractionDigits: 2 }).format(Number(value)),
    list: (items) => lists.format(items),
  };
}

export function WordsProvider({ lang, children }: { lang: Lang; children: ReactNode }) {
  const value = useMemo(() => words(lang), [lang]);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.documentElement.dir = direction(lang);
  }, [lang]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useWords(): Words {
  const value = useContext(Context);
  if (!value) throw new Error("useWords outside WordsProvider");
  return value;
}

/** The browser's language, until the person has chosen one. */
export function browserLang(): Lang {
  const wanted = (navigator.languages ?? [navigator.language]).map((l) => l.slice(0, 2));
  return (wanted.find((l): l is Lang => (LANGS as string[]).includes(l)) ?? "en") as Lang;
}
