// Signing in (R24). The browser may offer to remember the password: the fields say what they are for.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { useWords } from "../i18n";
import { Band, Field, Notice, problem, useTitle } from "../ui";

export function SignIn() {
  const { t } = useWords();
  const client = useQueryClient();
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useTitle(t.signIn.title);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.signIn(login, password);
      setPassword("");
      await client.resetQueries();
    } catch (e) {
      setError(problem(e, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="page" onSubmit={submit}>
      <Band><h1>{t.signIn.title}</h1><p>{t.signIn.help}</p></Band>
      <div className="panel sign-in">
      <Field label={t.signIn.name} autoComplete="username" autoCapitalize="none" spellCheck={false} required value={login} onChange={(e) => setLogin(e.target.value)} />
      <Field label={t.signIn.password} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      {error ? <Notice tone="bad"><p role="alert">{error}</p></Notice> : null}
      <div><button className="main big" disabled={busy}>{busy ? t.signIn.busy : t.signIn.submit}</button></div>
      </div>
    </form>
  );
}
