// Questions about the household's letters (R19). Fixed questions are answered by code; a question in a person's own words
// is sorted by the model and answered from the letters, every sentence with its sources (rules 6 and 7).
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router";
import { api } from "../api";
import { useWords } from "../i18n";
import { isoToday, name, when } from "../logic";
import type { DueDate, QuestionAnswer, ToPay, ToPayItem } from "../types";
import { Band, DateState, Fold, Mark, Notice, Segments, Spinner, Text, problem, useAction, useTitle, Waiting } from "../ui";
import { useWho, WhoFilter } from "../who";
import { LetterLink } from "./Letters";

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
  useTitle(t.ask.freeTitle);
  return (
    <>
      <Band>
        <h1>{t.ask.freeTitle}</h1>
        <AskBox />
      </Band>
      <div className="folds">
        <Fold icon="money" tone="money" title={t.ask.payTitle}><ToPayAnswer /></Fold>
        <Fold icon="letters" tone="office" title={t.ask.sendersTitle}><Senders /></Fold>
      </div>
      <Asked />
    </>
  );
}

function ToPayAnswer() {
  const { t } = useWords();
  const [params, setParams] = useSearchParams();
  const who = useWho();
  const period = (["this", "next"].includes(params.get("when") ?? "") ? params.get("when") : "") as Period;
  const [start, end] = month(period);
  const { data, error } = useQuery({ queryKey: ["to-pay", start, end, who.id], queryFn: () => api.toPay(start, end, who.id) });
  const choose = (value: Period) => {
    const next = new URLSearchParams(params);
    if (value) next.set("when", value); else next.delete("when");
    setParams(next, { replace: true });
  };
  return (
    <div className="block" aria-live="polite">
      <Segments<Period> label={t.ask.period} value={period} choose={choose} options={[["", t.ask.allOpen], ["this", t.ask.thisMonth], ["next", t.ask.nextMonth]]} />
      <WhoFilter who={who} />
      {error ? <Notice tone="bad"><p>{problem(error, t)}</p></Notice> : null}
      {data ? <PayList data={data} /> : null}
    </div>
  );
}

function PayList({ data }: { data: ToPay }) {
  const { t, money } = useWords();
  if (!data.items.length) return <Notice><p>{t.ask.nonePay}</p></Notice>;
  const counted = data.items.filter((i) => i.counted);
  const left = data.items.filter((i) => !i.counted);
  const row = (i: ToPayItem) => <Amount key={`${i.document}-${i.amount}`} item={i} />;
  return (
    <>
      {data.totals.length ? (
        <div>
          <p className="sum num">{data.totals.map((x) => money(`${x.amount} ${x.currency}`)).join(" + ")}</p>
          <p className="muted">{t.ask.total(new Set(counted.map((i) => i.document)).size)}</p>
        </div>
      ) : null}
      {counted.length ? <ul className="list">{counted.map(row)}</ul> : null}
      {left.length ? <><h3>{t.ask.notAdded}</h3><ul className="list">{left.map(row)}</ul></> : null}
      <p className="small muted">{t.ask.notAdvice}</p>
    </>
  );
}

function Amount({ item }: { item: ToPayItem }) {
  const { t, day, money } = useWords();
  const title = name({ title: item.title, result: null }, t, item.type);
  return (
    <LetterLink id={item.document} type={item.type} careful={item.not_counted === "careful"} title={<span className="num">{money(item.amount)}</span>} sender={item.sender ? `${item.sender}, ${title}` : title}
      text={item.source_text ? <>{item.page ? `${t.search.page(item.page)}: ` : null}<span>{item.source_text}</span></> : null}>
      <span className="meta">
        <span>{item.date ? t.ask.byDate(day(item.date, true)) : t.ask.noDate}</span>
        {item.date && !item.date_certain ? <Mark tone="check">{t.mark.unsure}</Mark> : null}
        {item.not_counted ? <Mark tone={item.not_counted === "careful" ? "bad" : "check"}>{t.ask.why[item.not_counted]}</Mark> : null}
      </span>
    </LetterLink>
  );
}

