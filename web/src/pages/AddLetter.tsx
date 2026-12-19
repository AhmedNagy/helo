// Adding a letter: the pages, when it arrived, its language, who it is for. Nothing about the date is chosen beforehand
// (R33): a wrong "today" would make a deadline too late. Without an answer Helo uses the earliest date and asks (rule 5).
// With ?replaces=ID it takes new photos of a letter that was too poor to read (R4).
import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { api, ApiError } from "../api";
import { LANGS, useWords, type Lang } from "../i18n";
import { addDays, isoToday } from "../logic";
import { useLetter, usePeople } from "../queries";
import { Field, Notice, Segments, problem, useTitle, useToast } from "../ui";

type When = "today" | "yesterday" | "other" | "unknown";
const ACCEPT = ".pdf,.jpg,.jpeg,.png,.heic,.tif,.tiff,.eml,image/*,application/pdf,message/rfc822";

export function AddLetter() {
  const { t } = useWords();
  const [params] = useSearchParams();
  const replaces = params.get("replaces");
  const earlier = useLetter(replaces ?? "", Boolean(replaces)).data;
  // A new photo of the same letter: its answers so far, which the person can still change.
  return replaces && !earlier ? <p className="muted">{t.loading}</p> : <Form key={earlier?.id ?? "new"} earlier={earlier} />;
}

function Form({ earlier }: { earlier?: { id: string; language: Lang; arrival_date: string | null; served_date: string | null; concerns: string | null } }) {
  const { t } = useWords();
  const toast = useToast();
  const navigate = useNavigate();
  const client = useQueryClient();
  const people = usePeople().data ?? [];
  const today = isoToday();
  const [files, setFiles] = useState<File[]>([]);
  const [when, setWhen] = useState<When | null>(earlier ? (earlier.arrival_date ? "other" : "unknown") : null);
  const [other, setOther] = useState(earlier?.arrival_date ?? "");
  const [envelope, setEnvelope] = useState(Boolean(earlier?.served_date));
  const [served, setServed] = useState(earlier?.served_date ?? "");
  const [language, setLanguage] = useState<Lang>(earlier?.language ?? "de");
  const [concerns, setConcerns] = useState(earlier?.concerns ?? "");
  const [sent, setSent] = useState<number | null>(null);
  useTitle(earlier ? t.add.replaceTitle : t.add.title);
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
    form.append("concerns", concerns);
    if (earlier) form.append("replaces", earlier.id);
    setSent(0);
    try {
      const { id } = await api.add(form, setSent);
      await client.invalidateQueries({ queryKey: ["overview"] });
      navigate(`/letters/${id}`, { replace: Boolean(earlier) });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409 && typeof error.body.id === "string") {
        toast(t.add.already);
        navigate(`/letters/${error.body.id}`);
      } else toast(problem(error, t));
    } finally {
      setSent(null);
    }
  }

  const move = (from: number, to: number) => {
    const next = [...files];
    const [file] = next.splice(from, 1);
    next.splice(to, 0, file!);
    setFiles(next);
  };

  return (
    <>
      <Link className="back" to={earlier ? `/letters/${earlier.id}` : "/"}>{earlier ? t.view.backToText : t.myLetters}</Link>
      <h1>{earlier ? t.add.replaceTitle : t.add.title}</h1>
      {earlier ? <Notice tone="check"><p>{t.add.replaceNote}</p></Notice> : null}
      <form onSubmit={submit} className="block">
        <section className="panel">
          <h2>{t.add.pages}</h2>
          <p className="muted">{t.add.pagesHelp}</p>
          {camera ? null : <p className="small muted">{t.add.emailHint}</p>}
          <Pages files={files} remove={(i) => setFiles(files.filter((_, j) => j !== i))} move={move} />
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
        {people.length ? (
          <section className="panel">
            <h2>{t.add.who}</h2>
            <Segments<string> label={t.add.whoLabel} value={concerns} choose={setConcerns}
              options={[["", t.add.everybody], ...people.map((p): [string, string] => [p.id, p.name])]} />
          </section>
        ) : null}
        <div className="block">
          <div>
            <button className="main big" type="submit" disabled={!files.length || sent !== null}>
              {sent !== null ? t.add.adding : earlier ? t.add.replaceTitle : t.add.submit}
            </button>
          </div>
          {sent !== null ? (
            <div className="sending" role="status">
              <progress max={1} value={sent} aria-label={t.add.sending(Math.round(sent * 100))} />
              <span className="small muted">{t.add.sending(Math.round(sent * 100))}</span>
            </div>
          ) : null}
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

/** The pages in the order they will be read (R2). Each can move or go. */
function Pages({ files, remove, move }: { files: File[]; remove: (index: number) => void; move: (from: number, to: number) => void }) {
  const { t } = useWords();
  const urls = useMemo(() => files.map((f) => (f.type.startsWith("image/") && typeof URL.createObjectURL === "function" ? URL.createObjectURL(f) : null)), [files]);
  useEffect(() => () => urls.forEach((u) => u && URL.revokeObjectURL(u)), [urls]);
  if (!files.length) return null;
  return (
    <ol className="pages">
      {files.map((f, i) => (
        <li key={`${i}-${f.name}-${f.size}`}>
          <span className="number small muted">{t.add.page(i + 1)}</span>
          {urls[i] ? <img src={urls[i]!} alt={t.add.page(i + 1)} /> : <span className="file">{f.name}</span>}
          <div className="row tools">
            {files.length > 1 ? (
              <>
                <button type="button" disabled={i === 0} aria-label={t.add.moveEarlier(i + 1)} onClick={() => move(i, i - 1)}>{t.add.earlier}</button>
                <button type="button" disabled={i === files.length - 1} aria-label={t.add.moveLater(i + 1)} onClick={() => move(i, i + 1)}>{t.add.later}</button>
              </>
            ) : null}
            <button type="button" aria-label={t.add.remove(i + 1)} onClick={() => remove(i)}>{t.add.removeShort}</button>
          </div>
        </li>
      ))}
    </ol>
  );
}
