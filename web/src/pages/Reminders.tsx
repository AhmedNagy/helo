// Reminders in the person's own calendar (R15-R17, D49). A calendar app cannot sign in, so it gets a secret address,
// shown once. Helo shows when each calendar last fetched its dates.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api } from "../api";
import { useWords } from "../i18n";
import { useCalendars, usePeople } from "../queries";
import type { Calendar } from "../types";
import { Field, Fold, Mark, Notice, Segments, useAction, useConfirm, useToast, Waiting } from "../ui";

export function Reminders() {
  const { t, list } = useWords();
  const { data, error, refetch } = useCalendars();
  const calendars = data ?? [];
  const people = usePeople().data ?? [];
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [name, setName] = useState(t.reminders.defaultName);
  const [person, setPerson] = useState("");
  const [made, setMade] = useState<{ url: string; webcal: string } | null>(null);

  async function make(event: FormEvent) {
    event.preventDefault();
    const result = await run(() => api.addCalendar(name, person || null));
    if (!result) return;
    setMade(result);
    await client.invalidateQueries({ queryKey: ["calendars"] });
  }

  return (
    <Fold id="reminders" icon="bell" tone="money" title={t.reminders.title} value={calendars.length ? list(calendars.map((c) => c.name)) : null}>
      <p className="muted">{t.reminders.intro}</p>
      <p className="small muted">{t.reminders.privacy}</p>
      {error && !data ? <Waiting error={error} again={refetch} /> : null}
      {calendars.length ? <ul className="devices">{calendars.map((c) => <Row key={c.id} calendar={c} />)}</ul> : null}
      {made ? <Made made={made} done={() => setMade(null)} /> : (
        <form className="block" onSubmit={make}>
          <Field label={t.reminders.name} help={t.reminders.nameHelp} maxLength={80} required value={name} onChange={(e) => setName(e.target.value)} />
          {people.length ? (
            <div className="field">
              <span>{t.reminders.for}</span>
              <Segments<string> label={t.reminders.for} value={person} choose={setPerson}
                options={[["", t.home.everybody], ...people.map((p): [string, string] => [p.id, p.name])]} />
            </div>
          ) : null}
          <div><button className="main" disabled={busy}>{t.reminders.make}</button></div>
        </form>
      )}
    </Fold>
  );
}

/** The address, once. Tapping it on a phone opens the calendar app's subscribe dialog. */
function Made({ made, done }: { made: { url: string; webcal: string }; done: () => void }) {
  const { t } = useWords();
  const toast = useToast();
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(made.url);
      toast(t.reminders.copied);
    } catch {
      (document.getElementById("calendar-url") as HTMLInputElement | null)?.select();
    }
  };
  return (
    <div className="block made">
      <Notice tone="check"><p>{t.reminders.shownOnce}</p></Notice>
      <div className="row">
        <a className="button main big" href={made.webcal}>{t.reminders.open}</a>
        <button type="button" onClick={copy}>{t.reminders.copy}</button>
      </div>
      <input id="calendar-url" className="address" readOnly value={made.url} aria-label={t.reminders.copy} dir="ltr" onFocus={(e) => e.target.select()} />
      <ul className="plain-list small">
        <li>{t.reminders.iphone}</li>
        <li>{t.reminders.android}</li>
        <li>{t.reminders.mac}</li>
      </ul>
      <div><button type="button" onClick={done}>{t.reminders.done}</button></div>
    </div>
  );
}

function Row({ calendar: c }: { calendar: Calendar }) {
  const { t, day } = useWords();
  const client = useQueryClient();
  const people = usePeople().data ?? [];
  const { run, busy } = useAction();
  const [dialog, ask] = useConfirm();
  const person = people.find((p) => p.id === c.person_id);
  return (
    <li>
      <div>
        <strong dir="auto">{c.name}</strong>
        {person ? <div className="small muted">{t.home.for(person.name)}</div> : null}
        <div className="small">
          {c.stale ? <Mark tone="check">{c.last_fetched_at ? t.reminders.fetched(day(c.last_fetched_at.slice(0, 10))) : t.reminders.never}</Mark>
            : <span className="muted">{c.last_fetched_at ? t.reminders.fetched(day(c.last_fetched_at.slice(0, 10))) : t.reminders.never}</span>}
        </div>
      </div>
      <button className="danger" disabled={busy} onClick={async () => {
        if (await ask(t.reminders.removeAsk(c.name), t.reminders.removeText, t.reminders.remove)) {
          await run(async () => { await api.removeCalendar(c.id); await client.invalidateQueries({ queryKey: ["calendars"] }); });
        }
      }}>{t.reminders.remove}</button>
      {dialog}
    </li>
  );
}

/** On the overview: a calendar that stopped fetching must not fail silently (R17). */
export function CalendarWarnings({ calendars }: { calendars: Calendar[] }) {
  const { t, day } = useWords();
  const stale = calendars.filter((c) => c.stale);
  if (!stale.length) return null;
  return (
    <Notice tone="check">
      {stale.map((c) => (
        <p key={c.id}><strong>{c.last_fetched_at ? t.reminders.staleSince(c.name, day(c.last_fetched_at.slice(0, 10))) : t.reminders.staleNever(c.name)}</strong></p>
      ))}
      <p>{t.reminders.staleHelp}</p>
    </Notice>
  );
}

/** Until there is a calendar, the end of the first page offers one. */
export function CalendarHint() {
  const { t } = useWords();
  return <p className="muted links">{t.reminders.none} <Link to="/settings#reminders">{t.reminders.setUp}</Link></p>;
}