function Senders() {
  const { t, day } = useWords();
  const { data, error } = useQuery({ queryKey: ["senders"], queryFn: api.senders });
  if (error) return <Notice tone="bad"><p>{problem(error, t)}</p></Notice>;
  if (!data) return null;
  if (!data.length) return <Notice><p>{t.ask.noSenders}</p></Notice>;
  return (
    <div className="block">
      {data.map((s) => (
        <details key={`${s.name}-${s.newest}`}>
          <summary><bdi className="what">{s.name}</bdi><span className="value">{t.ask.letters(s.letters.length)}</span></summary>
          <ul className="list">
            {s.letters.map((l) => (
              <LetterLink key={l.id} id={l.id} type={l.type} title={name({ title: l.title, result: null }, t, l.type)}>
                <span className="meta"><span>{day(l.date)}</span>{l.done ? <Mark tone="good">{t.mark.done}</Mark> : null}</span>
              </LetterLink>
            ))}
          </ul>
        </details>
      ))}
      <p className="small muted">{t.ask.sameName}</p>
    </div>
  );
}

// --- Questions in a person's own words ---------------------------------------------------------------------------------

function AskBox() {
  const { t } = useWords();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [text, setText] = useState("");
  const field = useRef<HTMLTextAreaElement>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return field.current?.focus();
    if (await run(() => api.askQuestion(text.trim()))) {
      setText("");
      await client.invalidateQueries({ queryKey: ["questions"] });
    }
  }
  return (
    <form className="ask-box" onSubmit={submit}>
      <textarea ref={field} aria-label={t.ask.freeTitle} placeholder={t.ask.placeholder} value={text} maxLength={300} rows={3} dir="auto"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); e.currentTarget.form?.requestSubmit(); } }} />
      <button className="main big" disabled={busy}>{t.ask.send}</button>
      {text ? null : (
        <div className="ideas" role="group" aria-label={t.ask.ideasLabel}>
          {t.ask.ideas.map((idea) => <button key={idea} type="button" onClick={() => { setText(idea); field.current?.focus(); }}>{idea}</button>)}
        </div>
      )}
      <p className="small muted">{t.ask.freeHelp}</p>
    </form>
  );
}

/** The newest question stands open, the earlier ones are one line each. */
function Asked() {
  const { t } = useWords();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const { data, error, refetch } = useQuery({
    queryKey: ["questions"], queryFn: api.questions,
    refetchInterval: (query) => (query.state.data?.some((q) => q.state === "waiting") ? 3000 : false),
  });
  if (!data && error) return <Waiting error={error} again={refetch} />;
  if (!data?.length) return null;
  const forget = (id: string) => run(async () => { await api.forgetQuestion(id); await client.invalidateQueries({ queryKey: ["questions"] }); });
  return (
    <section className="block" aria-labelledby="asked">
      <h2 id="asked">{t.ask.recent}</h2>
      <div className="folds" aria-live="polite">
        {data.map((q, i) => (
          <Fold key={q.id} icon="ask" title={<bdi>{q.text}</bdi>} open={i === 0}>
            {q.state === "waiting" ? <div className="working" role="status"><Spinner /><p>{t.ask.thinking}</p></div>
              : q.state === "failed" || q.answer?.error ? <Notice tone="bad"><p>{t.ask.failed}</p></Notice>
              : q.answer ? <AnswerView id={q.id} answer={q.answer} /> : null}
            <div><button className="plain quiet" disabled={busy} onClick={() => forget(q.id)}>{t.ask.forget}</button></div>
          </Fold>
        ))}
      </div>
    </section>
  );
}

function AnswerView({ id, answer }: { id: string; answer: QuestionAnswer }) {
  const { t } = useWords();
  return (
    <div className="answer-body">
      {answer.sender_not_found ? <p className="small muted">{t.ask.noSender(answer.sender_not_found)}</p> : null}
      {answer.kind === "to_pay" && answer.to_pay ? <PayList data={answer.to_pay} /> : null}
      {answer.kind === "due" ? (answer.dates?.length ? <Dates dates={answer.dates} /> : <Notice><p>{t.ask.dueNone}</p></Notice>) : null}
      {answer.kind === "due" && answer.outside ? <Notice tone="check"><p>{t.ask.outside(answer.outside)} <Link to="/">{t.nav.todo}</Link></p></Notice> : null}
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
            <p key={i}><Text>{s.text}</Text>{" "}{s.sources.map((n) => <a key={n} className="cite" href={`#${id}-${n}`}>{n}</a>)}</p>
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
              {s.sender ? <div className="small muted"><bdi>{s.sender}</bdi></div> : null}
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
          <span>, {name({ title: d.title, result: null }, t, d.type)}</span>{" "}
          {d.careful ? <Mark tone="bad">{t.mark.suspiciousLetter}</Mark> : <DateState certain={d.certain !== false} confirmed={d.confirmed} />}
        </li>
      ))}
    </ul>
  );
}
