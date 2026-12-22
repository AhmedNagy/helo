// Small parts used on every screen. Text from letters only ever becomes text, never HTML: React escapes it.
import { createContext, useCallback, useContext, useEffect, useId, useRef, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { ApiError, pageUrl } from "./api";
import { useWords } from "./i18n";
import type { Messages } from "./i18n/en";
import { addDays, isoToday, standsOut, type Family } from "./logic";

export function Mark({ tone, children }: { tone: "good" | "check" | "bad" | "off"; children: ReactNode }) {
  const sign = { good: "✓", check: "?", bad: "✕", off: "–" }[tone];
  return (
    <span className={`mark ${tone}`} data-sign={sign}>
      {children}
    </span>
  );
}

/** `wide`: large answers in two columns, for a question that decides something. */
export function Segments<T extends string>({ options, value, choose, label, wide }: {
  options: [T, string][]; value: T | null; choose: (value: T) => void; label: string; wide?: boolean;
}) {
  return (
    <div className={wide ? "answers" : "segments"} role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => choose(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}

/** A labelled field. What is wrong with it is said right below it, and stays until it is put right. */
export function Field({ label, help, error, type, ...input }: { label: string; help?: string; error?: string } & InputHTMLAttributes<HTMLInputElement>) {
  const { t } = useWords();
  const id = useId();
  const [shown, setShown] = useState(false);
  const about = [help ? `${id}-help` : "", error ? `${id}-error` : ""].filter(Boolean).join(" ") || undefined;
  const field = <input id={id} type={shown ? "text" : type} aria-invalid={error ? true : undefined} aria-describedby={about} {...input} />;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {type === "password" ? (
        <span className="with-button">{field}<button type="button" className="plain" onClick={() => setShown(!shown)}>{shown ? t.hidePassword : t.showPassword}</button></span>
      ) : field}
      {help ? <span id={`${id}-help`} className="small muted">{help}</span> : null}
      {error ? <span id={`${id}-error`} className="field-error" role="alert">{error}</span> : null}
    </div>
  );
}

/** The shape of what is coming. It appears only when loading takes a moment, so that nothing flashes. */
export function Loading() {
  const { t } = useWords();
  return (
    <>
      <Band><span className="ghost line" /><span className="ghost line short" /></Band>
      <div className="ghosts" role="status" aria-label={t.loading}><span className="ghost" /><span className="ghost" /><span className="ghost" /></div>
    </>
  );
}

/** Instead of a screen without data: that it loads, or why it could not. A screen must not look as if it were loading forever. */
export function Waiting({ error, again }: { error: unknown; again: () => unknown }) {
  const { t } = useWords();
  if (!error) return <Loading />;
  return <Notice tone="bad"><div role="alert"><p>{problem(error, t)}</p></div><div><button onClick={() => again()}>{t.tryAgain}</button></div></Notice>;
}

/** Above data that could not be refreshed: it may be old. */
export function Old({ error, again }: { error: unknown; again: () => unknown }) {
  const { t } = useWords();
  return error ? <Notice tone="check"><p role="status">{problem(error, t)} {t.mayBeOld}</p><div><button onClick={() => again()}>{t.tryAgain}</button></div></Notice> : null;
}

/** What is known about a date nobody confirmed (R13). Only a date Helo doubts itself carries the yellow sign: on every date
 *  it would soon mean nothing. */
export function DateState({ certain, confirmed }: { certain: boolean; confirmed: boolean }) {
  const { t } = useWords();
  return confirmed ? null : certain ? <span className="muted">{t.mark.unconfirmed}</span> : <Mark tone="check">{t.mark.unsure}</Mark>;
}

export function Notice({ tone, children }: { tone?: "check" | "bad"; children: ReactNode }) {
  return <div className={`notice${tone ? ` ${tone}` : ""}`}>{children}</div>;
}

/** One family of drawings: 24 by 24, one line weight. Always beside words, so screen readers skip them. */
const DRAWINGS = {
  todo: <><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M8.5 3v4M15.5 3v4M9 15l2 2 4-4" /></>,
  letters: <><rect x="3" y="5.5" width="18" height="13" rx="2" /><path d="M4 7.5l8 6 8-6" /></>,
  add: <path d="M12 5v14M5 12h14" />,
  ask: <path d="M4 6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v8a1.5 1.5 0 0 1-1.5 1.5H11l-4.5 4v-4h-1A1.5 1.5 0 0 1 4 14.5z" />,
  settings: <path d="M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4" />,
  camera: <><path d="M4 8h3.5L9 5.5h6L16.5 8H20a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" /><circle cx="12" cy="13" r="3.5" /></>,
  file: <><path d="M6 3.5h8l4 4V20a.5.5 0 0 1-.5.5h-11A.5.5 0 0 1 6 20z" /><path d="M14 3.5V8h4M9 12.5h6M9 16h4" /></>,
  money: <><rect x="3" y="6.5" width="18" height="11" rx="2" /><circle cx="12" cy="12" r="2.6" /><path d="M6.5 12h.01M17.5 12h.01" /></>,
  office: <path d="M4 20h16M5 9.5h14L12 4.500zM6.500 12.500V17M10.200 12.500V17M13.800 12.500V17M17.500 12.500V17" />,
  contract: <><path d="M7 3.500h7l4 4V11M7 3.500V20.500h5" /><path d="M10 9h4M10 12.500h3M14.500 20.500l.7-2.800 4.300-4.300 2 2-4.300 4.300z" /></>,
  visit: <><rect x="4" y="5" width="16" height="15" rx="2" /><path d="M4 10h16M8.500 3v4M15.500 3v4" /><circle cx="12" cy="15" r="1.300" /></>,
  paper: <><rect x="3" y="5" width="18" height="14" rx="2" /><circle cx="8.500" cy="11" r="2" /><path d="M5.800 16c.5-1.600 4.900-1.600 5.400 0M14 10h4M14 14h4" /></>,
  plain: <><rect x="3" y="5.5" width="18" height="13" rx="2" /><path d="M4 7.5l8 6 8-6" /></>,
  alert: <><path d="M12 4.500l8.500 15h-17z" /><path d="M12 10v4.200M12 16.900h.01" /></>,
  change: <path d="M4 9h14l-3.500-3.500M20 15H6l3.500 3.500" />,
  people: <><circle cx="9" cy="8.500" r="3" /><path d="M3.500 19c.6-6 10.400-6 11 0M15.500 5.800a3 3 0 0 1 0 5.400M17 14.500c2 .6 3.300 2.200 3.500 4.500" /></>,
  bell: <path d="M6 16.500V11a6 6 0 0 1 12 0v5.500l1.500 1.500h-15zM10 20.500h4" />,
  language: <path d="M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM3.500 12h17M12 3.500c-5 5.500-5 11.500 0 17M12 3.500c5 5.500 5 11.500 0 17" />,
  lock: <><rect x="5" y="10.500" width="14" height="9.500" rx="2" /><path d="M8 10.500V8a4 4 0 0 1 8 0v2.500" /></>,
  device: <><rect x="7" y="3" width="10" height="18" rx="2" /><path d="M11 18h2" /></>,
  save: <path d="M12 4v11M7.500 11l4.500 4.500L16.500 11M5 19.500h14" />,
  trash: <path d="M4.500 7h15M9 7V4.500h6V7M6.500 7l1 13h9l1-13M10 11v5.500M14 11v5.500" />,
  search: <><circle cx="10.500" cy="10.500" r="6" /><path d="M15 15l5 5" /></>,
  more: <path d="M4 6.500h16M4 12h16M4 17.500h10" />,
  clock: <><circle cx="12" cy="12" r="8.500" /><path d="M12 7v5.300l3.500 2" /></>,
} as const;

export type IconName = keyof typeof DRAWINGS;

/** A picture on its colour. The same thing has the same picture everywhere, and words always stand beside it. */
export function Tile({ icon, tone = "plain", small }: { icon: IconName; tone?: Family; small?: boolean }) {
  return <span className={`tile t-${tone}${small ? " small-tile" : ""}`} aria-hidden="true"><Icon name={icon} /></span>;
}

/** How much time is left, or how long ago it was. */
export function Left({ date }: { date: string }) {
  const { daysLeft } = useWords();
  return <span className={`left${date < isoToday() ? " passed" : ""}`}>{daysLeft(date)}</span>;
}

/** A leaf of a calendar. The date stands in words beside it, so screen readers skip the leaf. */
export function Leaf({ date, year, large }: { date: string | null; year?: boolean; large?: boolean }) {
  const { short } = useWords();
  const parts = date ? short(date) : null;
  const tone = !date ? "" : date < isoToday() ? " passed" : date <= addDays(isoToday(), 7) ? " soon" : "";
  return (
    <span className={`date${tone}${large ? " large" : ""}`} aria-hidden="true">
      {parts ? <><span>{year ? parts.year : parts.weekday}</span><b>{parts.number}</b><span>{parts.month}</span></> : <b>?</b>}
    </span>
  );
}

/** Text whose sums and dates stand out, so that the eye finds them. */
export function Text({ children }: { children: string | undefined }) {
  return <>{standsOut(children ?? "").map((x, i) => (i % 2 ? <strong key={i} className="stands-out">{x}</strong> : x))}</>;
}

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
      {DRAWINGS[name]}
    </svg>
  );
}

