// Adding a letter: the pages, when it arrived, its language. Nothing about the date is chosen beforehand (R33):
// a wrong "today" would make a deadline too late. Without an answer Helo uses the earliest date and asks (rule 5).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { api, ApiError } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { addDays, isoToday } from "../logic";
import { Field, Segments, problem, useTitle, useToast } from "../ui";

type When = "today" | "yesterday" | "other" | "unknown";
const ACCEPT = ".pdf,.jpg,.jpeg,.png,.heic,.tif,.tiff,image/*,application/pdf";

export function AddLetter() {
  const { t } = useWords();
  const toast = useToast();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [files, setFiles] = useState<File[]>([]);
  const [when, setWhen] = useState<When | null>(null);
  const [other, setOther] = useState("");
  const [envelope, setEnvelope] = useState(false);
  const [served, setServed] = useState("");
  const [language, setLanguage] = useState<Lang>("de");
  const [busy, setBusy] = useState(false);
  useTitle(t.add.title);
  const today = isoToday();
  const camera = useMemo(() => typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches, []);
  const arrival = when === "today" ? today : when === "yesterday" ? addDays(today, -1) : when === "other" ? other : "";

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!files.length) return toast(t.add.chooseFile);
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    form.append("language", language);
    form.append("arrival_date", arrival);
    form.append("served_date", envelope ? served : "");
    setBusy(true);
    try {
      const { id } = await api.add(form);
      await client.invalidateQueries({ queryKey: ["overview"] });
      navigate(`/letters/${id}`);
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && typeof error.body.id === "string") {
        toast(t.add.already);
        navigate(`/letters/${error.body.id}`);
      } else toast(problem(error, t));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Link className="back" to="/">{t.myLetters}</Link>
      <h1>{t.add.title}</h1>
      <form onSubmit={submit} className="block">
        <section className="panel">
          <h2>{t.add.pages}</h2>
          <p className="muted">{t.add.pagesHelp}</p>
          <Pages files={files} remove={(i) => setFiles(files.filter((_, j) => j !== i))} />
          <div className="row">
            {camera ? (
              <Picker main={!files.length} text={files.length ? t.add.nextPhoto : t.add.takePhoto} accept="image/*" capture take={(f) => setFiles([...files, ...f])} />
            ) : null}
            <Picker main={!camera && !files.length} multiple accept={ACCEPT}
              text={files.length ? t.add.another : camera ? t.add.chooseOne : t.add.choose} take={(f) => setFiles([...files, ...f])} />
          </div>
        </section>
        <section className="panel">
          <h2>{t.add.when}</h2>
          <p className="muted">{t.add.whenHelp}</p>
          <div className="choice">
            <Segments<When> label={t.add.whenLabel} value={when} choose={setWhen}
              options={[["today", t.add.today], ["yesterday", t.add.yesterday], ["other", t.add.anotherDay], ["unknown", t.add.unknown]]} />
            {when === "other" ? <Field type="date" label={t.add.arrivalLabel} max={today} value={other} onChange={(e) => setOther(e.target.value)} /> : null}
            {when === "unknown" ? <p className="small muted">{t.add.unknownHelp}</p> : null}
          </div>
          <label className="check">
            <input type="checkbox" checked={envelope} onChange={(e) => setEnvelope(e.target.checked)} />
            <span>{t.add.envelope}</span>
          </label>
          {envelope ? <Field type="date" label={t.add.envelopeDate} max={today} value={served} onChange={(e) => setServed(e.target.value)} /> : null}
        </section>
        <section className="panel">
          <h2>{t.add.language}</h2>
          <Segments<Lang> label={t.add.languageLabel} value={language} choose={setLanguage} options={LANGS.map((l) => [l, t.languages[l]])} />
        </section>
        <div>
          <button className="main big" type="submit" disabled={!files.length || busy}>
            {busy ? t.add.adding : t.add.submit}
          </button>
        </div>
      </form>
    </>
  );
}

function Picker({ text, main, take, ...input }: { text: string; main: boolean; take: (files: File[]) => void; accept: string; multiple?: boolean; capture?: boolean }) {
  return (
    <label className={`button big${main ? " main" : ""}`}>
      <input type="file" className="hidden" accept={input.accept} multiple={input.multiple} capture={input.capture ? "environment" : undefined}
        onChange={(e) => { take([...(e.target.files ?? [])]); e.target.value = ""; }} />
      {text}
    </label>
  );
}

function Pages({ files, remove }: { files: File[]; remove: (index: number) => void }) {
  const { t } = useWords();
  const urls = useMemo(() => files.map((f) => (f.type.startsWith("image/") && typeof URL.createObjectURL === "function" ? URL.createObjectURL(f) : null)), [files]);
  useEffect(() => () => urls.forEach((u) => u && URL.revokeObjectURL(u)), [urls]);
  if (!files.length) return null;
  return (
    <ol className="pages">
      {files.map((f, i) => (
        <li key={`${i}-${f.name}`}>
          {urls[i] ? <img src={urls[i]!} alt={t.add.page(i + 1)} /> : <span className="file">{f.name}</span>}
          <button type="button" aria-label={t.add.remove(i + 1)} onClick={() => remove(i)}>{t.add.removeShort}</button>
        </li>
      ))}
    </ol>
  );
}
