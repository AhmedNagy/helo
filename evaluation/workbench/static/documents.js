import { api, day, field, guard, h, LANGUAGE, mark, plural, segments, select, tag, check, toast } from "./ui.js";
import { cannotRead, startReading } from "./app.js";
import { privateSetup } from "./overview.js";

const filter = { who: "all", language: "", state: "", text: "" };

export function status(d) {
  if (d.state === "reading") return mark("off", "Being read");
  if (d.state === "answers" && !d.result) return mark("check", "Answers missing");
  if (d.state === "locked") return d.has_answers ? mark("off", "Kept for final test") : mark("check", "Kept for final test, answers missing");
  if (d.state === "ready") return mark("off", "Ready to read");
  if (d.state === "failed" || d.result?.error) return mark("bad", "Could not be read");
  if (d.result.warnings) return mark("check", "Suspicious letter");
  return d.result.needs_confirmation ? mark("check", "Please check") : mark("good", "Read, checks passed");
}

const VERDICT = { right: ["good", "Matches"], check: ["check", "Small mistake"], wrong: ["bad", "Deadline wrong"] };

export const SETS = [["development", "Read now, to test and improve Helo"], ["final", "Keep closed for the final test"]];
export const demoNotice = () => h("div", { class: "notice check" }, h("p", {}, h("strong", {}, "This is the demo. "), "Letters you add here are deleted when it stops. To keep them, stop it and start ", h("code", {}, "uv run helo-eval workbench"), "."));
const STATES = [["", "Any status"], ["answers", "Answers missing"], ["ready", "Ready to read"], ["check", "Please check"], ["wrong", "Read wrongly"], ["failed", "Could not be read"], ["locked", "Kept for final test"]];

const matches = (d) =>
  (filter.who === "all" || (filter.who === "samples") === d.sample) && (!filter.language || d.language === filter.language) &&
  (!filter.state || d.state === filter.state || (filter.state === "check" && d.result?.needs_confirmation && !d.result.error) || (filter.state === "answers" && !d.has_answers) || (filter.state === "wrong" && d.result?.verdict === "wrong")) &&
  (!filter.text || [d.id, d.title, d.result?.sender].join(" ").toLowerCase().includes(filter.text.toLowerCase()));

export async function documents(app) {
  const s = app.state;
  const body = h("div");
  const draw = () => {
    const shown = s.documents.filter(matches);
    const next = shown.filter((d) => ["ready", "read", "failed"].includes(d.state) && !cannotRead(d));
    const fresh = next.filter((d) => d.state === "ready");
    const target = fresh.length ? fresh : next;
    button.replaceChildren(fresh.length ? `Read ${plural(fresh.length, "new document")}` : `Read ${plural(next.length, "document")} again`);
    button.disabled = !target.length;
    button.onclick = guard(() => startReading(target.map((d) => d.id)));
    count.textContent = shown.length === s.documents.length ? plural(shown.length, "document") : `${shown.length} of ${plural(s.documents.length, "document")}`;
    body.replaceChildren(shown.length ? table(s, shown) : h("div", { class: "panel empty" }, h("h2", {}, "No document matches"), h("p", { class: "muted" }, "Change the filters above, or add a document.")));
  };
  const set = (key) => (value) => { filter[key] = value; draw(); };
  const button = h("button"), count = h("span", { class: "muted small" });
  const who = h("div");
  const drawWho = () => who.replaceChildren(segments([["all", "All"], ["real", "My documents"], ["samples", "Invented samples"]], filter.who, (v) => { set("who")(v); drawWho(); }, "Whose documents"));
  drawWho();
  const out = [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "Documents"), h("p", { class: "muted" }, "Open one to see the letter beside what Helo understood.")),
      h("div", { class: "row" }, button, h("button", { class: "main", onclick: () => addDialog(app) }, "Add document"))),
    s.demo ? demoNotice() : null,
    h("div", { class: "row" }, who,
      select([["", "Any language"], ...Object.entries(LANGUAGE)], filter.language, { "aria-label": "Language", onchange: (e) => set("language")(e.target.value) }),
      select(STATES, filter.state, { "aria-label": "Status", onchange: (e) => set("state")(e.target.value) }),
      h("input", { type: "search", placeholder: "Search title or sender", "aria-label": "Search title or sender", value: filter.text, oninput: (e) => set("text")(e.target.value) }), count),
    body,
  ];
  draw();
  return out;
}

