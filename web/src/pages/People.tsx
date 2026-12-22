// The people of the household (R6). A person can have letters without signing in.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useWords } from "../i18n";
import { usePeople } from "../queries";
import type { Person } from "../types";
import { Field, Fold, useAction, useConfirm, Waiting } from "../ui";

export function People() {
  const { t, list } = useWords();
  const { data, error, refetch } = usePeople();
  const people = data ?? [];
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [name, setName] = useState("");
  const refresh = () => Promise.all([client.invalidateQueries({ queryKey: ["people"] }), client.invalidateQueries({ queryKey: ["overview"] })]);

  async function add(event: FormEvent) {
    event.preventDefault();
    if (await run(() => api.addPerson(name))) {
      setName("");
      await refresh();
    }
  }

  return (
    <Fold id="people" icon="people" tone="paper" title={t.setup.people} value={people.length ? list(people.map((p) => p.name)) : null}>
      <p className="small muted">{t.setup.peopleHelp}</p>
      {error && !data ? <Waiting error={error} again={refetch} /> : null}
      {people.length ? <ul className="devices">{people.map((p) => <Row key={p.id} person={p} refresh={refresh} />)}</ul> : null}
      <form className="row end-items" onSubmit={add}>
        <Field label={t.setup.personName} maxLength={120} required value={name} onChange={(e) => setName(e.target.value)} />
        <button disabled={busy}>{t.setup.addPerson}</button>
      </form>
    </Fold>
  );
}

function Row({ person, refresh }: { person: Person; refresh: () => Promise<unknown> }) {
  const { t } = useWords();
  const { run, busy } = useAction();
  const [dialog, ask] = useConfirm();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(person.name);
  if (editing) {
    return (
      <li>
        <form className="row end-items" onSubmit={async (e) => {
          e.preventDefault();
          if (await run(() => api.renamePerson(person.id, name))) { setEditing(false); await refresh(); }
        }}>
          <Field label={t.setup.personName} maxLength={120} required value={name} onChange={(e) => setName(e.target.value)} />
          <button className="main" disabled={busy}>{t.view.save}</button>
          <button type="button" onClick={() => setEditing(false)}>{t.view.cancel}</button>
        </form>
      </li>
    );
  }
  return (
    <li>
      <div><strong dir="auto">{person.name}</strong><div className="small muted">{t.setup.letters(person.letters)}</div></div>
      <div className="row">
        <button onClick={() => setEditing(true)}>{t.setup.rename}</button>
        <button className="danger" disabled={busy} onClick={async () => {
          if (await ask(t.setup.removeAsk(person.name), t.setup.removeText, t.setup.remove)) await run(async () => { await api.removePerson(person.id); await refresh(); });
        }}>{t.setup.remove}</button>
      </div>
      {dialog}
    </li>
  );
}
