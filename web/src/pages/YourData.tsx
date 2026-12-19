// The household's data, for the person who manages it: everything as a file (R22), or deleted for good (R23).
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useWords } from "../i18n";
import type { Me } from "../types";
import { Field, useAction, useToast } from "../ui";

export function YourData({ me }: { me: Me }) {
  const { t } = useWords();
  const toast = useToast();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [confirm, setConfirm] = useState("");
  const [password, setPassword] = useState("");
  if (!me.user.is_admin) return null;

  async function remove(event: FormEvent) {
    event.preventDefault();
    if (await run(() => api.deleteHousehold(confirm, password))) {
      toast(t.data.deleted);
      await client.resetQueries();
    }
  }

  return (
    <>
      <section className="panel" aria-labelledby="data">
        <h2 id="data">{t.data.title}</h2>
        <p className="muted">{t.data.exportHelp}</p>
        <div><a className="button" href="/api/export" download>{t.data.export}</a></div>
      </section>
      <form className="panel danger-zone" aria-labelledby="delete-household" onSubmit={remove}>
        <h2 id="delete-household">{t.data.deleteTitle}</h2>
        <p>{t.data.deleteHelp}</p>
        <Field label={t.data.deleteName(me.household)} autoComplete="off" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        {me.signed_in ? (
          <Field label={t.data.password} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        ) : null}
        <div>
          <button className="danger" disabled={busy || confirm.trim().toLowerCase() !== me.household.trim().toLowerCase()}>{t.data.deleteButton}</button>
        </div>
      </form>
    </>
  );
}
