// Questions about the household's letters (R19). Fixed questions are answered by code; a question in a person's own words
// is sorted by the model and answered from the letters, every sentence with its sources (rules 6 and 7).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../api";
import { useWords } from "../i18n";
import { isoToday, name, when } from "../logic";
import { usePeople } from "../queries";
import type { AskedQuestion, DueDate, QuestionAnswer, ToPay, ToPayItem } from "../types";
import { Mark, Notice, Segments, Spinner, problem, useAction, useTitle } from "../ui";

type Period = "" | "this" | "next";

/** The first and last day of this or next month, as ISO dates. */
export function month(which: Period, today = isoToday()): [string, string] {
  if (!which) return ["", ""];
  const [y, m] = today.split("-").map(Number) as [number, number];
  const first = new Date(Date.UTC(y, m - 1 + (which === "next" ? 1 : 0), 1));
  const last = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0));
  return [first.toISOString().slice(0, 10), last.toISOString().slice(0, 10)];
}

export function AskPage() {
  const { t } = useWords();
  useTitle(t.ask.title);
  return (
    <>
      <h1>{t.ask.title}</h1>
      <p className="muted">{t.ask.intro}</p>
      <FreeQuestions />
      <ToPayAnswer />
      <Senders />
    </>
  );
}

function ToPayAnswer() {
  const { t, money } = useWords();
  const [params, setParams] = useSearchParams();
  const people = usePeople().data ?? [];
  const period = (["this", "next"].includes(params.get("when") ?? "") ? params.get("when") : "") as Period;
  const person = people.some((p) => p.id === params.get("for")) ? params.get("for")! : "";
  const [start, end] = month(period);
  const { data, error } = useQuery({ queryKey: ["to-pay", start, end, person], queryFn: () => api.toPay(start, end, person) });
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value); else next.delete(key);
    setParams(next, { replace: true });
  };
  const counted = data?.items.filter((i) => i.counted) ?? [];
  const left = data?.items.filter((i) => !i.counted) ?? [];
  const letters = new Set(counted.map((i) => i.document)).size;

  return (
    <section className="block" aria-live="polite">
      <h2>{t.ask.payTitle}</h2>
      <Segments<Period> label={t.ask.period} value={period} choose={(v) => set("when", v)}
        options={[["", t.ask.allOpen], ["this", t.ask.thisMonth], ["next", t.ask.nextMonth]]} />
      {people.length ? (
        <Segments<string> label={t.home.showFor} value={person} choose={(v) => set("for", v)}
          options={[["", t.home.everybody], ...people.map((p): [string, string] => [p.id, p.name])]} />
      ) : null}
      {error ? <Notice tone="bad"><p>{problem(error, t)}</p></Notice> : null}
      {data && !data.items.length ? <Notice><p>{t.ask.nonePay}</p></Notice> : null}
      {data && data.totals.length ? (
        <div className="panel total">
          <p className="sum num">{data.totals.map((x) => money(`${x.amount} ${x.currency}`)).join(" + ")}</p>
          <p className="muted">{t.ask.total(letters)}</p>
        </div>
      ) : null}
      {counted.length ? <ul className="letters">{counted.map((i) => <Amount key={`${i.document}-${i.amount}`} item={i} />)}</ul> : null}
      {left.length ? (
        <>
          <h3>{t.ask.notAdded}</h3>
          <ul className="letters">{left.map((i) => <Amount key={`${i.document}-${i.amount}`} item={i} />)}</ul>
        </>
      ) : null}
      {data?.items.length ? <p className="small muted">{t.ask.notAdvice}</p> : null}
    </section>
  );
}

function Amount({ item }: { item: ToPayItem }) {
  const { t, day, money } = useWords();
  return (
    <li>
      <Link to={`/letters/${item.document}`}>
        <span className="what num">{money(item.amount)}</span>
        <span><bdi>{name({ title: item.title, result: null }, t, item.type)}</bdi>{item.sender ? <> · <bdi>{item.sender}</bdi></> : null}</span>
        <span className="small">
          {item.date ? t.ask.byDate(day(item.date, true)) : t.ask.noDate}
          {item.date && !item.date_certain ? <> <Mark tone="check">{t.ask.confirm}</Mark></> : null}
        </span>
        {item.source_text ? (
          <span className="passage small" dir="auto">{item.page ? <span className="muted">{t.search.page(item.page)}: </span> : null}{item.source_text}</span>
        ) : null}
        {item.not_counted ? <span className="small"><Mark tone={item.not_counted === "careful" ? "bad" : "check"}>{t.ask.why[item.not_counted]}</Mark></span> : null}
      </Link>
    </li>
  );
}

