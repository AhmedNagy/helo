// Search (R18): in the text Helo read from the letters, their names and senders, filtered by kind and date.
// The address keeps the search, so going back to it shows the same results.
import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api } from "../api";
import { useWords } from "../i18n";
import { name } from "../logic";
import { Field, Notice, problem, useTitle } from "../ui";

const KINDS = ["invoice", "payment_reminder", "tax_notice", "official_decision", "court_payment_order", "enforcement_order", "contract",
  "rent_increase", "insurance_increase", "appointment", "information", "identity_document", "certificate", "payslip", "other"];

/** The search field of the overview. */
export function SearchBox() {
  const { t } = useWords();
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  return (
    <div className="search-area">
      <form role="search" className="search-box" onSubmit={(e) => { e.preventDefault(); if (q.trim()) navigate(`/search?${new URLSearchParams({ q: q.trim() })}`); }}>
        <input type="search" aria-label={t.search.label} placeholder={t.search.placeholder} value={q} onChange={(e) => setQ(e.target.value)} enterKeyHint="search" />
        <button>{t.search.button}</button>
      </form>
    </div>
  );
}

export function SearchPage() {
  const { t, day } = useWords();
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
      <Link className="back" to="/">{t.myLetters}</Link>
      <h1>{t.search.title}</h1>
      <form className="panel" role="search" onSubmit={submit}>
        <Field type="search" label={t.search.label} placeholder={t.search.placeholder} value={draft.q} onChange={(e) => setDraft({ ...draft, q: e.target.value })} />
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
        <div><button className="main">{t.search.button}</button></div>
      </form>
      {error ? <Notice tone="bad"><p>{problem(error, t)}</p></Notice> : null}
      {asked && data ? (
        <section className="block" aria-live="polite" aria-busy={isFetching}>
          <h2>{t.search.results(byWords.length)}</h2>
          {byWords.length ? (
            <ul className="letters">
              {byWords.map((d) => (
                <li key={d.id} className={d.done ? "over" : undefined}>
                  <Link to={`/letters/${d.id}`}>
                    <span className="what">{name({ title: d.title, result: null }, t, d.type)}</span>
                    {d.sender ? <span dir="auto">{d.sender}</span> : null}
                    {d.passage ? <span className="passage small" dir="auto"><span className="muted">{t.search.page(d.passage.page)}: </span>{marked(d.passage.text, q!)}</span> : null}
                    <span className="small muted">{d.arrival_date ? t.date.arrived(day(d.arrival_date)) : t.date.added(day(d.added_at))}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : <Notice><p>{t.search.none}</p></Notice>}
          {byWords.length >= 50 ? <p className="small muted">{t.search.many}</p> : null}
        </section>
      ) : null}
      {asked && byMeaning.length ? (
        <section className="block">
          <h2>{t.search.meaningTitle}</h2>
          <p className="small muted">{t.search.meaningHelp}</p>
          <ul className="letters">
            {byMeaning.map((d) => (
              <li key={d.id} className={d.done ? "over" : undefined}>
                <Link to={`/letters/${d.id}`}>
                  <span className="what">{name({ title: d.title, result: null }, t, d.type)}</span>
                  {d.sender ? <span dir="auto">{d.sender}</span> : null}
                  {d.passage ? <span className="passage small" dir="auto"><span className="muted">{t.search.page(d.passage.page)}: </span>{d.passage.text}</span> : null}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </>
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
