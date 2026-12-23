// Every setting is one line with its value. What it means and how to change it opens below.
import { useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { useMe } from "../queries";
import { Band, Fold, Segments, useAction, useTitle, useToast, Waiting } from "../ui";
import { Account, SignOut } from "./Account";
import { People } from "./People";
import { ReadAgain } from "./ReadAgain";
import { Reminders } from "./Reminders";
import { YourData } from "./YourData";

export function Settings() {
  const { t, list } = useWords();
  const { data: me, error, refetch } = useMe();
  const client = useQueryClient();
  const toast = useToast();
  const { run, busy } = useAction();
  useTitle(t.setup.title);
  if (!me) return <Waiting error={error} again={refetch} />;
  const save = (change: { language?: Lang; explain_in?: Lang[] }) =>
    run(async () => {
      await api.setMe(change);
      await client.invalidateQueries({ queryKey: ["me"] });
      toast(t.setup.saved);
    });
  const explain = new Set(me.user.explain_in);
  return (
    <>
      <Band>
        <h1>{t.setup.title}</h1>
        <p className="from">{t.setup.who(me.user.name, me.household)}</p>
      </Band>
      <ReadAgain />
      <div className="folds">
        <Fold id="language" icon="language" tone="office" title={t.setup.appLanguage} value={t.languages[me.user.language]}>
          <Segments<Lang> label={t.setup.appLanguage} value={me.user.language} choose={(language) => save({ language })}
            options={LANGS.map((l) => [l, t.languages[l]])} />
        </Fold>
        <Fold id="explain" icon="ask" tone="contract" title={t.setup.explainIn} value={list(LANGS.filter((l) => explain.has(l)).map((l) => t.languages[l]))}>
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
        </Fold>
        <Reminders />
        <People me={me} />
        <Account me={me} />
        <YourData me={me} />
      </div>
      {me.signed_in ? <SignOut /> : <p className="small muted">{t.account.local}</p>}
    </>
  );
}
