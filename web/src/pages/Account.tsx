// The person's own sign-in: devices, signing out, the password.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useWords } from "../i18n";
import { useDevices } from "../queries";
import type { Me } from "../types";
import { Field, Fold, Mark, useAction, useToast } from "../ui";

export function Account({ me }: { me: Me }) {
  if (!me.signed_in) return null;
  return (
    <>
      <Devices />
      <Password />
    </>
  );
}

function Devices() {
  const { t, day } = useWords();
  const devices = useDevices().data ?? [];
  const client = useQueryClient();
  const { run, busy } = useAction();
  return (
    <Fold id="devices" icon="device" tone="visit" title={t.account.devices} value={devices.length || null}>
      <ul className="devices">
        {devices.map((d) => (
          <li key={d.id}>
            <div>
              <strong>{d.device}</strong>
              {d.this ? <> <Mark tone="good">{t.account.thisDevice}</Mark></> : null}
              <div className="small muted">{t.account.lastUsed(day(d.last_seen_at.slice(0, 10)))}</div>
            </div>
            {d.this ? null : (
              <button disabled={busy} onClick={() => run(async () => { await api.forgetDevice(d.id); await client.invalidateQueries({ queryKey: ["devices"] }); })}>
                {t.account.signOut}
              </button>
            )}
          </li>
        ))}
      </ul>
    </Fold>
  );
}

export function SignOut() {
  const { t } = useWords();
  const client = useQueryClient();
  const toast = useToast();
  const { run, busy } = useAction();
  return (
    <div>
      <button disabled={busy} onClick={() => run(async () => { await api.signOut(); toast(t.account.signedOut); await client.resetQueries(); })}>
        {t.account.signOutHere}
      </button>
    </div>
  );
}

function Password() {
  const { t } = useWords();
  const toast = useToast();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [differ, setDiffer] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (next !== again) return setDiffer(true);
    const done = await run(() => api.password(current, next));
    if (!done) return;
    setCurrent(""); setNext(""); setAgain("");
    toast(t.account.changed);
    await client.invalidateQueries({ queryKey: ["devices"] });
  }

  return (
    <Fold id="password" icon="lock" tone="contract" title={t.account.password}>
    <form className="block" onSubmit={submit}>
      <Field label={t.account.current} type="password" autoComplete="current-password" required value={current} onChange={(e) => setCurrent(e.target.value)} />
      <Field label={t.account.next} type="password" autoComplete="new-password" minLength={10} required help={t.account.passwordHelp}
        value={next} onChange={(e) => setNext(e.target.value)} />
      <Field label={t.account.again} type="password" error={differ && next !== again ? t.account.differ : undefined} autoComplete="new-password" required value={again} onChange={(e) => setAgain(e.target.value)} />
      <div><button className="main" disabled={busy}>{t.account.save}</button></div>
    </form>
    </Fold>
  );
}
