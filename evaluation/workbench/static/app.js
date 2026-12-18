import { api, check, guard, h, LANGUAGE, plural, select, toast } from "./ui.js";
import { overview } from "./overview.js";
import { documents } from "./documents.js";
import { documentView } from "./document.js";
import { results } from "./results.js";
import { how } from "./how.js";

const main = document.getElementById("main");
const pages = [["", "Overview"], ["documents", "Documents"], ["results", "Results"], ["how", "How it works"]];
export const app = { state: null, refresh, reader: () => app.state?.reader };

// Only a choice that differs from Helo's usual model is remembered, so that a new usual model reaches everybody.
const remembered = () => { try { return localStorage.getItem("other_reader"); } catch { return null; } };
const remember = (id) => { try { id === app.state.default_reader ? localStorage.removeItem("other_reader") : localStorage.setItem("other_reader", id); } catch { /* not remembered */ } };

/** Languages to explain letters in. English only, unless chosen otherwise on this device. */
export function explainIn() {
  try {
    const kept = JSON.parse(localStorage.getItem("explain_in"));
    const known = Object.keys(LANGUAGE).filter((l) => kept.includes(l));
    if (known.length) return known;
  } catch { /* nothing chosen yet */ }
  return ["en"];
}

function explainChoice() {
  const names = h("strong", {}), show = () => (names.textContent = explainIn().map((l) => LANGUAGE[l]).join(", "));
  show();
  return h("details", { class: "menu" }, h("summary", {}, "Explain in ", names),
    h("div", { class: "panel" }, Object.entries(LANGUAGE).map(([l, name]) => check(name, explainIn().includes(l), { onchange: (e) => {
      const chosen = explainIn().filter((x) => x !== l).concat(e.target.checked ? l : []);
      if (!chosen.length) { e.target.checked = true; return toast("Keep at least one language."); }
      try { localStorage.setItem("explain_in", JSON.stringify(chosen)); } catch { e.target.checked = !e.target.checked; return toast("This browser does not keep settings."); }
      show();
    } })), h("p", { class: "small muted" }, "Used the next time a letter is read. Each language takes extra time.")));
}
addEventListener("click", (e) => { for (const menu of document.querySelectorAll("details.menu[open]")) if (!menu.contains(e.target)) menu.open = false; });

async function load() {
  const wanted = remembered();
  app.state = await api("/state" + (wanted ? `?reader=${encodeURIComponent(wanted)}` : ""));
}

function header(current) {
  const s = app.state;
  document.getElementById("top").replaceChildren(
    h("a", { class: "brand", href: "#/" }, h("img", { src: "icon.svg", alt: "" }), "Helo workbench"),
    h("nav", { "aria-label": "Main" }, pages.map(([path, name]) => h("a", { href: "#/" + path, "aria-current": path === current ? "page" : null }, name))),
    h("label", { class: "reader" }, "Model",
      s.readers.length
        ? select([...(s.reader ? [] : [["", "Choose a model"]]), ...s.readers.map((r) => [r.id, r.name + (r.id === s.default_reader ? ", used by Helo" : r.local ? "" : ", outside service")])], s.reader ?? "",
            { onchange: guard(async (e) => { if (!e.target.value) return; remember(e.target.value); await refresh(); }) })
        : h("strong", {}, "none available")),
    explainChoice(), h("a", { href: "/letters.html", class: "small" }, "Simple page: My letters"));
}

function progress() {
  const { jobs } = app.state, box = document.getElementById("progress");
  if (!jobs.length) return box.replaceChildren();
  const now = jobs.find((j) => j.state === "reading"), waiting = jobs.filter((j) => j.state === "waiting").length;
  const title = now && app.state.documents.find((d) => d.id === now.document)?.title;
  box.replaceChildren(...[
    h("span", {}, now ? h("strong", {}, `${now.detail ? "Explaining" : "Reading"} ${title || now.document}. `) : null, now?.step ?? "", waiting ? ` · ${plural(waiting, "more document")} waiting` : ""),
    waiting ? h("button", { onclick: guard(async () => { await api("/read/stop", { method: "POST" }); await refresh(); }) }, "Stop after this one") : null].filter(Boolean));
}

async function show(keepPlace = false) {
  const [page = "", id] = location.hash.replace(/^#\/?/, "").split("/");
  header(page === "document" ? "documents" : page);
  progress();
  const view = { "": overview, documents, document: documentView, results, how }[page] ?? overview;
  const place = scrollY;
  const content = await view(app, id);
  main.classList.toggle("wide", page === "document");
  main.replaceChildren(...[content].flat().filter(Boolean));
  document.title = (main.querySelector("h1")?.textContent ?? "Helo") + " · Helo workbench";
  scrollTo({ top: keepPlace ? place : 0, behavior: "instant" });
  if (!keepPlace) { main.focus({ preventScroll: true }); }
}

export async function refresh() { await load(); await show(true); }

// While something is being read: update the bar, and the page only when a result arrives and nobody is typing.
async function tick() {
  try {
    if (app.state?.jobs.length) {
      const before = app.state.jobs.map((j) => j.id).join();
      await load();
      progress();
      const typing = main.querySelector("form") || document.querySelector("dialog[open]");
      if (before !== app.state.jobs.map((j) => j.id).join() && !typing) await show(true);
    }
  } catch (e) { toast(e.message); }
  setTimeout(tick, 1200);
}

export async function startReading(ids) {
  const { started } = await api("/read", { method: "POST", body: { ids, reader: app.state.reader, explain_in: explainIn() } });
  toast(started === 1 ? "Reading started. You can leave this page." : `Reading ${started} documents, one after another. You can leave this page.`);
  await refresh();
}

/** Why a document cannot be read with the chosen model, or null. */
export function cannotRead(d) {
  const reader = app.state.readers.find((r) => r.id === app.state.reader);
  if (!reader) return "Helo's usual model is not available. Choose another one at the top, or see “How it works”.";
  if (d.state === "locked") return "Kept aside for the final test.";
  if (!reader.local && !d.invented && !d.redacted) return "Real documents may only be read by a model on your own computer.";
  if (!reader.languages.includes(d.language)) return `This model cannot read ${LANGUAGE[d.language]}.`;
  return null;
}

addEventListener("hashchange", guard(async () => { await load(); await show(); }));
guard(async () => { await load(); await show(); tick(); })();
