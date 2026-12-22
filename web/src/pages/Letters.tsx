// Every letter, the newest first. What to do with them stands on the first page.
import type { ReactNode } from "react";
import { Link } from "react-router";
import { useWords } from "../i18n";
import { byMonth, dateOf, family, name, nextDate, status, TONE, when, type Status } from "../logic";
import { useAmounts, useOverview } from "../queries";
import type { Job, Summary } from "../types";
import { Band, Fold, Icon, Mark, Old, Text, Tile, useTitle, Waiting } from "../ui";
import { PersonTag, useWho, WhoFilter, type Who } from "../who";
import { SearchBox } from "./Search";

export function Letters() {
  const { t, month } = useWords();
  const { data, error, refetch } = useOverview();
  const who = useWho();
  const amountOf = useAmounts();
  useTitle(t.myLetters);
  if (!data) return <Waiting error={error} again={refetch} />;
  const letters = data.documents.filter(who.shows);
  const [open, done] = [letters.filter((d) => !d.done), letters.filter((d) => d.done)];
  const row = (d: Summary) => <LetterRow key={d.id} letter={d} job={data.jobs.find((j) => j.document_id === d.id)} who={who} amount={amountOf(d.id)} />;
  return (
    <>
      <Old error={error} again={refetch} />
      <Band>
        <h1>{t.myLetters}</h1>
        {data.documents.length ? <SearchBox /> : <><p>{t.home.welcome}</p><Link className="button main big" to="/add">{t.home.addFirst}</Link></>}
        <WhoFilter who={who} />
      </Band>
      {byMonth(open).map(([m, of]) => (
        <section key={m} aria-labelledby={`m${m}`}>
          <h2 id={`m${m}`}>{month(m)}</h2>
          <ul className="list">{of.map(row)}</ul>
        </section>
      ))}
      {done.length ? <div className="folds"><Fold icon="todo" title={t.home.done(done.length)}><ul className="list">{done.map(row)}</ul></Fold></div> : null}
    </>
  );
}

// What is unusual about a letter is said in words. A date to check carries the yellow sign.
const QUIET: Status[] = ["read", "done", "pleaseCheck"];

function LetterRow({ letter, job, who, amount }: { letter: Summary; job: Job | undefined; who: Who; amount: string | undefined }) {
  const { t, day, short, money } = useWords();
  const r = letter.result;
  const careful = Boolean(r?.warnings);
  const ends = r?.deadlines.find((x) => x.action === "expire" && dateOf(x));
  const headline = !r || r.error || careful ? null : r.type === "identity_document" && ends ? t.date.validUntil(day(dateOf(ends))) : r.headline;
  const state = status(letter, job);
  const due = !letter.done && !careful ? nextDate(letter) : undefined;
  return (
    <LetterLink id={letter.id} title={name(letter, t)} sender={r?.sender} text={headline ? <Text>{headline}</Text> : null} type={r?.type} careful={careful}>
      <span className="chips">
        {amount && !letter.done ? <span className="chip t-money num">{money(amount)}</span> : null}
        {due ? <DateChip words={when(due.action, short(dateOf(due)!).day, t)} certain={due.certain} confirmed={Boolean(due.answer)} /> : null}
        {QUIET.includes(state) ? null : <Mark tone={TONE[state]}>{t.mark[state]}</Mark>}
        <PersonTag who={who} id={letter.concerns} />
      </span>
    </LetterLink>
  );
}

/** A date in a few words. If Helo doubts it, it carries the yellow sign, and says so to screen readers. */
export function DateChip({ words, certain, confirmed }: { words: string; certain: boolean; confirmed: boolean }) {
  const { t } = useWords();
  const state = confirmed ? undefined : certain ? t.mark.unconfirmed : t.mark.unsure;
  return (
    <span className="chip date-chip" title={state}>
      <Icon name="visit" />{words}{confirmed || certain ? null : <span className="sign" aria-hidden="true">?</span>}{state ? <span className="hidden">{state}</span> : null}
    </span>
  );
}

/** One letter in any list: its name, who wrote it, and what this list has to say about it. */
export function LetterLink({ id, title, sender, text, clip, type, careful, children }: { type?: string | null; careful?: boolean; id: string; title: ReactNode; sender?: string | null; text?: ReactNode; clip?: boolean; children?: ReactNode }) {
  const kind = family(type, careful);
  return (
    <li>
      <Link to={`/letters/${id}`}>
        <Tile icon={kind} tone={kind} />
        <span className="body">
          <span className="what"><bdi>{title}</bdi></span>
          {sender ? <bdi className="who">{sender}</bdi> : null}
          {text ? <span className={clip ? "clip small" : "small"} dir="auto">{text}</span> : null}
          {children}
        </span>
      </Link>
    </li>
  );
}
