// The overview: what is next, then every letter. Never "nothing is due" (rule 7, R20).
import { Link, useSearchParams } from "react-router";
import { useWords } from "../i18n";
import { dateOf, name, plan, status, TONE, when, type Task } from "../logic";
import type { Job, Person, Summary } from "../types";
import { Mark, Notice, Segments, useTitle } from "../ui";
import { useOverview, usePeople } from "../queries";
import { CalendarWarnings } from "./Reminders";
import { SearchBox } from "./Search";

export function Home() {
  const { t } = useWords();
  const { data } = useOverview();
  const people = usePeople().data ?? [];
  const [params, setParams] = useSearchParams();
  useTitle(data?.documents.length ? t.myLetters : t.home.welcomeTitle);
  if (!data) return <p className="muted">{t.loading}</p>;
  // Letters for one person, and those for the whole household, which concern everybody.
  const only = people.some((p) => p.id === params.get("for")) ? params.get("for") : null;
  const letters = only ? data.documents.filter((d) => d.concerns === only || !d.concerns) : data.documents;
  const { open, unclear, next, later, past, asked } = plan(letters);
  const jobOf = (id: string) => data.jobs.find((j) => j.document_id === id);
  const add = (
    <Link className="button main big" to="/add">
      {data.documents.length ? t.home.add : t.home.addFirst}
    </Link>
  );
  return (
    <>
      <div className="head">
        <h1>{data.documents.length ? t.myLetters : t.home.welcomeTitle}</h1>
        {data.documents.length ? add : null}
      </div>
      {data.documents.length ? <SearchBox /> : null}
      {people.length && data.documents.length ? (
        <Segments<string> label={t.home.showFor} value={only ?? ""} choose={(v) => setParams(v ? { for: v } : {}, { replace: true })}
          options={[["", t.home.everybody], ...people.map((p): [string, string] => [p.id, p.name])]} />
      ) : null}
      {data.documents.length ? null : (
        <section className="panel welcome">
          <p>{t.home.welcome}</p>
          <div>{add}</div>
          <p className="muted">{t.home.privacy}</p>
        </section>
      )}
      {data.documents.length ? <CalendarWarnings calendars={data.calendars ?? []} /> : null}
      {data.model_ready === false ? (
        <Notice tone="bad">
          <p>{t.home.modelMissing}</p>
          <p>{t.home.modelMissingKept}</p>
        </Notice>
      ) : null}
      {data.documents.length ? (
        <section className="block" aria-labelledby="next">
          <h2 id="next">{t.home.next}</h2>
          {next.length || unclear.length || asked.length ? (
            <ul className="todo">
              {[...unclear, ...next].map((task) => <TaskRow key={`${task.letter.id}${task.deadline.key}`} task={task} />)}
              {asked.map((d) => <Asked key={d.id} letter={d} />)}
            </ul>
          ) : (
            <Notice><p>{t.home.nothingFound}</p></Notice>
          )}
          {later.length ? (
            <details>
              <summary>{t.home.later(later.length)}</summary>
              <ul className="todo">{later.map((task) => <TaskRow key={`${task.letter.id}${task.deadline.key}`} task={task} />)}</ul>
            </details>
          ) : null}
          {past.length ? (
            <details>
              <summary>{t.home.past(past.length)}</summary>
              <ul className="todo">{past.map((task) => <TaskRow key={`${task.letter.id}${task.deadline.key}`} task={task} />)}</ul>
            </details>
          ) : null}
          <p className="small muted">{t.home.basedOn(open.length)}</p>
        </section>
      ) : null}
      {data.documents.length ? (
        <section className="block" aria-labelledby="all">
          <h2 id="all">{t.home.all}</h2>
          <ul className="letters">
            {[...open].reverse().concat(letters.filter((d) => d.done).reverse()).map((d) => (
              <LetterRow key={d.id} letter={d} job={jobOf(d.id)} people={people} />
            ))}
          </ul>
        </section>
      ) : null}
    </>
  );
}

function TaskRow({ task }: { task: Task }) {
  const { t, day, daysLeft } = useWords();
  const { letter, deadline, date } = task;
  const result = letter.result!;
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <span className="what">{t.todo[deadline.action] ?? t.todo.other}</span>
        <span className="when num">{date ? when(deadline.action, day(date, true), t) : t.date.unclear}</span>
        <span className="muted">
          {date ? daysLeft(date) : null}
          {date && result.sender ? " · " : null}
          {result.sender ? <bdi>{result.sender}</bdi> : null}
        </span>
        {result.warnings ? <Mark tone="bad">{t.mark.suspiciousLetter}</Mark>
          : deadline.answer ? <Mark tone="good">{t.mark.confirmed}</Mark>
          : <Mark tone="check">{t.mark.confirm}</Mark>}
      </Link>
    </li>
  );
}

function Asked({ letter }: { letter: Summary }) {
  const { t } = useWords();
  return (
    <li>
      <Link to={`/letters/${letter.id}`}>
        <span className="what">{name(letter, t)}</span>
        <span className="asks" dir="auto">{letter.result!.asks}</span>
        <span className="muted">
          {t.home.noDate}
          {letter.result!.sender ? <> · <bdi>{letter.result!.sender}</bdi></> : null}
        </span>
      </Link>
    </li>
  );
}

function LetterRow({ letter, job, people }: { letter: Summary; job: Job | undefined; people: Person[] }) {
  const { t, day } = useWords();
  const r = letter.result;
  const ends = r?.deadlines.find((x) => x.action === "expire" && dateOf(x));
  const headline = !r || r.error || r.warnings ? null : r.type === "identity_document" && ends ? t.date.validUntil(day(dateOf(ends))) : r.headline;
  const state = status(letter, job);
  const person = people.find((p) => p.id === letter.concerns);
  return (
    <li className={letter.done ? "over" : undefined}>
      <Link to={`/letters/${letter.id}`}>
        <span className="what">{name(letter, t)}</span>
        {r?.sender ? <span dir="auto">{r.sender}</span> : null}
        {headline ? <span className="headline small" dir="auto">{headline}</span> : null}
        <span className="small muted">
          {letter.arrival_date ? t.date.arrived(day(letter.arrival_date)) : t.date.added(day(letter.added_at))}
          {person ? <> · {t.home.for(person.name)}</> : null}
        </span>
        <Mark tone={TONE[state]}>{t.mark[state]}</Mark>
      </Link>
    </li>
  );
}
