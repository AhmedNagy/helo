// Search (R18): in the text Helo read from the letters, their names and senders, filtered by kind and date.
// The address keeps the search, so going back to it shows the same results.
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { api } from "../api";
import { useWords } from "../i18n";
import { name } from "../logic";
import type { Found } from "../types";
import { Back, Band, Field, Icon, Mark, Notice, problem, useTitle } from "../ui";
import { LetterLink } from "./Letters";

const KINDS = ["invoice", "payment_reminder", "tax_notice", "official_decision", "court_payment_order", "enforcement_order", "contract",
  "rent_increase", "insurance_increase", "appointment", "information", "identity_document", "certificate", "payslip", "other"];

/** The search field above the letters. */
export function SearchBox() {
  const { t } = useWords();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  return (
      <form role="search" className="search-box" onSubmit={(e) => { e.preventDefault(); if (q.trim()) navigate(`/search?${new URLSearchParams({ q: q.trim() })}`); }}>
        <Icon name="search" />
        <input type="search" aria-label={t.search.label} placeholder={t.search.placeholder} value={q} onChange={(e) => setQ(e.target.value)} enterKeyHint="search" />
        <button>{t.search.button}</button>
      </form>
  );
}

export function SearchPage() {
  const { t } = useWords();
  const [params, setParams] = useSearchParams();
  const [q, type, start, end] = ["q", "type", "start", "end"].map((k) => params.get(k) ?? "");
  const [draft, setDraft] = useState({ q: q!, type: type!, start: start!, end: end! });
  useTitle(t.search.title);
  const asked = Boolean(q || type || start || end);
  const { data, error, isFetching } = useQuery({ queryKey: ["search", q, type, start, end], queryFn: () => api.search(q!, type!, start!, end!), enabled: asked });

  const byWords = (data ?? []).filter((d) => d.by !== "meaning");
  const byMeaning = (data ?? []).filter((d) => d.by === "meaning");

  function submit(event: FormEvent) {
    event.preventDefault();
    setParams(Object.fromEntries(Object.entries(draft).filter(([, v]) => v.trim())), { replace: true });
  }

  return (
    <>
      <Band>
      <Back to="/letters" />
      <h1>{t.search.title}</h1>
      <form className="block" role="search" onSubmit={submit}>
        <div className="search-box"><Icon name="search" />
          <input type="search" aria-label={t.search.label} placeholder={t.search.placeholder} value={draft.q} onChange={(e) => setDraft({ ...draft, q: e.target.value })} enterKeyHint="search" />
          <button className="main">{t.search.button}</button>
        </div>
        <details open={Boolean(type || start || end)}>
          <summary>{t.search.narrow}</summary>
          <div className="row end-items">
            <label className="field">
              <span>{t.search.kind}</span>
              <select value={draft.type} onChange={(e) => setDraft({ ...draft, type: e.target.value })}>
                <option value="">{t.search.anyKind}</option>
                {KINDS.map((k) => <option key={k} value={k}>{t.kind[k]}</option>)}
              </select>
            </label>
            <Field type="date" label={t.search.from} value={draft.start} onChange={(e) => setDraft({ ...draft, start: e.target.value })} />
            <Field type="date" label={t.search.to} value={draft.end} onChange={(e) => setDraft({ ...draft, end: e.target.value })} />
          </div>
        </details>
      </form>
      </Band>
      {error ? <Notice tone="bad"><p>{problem(error, t)}</p></Notice> : null}
      {asked && data ? (
        <section className="block" aria-live="polite" aria-busy={isFetching}>
          <h2>{t.search.results(byWords.length)}</h2>
          {byWords.length ? <ul className="list">{byWords.map((d) => <Hit key={d.id} found={d} words={q!} />)}</ul> : <Notice><p>{t.search.none}</p></Notice>}
          {byWords.length >= 50 ? <p className="small muted">{t.search.many}</p> : null}
        </section>
      ) : null}
      {asked && byMeaning.length ? (
        <section className="block">
          <h2>{t.search.meaningTitle}</h2>
          <p className="small muted">{t.search.meaningHelp}</p>
          <ul className="list">{byMeaning.map((d) => <Hit key={d.id} found={d} />)}</ul>
        </section>
      ) : null}
    </>
  );
}

function Hit({ found: d, words }: { found: Found; words?: string }) {
  const { t, day } = useWords();
  return (
    <LetterLink clip id={d.id} type={d.type} title={name({ title: d.title, result: null }, t, d.type)} sender={d.sender}
      text={d.passage ? <>{t.search.page(d.passage.page)}: <span>{words ? marked(d.passage.text, words) : d.passage.text}</span></> : null}>
      <span className="meta">
        <span>{d.arrival_date ? t.date.arrived(day(d.arrival_date)) : t.date.added(day(d.added_at))}</span>
        {d.done ? <Mark tone="good">{t.mark.done}</Mark> : null}
      </span>
    </LetterLink>
  );
}

/** The words searched for, marked. Plain text throughout: React escapes what the letter says. */
function marked(text: string, words: string): ReactNode[] {
  const terms = words.split(/\s+/).filter((w) => w.length >= 2).map((w) => w.toLocaleLowerCase());
  if (!terms.length) return [text];
  const low = text.toLocaleLowerCase();
  const out: ReactNode[] = [];
  let at = 0;
  while (at < text.length) {
    const next = terms.map((w) => ({ w, i: low.indexOf(w, at) })).filter((x) => x.i >= 0).sort((a, b) => a.i - b.i)[0];
    if (!next) break;
    out.push(text.slice(at, next.i), <mark key={next.i}>{text.slice(next.i, next.i + next.w.length)}</mark>);
    at = next.i + next.w.length;
  }
  out.push(text.slice(at));
  return out;
}
