import { api, guard, h, LANGUAGE, plural, select, toast } from "./ui.js";
import { overview } from "./overview.js";
import { documents } from "./documents.js";
import { documentView } from "./document.js";
import { results } from "./results.js";
import { how } from "./how.js";

const main = document.getElementById("main");
const pages = [["", "Overview"], ["documents", "Documents"], ["results", "Results"], ["how", "How it works"]];
export const app = { state: null, refresh, reader: () => app.state?.reader };

const remembered = () => { try { return localStorage.getItem("reader"); } catch { return null; } };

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
        ? select(s.readers.map((r) => [r.id, r.name + (r.local ? "" : ", outside service")]), s.reader,
            { onchange: guard(async (e) => { try { localStorage.setItem("reader", e.target.value); } catch { /* not remembered */ } await refresh(); }) })
        : h("strong", {}, "none available")));
}

function progress() {
  const { jobs } = app.state, box = document.getElementById("progress");
  if (!jobs.length) return box.replaceChildren();
  const now = jobs.find((j) => j.state === "reading"), waiting = jobs.filter((j) => j.state === "waiting").length;
  const title = now && app.state.documents.find((d) => d.id === now.document)?.title;
  box.replaceChildren(
    h("span", {}, now ? h("strong", {}, `Reading ${title || now.document}. `) : null, now?.step ?? "", waiting ? ` · ${plural(waiting, "more document")} waiting` : ""),
    waiting ? h("button", { onclick: guard(async () => { await api("/read/stop", { method: "POST" }); await refresh(); }) }, "Stop after this one") : null);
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
  const { started } = await api("/read", { method: "POST", body: { ids, reader: app.state.reader } });
  toast(started === 1 ? "Reading started. You can leave this page." : `Reading ${started} documents, one after another. You can leave this page.`);
  await refresh();
}

/** Why a document cannot be read with the chosen model, or null. */
export function cannotRead(d) {
  const reader = app.state.readers.find((r) => r.id === app.state.reader);
  if (!reader) return "No model is available.";
  if (d.state === "locked") return "Kept aside for the final test.";
  if (!reader.local && !d.invented && !d.redacted) return "Real documents may only be read by a model on your own computer.";
  if (!reader.languages.includes(d.language)) return `This model cannot read ${LANGUAGE[d.language]}.`;
  return null;
}

addEventListener("hashchange", guard(async () => { await load(); await show(); }));
guard(async () => { await load(); await show(); tick(); })();
