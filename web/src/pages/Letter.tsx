// One letter: what to do and by when first, then what else matters, each with the place in the letter it comes from (R8).
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError } from "../api";
import { direction, useWords, type Lang } from "../i18n";
import { name, stepText, when } from "../logic";
import { useLetter, useMe } from "../queries";
import type { Deadline, Explanation, Fact, Job, Letter, Place, Reading } from "../types";
import { Field, Mark, Notice, Spinner, problem, useAction, useConfirm, useTitle, useToast } from "../ui";
import { Details } from "./Details";
import { Viewer, type Point } from "./Viewer";

export function LetterPage() {
  const { id = "" } = useParams();
  const { t } = useWords();
  const { data: letter, error } = useLetter(id);
  const [spot, setSpot] = useState<Point | null>(null);
  const r = letter?.reading;
  useTitle(letter ? name(letter, t, r && !r.error ? r.type : null) : null);
  if (error) {
    return (
      <>
        <Link className="back" to="/">{t.myLetters}</Link>
        <Notice tone="bad"><p>{error instanceof ApiError && error.status === 404 ? error.message : problem(error, t)}</p></Notice>
      </>
    );
  }
  if (!letter) return <p className="muted">{t.loading}</p>;
  const point = (place: Place) => place.page && setSpot({ ...place, at: Date.now() });
  return (
    <>
      <Link className="back" to="/">{t.myLetters}</Link>
      <div className="two">
        <div className="block">
          <Content letter={letter} point={point} />
        </div>
        <Viewer letter={letter} spot={spot} />
      </div>
    </>
  );
}

function useRefresh(id: string) {
  const client = useQueryClient();
  return () => Promise.all([client.invalidateQueries({ queryKey: ["letter", id] }), client.invalidateQueries({ queryKey: ["overview"] })]);
}

function Content({ letter, point }: { letter: Letter; point: (p: Place) => void }) {
  const { t } = useWords();
  const r = letter.reading;
  const reading = letter.jobs.find((j) => j.kind === "read");
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const again = (
    <button className="main" disabled={busy} onClick={() => run(async () => { await api.readAgain(letter.id); await refresh(); })}>
      {r ? t.read.tryAgain : t.read.explain}
    </button>
  );
  if (reading && (!r || r.error || r.old)) {
    return (<><h1>{t.read.title}</h1><Working job={reading} /><Bottom letter={letter} /></>);
  }
  if (!r) return (<><h1>{t.read.notReadTitle}</h1><div>{again}</div><Details letter={letter} /><Bottom letter={letter} /></>);
  if (r.error) {
    return (
      <>
        <h1>{t.read.errorTitle}</h1>
        <Notice tone="bad"><p>{r.error}</p><p>{t.read.newPhoto}</p></Notice>
        <div className="row">
          <Link className="button main" to={`/add?replaces=${letter.id}`}>{t.view.newPhoto}</Link>
          {again}
        </div>
        <Details letter={letter} />
        <Bottom letter={letter} />
      </>
    );
  }
  return (<><Result letter={letter} reading={r} point={point} job={reading} /><Details letter={letter} /><Bottom letter={letter} /></>);
}

function Working({ job }: { job: Job }) {
  const { t } = useWords();
  return (
    <div className="working" role="status">
      <Spinner />
      <div>
        <strong>{stepText(job, t)}</strong>
        <p className="muted">{job.kind === "detail" ? t.read.takesDetail : t.read.takes}</p>
      </div>
    </div>
  );
}

function Bottom({ letter }: { letter: Letter }) {
  const { t } = useWords();
  const toast = useToast();
  const navigate = useNavigate();
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const [dialog, ask] = useConfirm();
  return (
    <div className="row end">
      {letter.reading && !letter.reading.error ? (
        <button className={letter.done ? "" : "main"} disabled={busy} onClick={() => run(async () => {
          await api.change(letter.id, { done: !letter.done });
          await refresh();
          if (!letter.done) { toast(t.view.markedDone); navigate("/"); }
        })}>
          {letter.done ? t.view.notDone : t.view.done}
        </button>
      ) : null}
      <button className="danger" disabled={busy} onClick={async () => {
        if (!(await ask(t.view.deleteAsk, t.view.deleteText, t.view.deleteConfirm))) return;
        await run(async () => { await api.remove(letter.id); await refresh(); navigate("/"); });
      }}>
        {t.view.delete}
      </button>
      {dialog}
    </div>
  );
}