function table(s, list) {
  const soonest = (d) => [...(d.result?.deadlines ?? [])].filter((x) => x.date).sort((a, b) => a.date.localeCompare(b.date))[0];
  return h("div", { class: "table scroll" }, h("table", { class: "docs" },
    h("thead", {}, h("tr", {}, ["Document", "Language", "Status", "Kind of letter", "First deadline", "Compared with answers"].map((t) => h("th", {}, t)))),
    h("tbody", {}, list.map((d) => {
      const x = soonest(d), v = d.state === "read" && VERDICT[d.result.verdict];
      return h("tr", { onclick: (e) => { if (!e.target.closest("a") && !getSelection().toString()) location.hash = `#/document/${d.id}`; } },
        h("td", {}, h("a", { href: `#/document/${d.id}` }, d.title || d.id),
          h("div", { class: "row small muted", style: { gap: "6px" } }, d.id, d.invented && tag("Invented"), d.set === "final" && tag("Final test"), d.set === "household" && tag("My letters"))),
        h("td", {}, LANGUAGE[d.language]), h("td", {}, status(d)),
        h("td", {}, d.result?.type ? s.words.types[d.result.type].replace(/ \(.*/, "") : h("span", { class: "muted" }, "–")),
        h("td", { class: "num", style: { "white-space": "nowrap" } }, x ? [day(x.date), h("div", { class: "small muted" }, x.certain ? "" : "uncertain")] : h("span", { class: "muted" }, d.state === "read" ? "None found" : "–")),
        h("td", {}, v ? mark(...v) : h("span", { class: "muted" }, "–")));
    }))));
}

function addDialog(app) {
  const s = app.state;
  let files = [];
  const close = () => { box.close(); box.remove(); };
  if (!s.private_ready) {
    const box2 = h("dialog", { "aria-label": "Add document" }, h("form", { onsubmit: (e) => e.preventDefault() }, h("h2", {}, "Add document"), privateSetup(app, true),
      h("button", { type: "button", onclick: () => { box2.close(); box2.remove(); } }, "Close")));
    document.body.append(box2);
    return box2.showModal();
  }
  const picker = h("input", { type: "file", multiple: true, accept: ".pdf,.jpg,.jpeg,.png,.heic,.tif,.tiff", "aria-label": "Files", onchange: () => take([...picker.files]) });
  const names = h("ol", { class: "small" });
  const take = (list) => {
    files = list.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    draw();
    save.disabled = !files.length;
  };
  const apart = () => files.length > 1 && separate.querySelector("input").checked;
  const draw = () => {
    names.replaceChildren(...files.map((f, i) => h("li", {}, files.length > 1 && !apart() ? `Page ${i + 1}: ` : "", f.name)));
    separate.hidden = files.length < 2;
    save.textContent = apart() ? `Add ${plural(files.length, "letter")}` : "Add document";
  };
  const drop = h("div", { class: "drop", ondragover: (e) => { e.preventDefault(); drop.classList.add("over"); }, ondragleave: () => drop.classList.remove("over"),
    ondrop: (e) => { e.preventDefault(); drop.classList.remove("over"); take([...e.dataTransfer.files]); } },
    h("strong", {}, "Drop a PDF or photos here"), h("span", { class: "small muted" }, "Several photos become one letter, in the order of their file names."), picker, names);
  const title = h("input", { placeholder: "For example: gas bill, winter" });
  const group = select(SETS, "development", { onchange: () => { chosen = true; } });
  let chosen = false;
  const language = select([["", "Choose"], ...Object.entries(LANGUAGE)], "", { required: true, onchange: () => {
    if (!chosen) group.value = s.collection.suggested_set?.[language.value] ?? "development";
  } });
  const arrived = h("input", { type: "date" }), served = h("input", { type: "date" });
  const invented = check("This letter is invented", false, {}, "It is counted separately.");
  const separate = check("Each file is a separate letter", false, { onchange: () => draw() }, "Otherwise the files become the pages of one letter. Each letter gets its file name as title; add the arrival dates with the answers.");
  separate.hidden = true;
  const save = h("button", { class: "main", disabled: true }, "Add document");
  const box = h("dialog", { "aria-label": "Add document", oncancel: () => box.remove() },
    h("form", { onsubmit: guard(async (e) => {
      e.preventDefault();
      save.disabled = true;
      const send = async (list, name) => {
        const form = new FormData();
        list.forEach((f) => form.append("files", f));
        // Several letters at once: unless a set was chosen, each one gets the set Helo suggests at that moment.
        for (const [k, el] of Object.entries({ title, language, set: group, arrival_date: arrived, served_date: served }))
          form.append(k, k === "title" && name ? (el.value ? `${el.value}, ${name}` : name) : k === "set" && name && !chosen ? "" : el.value);
        form.append("invented", invented.querySelector("input").checked);
        return (await api("/documents", { method: "POST", form })).id;
      };
      try {
        if (!apart()) {
          const id = await send(files);
          close();
          toast("Added. Next, write down what the letter says.");
          location.hash = `#/document/${id}`;
          return;
        }
        const added = [], failed = [];
        for (const [i, f] of files.entries()) {
          save.textContent = `Adding ${i + 1} of ${files.length}`;
          try { added.push(await send([f], f.name.replace(/\.[^.]+$/, ""))); } catch (e) { failed.push(`${f.name}: ${e.message}`); }
        }
        close();
        toast(failed.length ? `${plural(added.length, "letter")} added. Not added: ${failed.join(" ")}` : `${plural(added.length, "letter")} added. Next, write down what the first one says.`);
        if (added.length) location.hash = `#/document/${added[0]}`;
        else await app.refresh();
      } finally { save.disabled = false; draw(); }
    }) },
      h("h2", {}, "Add document"), s.demo ? demoNotice() : null, drop, field("Title", title, "Only for you, to find it again."),
      h("div", { class: "grid2" }, field("Language of the letter", language), field("Arrived on", arrived, "Many deadlines count from this day."),
        field("Date on the yellow envelope", served, "Only if it was formally delivered (Zustellung).")),
      separate, invented,
      field("What is it for?", group, "Helo suggests the first choice until 40 letters are collected, then the second. You can change it until the letter is read."),
      h("p", { class: "small muted" }, "The file is kept only on the computer that runs Helo."),
      h("div", { class: "row" }, save, h("button", { type: "button", onclick: close }, "Cancel"))));
  document.body.append(box);
  box.showModal();
}
