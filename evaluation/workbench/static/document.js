import { api, ask, check, day, daysLeft, field, guard, h, LANGUAGE, mark, plural, segments, select, tag, toast } from "./ui.js";
import { cannotRead, startReading } from "./app.js";
import { SETS, status } from "./documents.js";

const memory = { id: null, tab: null, language: "en", depth: "brief" };
const FACTS = { type: "Kind of letter", sender: "From", recipient: "To", printed_date: "Date of letter", posted_date: "Posted", amount: "Amount", deadline: "Deadline text", notice_period: "Notice period", request: "Request", other_date: "Other date", choice: "Ticked", warning: "Warning" };

export async function documentView(app, id) {
  const s = app.state;
  const d = await api(`/documents/${id}?reader=${encodeURIComponent(s.reader ?? "")}`);
  if (memory.id !== id) Object.assign(memory, { id, tab: null });
  memory.tab ??= d.reading || d.label ? "understood" : "answers";

  const paper = h("section", { class: "paper", "aria-label": "The letter" }, d.page_error ? h("div", { class: "notice bad" }, d.page_error)
    : d.pages.map((p) => h("div", { class: "sheet", "data-page": p.number, style: { "aspect-ratio": `${p.width} / ${p.height}` } },
      h("img", { src: `/api/documents/${id}/pages/${p.number}`, alt: `Page ${p.number} of the letter`, width: p.width, height: p.height }))));

  const point = (fact) => {
    paper.querySelectorAll(".spot").forEach((e) => e.remove());
    if (!fact?.page) return;
    const sheet = paper.querySelector(`[data-page="${fact.page}"]`);
    if (!sheet) return;
    const spots = fact.boxes.map(([x, y, w, hh]) => h("div", { class: "spot", style: { left: `${x * 100 - 0.4}%`, top: `${y * 100 - 0.2}%`, width: `${w * 100 + 0.8}%`, height: `${hh * 100 + 0.4}%` } }));
    sheet.append(...spots);
    const top = sheet.offsetTop + fact.boxes[0][1] * sheet.offsetHeight - paper.clientHeight / 3;
    paper.scrollTo({ top, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };

  const body = h("div", { class: "side" });
  const tabs = h("div", { class: "tabs", role: "tablist" });
  const open = (tab) => {
    memory.tab = tab;
    tabs.replaceChildren(...[["understood", "What Helo understood"], ["answers", "Correct answers"], ["manage", "Manage"]].map(([k, t]) =>
      h("button", { role: "tab", "aria-selected": String(k === tab), onclick: () => open(k) }, t)));
    point(null);
    body.replaceChildren(...[{ understood, answers, manage }[tab](app, d, point)].flat(Infinity).filter(Boolean));
  };
  open(memory.tab);

  const why = cannotRead(d);
  return [
    h("div", { class: "head" },
      h("div", {}, h("a", { href: "#/documents", class: "small" }, "All documents"), h("h1", {}, d.title || d.id),
        h("div", { class: "row small muted" }, status(d), [d.id, LANGUAGE[d.language], d.arrival_date ? `arrived ${day(d.arrival_date)}` : "arrival date unknown"].join(" · "), d.invented && tag("Invented"), d.set === "final" && tag("Final test"), d.set === "household" && tag("My letters"))),
      h("div", { class: "row" }, why ? h("span", { class: "small muted" }, why) : null,
        d.state === "locked" ? unlock(app, d) : h("button", { class: d.reading ? "" : "main", disabled: !!why || d.state === "reading", title: why, onclick: guard(async () => {
          if (!d.label && !d.reading && !(await ask("Read before writing the answers?", "Once you have seen Helo's result, your answers are no longer independent. This letter will then be left out of the score.", "Read anyway"))) return;
          memory.tab = "understood";
          await startReading([id]);
        }) }, d.state === "reading" ? "Being read" : d.reading ? "Read again" : "Read this letter"))),
    h("div", { class: "reader-view" }, paper, h("div", { class: "side" }, tabs, body)),
  ];
}

const unlock = (app, d) => h("button", { class: "main", onclick: guard(async () => {
  await api(`/documents/${d.id}`, { method: "PATCH", body: { set: "development" } });
  toast("Unlocked. Now choose “Read this letter”.");
  await app.refresh();
}) }, "Unlock this letter");

// --- What Helo understood -------------------------------------------------------------------

function understood(app, d, point) {
  const r = d.reading, words = app.state.words;
  if (d.state === "locked") return h("div", { class: "panel" }, h("h2", {}, "Kept closed for the final test"),
    h("p", {}, "Nothing is wrong with this letter. Helo keeps some letters unread until the end, to see how well it reads letters it was never improved on."),
    h("p", {}, "Want to see the result now? Unlock it. Then it is used for testing and improving instead, and no longer counts in the final test."),
    h("div", {}, unlock(app, d)));
  if (!r) return h("div", { class: "panel" }, h("h2", {}, d.state === "reading" ? "Helo is reading this letter" : "Not read yet"), h("p", { class: "muted" }, d.state === "reading" ? "The result appears here by itself, after about a minute for a short letter." : d.label ? "The answers are ready. Let Helo read the letter and compare." : "Write the correct answers first, then let Helo read it."));
  if (r.error) return [h("div", { class: "notice bad" }, h("strong", {}, "Helo could not read this letter"), h("p", {}, r.error)), flow(r)];

  const warnings = r.facts.filter((f) => f.kind === "warning");
  const list = h("div", { class: "facts" });
  const choose = (f, row) => { list.querySelectorAll(".on").forEach((e) => e.classList.remove("on")); row?.classList.add("on"); point(f); };
  list.append(...r.facts.filter((f) => f.kind !== "warning").map((f) => {
    const value = f.kind === "type" ? words.types[f.value] : f.kind.endsWith("date") ? day(f.value) : f.kind === "deadline" ? words.actions[f.detail].replace(/ \(.*/, "") : f.value;
    const row = h("button", { class: "fact", type: "button", disabled: !f.page, onclick: () => choose(f, row) },
      h("span", { class: "muted" }, f.kind === "amount" ? words.amount_kinds[f.detail] ?? "Amount" : FACTS[f.kind]),
      h("span", {}, f.kind === "request" ? null : h("b", { dir: "auto" }, value ?? "Not found"),
        ["deadline", "request", "other_date", "choice", "notice_period"].includes(f.kind) ? h("span", { class: "quote", dir: "auto" }, ["other_date", "choice"].includes(f.kind) ? f.detail : f.source_text || f.value) : null),
      f.certain ? mark("good", f.page ? `Page ${f.page}${f.twice ? ", read twice" : ""}` : "Confirmed") : mark("check", "Please check"),
      f.reasons.length ? h("span", { class: "why small muted" }, f.reasons.join(" ")) : null);
    return row;
  }));

  return [
    r.old && h("div", { class: "notice" }, h("p", { class: "small" }, "This result comes from an older version of Helo. Read the letter again to update it.")),
    warnings.length ? h("div", { class: "notice bad" }, h("strong", {}, "Suspicious signs"), h("ul", {}, warnings.map((w) => h("li", {}, w.value, " ", w.page && h("button", { class: "plain small", onclick: () => choose(w) }, "Show in letter")))),
      h("p", { class: "small" }, "Helo cannot tell whether a letter is genuine. Contact the sender through an address you already know.")) : null,
    r.help_reasons.length ? h("div", { class: "notice check" }, h("strong", {}, "Get help from a person"), h("p", {}, r.help_reasons.join(" "), " An advice centre or a lawyer can help.")) : null,
    h("section", { class: "side", style: { gap: "12px" } }, h("h2", {}, "Deadlines"),
      r.deadlines.length ? r.deadlines.map((x) => due(app, d, r, x, choose)) : h("div", { class: "notice" }, h("p", {}, "Helo found no deadline in this letter. That does not mean that nothing is due.")),
      d.comparison?.deadlines.filter((x) => x.state === "missed").map((x) => h("div", { class: "notice bad" }, h("strong", {}, "Missed"), h("p", {}, `${words.actions[x.action]}: ${day(x.date)}, according to the correct answers.`)))),
    explanation(app, d, r, point),
    h("section", { class: "panel" }, h("h2", {}, "Details from the letter"), h("p", { class: "small muted" }, "Choose a detail to see where it stands in the letter."), list),
    d.comparison && h("section", { class: "panel" }, h("h2", {}, "Compared with the correct answers"), h("ul", { class: "list" },
      [...Object.entries(d.comparison.details).map(([k, ok]) => h("li", {}, { sender: "Sender", type: "Kind of letter", amounts: "Amounts" }[k], ok ? mark("good", "Correct") : mark("bad", "Different"))),
        ...d.comparison.deadlines.map((x) => h("li", {}, `${words.actions[x.action]}, ${day(x.date)}`, { correct: mark("good", "Correct"), uncertain: mark("check", "Marked uncertain"), missed: mark("bad", "Missed") }[x.state])),
        ...d.comparison.wrong_certain.map((x) => h("li", {}, `${words.actions[x.action]}, ${day(x.date)}`, mark("bad", "Wrong, but shown as certain")))])),
    flow(r),
  ];
}

function due(app, d, r, x, choose) {
  const rule = x.rule, fact = r.facts.find((f) => x.facts.includes(f.id));
  return h("article", { class: "due" + (x.certain ? "" : " open") },
    h("div", {},
      h("div", { class: "top" }, h("div", {}, h("div", {}, app.state.words.actions[x.action]), h("div", { class: "when num" }, x.date ? day(x.date, true) : "Date unclear"), x.date && h("div", { class: "muted small" }, daysLeft(x.date))),
        r.facts.some((f) => f.kind === "warning") ? mark("check", "Suspicious letter") : x.certain ? mark("good", "Checks passed") : mark("check", "Please check")),
      h("div", { class: "row" }, fact?.page ? h("button", { onclick: () => choose(fact) }, "Show in letter") : null),
      x.steps.length ? h("details", {}, h("summary", {}, "How this date was found"), h("ol", { class: "sum" }, x.steps.map((t) => h("li", {}, t))),
        rule && h("p", { class: "small muted", style: { "margin-top": "8px" } }, "Uses a legal rule that no lawyer has reviewed yet. ", h("a", { href: "#/how" }, "See the rules"))) : null),
    x.certain ? null : h("div", { class: "flag small" }, h("ul", {}, x.reasons.map((t) => h("li", {}, t)), x.questions.map((q) => h("li", {}, h("strong", {}, q))),
      x.possible.length > 1 ? h("li", {}, `Possible dates: ${x.possible.map((p) => day(p)).join(", ")}`) : null)));
}

// Older results do not say which pages were used, and could have skipped the end of a long letter.
function covered(x, pages) {
  if (!x) return pages > 1 ? h("div", { class: "notice check small" }, h("p", {}, "This explanation comes from an older version and may leave out later pages. Read the letter again.")) : null;
  if (x.left_out.length) return h("div", { class: "notice check small" }, h("p", {}, `This explanation does not cover page${x.left_out.length > 1 ? "s" : ""} ${x.left_out.join(", ")}. Please read ${x.left_out.length > 1 ? "them" : "it"} yourself.`));
  return x.pages.length > 1 ? h("p", { class: "small muted" }, `Based on all ${x.pages.length} pages${x.parts > 1 ? `, read in ${x.parts} parts. Less important points may be missing` : ""}.`) : null;
}

// What such a letter normally answers. The answers are points from below or lines of the letter, never new text.
function answered(x, l, show) {
  if (!x.questions?.length) return null;
  const points = x.sections.flatMap((s) => s.points), open = x.questions.filter((q) => q.state.startsWith("not")).length;
  const text = { lang: l, dir: l === "ar" ? "rtl" : "ltr" };
  const reply = {
    explained: (q) => q.points.map((i) => h("div", text, points[i].text, " ", show(points[i]), points[i].doubts.length ? [" ", mark("check", "Please check")] : null)),
    in_letter: (q) => [h("div", { class: "small muted" }, "Not explained below, but the letter says:"), ...q.quotes.map((p) => h("div", {}, h("span", { class: "quote", dir: "auto" }, p.source_text), " ", show(p)))],
    not_found: () => h("div", { class: "small" }, mark("check", "Not found"), " Helo did not find this. The letter may still say it."),
    not_checked: () => h("div", { class: "small" }, mark("check", "Not checked"), " Helo could not look this up in the whole letter."),
  };
  // Questions with the same answer stand together, so that it is shown once.
  const groups = new Map();
  for (const q of x.questions) {
    const key = q.state === "explained" ? q.points.join() : q.state === "in_letter" ? q.question : q.state;
    groups.set(key, [...(groups.get(key) ?? []), q]);
  }
  return h("section", { class: "topic asked" }, h("h3", {}, "What such a letter normally answers"),
    h("p", { class: "small muted" }, `Questions for: ${x.kind}. ${open ? `${open} of ${x.questions.length} without an answer.` : "All answered."}`),
    h("dl", {}, [...groups.values()].sort((a, b) => a[0].state.startsWith("not") - b[0].state.startsWith("not"))
      .map((qs) => h("div", {}, qs.map((q) => h("dt", {}, q.question)), h("dd", {}, reply[qs[0].state](qs[0]))))));
}

// Every point can be shown in the letter. What Helo left out is listed, so that a gap cannot be overlooked.
function detailed(app, d, r, l, point) {
  const kept = r.detailed?.[l], x = kept?.error ? null : kept, job = app.state.jobs.find((j) => j.document === d.id && j.detail === l);
  const write = h("button", { class: x ? "" : "main", disabled: !!job || d.state === "reading", onclick: guard(async () => {
    await api(`/documents/${d.id}/detail`, { method: "POST", body: { reader: app.state.reader, language: l } });
    toast("Helo is writing the detailed explanation. You can leave this page.");
    await app.refresh();
  }) }, job ? "Being written" : x ? "Write it again" : "Write the detailed explanation");
  if (!x) return [h("p", {}, "Goes through the whole letter: what is happening, every answer in a form, all payments, periods and conditions."),
    kept ? h("div", { class: "notice bad small" }, h("p", {}, kept.error)) : null,
    h("p", { class: "small muted" }, "With Qwen, one page takes about a minute and a half, and ten pages about five minutes. It appears here by itself."),
    app.state.reader === "apple" ? h("div", { class: "notice check small" }, h("p", {}, "The model built into this Mac is too small to do this well. Choose a larger one at the top, such as Qwen, and read the letter with it first.")) : null, h("div", {}, write)];
  const show = (p) => h("button", { class: "plain small", disabled: !p.page, onclick: () => point(p) }, p.page ? `Page ${p.page}` : "No place");
  const count = x.missed.length;
  return [
    x.overview && h("div", { class: "text", lang: l, dir: l === "ar" ? "rtl" : "ltr" }, h("p", {}, x.overview)),
    x.problems.length ? h("div", { class: "notice check small" }, h("ul", {}, x.problems.map((p) => h("li", {}, p)))) : null,
    h("div", { class: "text strong", lang: l, dir: l === "ar" ? "rtl" : "ltr" }, x.deadlines.map((t) => h("p", {}, t))),
    x.left_out.length ? h("div", { class: "notice check small" }, h("p", {}, `Helo could not explain everything on page ${x.left_out.join(", ")}. Please read it yourself.`)) : null,
    answered(x, l, show),
    x.questions?.length ? h("h3", {}, "Everything, point by point") : null,
    ...x.sections.map((s) => h("section", { class: "topic", lang: l, dir: l === "ar" ? "rtl" : "ltr" }, s.title && h("h3", {}, s.title),
      h("ul", {}, s.points.map((p) => h("li", {}, h("span", {}, p.text, " ", show(p)),
        p.doubts.length ? h("div", { class: "flag small", lang: "en", dir: "ltr" }, mark("check", "Please check"), " ", p.doubts.join(" ")) : null))))),
    count ? h("details", { open: count <= 6 }, h("summary", {}, `${plural(count, "line")} with an amount, date or tick that the explanation does not mention`),
      h("ul", { class: "left small" }, x.missed.map((m) => h("li", {}, h("span", { dir: "auto" }, m.text), " ", show(m)))))
      : h("p", { class: "small muted" }, "Every amount, date and tick that Helo found in the letter is mentioned above."),
    h("div", { class: "row small" }, write, h("span", { class: "muted" }, "Written by the model and checked line by line. Compare important points with the letter.")),
  ];
}

function explanation(app, d, r, point) {
  const box = h("div", { class: "text" }), choice = h("div", { class: "row" });
  const written = Object.entries(LANGUAGE).filter(([l]) => r.explanations[l]), others = Object.entries(LANGUAGE).filter(([l]) => !r.explanations[l]).map(([, name]) => name);
  if (!r.explanations[memory.language]) memory.language = written[0][0];
  const draw = () => {
    const l = memory.language, e = r.explanations[l], judged = r.judged?.[l];
    const deep = memory.depth === "detailed" && app.state.versions.detail;
    choice.replaceChildren(...[written.length > 1 && segments(written, l, (v) => { memory.language = v; draw(); }, "Language of the explanation"),
      app.state.versions.detail && segments([["brief", "Brief"], ["detailed", "Detailed"]], deep ? "detailed" : "brief", (v) => { memory.depth = v; draw(); }, "How much detail")].filter(Boolean));
    if (deep) return box.replaceChildren(...detailed(app, d, r, l, point).filter(Boolean));
    const set = (good) => guard(async () => {
      await api(`/documents/${d.id}/judge`, { method: "POST", body: { reading: r.name, language: l, good } });
      (r.judged ??= {})[l] = good;
      draw();
    });
    box.replaceChildren(...[
      h("div", { class: "text", lang: l, dir: l === "ar" ? "rtl" : "ltr" }, e.missing ? h("p", { class: "muted", dir: "ltr", lang: "en" }, e.missing) : [h("p", {}, e.summary), h("p", {}, e.request)], e.deadlines.map((t) => h("p", {}, t))),
      e.important ? h("div", {}, h("h3", {}, "What one needs to know"), e.important.points.length ? h("ul", { class: "points" }, e.important.points.map((p) => h("li", {}, h("span", { lang: l, dir: l === "ar" ? "rtl" : "ltr" }, p.text), " ",
        h("button", { class: "plain small", disabled: !p.page, onclick: () => point(p) }, `Page ${p.page}`), h("span", { class: "small muted" }, ` ${app.state.words.important?.[p.kind] ?? ""}`),
        p.doubts.length ? h("div", { class: "flag small" }, mark("check", "Please check"), " ", p.doubts.join(" ")) : null))) : h("p", { class: "muted" }, "No points found."),
        e.important.left_out.length ? h("p", { class: "small muted" }, `Page ${e.important.left_out.join(", ")} could not be searched for this.`) : null) : null,
      e.missing ? null : covered(r.explained, d.pages.length),
      e.problems?.length ? h("div", { class: "notice check small" }, h("ul", {}, e.problems.map((p) => h("li", {}, p)))) : null,
      e.missing ? null : h("div", { class: "row small" }, h("span", {}, "Is this correct and complete?"),
        h("button", { "aria-pressed": String(judged === true), onclick: set(judged === true ? null : true) }, "Yes"), h("button", { "aria-pressed": String(judged === false), onclick: set(judged === false ? null : false) }, "No"),
        h("span", { class: "muted" }, "Counts for the score. Judge only languages you speak fluently.")),
      others.length ? h("p", { class: "small muted" }, `For ${others.join(" or ")}, choose it at the top under “Explain in” and read the letter again.`) : null,
    ].filter(Boolean));
  };
  draw();
  return h("section", { class: "panel explain" }, h("div", { class: "head" }, h("h2", {}, "Explanation"), choice), box);
}

const flow = (r) => h("details", { class: "panel" }, h("summary", {}, `What Helo did, in ${Math.round(r.seconds)} seconds`),
  h("ol", { class: "flow small" }, r.steps.map((x) => h("li", {}, mark(x.ok ? "good" : "check", ""), h("span", {}, h("strong", {}, x.name), h("div", { class: "muted" }, x.note)), h("span", { class: "num muted" }, `${x.seconds} s`)))),
  h("p", { class: "small muted" }, `${r.reader.name}, ${r.reader.version}. Version ${r.pipeline}, instructions ${r.prompt}. Read ${new Date(r.read_at).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })}.`));

// --- Correct answers ------------------------------------------------------------------------------

function answers(app, d) {
  const w = app.state.words, a = d.label ?? { amounts: [], deadlines: [], image_quality: "good" };
  const input = (value, type = "text") => h("input", { type, value: value ?? "", dir: type === "text" ? "auto" : null });
  const f = {
    type: select([["", "Choose"], ...Object.entries(w.types)], a.type ?? "", { required: true }), sender: input(a.sender), concerns: input(a.concerns),
    printed_date: input(a.printed_date, "date"), posted_date: input(a.posted_date, "date"), request: input(a.request), note: input(a.note),
    image_quality: select([["good", "Good"], ["poor", "Poor"], ["unreadable", "Unreadable"]], a.image_quality),
  };
  f.sender.required = true;
  const box = (text, key, help) => { const el = check(text, !!a[key], {}, help); f[key] = el.querySelector("input"); return el; };
  const rows = (items, make, label) => {
    const list = h("div", { class: "side", style: { gap: "10px" } });
    const add = (item) => { const row = make(item); row.el.append(h("div", {}, h("button", { type: "button", class: "plain danger small", onclick: () => row.el.remove() }, "Remove"))); row.el.read = row.read; list.append(row.el); };
    items.forEach(add);
    return { el: h("div", { class: "side", style: { gap: "10px" } }, list, h("div", {}, h("button", { type: "button", onclick: () => add({}) }, label))), read: () => [...list.children].map((e) => e.read()) };
  };
  const amounts = rows(a.amounts, (x) => {
    const kind = select(Object.entries(w.amount_kinds), x.kind ?? "payment_due"), value = input(x.value, "number"), currency = input(x.currency ?? "EUR");
    value.step = "0.01";
    return { el: h("div", { class: "edit-row" }, h("div", { class: "grid2" }, field("Kind", kind), field("Amount", value), field("Currency", currency))), read: () => ({ kind: kind.value, value: value.value, currency: currency.value }) };
  }, "Add an amount");
  const deadlines = rows(a.deadlines, (x) => {
    const action = select(Object.entries(w.actions), x.action ?? "pay"), date = input(x.date, "date"), source = input(x.source_text), critical = check("Critical", x.critical ?? true, {}, "Missing it could cost money, a right or a service.");
    return { el: h("div", { class: "edit-row" }, h("div", { class: "grid2" }, field("What for", action), field("Last day", date)), field("Words in the letter", source), critical),
      read: () => ({ action: action.value, date: date.value, source_text: source.value, critical: critical.querySelector("input").checked, rule: x.rule }) };
  }, "Add a deadline");

  const form = h("form", { onsubmit: guard(async (e) => {
    e.preventDefault();
    const body = Object.fromEntries(Object.entries(f).map(([k, el]) => [k, el.type === "checkbox" ? el.checked : el.value || null]));
    await api(`/documents/${d.id}/answers`, { method: "PUT", body: { ...body, amounts: amounts.read(), deadlines: deadlines.read() } });
    toast("Answers saved.");
    memory.tab = "understood";
    await app.refresh();
  }) },
    h("div", { class: "grid2" }, field("Kind of letter", f.type), field("Sender", f.sender, "As written in the letterhead."), field("Date on the letter", f.printed_date), field("Posting date", f.posted_date, "Only if the letter states it."),
      field("Who it concerns", f.concerns), field("Picture quality", f.image_quality)),
    h("h3", {}, "Amounts"), amounts.el,
    h("h3", {}, "Deadlines"), h("p", { class: "small muted" }, "Work out the last day yourself. Count only holidays that apply in every state. For rules, see “How it works”."), deadlines.el,
    field("What the letter asks for", f.request),
    h("div", { class: "side", style: { gap: "10px" } }, box("Formally delivered (Zustellung)", "served_formally"), box("Needs help from a professional", "needs_professional"), box("Fake or suspicious", "suspicious")),
    field("Note", f.note, "Why was it difficult? It will be difficult for Helo too."),
    d.sample ? null : h("div", {}, h("button", { class: "main" }, "Save answers")));
  if (d.sample) form.querySelectorAll("input, select, button").forEach((e) => (e.disabled = true));
  return [
    d.sample ? h("div", { class: "notice" }, h("p", {}, "This letter is invented, so its answers are fixed.")) : d.late_answers || (!d.label && d.reading)
      ? h("div", { class: "notice check" }, h("p", {}, "Helo read this letter before the answers were written, so it is left out of the score."))
      : !d.label ? h("div", { class: "notice check" }, h("strong", {}, "Write this before Helo reads the letter"), h("p", {}, "Use only the letter itself. Helo's result is compared with your answers.")) : null,
    h("section", { class: "panel" }, form),
  ];
}

// --- Manage -----------------------------------------------------------------------------------------------

function manage(app, d) {
  if (d.sample) return h("div", { class: "panel" }, h("h2", {}, "Invented sample"), h("p", {}, "It belongs to the project and cannot be changed or deleted here."), dates(d));
  const title = h("input", { value: d.title ?? "" }), language = select(Object.entries(LANGUAGE), d.language), arrived = h("input", { type: "date", value: d.arrival_date ?? "" }),
    served = h("input", { type: "date", value: d.served_date ?? "" }), set = select(d.set === "household" ? [["household", "My letters, not part of the test"], ...SETS] : SETS, d.set, { disabled: !!d.reading }),
    redacted = check("All personal details are blacked out", d.redacted, {}, "Only then may an outside service read it.");
  return [
    h("section", { class: "panel" }, h("form", { onsubmit: guard(async (e) => {
      e.preventDefault();
      await api(`/documents/${d.id}`, { method: "PATCH", body: { title: title.value, language: language.value, arrival_date: arrived.value, served_date: served.value, set: set.value, redacted: redacted.querySelector("input").checked } });
      toast(d.reading ? "Saved. Read the letter again to use the new dates." : "Saved.");
      await app.refresh();
    }) },
      field("Title", title), h("div", { class: "grid2" }, field("Language", language), field("What is it for?", set, d.reading ? "Cannot change after the letter was read." : null), field("Arrived on", arrived), field("Date on the yellow envelope", served, "Only if formally delivered (Zustellung).")),
      redacted, h("div", {}, h("button", { class: "main" }, "Save changes")))),
    h("section", { class: "panel" }, h("h2", {}, "Delete"), h("p", {}, "Removes the original file, the answers and all results from this computer. Your own backups are not touched."),
      h("div", {}, h("button", { class: "danger", onclick: guard(async () => {
        if (!(await ask("Delete this document?", `“${d.title || d.id}” and everything Helo made from it will be gone. This cannot be undone.`, "Delete document", true))) return;
        await api(`/documents/${d.id}`, { method: "DELETE" });
        toast("Document deleted.");
        location.hash = "#/documents";
      }) }, "Delete document"))),
  ];
}
const dates = (d) => h("ul", { class: "list" }, [["Arrived on", day(d.arrival_date)], ["Formally delivered on", day(d.served_date)], ["Added on", day(d.added)]].map(([a, b]) => h("li", {}, a, h("span", {}, b))));
