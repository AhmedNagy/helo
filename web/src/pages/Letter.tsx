// One letter: what it is about and its sums, the dates to confirm, then what else matters, each with the place in the letter it comes from (R8).
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { api, ApiError } from "../api";
import { direction, useWords, type Lang } from "../i18n";
import { family, isoToday, name, stepText, when, type Family } from "../logic";
import { useLetter, useMe } from "../queries";
import type { Deadline, Explanation, Fact, Job, Letter, Place, Reading } from "../types";
import { Back, Band, Field, Fold, Icon, Leaf, Left, Mark, Notice, Old, Peek, Spinner, Text, Tile, useAction, useTitle, useToast, Waiting, type IconName } from "../ui";
import { Details } from "./Details";
import { isWide, Viewer, type Point } from "./Viewer";

export function LetterPage() {
  const { id = "" } = useParams();
  const { t } = useWords();
  const { data: letter, error, refetch } = useLetter(id);
  const [spot, setSpot] = useState<Point | null>(null);
  const [open, setOpen] = useState(false);  // the pages in a window of their own, on a phone
  const r = letter?.reading;
  useTitle(letter ? name(letter, t, r && !r.error ? r.type : null) : null);
  if (error && (!letter || (error instanceof ApiError && error.status === 404))) {
    return (
      <>
        <Back to="/letters" />
        {error instanceof ApiError && error.status === 404 ? <Notice tone="bad"><p>{error.message}</p></Notice> : <Waiting error={error} again={refetch} />}
      </>
    );
  }
  if (!letter) return <Waiting error={null} again={refetch} />;
  const point = (place: Place) => {
    if (!place.page) return;
    setSpot({ ...place, at: Date.now() });
    if (!isWide()) setOpen(true);
  };
  const reading = letter.jobs.some((j) => j.kind === "read");
  const sender = r && !r.error ? r.facts.find((f) => f.kind === "sender")?.value : null;
  const kind = family(r?.type, r?.facts?.some((f) => f.kind === "warning"));
  const title = reading && (!r || r.error || r.old) ? t.read.title : !r ? t.read.notReadTitle : r.error ? t.read.errorTitle : name(letter, t, r.type);
  return (
    <>
      <Old error={error} again={refetch} />
      <Band>
        <Back to="/letters" />
        <div className="title-row">
        <Tile icon={kind} tone={kind} />
        <div className="title">
          {sender ? <p className="from">{["identity_document", "certificate"].includes(r!.type ?? "") ? t.view.issuedBy : t.view.from} <bdi>{sender}</bdi></p> : null}
          <h1>{title}</h1>
          {letter.invented ? <p className="small muted">{t.view.example}</p> : letter.done ? <div><Mark tone="good">{t.view.youAreDone}</Mark></div> : null}
        </div>
        </div>
        {letter.pages.length ? (
          <button className="see only-narrow" onClick={() => { setSpot(null); setOpen(true); }}><Peek id={letter.id} /><span className="see-words"><Icon name="file" />{t.view.seeLetter}</span></button>
        ) : null}
      </Band>
      <div className="two">
        <div className="letter">
          <Content letter={letter} point={point} />
        </div>
        <Viewer letter={letter} spot={spot} open={open} close={() => setOpen(false)} />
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
  const details = <div className="folds"><Details letter={letter} /></div>;
  if (reading && (!r || r.error || r.old)) return <><Working job={reading} />{details}</>;
  if (!r) return <><div>{again}</div>{details}</>;
  if (r.error) {
    return (
      <>
        <Notice tone="bad"><p>{r.error}</p><p>{t.read.newPhoto}</p></Notice>
        <div className="row">
          <Link className="button main" to={`/add?replaces=${letter.id}`}>{t.view.newPhoto}</Link>
          {again}
        </div>
        {details}
      </>
    );
  }
  return <Result letter={letter} reading={r} point={point} job={reading} />;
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

/** The main button of the screen only once no date waits for an answer. */
function Done({ letter, waiting }: { letter: Letter; waiting: boolean }) {
  const { t } = useWords();
  const toast = useToast();
  const navigate = useNavigate();
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  return (
    <button className={letter.done || waiting ? "big" : "main big"} disabled={busy} onClick={() => run(async () => {
      await api.change(letter.id, { done: !letter.done });
      await refresh();
      if (letter.done) return;
      const undo = () => run(async () => { await api.change(letter.id, { done: false }); await refresh(); });
      toast(t.view.markedDone, { undo });
      navigate("/");
    })}>
      {letter.done ? t.view.notDone : t.view.done}
    </button>
  );
}

const MONEY = ["payment_due", "refund", "new_price"];
const PRESSING = ["do", "danger"];
const ABOUT: Record<string, { icon: IconName; tone: Family }> = {
  do: { icon: "todo", tone: "office" }, danger: { icon: "alert", tone: "alert" }, money: { icon: "money", tone: "money" },
  change: { icon: "change", tone: "contract" }, other: { icon: "file", tone: "plain" },
};
const DOUBTFUL = ["sender", "recipient", "printed_date", "amount", "choice"];

function Result({ letter, reading: r, point, job }: { letter: Letter; reading: Reading; point: (p: Place) => void; job: Job | undefined }) {
  const { t, lang, day, money, list } = useWords();
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const warnings = r.facts.filter((f) => f.kind === "warning");
  const language = pick(r.explanations, lang);
  const e: Explanation | undefined = language ? r.explanations[language] : undefined;
  const text = { lang: language ?? undefined, dir: language ? direction(language) : undefined, className: "text" };
  const amounts = r.facts.filter((f) => f.kind === "amount" && f.value && MONEY.includes(f.detail));
  const notices = r.facts.filter((f) => f.kind === "notice_period");
  const doubts = r.facts.filter((f) => !f.certain && DOUBTFUL.includes(f.kind));
  return (
    <>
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
      <section className="panel" aria-labelledby="short">
        <h2 id="short">{t.view.inShort}</h2>
        {e?.missing ? <p className="muted" lang="en">{e.missing}</p> : e ? <div {...text}><p><Text>{e.summary}</Text></p>{e.important?.points.some((p) => p.kind === "do") ? null : <p><Text>{e.request}</Text></p>}</div> : null}
        {e && !e.missing ? <p className="small muted">{t.view.byAI}</p> : null}
        {e?.problems?.length ? <Notice tone="check"><p>{t.view.mayBeWrong} <span lang="en">{e.problems.join(" ")}</span></p></Notice> : null}
        {r.explained?.left_out.length ? <Notice tone="check"><p>{t.view.leavesOut(list(r.explained.left_out.map(String)))}</p></Notice> : null}
        {amounts.length ? (
          <dl className="sums">
            {amounts.map((f) => (
              <div key={f.id}>
                <Tile icon="money" tone="money" />
                <dt>{t.view.amount[f.detail]}</dt>
                <dd className="num">{money(f.value!)} {f.certain ? null : <Mark tone="check">{t.mark.pleaseCheck}</Mark>} <ShowIt place={f} point={point} /></dd>
              </div>
            ))}
          </dl>
        ) : null}
      </section>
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
      {r.deadlines.length ? null : <p className="muted">{t.view.noDeadline}</p>}
      <ToKnow explanation={e} text={text} point={point} careful={warnings.length > 0} />
      {notices.length ? (
        <Notice>
          <p>{t.view.notice}</p>
          <ul>{notices.map((f) => <li key={f.id}><span className="quote" dir="auto">{f.source_text}</span> <ShowIt place={f} point={point} /></li>)}</ul>
        </Notice>
      ) : null}
      <Done letter={letter} waiting={r.deadlines.some((x) => !letter.answers[x.key])} />
      <div className="folds">
        {doubts.length ? (
          <Fold icon="ask" title={t.view.unsure(doubts.length)}>
            <ul className="plain-list">
              {doubts.map((f) => (
                <li key={f.id}>
                  <strong dir="auto">{doubtful(f, t.view, day, money)}</strong> <ShowIt place={f} point={point} />
                  <div className="small muted" lang="en">{f.reasons.join(" ")}</div>
                </li>
              ))}
            </ul>
          </Fold>
        ) : null}
        <Everything letter={letter} reading={r} language={language ?? lang} point={point} />
        <Details letter={letter} />
      </div>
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

/** Where it stands in the letter (rule 6). Short, because it follows every point: "Page 2". */
function ShowIt({ place, point }: { place: Place; point: (p: Place) => void }) {
  const { t } = useWords();
  if (!place.page) return null;
  const page = t.search.page(place.page);
  return (
    <button className="plain place" type="button" onClick={() => point(place)} aria-label={`${page}: ${t.view.showIt}`} title={t.view.showIt}>
      <Icon name="file" />{page}
    </button>
  );
}

/** The letter's own words right beside the question about them, so that a date can be checked without looking for it. */
function Said({ place, text, point }: { place: Place; text: string; point: (p: Place) => void }) {
  const { t } = useWords();
  if (!place.page || !text) return <ShowIt place={place} point={point} />;
  return (
    <button className="paper-strip" type="button" onClick={() => point(place)}>
      <span dir="auto"><span className="marker">{text}</span></span>
      <span className="paper-link"><Icon name="file" />{t.view.showIt}</span>
    </button>
  );
}

/** What matters besides dates. Helo chose these points, so the list never claims to be complete (D42). */
function ToKnow({ explanation, text, point, careful }: { explanation?: Explanation; text: object; point: (p: Place) => void; careful: boolean }) {
  const { t, list } = useWords();
  if (!explanation?.important) return null;
  const { points, left_out } = explanation.important;
  // The first three, and whatever is asked or dangerous further down. The rest is one tap away.
  const [first, rest] = [points.filter((p, i) => i < 3 || PRESSING.includes(p.kind)), points.filter((p, i) => i >= 3 && !PRESSING.includes(p.kind))];
  const item = (p: (typeof points)[number], i: number) => (
    <li key={i} className={PRESSING.includes(p.kind) ? "first" : undefined}>
      <Tile {...(ABOUT[p.kind] ?? ABOUT.other!)} small />
      <div>
      {t.about[p.kind] ? <div className="about">{t.about[p.kind]}</div> : null}
      <span {...text}><Text>{p.text}</Text></span> <ShowIt place={p} point={point} />
      {p.doubts.length ? <div className="small"><Mark tone="check">{t.mark.pleaseCheck}</Mark> <span lang="en">{p.doubts.join(" ")}</span></div> : null}
      </div>
    </li>
  );
  return (
    <section className="panel" aria-labelledby="know">
      <h2 id="know">{careful ? t.view.claims : t.view.toKnow}</h2>
      {points.length ? <ul className="know">{first.map(item)}</ul> : <p className="muted">{left_out.length ? t.view.noPoints : t.view.noFurther}</p>}
      {rest.length ? <details><summary>{t.view.morePoints(rest.length)}</summary><ul className="know">{rest.map(item)}</ul></details> : null}
      {points.length && left_out.length ? <Notice tone="check"><p>{t.view.notSearched(list(left_out.map(String)))}</p></Notice> : null}
      {points.length ? <p className="small muted">{t.view.picked}</p> : null}
    </section>
  );
}

// After these dates something may still be possible, such as an objection to a court order until it is enforced (ZPO § 694).
const MAY_COUNT = ["object", "sue", "defend", "cancel", "agree"];

/** The person confirms every date (R13). Until then it counts as Helo's reading only. */
function DeadlineCard({ letter, reading, deadline: x, point, careful }: { letter: Letter; reading: Reading; deadline: Deadline; point: (p: Place) => void; careful: boolean }) {
  const { t, lang, day, list } = useWords();
  const me = useMe().data;
  const refresh = useRefresh(letter.id);
  const { run, busy } = useAction();
  const [changing, setChanging] = useState(false);
  const [value, setValue] = useState("");
  const [missingValue, setMissingValue] = useState("");
  const [empty, setEmpty] = useState(false);  // asked to save without a date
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
        <div className="on-day">
          <Leaf date={date} large />
          <div>
            <div className="when num">{date ? when(x.action, day(date, true), t) : t.date.unclear}</div>
            {date ? <div><Left date={date} /></div> : null}
          </div>
        </div>
        {date && date < isoToday() && !letter.done && !careful && x.action !== "appear" ? <p className="passed-note">{MAY_COUNT.includes(x.action) ? t.deadline.passedRight : t.deadline.passed}</p> : null}
        {careful ? <div><Mark tone="bad">{t.deadline.fromSuspicious}</Mark></div>
          : x.certain || answer ? null
          : <div><Mark tone="check">{t.mark.unsure}</Mark>{x.reasons[0] ? <p className="small muted" lang="en">{x.reasons[0]}</p> : null}</div>}
        {fact ? <Said place={fact} text={fact.source_text} point={point} /> : null}
        {missing ? (
          <div className="answer">
            <Field type="date" error={empty && !missingValue ? t.deadline.choose : undefined} label={missing[1]} help={t.deadline.workOut} value={missingValue} onChange={(e) => setMissingValue(e.target.value)} />
            <div>
              <button disabled={busy} onClick={() => missingValue ? run(async () => { await api.change(letter.id, { [missing[0]]: missingValue }); await refresh(); }) : setEmpty(true)}>
                {t.deadline.saveAndWork}
              </button>
            </div>
          </div>
        ) : null}
        <div className="answer">
            {changing ? (
              <>
                <Field type="date" error={empty && !value ? t.deadline.choose : undefined} label={t.deadline.which} value={value} onChange={(e) => setValue(e.target.value)} />
                <div className="row">
                  <button className="main" disabled={busy} onClick={() => (value ? save(value) : setEmpty(true))}>{t.deadline.save}</button>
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
                <div className="decide">
                  {x.date ? <button className="main" disabled={busy} onClick={() => save(x.date)}>{t.deadline.yes}</button> : null}
                  <button onClick={() => { setValue(date ?? ""); setChanging(true); }}>{x.date ? t.deadline.change : t.deadline.enter}</button>
                </div>
              </>
            )}
        </div>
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
  const [asked, setAsked] = useState(false);  // once asked for, it stands open when it is there
  const job = letter.jobs.find((j) => j.kind === "detail");
  const kept = r.detailed[language];
  const x = kept?.error ? null : kept;
  const write = (
    <button className={x ? "" : "main"} disabled={busy} onClick={() => run(async () => { setAsked(true); await api.detail(letter.id, language); await refresh(); })}>
      {x ? t.detail.again : t.detail.explain}
    </button>
  );
  if (letter.jobs.some((j) => j.kind === "read")) return null;
  if (job) return <Fold icon="more" title={t.detail.title} open><Working job={job} /></Fold>;
  if (!x) {
    return (
      <Fold icon="more" title={t.detail.title}>
        <p className="muted">{t.detail.moreHelp}</p>
        {kept?.error ? <Notice tone="bad"><p lang="en">{kept.error}</p></Notice> : null}
        <div>{write}</div>
      </Fold>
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
    <Fold icon="more" title={t.detail.title} open={asked}>
      {groups.size ? (
        <dl className="qa">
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
        <details key={i}>
          <summary {...text}>{s.title || t.detail.part(i + 1)}</summary>
          <ul className="plain-list">{s.points.map((p) => <li key={points.indexOf(p)}>{told(points.indexOf(p))}</li>)}</ul>
        </details>
      ))}
      {x.missed.length ? (
        <details>
          <summary>{t.detail.missed(x.missed.length)}</summary>
          <ul className="plain-list">{x.missed.map((m, i) => <li key={i}><span dir="auto">{m.text}</span> <ShowIt place={m} point={point} /></li>)}</ul>
        </details>
      ) : null}
      <div className="row small">{write}<span className="muted">{t.detail.compare}</span></div>
    </Fold>
  );
}
