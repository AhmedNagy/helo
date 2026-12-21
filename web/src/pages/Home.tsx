// What to do next, and nothing else: the first thing large, with its letter, the others in a short list. Every letter has
// its own page. Never "nothing is due" (rule 7, R20).
import { Link } from "react-router";
import { useWords } from "../i18n";
import { addDays, family, isoToday, name, plan, when, type Task } from "../logic";
import type { Summary } from "../types";
import { Band, Fold, Icon, Loading, Mark, Notice, Peek, Spinner, Text, Tile, useTitle } from "../ui";
import { useAmounts, useOverview } from "../queries";
import { PersonTag, useWho, WhoFilter, type Who } from "../who";
import { CalendarHint, CalendarWarnings } from "./Reminders";

const SHOWN = 5;

export function Home() {
  const { t } = useWords();
  const { data } = useOverview();
  const who = useWho();
  const amounts = useAmounts();
  const amountOf = (x: Task) => (x.deadline.action === "pay" ? amounts(x.letter.id) : undefined);
  useTitle(data?.documents.length ? t.home.next : t.home.welcomeTitle);
  if (!data) return <Loading />;
  const missing = data.model_ready === false ? <Notice tone="bad"><p>{t.home.modelMissing}</p><p>{t.home.modelMissingKept}</p></Notice> : null;
  if (!data.documents.length) {
    return (
      <>
        <Band>
          <h1>{t.home.welcomeTitle}</h1>
          <p>{t.home.welcome}</p>
          <Link className="button main big" to="/add"><Icon name="camera" />{t.home.addFirst}</Link>
        </Band>
        {missing}
        <p className="muted">{t.home.privacy}</p>
      </>
    );
  }
  const { open, unclear, next, later, past, asked } = plan(data.documents.filter(who.shows));
  const first = next[0] ?? unclear[0];
  const after = [...next.slice(1), ...unclear].filter((x) => x !== first);
  const more = after.length > SHOWN + 1 ? after.slice(SHOWN) : [];
  const reading = data.documents.filter((d) => (!d.result || d.result.error) && data.jobs.some((j) => j.document_id === d.id));
  const row = (x: Task, year = false) => <TaskRow key={x.letter.id + x.deadline.key} task={x} amount={amountOf(x)} who={who} year={year} />;
  return (
    <>
      <Band>
        <WhoFilter who={who} />
        {first ? <First task={first} amount={amountOf(first)} who={who} /> : <><h1>{t.home.next}</h1>{asked.length ? null : <p>{t.home.nothingFound}</p>}</>}
      </Band>
      {missing}
      <CalendarWarnings calendars={data.calendars ?? []} />
      {reading.length ? (
        <Link className="working" to={reading.length === 1 ? `/letters/${reading[0]!.id}` : "/letters"} role="status">
          <Spinner /><strong>{t.home.reading(reading.length)}</strong>
        </Link>
      ) : null}
      {after.length ? (
        <section aria-labelledby="after">
          <h2 id="after">{t.home.after}</h2>
          <ul className="list">{after.slice(0, after.length - more.length).map((x) => row(x))}</ul>
        </section>
      ) : null}
      {asked.length ? (
        <section aria-labelledby="undated">
          <h2 id="undated">{t.home.undated}</h2>
          <ul className="list">{asked.map((d) => <Asked key={d.id} letter={d} who={who} />)}</ul>
        </section>
      ) : null}
      {more.length || later.length || past.length ? (
        <div className="folds">
          {more.length ? <Fold icon="more" title={t.home.moreDates(more.length)}><ul className="list">{more.map((x) => row(x))}</ul></Fold> : null}
          {later.length ? <Fold icon="visit" title={t.home.later(later.length)}><ul className="list">{later.map((x) => row(x, true))}</ul></Fold> : null}
          {past.length ? <Fold icon="clock" title={t.home.past(past.length)}><ul className="list">{past.map((x) => row(x, true))}</ul></Fold> : null}
        </div>
      ) : null}
      <p className="small muted">{t.home.basedOn(open.length)}</p>
      {data.calendars?.length ? null : <CalendarHint />}
    </>
  );
}

/** The next thing. It says what the letter asks for, never what somebody should do (rule 10). */
function First({ task: { letter, deadline, date }, amount, who }: { task: Task; amount: string | undefined; who: Who }) {
  const { t, day, daysLeft, money } = useWords();
  const result = letter.result!;
  const sender = result.sender ?? name(letter, t);
  const asks = !result.warnings && amount;
  return (
    <div className="first">
      {asks ? null : <p className="from"><bdi>{sender}</bdi></p>}
      <h1><span className="hidden">{t.home.next}: </span>{result.warnings ? t.view.careful : asks ? t.home.asksFor(sender, money(amount)) : t.todo[deadline.action] ?? t.todo.other}</h1>
      <p className="when num">{date ? when(deadline.action, day(date, true), t) : t.date.unclear}</p>
      <p className="meta">
        {date ? <span>{daysLeft(date)}</span> : null}
        <State task={{ letter, deadline, date }} />
        <PersonTag who={who} id={letter.concerns} />
      </p>
      <Link className="button main big" to={`/letters/${letter.id}`}>{t.home.look}</Link>
      <Link to={`/letters/${letter.id}`} tabIndex={-1} aria-hidden="true"><Peek id={letter.id} /></Link>
    </div>
  );
}

function State({ task: { letter, deadline } }: { task: Task }) {
  const { t } = useWords();
  return letter.result!.warnings ? <Mark tone="bad">{t.mark.suspiciousLetter}</Mark> : deadline.answer ? null : <Mark tone="check">{t.mark.confirm}</Mark>;
}

function TaskRow({ task, amount, who, year }: { task: Task; amount: string | undefined; who: Who; year: boolean }) {
  const { t, day, daysLeft, money, short } = useWords();
  const { letter, deadline, date } = task;
  const parts = date ? short(date) : null;
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <span className={`date${date && date <= addDays(isoToday(), 7) && !year ? " soon" : ""}`} aria-hidden="true">
          {parts ? <><span>{year ? parts.year : parts.weekday}</span><b>{parts.number}</b><span>{parts.month}</span></> : <b>?</b>}
        </span>
        <span className="body">
          <span className="top-line">
            <span className="what">{t.todo[deadline.action] ?? t.todo.other}</span>
            {amount && !letter.result!.warnings ? <span className="chip t-money num">{money(amount)}</span> : null}
          </span>
          <bdi className="who">{letter.result!.sender ?? name(letter, t)}</bdi>
          <span className="hidden">{date ? when(deadline.action, day(date, true), t) : null}</span>
          <span className="meta">
            <span>{date ? daysLeft(date) : t.date.unclear}</span>
            <State task={task} />
            <PersonTag who={who} id={letter.concerns} />
          </span>
        </span>
      </Link>
    </li>
  );
}

function Asked({ letter, who }: { letter: Summary; who: Who }) {
  const { t } = useWords();
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <Tile icon={family(letter.result!.type)} tone={family(letter.result!.type)} />
        <span className="body">
          <span dir="auto"><Text>{letter.result!.asks ?? ""}</Text></span>
          <bdi className="who">{letter.result!.sender ?? name(letter, t)}</bdi>
          {letter.concerns ? <span className="meta"><PersonTag who={who} id={letter.concerns} /></span> : null}
        </span>
      </Link>
    </li>
  );
}
