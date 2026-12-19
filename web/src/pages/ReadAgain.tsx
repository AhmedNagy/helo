// After Helo improves: read the open letters that an older Helo read, in one go. An answer stays where Helo reads the same date again.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api";
import { useWords } from "../i18n";
import { useAction, useToast } from "../ui";

export function ReadAgain() {
  const { t } = useWords();
  const toast = useToast();
  const client = useQueryClient();
  const { run, busy } = useAction();
  const old = useQuery({ queryKey: ["read-again"], queryFn: api.oldReadings }).data;
  if (!old?.letters) return null;
  return (
    <section className="panel" aria-labelledby="better">
      <h2 id="better">{t.better.title}</h2>
      <p>{t.better.text(old.letters)}</p>
      <div>
        <button className="main" disabled={busy} onClick={() => run(async () => {
          const { queued } = await api.readOldAgain();
          toast(t.better.queued(queued));
          await Promise.all([client.invalidateQueries({ queryKey: ["read-again"] }), client.invalidateQueries({ queryKey: ["overview"] })]);
        })}>{t.better.button}</button>
      </div>
    </section>
  );
}