function Senders() {
  const { t, day } = useWords();
  const { data, error } = useQuery({ queryKey: ["senders"], queryFn: api.senders });
  return (
    <section className="block">
      <h2>{t.ask.sendersTitle}</h2>
      {error ? <Notice tone="bad"><p>{problem(error, t)}</p></Notice> : null}
      {data && !data.length ? <Notice><p>{t.ask.noSenders}</p></Notice> : null}
      {data?.length ? (
        <>
          <ul className="senders">
            {data.map((s) => (
              <li key={`${s.name}-${s.newest}`}>
                <details>
                  <summary>
                    <bdi className="what">{s.name}</bdi>
                    <span className="small muted"> {t.ask.letters(s.letters.length)}{s.open && s.open < s.letters.length ? ` · ${t.ask.open(s.open)}` : ""}</span>
                  </summary>
                  <ul>
                    {s.letters.map((l) => (
                      <li key={l.id} className={l.done ? "over" : undefined}>
                        <Link to={`/letters/${l.id}`}>{name({ title: l.title, result: null }, t, l.type)}</Link>
                        <span className="small muted"> · {day(l.date)}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
          <p className="small muted">{t.ask.sameName}</p>
        </>
      ) : null}
    </section>
  );
}

// --- Questions in a person's own words ---------------------------------------------------------------------------------

function FreeQuestions() {
  const { t } = useWords();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [text, setText] = useState("");
  const { data } = useQuery({
    queryKey: ["questions"], queryFn: api.questions,
    refetchInterval: (query) => (query.state.data?.some((q) => q.state === "waiting") ? 3000 : false),
  });
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    const done = await run(() => api.askQuestion(text.trim()));
    if (done) {
      setText("");
      await client.invalidateQueries({ queryKey: ["questions"] });
    }
  }
  return (
    <section className="block" aria-labelledby="free">
      <h2 id="free">{t.ask.freeTitle}</h2>
      <form className="panel ask-box" onSubmit={submit}>
        <p className="small muted">{t.ask.freeHelp}</p>
        <textarea aria-label={t.ask.freeTitle} placeholder={t.ask.placeholder} value={text} maxLength={300} rows={2} dir="auto"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} />
        <div><button className="main" disabled={busy || !text.trim()}>{t.ask.send}</button></div>
      </form>
      {data?.length ? (
        <div className="questions" aria-live="polite">
          {data.map((q) => <QuestionCard key={q.id} question={q} />)}
        </div>
      ) : null}
    </section>
  );
}

function QuestionCard({ question }: { question: AskedQuestion }) {
  const { t } = useWords();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const forget = () => run(async () => { await api.forgetQuestion(question.id); await client.invalidateQueries({ queryKey: ["questions"] }); });
  return (
    <article className="panel question">
      <p className="asked" dir="auto">{question.text}</p>
      {question.state === "waiting" ? (
        <div className="working" role="status"><Spinner /><p>{t.ask.thinking}</p></div>
      ) : question.state === "failed" || question.answer?.error ? (
        <Notice tone="bad"><p>{t.ask.failed}</p></Notice>
      ) : question.answer ? <AnswerView id={question.id} answer={question.answer} /> : null}
      <div><button className="plain" disabled={busy} onClick={forget}>{t.ask.forget}</button></div>
    </article>
  );
}

function AnswerView({ id, answer }: { id: string; answer: QuestionAnswer }) {
  const { t } = useWords();
  return (
    <div className="answer-body">
      {answer.sender_not_found ? <p className="small muted">{t.ask.noSender(answer.sender_not_found)}</p> : null}
      {answer.kind === "to_pay" && answer.to_pay ? <PayList data={answer.to_pay} /> : null}
      {answer.kind === "due" ? (answer.dates?.length ? <Dates dates={answer.dates} /> : <Notice><p>{t.ask.dueNone}</p></Notice>) : null}
      {answer.kind === "due" && answer.outside ? <Notice tone="check"><p>{t.ask.outside(answer.outside)} <Link to="/">{t.nav.letters}</Link></p></Notice> : null}
      {answer.kind === "from_sender" ? (
        <>
          <h3><bdi>{t.ask.lettersFrom(answer.sender ?? "")}</bdi></h3>
          <ul className="plain-list">
            {(answer.letters ?? []).map((l) => <li key={l.id}><Link to={`/letters/${l.id}`}>{name({ title: l.title, result: null }, t, l.type)}</Link></li>)}
          </ul>
        </>
      ) : null}
      {answer.kind === "find" ? <Found id={id} answer={answer} /> : null}
    </div>
  );
}

function Found({ id, answer }: { id: string; answer: QuestionAnswer }) {
  const { t } = useWords();
  const sources = answer.sources ?? [];
  const sentences = answer.sentences ?? [];
  const values = answer.values ?? [];
  // The rows of each page the answer rests on. The rest of the page stays folded, so that it does not bury the answer.
  const rowsOf = (n: number) => [...new Set([...values.filter((v) => v.source === n).map((v) => v.rows.join("\n")),
    ...sentences.flatMap((s) => (s.quote?.source === n ? [s.quote.rows.join("\n")] : []))])]
    .filter((rows, _, all) => !all.some((other) => other !== rows && other.includes(rows)));
  if (!sources.length) return <Notice><p>{t.ask.nothingFound}</p></Notice>;
  return (
    <>
      {values.length ? (
        <dl className="values">
          {values.map((v, i) => (
            <div key={i}>
              <dt dir="auto">{v.name}</dt>
              <dd><Value value={v} />{" "}<a className="cite" href={`#${id}-${v.source}`}>{v.source}</a></dd>
            </div>
          ))}
        </dl>
      ) : null}
      {sentences.length ? (
        <div className="said" dir="auto">
          {sentences.map((s, i) => (
            <p key={i}>{s.text}{" "}{s.sources.map((n) => <a key={n} className="cite" href={`#${id}-${n}`}>{n}</a>)}</p>
          ))}
        </div>
      ) : values.length ? null : <Notice tone="check"><p>{t.ask.onlyPlaces}</p></Notice>}
      {answer.dropped ? <p className="small muted">{t.ask.dropped(answer.dropped)}</p> : null}
      <h3>{t.ask.sources}</h3>
      <ol className="sources">
        {sources.map((s) => (
          <li key={s.n} id={`${id}-${s.n}`}>
            <span className="cite">{s.n}</span>
            <div>
              <Link to={`/letters/${s.document}`}>{t.ask.source(name({ title: s.title, result: null }, t, s.type), s.page)}</Link>
              {s.sender ? <span className="small muted"> · <bdi>{s.sender}</bdi></span> : null}
              {rowsOf(s.n).map((rows) => <p key={rows} className="quote rows" dir="auto">{rows}</p>)}
              <details>
                <summary className="small">{t.ask.wholePlace}</summary>
                <p className="quote rows" dir="auto">{s.text}</p>
              </details>
            </div>
          </li>
        ))}
      </ol>
      {answer.dates?.length ? <><h3>{t.ask.datesBeside}</h3><Dates dates={answer.dates} /></> : null}
    </>
  );
}

/** A sum in the person's own way of writing numbers. Anything else as the letter has it, such as an account number. */
function Value({ value: v }: { value: NonNullable<QuestionAnswer["values"]>[number] }) {
  const { money, number } = useWords();
  if (v.amount === null) return <bdi>{v.value}</bdi>;
  return <bdi>{v.currency ? money(`${v.amount} ${v.currency}`) : number(v.amount)}</bdi>;
}

function Dates({ dates }: { dates: DueDate[] }) {
  const { t, day } = useWords();
  return (
    <ul className="plain-list dates">
      {dates.map((d) => (
        <li key={`${d.document}-${d.action}-${d.date}`}>
          <Link to={`/letters/${d.document}`}><strong>{when(d.action, day(d.date, true), t)}</strong></Link>
          {" · "}<span>{name({ title: d.title, result: null }, t, d.type)}</span>{" "}
          {d.careful ? <Mark tone="bad">{t.mark.suspiciousLetter}</Mark> : d.confirmed ? null : <Mark tone="check">{t.mark.confirm}</Mark>}
        </li>
      ))}
    </ul>
  );
}

function PayList({ data }: { data: ToPay }) {
  const { t, money } = useWords();
  if (!data.items.length) return <Notice><p>{t.ask.nonePay}</p></Notice>;
  const counted = data.items.filter((i) => i.counted);
  const left = data.items.filter((i) => !i.counted);
  return (
    <>
      {data.totals.length ? <p className="sum num">{data.totals.map((x) => money(`${x.amount} ${x.currency}`)).join(" + ")}</p> : null}
      <ul className="letters">{counted.map((i) => <Amount key={`${i.document}-${i.amount}`} item={i} />)}</ul>
      {left.length ? <><h3>{t.ask.notAdded}</h3><ul className="letters">{left.map((i) => <Amount key={`${i.document}-${i.amount}`} item={i} />)}</ul></> : null}
      <p className="small muted">{t.ask.notAdvice}</p>
    </>
  );
}
