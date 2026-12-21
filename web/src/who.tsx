// Whose letters are shown (R6): one person's together with those for the whole household, which concern everybody.
import { useSearchParams } from "react-router";
import { useWords } from "./i18n";
import { usePeople } from "./queries";
import type { Person } from "./types";
import { Segments } from "./ui";

export interface Who {
  people: Person[];
  /** The person chosen in the address, or "" for everybody. */
  id: string;
  choose: (id: string) => void;
  shows: (letter: { concerns: string | null }) => boolean;
}

export function useWho(): Who {
  const people = usePeople().data ?? [];
  const [params, setParams] = useSearchParams();
  const wanted = params.get("for") ?? "";
  const id = people.some((p) => p.id === wanted) ? wanted : "";
  return {
    people, id,
    choose: (value) => {
      const next = new URLSearchParams(params);
      if (value) next.set("for", value); else next.delete("for");
      setParams(next, { replace: true });
    },
    shows: (letter) => !id || letter.concerns === id || !letter.concerns,
  };
}

/** Whose letter it is: a name with a colour that is the same on every screen. */
export function PersonTag({ who, id }: { who: Who; id: string | null }) {
  const i = who.people.findIndex((p) => p.id === id);
  const person = who.people[i];
  if (!person) return null;
  return <span className="person"><span className={`initial c${i % 5}`} aria-hidden="true">{[...person.name][0]?.toLocaleUpperCase()}</span><bdi>{person.name}</bdi></span>;
}

export function WhoFilter({ who }: { who: Who }) {
  const { t } = useWords();
  if (!who.people.length) return null;
  return (
    <Segments<string> label={t.home.showFor} value={who.id} choose={who.choose}
      options={[["", t.home.everybody], ...who.people.map((p): [string, string] => [p.id, p.name])]} />
  );
}