/** The calm field on top of every screen: what the screen is about, and its one task. */
export function Band({ children }: { children: ReactNode }) {
  return <div className="band"><div className="band-in">{children}</div></div>;
}

/** The top of a letter, looking out of its envelope, so that people recognise the paper in their hand. */
export function Peek({ id }: { id: string }) {
  const [gone, setGone] = useState(false);
  return gone ? null : (
    <span className="peek"><span className="peek-paper"><img src={pageUrl(id, 1)} alt="" onError={() => setGone(true)} /></span></span>
  );
}

/** One line that opens. The address can open it too, such as /settings#reminders. */
export function Fold({ id, title, value, open, icon, tone, children }: { id?: string; icon?: IconName; tone?: Family; title: ReactNode; value?: ReactNode; open?: boolean; children: ReactNode }) {
  const { hash } = useLocation();
  return (
    <details id={id} className="fold" open={open || (id !== undefined && hash === `#${id}`)}>
      <summary>{icon ? <Tile icon={icon} tone={tone} small /> : null}<span className="fold-title">{title}</span>{value ? <span className="value">{value}</span> : null}</summary>
      <div className="fold-body">{children}</div>
    </details>
  );
}

/** Back to where the person came from. Opened from outside, such as from a calendar, it leads to `to`. */
export function Back({ to, text }: { to: string; text?: string }) {
  const { t } = useWords();
  const navigate = useNavigate();
  const { key } = useLocation();
  return <Link className="back" to={to} onClick={(e) => { if (key !== "default") { e.preventDefault(); navigate(-1); } }}>{text ?? t.back}</Link>;
}

