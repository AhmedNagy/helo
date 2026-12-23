// What to do next, and nothing else: the first thing large, with its letter, the others in a short list. Every letter has
// its own page. Never "nothing is due" (rule 7, R20).
import { Link } from "react-router";
import { useWords } from "../i18n";
import { family, isoToday, name, plan, status, TONE, when, type Task } from "../logic";
import type { Summary } from "../types";
import { Band, DateState, Fold, Icon, Leaf, Left, Mark, Notice, Old, Peek, Spinner, Text, Tile, useTitle, Waiting } from "../ui";
import { useAmounts, useMe, useOverview } from "../queries";
import { PersonTag, useWho, WhoFilter, type Who } from "../who";
import { CalendarHint, CalendarWarnings } from "./Reminders";

const SHOWN = 5;
const SHOWN_PASSED = 3;

export function Home() {
  const { t } = useWords();
  const { data, error, refetch } = useOverview();
  const who = useWho();
  const manages = useMe().data?.user.is_admin;
  const amounts = useAmounts();
  const amountOf = (x: Task) => (x.deadline.action === "pay" ? amounts(x.letter.id) : undefined);
  useTitle(data?.documents.length ? t.home.next : t.home.welcomeTitle);
  if (!data) return <Waiting error={error} again={refetch} />;
  const missing = data.model_ready === false ? <Notice tone="bad"><p>{t.home.modelMissing}</p><p>{t.home.modelMissingKept}</p></Notice> : null;
  if (!data.documents.length) {
    return (
      <>
        <Band>
          <h1>{t.home.welcomeTitle}</h1>
          <p>{t.home.welcome}</p>
          <div className="row"><Link className="button main big" to="/add"><Icon name="camera" />{t.home.addFirst}</Link>{manages ? <Link className="button big" to="/settings#people">{t.home.addFamily}</Link> : null}</div>
        </Band>
        {missing}
        <ol className="steps">
          {([["camera", "money"], ["search", "office"], ["todo", "contract"]] as const).map(([icon, tone], i) => (
            <li key={icon}><Tile icon={icon} tone={tone} /><h2>{t.home.steps[i]![0]}</h2><p className="muted">{t.home.steps[i]![1]}</p></li>
          ))}
        </ol>
        <p className="assure"><Icon name="lock" /><span>{t.home.privacy}</span></p>
      </>
    );
  }
  const working = new Set(data.jobs.map((j) => j.document_id));
  const { open, unclear, next, later, overdue, past: longPast, asked, look } = plan(data.documents.filter(who.shows), isoToday(), working);
  const past = [...overdue.slice(SHOWN_PASSED), ...longPast];
  const known = open.filter((d) => d.result && !d.result.error).length;
  const first = next[0] ?? unclear[0];
  const after = [...next.slice(1), ...unclear].filter((x) => x !== first);
  const more = after.length > SHOWN + 1 ? after.slice(SHOWN) : [];
  const reading = data.documents.filter((d) => (!d.result || d.result.error) && data.jobs.some((j) => j.document_id === d.id));
  const row = (x: Task, year = false) => <TaskRow key={x.letter.id + x.deadline.key} task={x} amount={amountOf(x)} who={who} year={year} />;
  return (
    <>
      <Old error={error} again={refetch} />
      <Band>
        <WhoFilter who={who} />
        {first ? <First task={first} amount={amountOf(first)} who={who} /> : <><h1>{t.home.next}</h1>{asked.length || look.length || overdue.length ? null : <p>{t.home.nothingFound}</p>}</>}
      </Band>
      {missing}
      <CalendarWarnings calendars={data.calendars ?? []} />
      {reading.length ? (
        <Link className="working" to={reading.length === 1 ? `/letters/${reading[0]!.id}` : "/letters"} role="status">
          <Spinner /><strong>{t.home.reading(reading.length)}</strong>
        </Link>
      ) : null}
      {overdue.length ? (
        <section aria-labelledby="passed">
          <h2 id="passed">{t.home.passed}</h2>
          <p className="muted">{t.home.passedHelp}</p>
          <ul className="list">{overdue.slice(0, SHOWN_PASSED).map((x) => row(x))}</ul>
        </section>
      ) : null}
      {look.length ? (
        <section aria-labelledby="look">
          <h2 id="look">{t.home.lookYourself}</h2>
          <p className="muted">{t.home.lookHelp}</p>
          <ul className="list">{look.map((d) => <Look key={d.id} letter={d} who={who} />)}</ul>
        </section>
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
      <p className="small muted">{t.home.basedOn(known)}{known < open.length ? ` ${t.home.notIn(open.length - known)}` : null}</p>
      {data.calendars?.length ? null : <CalendarHint />}
    </>
  );
}

/** The next thing, with everything that matters about it on one sheet. It says what the letter asks for, never what somebody
 *  should do (rule 10). */
function First({ task: { letter, deadline, date }, amount, who }: { task: Task; amount: string | undefined; who: Who }) {
  const { t, day, money } = useWords();
  const result = letter.result!;
  const careful = Boolean(result.warnings);
  const sender = result.sender ?? name(letter, t);
  const asks = !careful && amount;
  const kind = family(result.type, careful);
  return (
    <article className="next-letter">
      <div className="next-from">
        <Tile icon={kind} tone={kind} />
        <div><bdi className="from">{sender}</bdi><div className="small muted">{name(letter, t)}</div></div>
      </div>
      <h1><span className="hidden">{t.home.next}: </span>{careful ? t.view.careful : asks ? t.home.asksFor(sender, money(amount)) : t.todo[deadline.action] ?? t.todo.other}</h1>
      <div className="on-day">
        <Leaf date={date} large />
        <div>
          <p className="when num">{date ? when(deadline.action, day(date, true), t) : t.date.unclear}</p>
          <p className="meta">
            {date ? <Left date={date} /> : null}
            <State task={{ letter, deadline, date }} />
            <PersonTag who={who} id={letter.concerns} />
          </p>
        </div>
      </div>
      {result.headline && !careful ? <p className="about" dir="auto"><Text>{result.headline}</Text></p> : null}
      <div className="row">
        <Link className="button main big" to={`/letters/${letter.id}`}>{t.home.look}</Link>
      </div>
      <Link to={`/letters/${letter.id}`} tabIndex={-1} aria-hidden="true"><Peek id={letter.id} /></Link>
    </article>
  );
}

function State({ task: { letter, deadline } }: { task: Task }) {
  const { t } = useWords();
  return letter.result!.warnings ? <Mark tone="bad">{t.mark.suspiciousLetter}</Mark> : <DateState certain={deadline.certain} confirmed={Boolean(deadline.answer)} />;
}

function TaskRow({ task, amount, who, year }: { task: Task; amount: string | undefined; who: Who; year: boolean }) {
  const { t, day, daysLeft, money } = useWords();
  const { letter, deadline, date } = task;
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <Leaf date={date} year={year} />
        <span className="body">
          <span className="top-line">
            <span className="what">{letter.result!.warnings ? t.view.careful : t.todo[deadline.action] ?? t.todo.other}</span>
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

/** A letter whose dates Helo does not know, with the reason. Not what a suspicious letter asks for. */
function Look({ letter, who }: { letter: Summary; who: Who }) {
  const { t, day } = useWords();
  const state = status(letter, undefined);
  const kind = family(letter.result?.type, Boolean(letter.result?.warnings));
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <Tile icon={kind} tone={kind} />
        <span className="body">
          <span className="what"><bdi>{name(letter, t)}</bdi></span>
          {letter.result?.sender ? <bdi className="who">{letter.result.sender}</bdi> : null}
          <span className="meta">
            <span>{letter.arrival_date ? t.date.arrived(day(letter.arrival_date)) : t.date.added(day(letter.added_at.slice(0, 10)))}</span>
            <Mark tone={TONE[state]}>{t.mark[state]}</Mark>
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
