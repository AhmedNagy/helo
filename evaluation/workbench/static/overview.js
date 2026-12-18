import { api, day, daysLeft, guard, h, LANGUAGE, mark, plural } from "./ui.js";
import { startReading, cannotRead } from "./app.js";

export const privateSetup = (app, big = false) => h("div", { class: "notice check" },
  h("strong", {}, "Set up a place for real documents"),
  h("p", {}, "Real letters stay in a folder outside the project, so they can never be published with the code. Helo creates it at ", h("code", {}, app.state.private_default),
    ". It should not be synced to a cloud or opened by AI coding tools."),
  h("div", {}, h("button", { class: big ? "main" : "", onclick: guard(async () => { await api("/private-folder", { method: "POST" }); await app.refresh(); }) }, "Create the private folder")));

export async function overview(app) {
  const s = app.state, c = s.collection;
  const real = s.documents.filter((d) => !d.sample && d.set !== "household");
  const read = (set) => real.filter((d) => d.set === set && d.state === "read").length;
  const ready = c.total >= c.target && c.labelled >= c.total;
  const now = !ready ? (c.total >= c.target ? 1 : 0) : !s.final_opened ? 2 : 3;
  const step = (i, name, n, of, text) => h("li", { class: i === now ? "now" : "", "aria-current": i === now ? "step" : null },
    h("h3", {}, `${i + 1}. ${name}`),
    of != null && h("div", { class: "count num" }, n, h("small", {}, ` of ${of}`)),
    of != null && h("div", { class: "bar" }, h("i", { style: { "--part": Math.min(100, (100 * n) / Math.max(of, 1)) } })),
    h("p", { class: "small muted" }, text));

  const needs = [];
  const add = (list, title, why) => list.length && needs.push(h("li", {},
    h("div", {}, h("strong", {}, title(list.length)), h("div", { class: "small muted" }, why)),
    h("a", { class: "button", href: list.length === 1 ? `#/document/${list[0].id}` : "#/documents" }, list.length === 1 ? "Open" : "Show")));
  add(real.filter((d) => !d.has_answers), (n) => `${plural(n, "document")} without answers`, "Write down what the letter says before Helo reads it.");
  add(s.documents.filter((d) => d.result?.verdict === "wrong"), (n) => `${plural(n, "document")} read wrongly`, "A critical deadline was missed, or a wrong one was shown as certain.");
  add(s.documents.filter((d) => d.result?.warnings), (n) => `${plural(n, "document")} with suspicious signs`, "Helo points them out. It does not decide whether a letter is genuine.");
  add(s.documents.filter((d) => d.result?.needs_confirmation && d.result?.verdict !== "wrong" && !d.result.error), (n) => `${plural(n, "document")} with uncertain details`, "Helo is not sure and asks you to check.");
  add(s.documents.filter((d) => d.state === "failed"), (n) => `${plural(n, "document")} could not be read`, "Open one to see the reason.");

  const today = new Date().toLocaleDateString("sv");
  const readDocs = s.documents.filter((d) => d.state === "read");
  const due = readDocs.flatMap((d) => d.result.deadlines.filter((x) => x.date && x.date >= today).map((x) => ({ ...x, d })))
    .sort((a, b) => a.date.localeCompare(b.date));
  const unread = s.documents.filter((d) => d.sample && d.state === "ready" && !cannotRead(d));

  return [
    h("div", { class: "head" }, h("div", {},
      h("h1", {}, "Can Helo read our letters reliably enough?"),
      h("p", { class: "muted" }, "That is the only question of Phase 1. The app for families is built only if every target is met."))),
    h("ol", { class: "steps" },
      step(0, "Collect letters", c.total, c.target, "Real letters in German, English and Arabic"),
      step(1, "Write answers", c.labelled, c.total || c.target, "What each letter really says, written by a person"),
      step(2, "Improve", read("development"), c.development_target, "Read the development letters, find mistakes, fix them"),
      step(3, "Final test", read("final"), c.final_target, "Letters Helo has never seen. Counted once"),
      step(4, "Decide", null, null, "All targets met: build the first version. If not: find out why, or stop")),
    !s.private_ready && privateSetup(app, true),
    h("div", { class: "columns" },
      h("section", { class: "panel" }, h("h2", {}, "Needs you"),
        needs.length ? h("ul", { class: "list" }, needs) : h("p", { class: "muted" }, s.documents.some((d) => d.result) ? "Nothing to check in the documents read so far." : "Nothing yet. Start by letting Helo read the invented samples."),
        unread.length ? h("div", {}, h("button", { class: "main", onclick: guard(() => startReading(unread.map((d) => d.id))) }, `Read ${plural(unread.length, "invented sample")}`)) : null),
      h("section", { class: "panel" }, h("h2", {}, "Deadlines Helo found"),
        due.length ? h("ul", { class: "list" }, due.slice(0, 8).map((x) => h("li", {},
          h("div", {}, h("strong", { class: "num" }, day(x.date)), h("span", { class: "muted" }, ` · ${daysLeft(x.date)}`),
            h("div", { class: "small" }, h("a", { href: `#/document/${x.d.id}` }, x.d.title || x.d.id), ` · ${s.words.actions[x.action]}`)),
          x.d.result.warnings ? mark("check", "Suspicious letter") : x.certain ? mark("good", "Checks passed") : mark("check", "Please check")))) : h("p", { class: "muted" }, "No upcoming dates in the documents read so far."),
        h("p", { class: "small muted" }, `Based on the ${plural(readDocs.length, "document")} Helo has read`, readDocs.some((d) => d.sample) ? ", including invented samples" : "",
          ". Letters that are not here are not counted, and Helo can miss something."))),
    h("section", { class: "panel" }, h("h2", {}, "Your collection"),
      h("p", { class: "muted" }, "The final result only means something if the letters are varied: old and new post, several pages, poor photos, handwriting."),
      h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["What", "So far", "Goal"].map((t) => h("th", {}, t)))),
        h("tbody", {}, [
          ...Object.entries(c.languages).map(([l, v]) => [LANGUAGE[l], v.count, v.target]),
          ["With a critical deadline", c.critical, `at least ${c.critical_target}`],
          ["Fake or suspicious", c.extra.suspicious.count, c.extra.suspicious.target],
          ["Needs help from a professional", c.extra.needs_professional.count, c.extra.needs_professional.target],
        ].map(([a, b, g]) => h("tr", {}, h("td", {}, a), h("td", { class: "num" }, b), h("td", { class: "num" }, g))))))),
  ];
}
