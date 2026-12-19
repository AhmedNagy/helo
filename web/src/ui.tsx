// Small parts used on every screen. Text from letters only ever becomes text, never HTML: React escapes it.
import { createContext, useCallback, useContext, useEffect, useRef, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { ApiError } from "./api";
import { useWords } from "./i18n";
import type { Messages } from "./i18n/en";

export function Mark({ tone, children }: { tone: "good" | "check" | "bad" | "off"; children: ReactNode }) {
  const sign = { good: "✓", check: "?", bad: "✕", off: "–" }[tone];
  return (
    <span className={`mark ${tone}`} data-sign={sign}>
      {children}
    </span>
  );
}

export function Segments<T extends string>({ options, value, choose, label }: {
  options: [T, string][]; value: T | null; choose: (value: T) => void; label: string;
}) {
  return (
    <div className="segments" role="group" aria-label={label}>
      {options.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === value} onClick={() => choose(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}

export function Field({ label, help, ...input }: { label: string; help?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <label className="field">
      <span>{label}</span>
      <input {...input} />
      {help ? <span className="small muted">{help}</span> : null}
    </label>
  );
}

export function Notice({ tone, children }: { tone?: "check" | "bad"; children: ReactNode }) {
  return <div className={`notice${tone ? ` ${tone}` : ""}`}>{children}</div>;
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

const ToastContext = createContext<(text: string) => void>(() => {});

export function ToastProvider({ children }: { children: ReactNode }) {
  const [text, setText] = useState("");
  const timer = useRef<number | undefined>(undefined);
  const show = useCallback((value: string) => {
    setText(value);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setText(""), 7000);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div id="toast" role="alert">
        {text}
      </div>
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
        toast(problem(error, t));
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
