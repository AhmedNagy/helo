import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Link, useLocation } from "react-router";
import { api } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { useMe } from "../queries";
import { Segments, useAction, useTitle, useToast } from "../ui";
import { Account } from "./Account";
import { People } from "./People";
import { ReadAgain } from "./ReadAgain";
import { Reminders } from "./Reminders";
import { YourData } from "./YourData";

export function Settings() {
  const { t } = useWords();
  const me = useMe().data;
  const client = useQueryClient();
  const toast = useToast();
  const { run, busy } = useAction();
  useTitle(t.setup.title);
  const { hash } = useLocation();
  useEffect(() => {
    if (me && hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [me, hash]);
  if (!me) return <p className="muted">{t.loading}</p>;
  const save = (change: { language?: Lang; explain_in?: Lang[] }) =>
    run(async () => {
      await api.setMe(change);
      await client.invalidateQueries({ queryKey: ["me"] });
      toast(t.setup.saved);
    });
  const explain = new Set(me.user.explain_in);
  return (
    <>
      <Link className="back" to="/">{t.myLetters}</Link>
      <h1>{t.setup.title}</h1>
      <section className="panel">
        <h2>{t.setup.appLanguage}</h2>
        <Segments<Lang> label={t.setup.appLanguage} value={me.user.language} choose={(language) => save({ language })}
          options={LANGS.map((l) => [l, t.languages[l]])} />
      </section>
      <section className="panel">
        <h2>{t.setup.explainIn}</h2>
        <fieldset className="choices" disabled={busy}>
          <legend className="hidden">{t.setup.explainIn}</legend>
          {LANGS.map((l) => (
            <label className="check" key={l}>
              <input type="checkbox" checked={explain.has(l)} disabled={explain.has(l) && explain.size === 1}
                onChange={(e) => save({ explain_in: LANGS.filter((x) => (x === l ? e.target.checked : explain.has(x))) })} />
              <span lang={l}>{t.languages[l]}</span>
            </label>
          ))}
        </fieldset>
        <p className="small muted">{t.setup.explainHelp}</p>
      </section>
      <ReadAgain />
      <Reminders />
      <People />
      <Account me={me} />
      <YourData me={me} />
      <dl className="panel facts">
        <div><dt>{t.setup.household}</dt><dd>{me.household}</dd></div>
        <div><dt>{t.setup.person}</dt><dd>{me.user.name}</dd></div>
      </dl>
    </>
  );
}