const MONEY = ["payment_due", "refund", "new_price"];
const DOUBTFUL = ["sender", "recipient", "printed_date", "amount", "choice"];

function Result({ letter, reading: r, point, job }: { letter: Letter; reading: Reading; point: (p: Place) => void; job: Job | undefined }) {
  const { t, lang, day, money, list } = useWords();
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const sender = r.facts.find((f) => f.kind === "sender")?.value;
  const warnings = r.facts.filter((f) => f.kind === "warning");
  const language = pick(r.explanations, lang);
  const e: Explanation | undefined = language ? r.explanations[language] : undefined;
  const text = { lang: language ?? undefined, dir: language ? direction(language) : undefined, className: "text" };
  const amounts = r.facts.filter((f) => f.kind === "amount" && f.value && MONEY.includes(f.detail));
  const notices = r.facts.filter((f) => f.kind === "notice_period");
  const doubts = r.facts.filter((f) => !f.certain && DOUBTFUL.includes(f.kind));
  return (
    <>
      <div className="title">
        <h1>{name(letter, t, r.type)}</h1>
        {sender ? <p className="from">{["identity_document", "certificate"].includes(r.type ?? "") ? t.view.issuedBy : t.view.from} <bdi>{sender}</bdi></p> : null}
      </div>
      {letter.invented ? <p className="badge">{t.view.example}</p> : letter.done ? <div><Mark tone="good">{t.view.youAreDone}</Mark></div> : null}
      {job ? (
        <div className="working" role="status"><Spinner /><div><strong>{t.read.again}</strong><p className="muted">{t.read.againHelp}</p></div></div>
      ) : !letter.invented && (r.old || !r.usual) ? (
        <Notice><p>{t.read.better}</p><div><button disabled={busy} onClick={() => run(async () => { await api.readAgain(letter.id); await refresh(); })}>{t.read.readAgain}</button></div></Notice>
      ) : null}
      {r.poor_photo && !job ? (
        <Notice tone="check">
          <p><strong>{r.poor_photo.kind === "empty" ? t.view.poorEmpty(r.poor_photo.page) : t.view.poorUnclear(r.poor_photo.page)}</strong></p>
          <p>{t.view.poorHelp}</p>
          <div><Link className="button main" to={`/add?replaces=${letter.id}`}>{t.view.newPhoto}</Link></div>
        </Notice>
      ) : null}
      {letter.look_alikes?.length ? (
        <Notice tone="check">
          <p>{t.view.lookAlike(list(letter.look_alikes.map((x) => `${t.letter} ${x.number}`)))}</p>
          <ul>{letter.look_alikes.map((x) => <li key={x.id}><Link to={`/letters/${x.id}`}>{t.letter} {x.number}</Link></li>)}</ul>
        </Notice>
      ) : null}
      {r.bank_changed ? (
        <Notice tone="bad">
          <h2>{t.view.bankChanged}</h2>
          <p>{t.view.bankHere} <bdi className="num">{r.bank_changed.here.join(", ")}</bdi></p>
          <p>{t.view.bankBefore(list(r.bank_changed.letters.map((n) => `${t.letter} ${n}`)))} <bdi className="num">{r.bank_changed.before.join(", ")}</bdi></p>
          <p>{t.view.bankHelp}</p>
        </Notice>
      ) : null}
      {warnings.length ? (
        <Notice tone="bad">
          <h2>{t.view.careful}</h2>
          <ul>{warnings.map((w) => <li key={w.id}><span dir="auto">{w.value}</span> <ShowIt place={w} point={point} /></li>)}</ul>
          <p>{t.view.carefulHelp}</p>
        </Notice>
      ) : null}
      {r.help_reasons.length ? (
        <Notice tone="check"><h2>{t.view.help}</h2><p><span lang="en">{r.help_reasons.join(" ")}</span> {t.view.helpTail}</p></Notice>
      ) : null}
      {r.deadlines.length || r.also_found.length ? (
        <section className="block" aria-labelledby="dates">
          <h2 id="dates">{t.view.dates}</h2>
          {r.deadlines.map((x) => <DeadlineCard key={x.key} letter={letter} reading={r} deadline={x} point={point} careful={warnings.length > 0} />)}
          {r.also_found.length ? (
            <Notice tone="check">
              <p>{t.view.readTwice}</p>
              <ul>{r.also_found.map((x) => <li key={`${x.action}${x.date}`}>{t.todo[x.action] ?? t.todo.other}: {when(x.action, day(x.date, true), t)}</li>)}</ul>
              <p>{t.view.lookIn}</p>
            </Notice>
          ) : null}
        </section>
      ) : null}
      <section className="panel" aria-labelledby="short">
        <h2 id="short">{t.view.inShort}</h2>
        {e?.missing ? <p className="muted" lang="en">{e.missing}</p> : e ? <div {...text}><p>{e.summary}</p><p>{e.request}</p></div> : null}
        {e?.problems?.length ? <Notice tone="check"><p>{t.view.mayBeWrong} <span lang="en">{e.problems.join(" ")}</span></p></Notice> : null}
        {r.explained?.left_out.length ? <Notice tone="check"><p>{t.view.leavesOut(list(r.explained.left_out.map(String)))}</p></Notice> : null}
        {amounts.length ? (
          <dl className="sums">
            {amounts.map((f) => (
              <div key={f.id}>
                <dt>{t.view.amount[f.detail]}</dt>
                <dd className="num">{money(f.value!)} {f.certain ? null : <Mark tone="check">{t.mark.pleaseCheck}</Mark>} <ShowIt place={f} point={point} /></dd>
              </div>
            ))}
          </dl>
        ) : null}
      </section>
      <ToKnow explanation={e} text={text} point={point} careful={warnings.length > 0} />
      {notices.length ? (
        <Notice>
          <p>{t.view.notice}</p>
          <ul>{notices.map((f) => <li key={f.id}><span className="quote" dir="auto">{f.source_text}</span> <ShowIt place={f} point={point} /></li>)}</ul>
        </Notice>
      ) : null}
      {r.deadlines.length ? null : <Notice><p>{t.view.noDeadline}</p></Notice>}
      {doubts.length ? (
        <details className="panel">
          <summary>{t.view.unsure(doubts.length)}</summary>
          <ul className="plain-list">
            {doubts.map((f) => (
              <li key={f.id}>
                <strong dir="auto">{doubtful(f, t.view, day, money)}</strong> <ShowIt place={f} point={point} />
                <div className="small muted" lang="en">{f.reasons.join(" ")}</div>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
      <Everything letter={letter} reading={r} language={language ?? lang} point={point} />
    </>
  );
}

function pick(explanations: Record<string, Explanation>, lang: Lang): Lang | null {
  const usable = (l: string) => explanations[l] && !explanations[l].missing;
  const order = [lang, "en", ...Object.keys(explanations)];
  return (order.find(usable) ?? Object.keys(explanations)[0] ?? null) as Lang | null;
}

function doubtful(f: Fact, v: { dateOfLetter: string; sender: string }, day: (iso: string) => string, money: (value: string) => string) {
  if (f.kind === "choice") return f.detail;
  if (f.kind === "amount") return money(f.value ?? "");
  if (f.kind.endsWith("date")) return f.value ? day(f.value) : v.dateOfLetter;
  return f.value ?? v.sender;
}

export function ShowIt({ place, point }: { place: Place; point: (p: Place) => void }) {
  const { t } = useWords();
  return place.page ? <button className="plain" type="button" onClick={() => point(place)}>{t.view.showIt}</button> : null;
}

/** What matters besides dates. Helo chose these points, so the list never claims to be complete (D42). */
function ToKnow({ explanation, text, point, careful }: { explanation?: Explanation; text: object; point: (p: Place) => void; careful: boolean }) {
  const { t, list } = useWords();
  if (!explanation?.important) return null;
  const { points, left_out } = explanation.important;
  return (
    <section className="panel" aria-labelledby="know">
      <h2 id="know">{careful ? t.view.claims : t.view.toKnow}</h2>
      {points.length ? (
        <ul className="know">
          {points.map((p, i) => (
            <li key={i} className={p.kind === "do" || p.kind === "danger" ? "first" : undefined}>
              {t.about[p.kind] ? <div className="about small">{t.about[p.kind]}</div> : null}
              <span {...text}>{p.text}</span> <ShowIt place={p} point={point} />
              {p.doubts.length ? <div className="small"><Mark tone="check">{t.mark.pleaseCheck}</Mark> <span lang="en">{p.doubts.join(" ")}</span></div> : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{left_out.length ? t.view.noPoints : t.view.noFurther}</p>
      )}
      {points.length && left_out.length ? <Notice tone="check"><p>{t.view.notSearched(list(left_out.map(String)))}</p></Notice> : null}
      {points.length ? <p className="small muted">{t.view.picked}</p> : null}
    </section>
  );
}

/** The person confirms every date (R13). Until then it counts as Helo's reading only. */
function DeadlineCard({ letter, reading, deadline: x, point, careful }: { letter: Letter; reading: Reading; deadline: Deadline; point: (p: Place) => void; careful: boolean }) {
  const { t, lang, day, daysLeft, list } = useWords();
  const me = useMe().data;
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const toast = useToast();
  const [changing, setChanging] = useState(false);
  const [value, setValue] = useState("");
  const [missingValue, setMissingValue] = useState("");
  const answer = letter.answers[x.key] ?? null;
  const date = answer ?? x.date;
  const fact = reading.facts.find((f) => x.facts.includes(f.id));
  const save = (to: string | null) => run(async () => { await api.answer(letter.id, x.key, to); setChanging(false); await refresh(); });
  const missing = x.questions.some((q) => /arrive/i.test(q)) ? (["arrival_date", t.deadline.whenArrived] as const)
    : x.questions.some((q) => /envelope/i.test(q)) ? (["served_date", t.deadline.envelope] as const) : null;
  const german = me?.actions[x.action] ? /\((.+)\)/.exec(me.actions[x.action]!)?.[1] : undefined;
  return (
    <article className={`due${answer && !careful ? "" : " open"}`}>
      <div>
        <div className="what">{t.todo[x.action] ?? t.todo.other}{german ? <> <bdi className="muted" lang="de">({german})</bdi></> : null}</div>
        <div className="when num">{date ? when(x.action, day(date, true), t) : t.date.unclear}</div>
        {date ? <div className="muted">{daysLeft(date)}</div> : null}
        {careful ? <div><Mark tone="bad">{t.deadline.fromSuspicious}</Mark></div>
          : x.certain || answer ? null
          : <div><Mark tone="check">{t.deadline.notSure}</Mark>{x.reasons[0] ? <p className="small muted" lang="en">{x.reasons[0]}</p> : null}</div>}
        {fact ? <div><ShowIt place={fact} point={point} /></div> : null}
        {missing ? (
          <div className="answer">
            <Field type="date" label={missing[1]} help={t.deadline.workOut} value={missingValue} onChange={(e) => setMissingValue(e.target.value)} />
            <div>
              <button disabled={busy} onClick={() => missingValue ? run(async () => { await api.change(letter.id, { [missing[0]]: missingValue }); await refresh(); }) : toast(t.deadline.choose)}>
                {t.deadline.saveAndWork}
              </button>
            </div>
          </div>
        ) : null}
        {(
          <div className="answer">
            {changing ? (
              <>
                <Field type="date" label={t.deadline.which} value={value} onChange={(e) => setValue(e.target.value)} />
                <div className="row">
                  <button className="main" disabled={busy} onClick={() => (value ? save(value) : toast(t.deadline.choose))}>{t.deadline.save}</button>
                  <button onClick={() => setChanging(false)}>{t.deadline.cancel}</button>
                </div>
              </>
            ) : answer ? (
              <div className="row">
                <Mark tone="good">{answer === x.date ? t.mark.confirmed : t.deadline.youSet(x.date ? day(x.date) : null)}</Mark>
                <button className="plain" disabled={busy} onClick={() => save(null)}>{t.deadline.undo}</button>
              </div>
            ) : (
              <>
                <p><strong>{x.date ? t.deadline.isRight : t.deadline.unreadable}</strong></p>
                <div className="row">
                  {x.date ? <button className="main" disabled={busy} onClick={() => save(x.date)}>{t.deadline.yes}</button> : null}
                  <button onClick={() => { setValue(date ?? ""); setChanging(true); }}>{x.date ? t.deadline.change : t.deadline.enter}</button>
                </div>
              </>
            )}
          </div>
        )}
        {x.steps.length || x.reasons.length ? (
          <details>
            <summary>{t.deadline.how}</summary>
            <ul className="plain-list small">
              {[...x.reasons, ...x.steps].map((s, i) => <li key={i} lang="en">{s}</li>)}
              {x.possible.length > 1 ? <li>{t.deadline.possible(list(x.possible.map((p) => day(p))))}</li> : null}
              {x.rule ? <li>{t.deadline.unreviewed}</li> : null}
            </ul>
            {lang === "en" ? null : <p className="small muted">{t.deadline.englishOnly}</p>}
          </details>
        ) : null}
      </div>
    </article>
  );
}

/** The detailed explanation: the usual questions first, then every point. What was left out is always listed (R30, R31). */
function Everything({ letter, reading: r, language, point }: { letter: Letter; reading: Reading; language: Lang; point: (p: Place) => void }) {
  const { t, list } = useWords();
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const job = letter.jobs.find((j) => j.kind === "detail");
  const kept = r.detailed[language];
  const x = kept?.error ? null : kept;
  const write = (
    <button className={x ? "" : "big"} disabled={busy} onClick={() => run(async () => { await api.detail(letter.id, language); await refresh(); })}>
      {x ? t.detail.again : t.detail.explain}
    </button>
  );
  if (letter.jobs.some((j) => j.kind === "read")) return null;
  if (job) return <Working job={job} />;
  if (!x) {
    return (
      <section className="panel">
        <h2>{t.detail.more}</h2>
        <p className="muted">{t.detail.moreHelp}</p>
        {kept?.error ? <Notice tone="bad"><p lang="en">{kept.error}</p></Notice> : null}
        <div>{write}</div>
      </section>
    );
  }
  const text = { lang: language, dir: direction(language) };
  const points = x.sections.flatMap((s) => s.points);
  const told = (i: number) => {
    const p = points[i];
    if (!p) return null;
    return (
      <div key={i} {...text}>
        {p.text} <ShowIt place={p} point={point} />
        {p.doubts.length ? <div className="small" lang="en" dir="ltr"><Mark tone="check">{t.mark.pleaseCheck}</Mark> {p.doubts.join(" ")}</div> : null}
      </div>
    );
  };
  const groups = new Map<string, NonNullable<typeof x.questions>>();
  for (const q of x.questions ?? []) {
    const k = q.state === "explained" ? q.points.join() : q.state === "in_letter" ? q.question : "open";
    groups.set(k, [...(groups.get(k) ?? []), q]);
  }
  const open = groups.get("open") ?? [];
  groups.delete("open");
  return (
    <section className="block" aria-labelledby="detail">
      <h2 id="detail">{t.detail.title}</h2>
      {groups.size ? (
        <dl className="panel qa">
          {[...groups.values()].map((qs, i) => (
            <div key={i}>
              {qs.map((q) => <dt key={q.question} lang="en">{q.question}</dt>)}
              <dd>
                {qs[0]!.state === "explained" ? qs[0]!.points.map(told) : (
                  <>
                    <div className="small muted">{t.detail.says}</div>
                    {qs[0]!.quotes.map((p, j) => <div key={j}><span className="quote" dir="auto">{p.source_text}</span> <ShowIt place={p} point={point} /></div>)}
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {open.length ? (
        <Notice tone="check">
          <strong>{t.detail.noAnswer}</strong>
          <ul>{open.map((q) => <li key={q.question} lang="en">{q.question}</li>)}</ul>
          <p className="small">{t.detail.mayStillSay}</p>
        </Notice>
      ) : null}
      {x.left_out.length ? <Notice tone="check"><p>{t.detail.notAll(list(x.left_out.map(String)))}</p></Notice> : null}
      {x.sections.map((s, i) => (
        <details className="panel" key={i}>
          <summary {...text}>{s.title || t.detail.part(i + 1)}</summary>
          <ul className="plain-list">{s.points.map((p) => <li key={points.indexOf(p)}>{told(points.indexOf(p))}</li>)}</ul>
        </details>
      ))}
      {x.missed.length ? (
        <details className="panel">
          <summary>{t.detail.missed(x.missed.length)}</summary>
          <ul className="plain-list">{x.missed.map((m, i) => <li key={i}><span dir="auto">{m.text}</span> <ShowIt place={m} point={point} /></li>)}</ul>
        </details>
      ) : null}
      <div className="row small">{write}<span className="muted">{t.detail.compare}</span></div>
    </section>
  );
}
