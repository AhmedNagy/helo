// A letter's own details: correct them (R21), see who it is for (R6), download the originals (R3), and what was changed.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api, fileUrl } from "../api";
import { useWords } from "../i18n";
import { isoToday } from "../logic";
import { usePeople } from "../queries";
import type { Change, Letter } from "../types";
import { Field, Segments, useAction, useToast } from "../ui";

export function Details({ letter }: { letter: Letter }) {
  const { t, day } = useWords();
  const people = usePeople().data ?? [];
  const [editing, setEditing] = useState(false);
  const person = people.find((p) => p.id === letter.concerns);
  return (
    <details className="panel letter-details">
      <summary>{t.view.details}</summary>
      {editing ? <Edit letter={letter} done={() => setEditing(false)} /> : (
        <>
          <dl className="facts">
            {letter.title ? <div><dt>{t.view.name}</dt><dd dir="auto">{letter.title}</dd></div> : null}
            <div><dt>{t.view.arrived}</dt><dd>{letter.arrival_date ? day(letter.arrival_date) : t.view.unknown}</dd></div>
            {letter.served_date ? <div><dt>{t.view.envelope}</dt><dd>{day(letter.served_date)}</dd></div> : null}
            {people.length ? <div><dt>{t.view.for}</dt><dd>{person?.name ?? t.add.everybody}</dd></div> : null}
          </dl>
          <div><button onClick={() => setEditing(true)}>{t.view.change}</button></div>
        </>
      )}
      <h3>{t.view.files}</h3>
      <ul className="row">
        {letter.files.map((f) => (
          <li key={f.position}><a href={fileUrl(letter.id, f.position)} download>{f.name || t.view.file(f.position)}</a></li>
        ))}
      </ul>
      {letter.history.length ? (
        <>
          <h3>{t.view.changes}</h3>
          <ul className="plain-list small">{letter.history.map((c, i) => <li key={i}><Changed change={c} /></li>)}</ul>
        </>
      ) : null}
    </details>
  );
}

function Changed({ change: c }: { change: Change }) {
  const { t, day } = useWords();
  const people = usePeople().data ?? [];
  const show = (value: string | null) => {
    if (value === null) return c.field === "concerns" ? t.add.everybody : t.view.nothing;
    if (c.field === "done") return value === "true" ? t.view.yes : t.view.no;
    if (c.field === "concerns") return people.find((p) => p.id === value)?.name ?? "–";
    return /^\d{4}-\d{2}-\d{2}$/.test(value) ? day(value) : value;
  };
  const what = c.field === "answer" ? `${t.view.field.answer} (${t.todo[c.key.split(":")[0]!] ?? t.todo.other})` : t.view.field[c.field];
  return (
    <>
      <span>{day(c.at.slice(0, 10))}: </span>
      <strong>{what}</strong> <bdi>{show(c.old_value)}</bdi> → <bdi>{show(c.new_value)}</bdi>
      {c.by ? <span className="muted"> {t.view.by(c.by)}</span> : null}
    </>
  );
}

function Edit({ letter, done }: { letter: Letter; done: () => void }) {
  const { t } = useWords();
  const toast = useToast();
  const client = useQueryClient();
  const people = usePeople().data ?? [];
  const { run, busy } = useAction();
  const [title, setTitle] = useState(letter.title);
  const [arrival, setArrival] = useState(letter.arrival_date ?? "");
  const [served, setServed] = useState(letter.served_date ?? "");
  const [concerns, setConcerns] = useState(letter.concerns ?? "");
  const today = isoToday();

  async function submit(event: FormEvent) {
    event.preventDefault();
    const result = await run(() => api.change(letter.id, { title, arrival_date: arrival || null, served_date: served || null, concerns: concerns || null }));
    if (!result) return;
    toast(result.reading_again ? t.view.readsAgain : t.view.saved);
    await Promise.all([client.invalidateQueries({ queryKey: ["letter", letter.id] }), client.invalidateQueries({ queryKey: ["overview"] })]);
    done();
  }

  return (
    <form className="block" onSubmit={submit}>
      <Field label={t.view.name} help={t.view.nameHelp} maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
      <Field type="date" label={t.view.arrived} max={today} value={arrival} onChange={(e) => setArrival(e.target.value)} />
      <Field type="date" label={t.view.envelope} max={today} value={served} onChange={(e) => setServed(e.target.value)} />
      {people.length ? (
        <div className="field">
          <span>{t.view.for}</span>
          <Segments<string> label={t.view.for} value={concerns} choose={setConcerns}
            options={[["", t.add.everybody], ...people.map((p): [string, string] => [p.id, p.name])]} />
        </div>
      ) : null}
      <div className="row">
        <button className="main" disabled={busy}>{t.view.save}</button>
        <button type="button" onClick={done}>{t.view.cancel}</button>
      </div>
    </form>
  );
}
