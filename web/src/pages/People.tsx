// The people of the household (R6). A person can have letters without signing in. Whoever manages the household also
// decides here who may sign in (D82).
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { loginFrom } from "../logic";
import { usePeople, useSignIns } from "../queries";
import type { Me, Person, SignIn } from "../types";
import { Field, Fold, Segments, useAction, useConfirm, useToast, Waiting } from "../ui";

export function People({ me }: { me: Me }) {
  const { t, list } = useWords();
  const { data, error, refetch } = usePeople();
  const signIns = useSignIns(me.user.is_admin);
  const people = data ?? [];
  const client = useQueryClient();
  const { run, busy } = useAction();
  const [name, setName] = useState("");
  const refresh = () => Promise.all(["people", "overview", "sign-ins"].map((key) => client.invalidateQueries({ queryKey: [key] })));
  const known = new Set(people.map((p) => p.id));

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
      {me.user.is_admin ? <p className="small muted">{t.setup.signInsHelp}</p> : null}
      {error && !data ? <Waiting error={error} again={refetch} /> : null}
      {signIns.error && !signIns.data ? <Waiting error={signIns.error} again={signIns.refetch} /> : null}
      <ul className="devices">
        {people.map((p) => <Row key={p.id} person={p} signIn={signIns.data?.find((s) => s.person === p.id)} manages={!!signIns.data} refresh={refresh} />)}
        {(signIns.data ?? []).filter((s) => !s.person || !known.has(s.person)).map((s) => (
          <li key={s.id}><div><strong dir="auto">{s.name}</strong><State signIn={s} /></div><Looked signIn={s} refresh={refresh} /></li>
        ))}
      </ul>
      <form className="row end-items" onSubmit={add}>
        <Field label={t.setup.personName} maxLength={120} required value={name} onChange={(e) => setName(e.target.value)} />
        <button disabled={busy}>{t.setup.addPerson}</button>
      </form>
    </Fold>
  );
}

function State({ signIn: s }: { signIn: SignIn }) {
  const { t } = useWords();
  return <div className="small muted">{s.stopped ? t.setup.signInStopped(s.login) : !s.has_password ? t.setup.noPassword(s.login) : s.you ? t.setup.signsInYou(s.login) : t.setup.signsIn(s.login)}</div>;
}

/** What a manager can do with somebody else's sign-in. Their own is under "Change your password". */
function Looked({ signIn: s, refresh }: { signIn: SignIn; refresh: () => Promise<unknown> }) {
  const { t } = useWords();
  const { run, busy } = useAction();
  const toast = useToast();
  const [dialog, ask] = useConfirm();
  const [password, setPassword] = useState<string | null>(null);
  if (s.you) return null;
  if (password !== null) {
    return (
      <form className="block" onSubmit={async (e) => {
        e.preventDefault();
        if (await run(() => api.signInPassword(s.id, password))) { setPassword(null); toast(t.setup.passwordSet(s.name)); await refresh(); }
      }}>
        <Field label={t.setup.passwordFor(s.name)} help={t.setup.passwordForHelp} type="password" autoComplete="new-password" minLength={10} required autoFocus
          value={password} onChange={(e) => setPassword(e.target.value)} />
        <div className="row"><button className="main" disabled={busy}>{t.view.save}</button><button type="button" onClick={() => setPassword(null)}>{t.view.cancel}</button></div>
      </form>
    );
  }
  const allow = (stopped: boolean) => run(async () => { await api.stopSignIn(s.id, stopped); await refresh(); });
  return (
    <div className="row">
      {s.stopped ? <button disabled={busy} onClick={() => allow(false)}>{t.setup.allowAgain}</button> : (
        <>
          <button onClick={() => setPassword("")}>{t.setup.newPassword}</button>
          <button className="danger" disabled={busy} onClick={async () => { if (await ask(t.setup.stopAsk(s.name), t.setup.stopText, t.setup.stop)) await allow(true); }}>{t.setup.stop}</button>
        </>
      )}
      {dialog}
    </div>
  );
}

function LetSignIn({ person, close, refresh }: { person: Person; close: () => void; refresh: () => Promise<unknown> }) {
  const { t, lang } = useWords();
  const { run, busy } = useAction();
  const toast = useToast();
  const [login, setLogin] = useState(loginFrom(person.name));
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<Lang>(lang);
  return (
    <form className="block" onSubmit={async (e) => {
      e.preventDefault();
      if (await run(() => api.addSignIn({ person: person.id, login, password, language }))) { close(); toast(t.setup.canSignIn(person.name)); await refresh(); }
    }}>
      <p><strong dir="auto">{person.name}</strong></p>
      <Field label={t.signIn.name} help={t.setup.signInNameHelp} dir="ltr" autoComplete="off" autoCapitalize="none" spellCheck={false} required value={login} onChange={(e) => setLogin(e.target.value)} />
      <Field label={t.setup.passwordFor(person.name)} help={t.setup.passwordForHelp} type="password" autoComplete="new-password" minLength={10} required
        value={password} onChange={(e) => setPassword(e.target.value)} />
      <Segments<Lang> label={t.setup.languageFor(person.name)} value={language} choose={setLanguage} options={LANGS.map((l) => [l, t.languages[l]])} />
      <div className="row"><button className="main" disabled={busy}>{t.setup.letSignIn}</button><button type="button" onClick={close}>{t.view.cancel}</button></div>
    </form>
  );
}

function Row({ person, signIn, manages, refresh }: { person: Person; signIn?: SignIn; manages: boolean; refresh: () => Promise<unknown> }) {
  const { t } = useWords();
  const { run, busy } = useAction();
  const [dialog, ask] = useConfirm();
  const [open, setOpen] = useState<"" | "name" | "sign-in">("");
  const [name, setName] = useState(person.name);
  if (open === "sign-in") return <li><LetSignIn person={person} close={() => setOpen("")} refresh={refresh} /></li>;
  if (open === "name") {
    return (
      <li>
        <form className="row end-items" onSubmit={async (e) => {
          e.preventDefault();
          if (await run(() => api.renamePerson(person.id, name))) { setOpen(""); await refresh(); }
        }}>
          <Field label={t.setup.personName} maxLength={120} required value={name} onChange={(e) => setName(e.target.value)} />
          <button className="main" disabled={busy}>{t.view.save}</button>
          <button type="button" onClick={() => setOpen("")}>{t.view.cancel}</button>
        </form>
      </li>
    );
  }
  return (
    <li>
      <div><strong dir="auto">{person.name}</strong><div className="small muted">{t.setup.letters(person.letters)}</div>{signIn ? <State signIn={signIn} /> : null}</div>
      <div className="row">
        {manages && !signIn ? <button onClick={() => setOpen("sign-in")}>{t.setup.letSignIn}</button> : null}
        <button onClick={() => setOpen("name")}>{t.setup.rename}</button>
        {signIn && !signIn.stopped ? null : (
          <button className="danger" disabled={busy} onClick={async () => {
            if (await ask(t.setup.removeAsk(person.name), t.setup.removeText, t.setup.remove)) await run(async () => { await api.removePerson(person.id); await refresh(); });
          }}>{t.setup.remove}</button>
        )}
      </div>
      {signIn ? <Looked signIn={signIn} refresh={refresh} /> : null}
      {dialog}
    </li>
  );
}
