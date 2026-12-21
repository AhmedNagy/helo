// The household's data, for the person who manages it: everything as a file (R22), or deleted for good (R23).
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useWords } from "../i18n";
import type { Me } from "../types";
import { Field, Fold, useAction, useToast } from "../ui";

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
      <Fold id="data" icon="save" title={t.data.title}>
        <p className="muted">{t.data.exportHelp}</p>
        <div><a className="button" href="/api/export" download>{t.data.export}</a></div>
      </Fold>
      <Fold id="delete-household" icon="trash" tone="alert" title={t.data.deleteTitle}>
      <form className="block" onSubmit={remove}>
        <p>{t.data.deleteHelp}</p>
        <Field label={t.data.deleteName(me.household)} autoComplete="off" required value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        {me.signed_in ? (
          <Field label={t.data.password} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        ) : null}
        <div>
          <button className="danger" disabled={busy || confirm.trim().toLowerCase() !== me.household.trim().toLowerCase()}>{t.data.deleteButton}</button>
        </div>
      </form>
      </Fold>
    </>
  );
}
