import { api, ask, guard, h, LANGUAGE, mark, plural, segments } from "./ui.js";

let group = null;
const NAMES = { samples: "Invented samples", development: "Development", final: "Final test" };
const ABOUT = {
  samples: "Invented letters are easier to read than real ones. A good score here proves only that the machinery works.",
  development: "Real letters used to find and fix mistakes. A good score here is encouraging, not proof.",
  final: "Real letters Helo has never seen. Only this result decides whether Phase 2 starts.",
};

export async function results(app) {
  const s = app.state;
  if (!s.reader) return [h("h1", {}, "Results"), h("p", {}, "No model is available. See “How it works”.")];
  const [all, models] = await Promise.all([api(`/scores?reader=${encodeURIComponent(s.reader)}`), api("/comparison")]);
  group ??= all.development.scored ? "development" : "samples";
  const g = all[group], reader = s.readers.find((r) => r.id === s.reader);
  return [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "Results"), h("p", { class: "muted" }, `How close ${reader.name} (${reader.version}) comes to the answers written by a person.`)),
      segments(Object.entries(NAMES), group, (v) => { group = v; app.refresh(); }, "Group of documents")),
    h("p", {}, ABOUT[group]),
    group === "final" && !s.final_opened ? finalTest(app) : null,
    compareModels(s, models[group]),
    ...Object.entries(g.languages).map(([l, m]) => language(s, l, m)),
    !Object.keys(g.languages).length && !(group === "final" && !s.final_opened) ? h("div", { class: "panel empty" }, h("h2", {}, "Nothing to score yet"),
      h("p", { class: "muted" }, `${plural(g.total, "document")} in this group, ${g.labelled} with answers. A score needs both the answers and a reading.`), h("a", { class: "button", href: "#/documents" }, "Go to documents")) : null,
    g.left_out ? h("div", { class: "notice check" }, h("p", {}, `${plural(g.left_out, "document")} left out, because the answers were written after Helo had read the letter.`)) : null,
    g.stale ? h("div", { class: "notice check" }, h("p", {}, "These results come from different versions of Helo. Read all documents again before comparing.")) : null,
  ];
}

const value = (m, k) => k === "wrong_certain" ? m[k].part : m[k].whole ? `${m[k].part} of ${m[k].whole}` : "–";

function compareModels(s, languages) {
  const rows = Object.entries(languages);
  if (new Set(rows.flatMap(([, models]) => models.map((m) => m.reader))).size < 2) return null;
  const cell = (m, k) => m.failed === m.documents ? h("td", { class: "num" }, "–") : h("td", { class: "num" }, m[k].met == null ? value(m, k) : mark(m[k].met ? "good" : "bad", value(m, k)));
  const versions = new Set(rows.flatMap(([, models]) => models.flatMap((m) => m.pipelines)));
  return h("section", { class: "panel" }, h("h2", {}, "Models side by side"),
    h("div", { class: "scroll" }, h("table", {},
      h("thead", {}, h("tr", {}, ["Letters", "Model", "Deadlines handled", "Wrong but certain", "Basic details", "Need confirmation", "Explanations", "Time per letter"].map((t) => h("th", {}, t)))),
      h("tbody", {}, rows.flatMap(([l, models]) => models.map((m, i) => h("tr", {},
        h("td", {}, i === 0 ? h("strong", {}, LANGUAGE[l]) : null, i === 0 ? h("div", { class: "small muted", style: { "white-space": "nowrap" } }, plural(Math.max(...models.map((x) => x.documents)), "letter")) : null),
        h("td", {}, m.name, m.failed ? h("div", { class: "small muted" }, m.failed === m.documents ? "Cannot read this language" : `${m.failed} could not be read`) : null,
          m.documents < Math.max(...models.map((x) => x.documents)) ? h("div", { class: "small muted" }, `Read only ${m.documents}`) : null),
        ...["critical", "wrong_certain", "details", "confirm", "explanations"].map((k) => cell(m, k)),
        h("td", { class: "num" }, m.failed === m.documents ? "–" : `${m.seconds} s`))))))),
    h("p", { class: "small muted" }, "A tick means the target is met. Explanations count only after a person has judged them."),
    versions.size > 1 ? h("div", { class: "notice check" }, h("p", {}, "Some of these results come from an older version of Helo. Read the letters again with each model before comparing.")) : null);
}

function language(s, l, m) {
  const goal = { critical: "all", wrong_certain: "0", details: "95%", confirm: "under 30%", explanations: "95%" };
  const percent = (k) => (m[k].whole ? ` (${Math.round((100 * m[k].part) / m[k].whole)}%)` : "");
  return h("section", { class: "panel" },
    h("div", { class: "head" }, h("h2", {}, LANGUAGE[l]), h("span", { class: "muted small" }, plural(m.documents, "document"), m.failed ? `, ${m.failed} could not be read` : "")),
    h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Measure", "Result", "Target", ""].map((t) => h("th", {}, t)))),
      h("tbody", {}, Object.entries(s.targets).map(([k, t]) => h("tr", {},
        h("td", {}, h("strong", {}, t.name), h("div", { class: "small muted" }, t.how, k === "critical" && m.critical.whole ? `. ${m.critical.certain} of ${m.critical.whole} were correct and certain` : "")),
        h("td", { class: "num" }, value(m, k) + percent(k)), h("td", { class: "num" }, goal[k]),
        h("td", {}, m[k].met == null ? mark("off", k === "explanations" ? "Not judged yet" : "Nothing to count") : m[k].met ? mark("good", "Met") : mark("bad", "Not met"))))))),
    m.could_still_miss ? h("p", { class: "small muted" }, `No critical deadline was missed, but ${plural(m.critical.whole, "deadline")} cannot prove much: the true miss rate could still be up to ${Math.round(100 * m.could_still_miss)}%.`) : null,
    l === "ar" ? h("p", { class: "small muted" }, "Arabic has a weaker promise. Its result decides what Helo offers for Arabic letters, not whether the project continues.") : null);
}

function finalTest(app) {
  const c = app.state.collection;
  return h("section", { class: "panel" }, h("h2", {}, "The final test has not been opened"),
    h("p", {}, "These letters stay unread while Helo is being improved. If you looked at their results and changed something, the score would mean nothing."),
    h("p", {}, `${c.final} of ${c.final_target} letters are kept aside so far. Open the test only when you have finished improving and the targets are agreed.`),
    h("div", {}, h("button", { disabled: !c.final, onclick: guard(async () => {
      if (await ask("Open the final test?", "Opening is recorded with today's date and cannot be undone. From then on these letters can be read, and results from later changes to Helo no longer count as a fresh test.", "Open the final test")) {
        await api("/final-test", { method: "POST" });
        await app.refresh();
      }
    }) }, "Open the final test")));
}
