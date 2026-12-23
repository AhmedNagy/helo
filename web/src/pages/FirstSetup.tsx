// The first screen of a new Helo (D82): the language, the household and the person who manages it. Only on the computer
// Helo runs on; a phone is told where to go. Everybody else is added later, in the settings.
import { useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { api, ApiError } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { loginFrom } from "../logic";
import { Band, Field, Icon, Notice, problem, Segments, useTitle } from "../ui";

export function FirstSetup({ here, speak }: { here: boolean; speak: (lang: Lang) => void }) {
  const { t, lang } = useWords();
  const client = useQueryClient();
  const navigate = useNavigate();
  const [household, setHousehold] = useState("");
  const [name, setName] = useState("");
  const [login, setLogin] = useState<string | null>(null);  // null: still follows the name
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [differ, setDiffer] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useTitle(t.first.title);
  const signInAs = login ?? loginFrom(name);
  const languages = <Segments<Lang> label={t.setup.appLanguage} value={lang} choose={speak} options={LANGS.map((l) => [l, t.languages[l]])} />;

  if (!here) return (
    <Band>
      {languages}
      <h1>{t.first.elsewhere}</h1>
      <p>{t.first.elsewhereHelp}</p>
      <div><button className="main big" onClick={() => client.resetQueries()}>{t.first.check}</button></div>
    </Band>
  );

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== again) return setDiffer(true);
    setBusy(true);
    try {
      await api.firstSetup({ household, name, login: signInAs, password, language: lang });
      navigate("/", { replace: true });
      await client.resetQueries();
    } catch (e) {
      setError(problem(e, t));
      if (e instanceof ApiError && e.code === "already_set_up") await client.resetQueries({ queryKey: ["first-setup"] });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="page" onSubmit={submit}>
      <Band>{languages}<h1>{t.first.title}</h1><p>{t.first.help}</p></Band>
      <div className="panel sign-in">
        <Field label={t.first.household} help={t.first.householdHelp} maxLength={120} autoComplete="off" required value={household} onChange={(e) => setHousehold(e.target.value)} />
        <Field label={t.first.name} maxLength={120} autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} />
        <Field label={t.signIn.name} help={t.setup.signInNameHelp} dir="ltr" autoComplete="username" autoCapitalize="none" spellCheck={false} required
          value={signInAs} onChange={(e) => setLogin(e.target.value)} />
        <Field label={t.signIn.password} help={t.account.passwordHelp} type="password" autoComplete="new-password" minLength={10} required
          value={password} onChange={(e) => setPassword(e.target.value)} />
        <Field label={t.first.again} type="password" autoComplete="new-password" required error={differ && password !== again ? t.first.differ : undefined}
          value={again} onChange={(e) => setAgain(e.target.value)} />
        {error ? <Notice tone="bad"><p role="alert">{error}</p></Notice> : null}
        <div><button className="main big" disabled={busy}>{busy ? t.first.busy : t.first.submit}</button></div>
      </div>
      <p className="assure"><Icon name="lock" /><span>{t.first.privacy}</span></p>
    </form>
  );
}