export function Spinner() {
  return <span className="spin" aria-hidden="true" />;
}

/** The browser tab names the screen, for people with many tabs and for screen readers. */
export function useTitle(text: string | null | undefined) {
  useEffect(() => {
    document.title = text ? `${text} · Helo` : "Helo";
  }, [text]);
}

// --- Messages that come and go -----------------------------------------------------------------------------------

interface More { error?: boolean; undo?: () => void }
const ToastContext = createContext<(text: string, more?: More) => void>(() => {});

/** A confirmation goes away by itself. An error stays until it is closed or the next action works. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const { t } = useWords();
  const [message, setMessage] = useState<({ text: string } & More) | null>(null);
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((text: string, more: More = {}) => {
    window.clearTimeout(timer.current);
    setMessage(text ? { text, ...more } : null);
    if (text && !more.error) timer.current = window.setTimeout(() => setMessage(null), more.undo ? 8000 : 5000);
  }, []);
  const box = message ? (
    <div className={`toast${message.error ? " wrong" : ""}`}>
      <span>{message.text}</span>
      {message.undo ? <button onClick={() => { message.undo!(); setMessage(null); }}>{t.deadline.undo}</button> : null}
      {message.error ? <button onClick={() => setMessage(null)}>{t.close}</button> : null}
    </div>
  ) : null;
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div className="toasts" role="status">{message?.error ? null : box}</div>
      <div className="toasts" role="alert">{message?.error ? box : null}</div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

export function problem(error: unknown, t: Messages): string {
  if (!(error instanceof ApiError)) return t.failed;
  if (error.status === 0) return t.offline;
  const words = error.code ? t.errors[error.code] : undefined;
  if (typeof words === "function") return words(error.params);
  return words ?? (error.message || t.failed);  // a message the app has no words for: the server's English
}

/** Runs an action, and shows what went wrong instead of failing silently. */
export function useAction() {
  const toast = useToast();
  const { t } = useWords();
  const [busy, setBusy] = useState(false);
  const run = useCallback(
    async <T,>(action: () => Promise<T>): Promise<T | undefined> => {
      setBusy(true);
      try {
        return await action();
      } catch (error) {
        toast(problem(error, t), { error: true });
        return undefined;
      } finally {
        setBusy(false);
      }
    },
    [toast, t],
  );
  return { run, busy };
}

// --- Asking before something that cannot be undone ------------------------------------------------------------------

interface Question {
  title: string;
  text: string;
  action: string;
  answer: (yes: boolean) => void;
}

export function useConfirm(): [ReactNode, (title: string, text: string, action: string) => Promise<boolean>] {
  const { t } = useWords();
  const [question, setQuestion] = useState<Question | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (question && dialog.current && !dialog.current.open) dialog.current.showModal();
  }, [question]);
  const ask = useCallback(
    (title: string, text: string, action: string) => new Promise<boolean>((answer) => setQuestion({ title, text, action, answer })),
    [],
  );
  const close = (yes: boolean) => {
    dialog.current?.close();
    question?.answer(yes);
    setQuestion(null);
  };
  const element = question ? (
    <dialog ref={dialog} aria-labelledby="ask-title" onCancel={(e) => { e.preventDefault(); close(false); }}>
      <form method="dialog" onSubmit={(e) => { e.preventDefault(); close(true); }}>
        <h2 id="ask-title">{question.title}</h2>
        <p>{question.text}</p>
        <div className="row">
          <button className="danger">{question.action}</button>
          <button type="button" autoFocus onClick={() => close(false)}>
            {t.keep}
          </button>
        </div>
      </form>
    </dialog>
  ) : null;
  return [element, ask];
}
