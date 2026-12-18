// "My letters": the simple page. What to do, by when, and what else matters. No models, scores or test words.
import { api, ask, check, day, daysLeft, field, guard, h, LANGUAGE, mark, plural, segments, toast } from "./ui.js";

const main = document.getElementById("main"), PAGE = "My letters · Helo";
let state = null;

const kept = (key, fallback) => { try { return localStorage.getItem(key) ?? fallback; } catch { return fallback; } };
const keep = (key, value) => { try { localStorage.setItem(key, value); } catch { toast("This browser does not keep settings."); } };

// Neutral wording. Helo says what the letter makes possible or asks for, never what somebody should choose.
const TODO = { pay: "Pay", object: "If you disagree: object", sue: "If you want to go to court", cancel: "If you want to cancel", agree: "Say whether you agree",
  reply: "Answer or send something", appear: "Go to an appointment", expire: "Valid until, or ends", other: "Something is due" };
const german = (action) => /\((.+)\)/.exec(state.words.actions[action])?.[1];
const KIND = { tax_notice: "Tax notice", official_decision: "Official decision", court_payment_order: "Court payment order", enforcement_order: "Court enforcement order", insurance_increase: "Insurance gets more expensive",
  rent_increase: "Rent increase", invoice: "Bill", payment_reminder: "Payment reminder", contract: "Contract", appointment: "Appointment", information: "Information letter",
  identity_document: "ID card or permit", certificate: "Certificate", payslip: "Payslip", other: "Letter" };
// What a point is about. Only where a word in front helps.
const ABOUT = { do: "Asked of you", danger: "Careful", money: "Money", change: "Change" };

const key = (x) => `${x.action}:${x.date ?? ""}`;
const dateOf = (d, x) => d.confirmed?.[key(x)] ?? x.date;
const sure = (d, x) => !!d.confirmed?.[key(x)];
const mine = (d) => !d.sample && d.state !== "locked";
const jobOf = (id) => state.jobs.find((j) => j.document === id);
const name = (d) => d.result?.error ? "A letter Helo could not read" : d.result ? KIND[d.result.type] ?? "Letter" : "New letter";
const by = (x, date) => ({ appear: "On ", expire: "" }[x.action] ?? "By ") + day(date, true);

async function load() { state = await api("/state?reader=simple"); }

/** One model reads every letter here. If it is missing, Helo says so. It never takes a weaker one quietly. */
const CANNOT = "Helo cannot read letters right now, because its reading model was not found on the computer it runs on.";
async function read(d) {
  if (!state.default_reader) throw new Error(CANNOT);
  await api("/read", { method: "POST", body: { ids: [d.id], reader: state.default_reader, explain_in: [kept("simple_language", "en")] } });
}

// --- Home ---------------------------------------------------------------------------------------

function home() {
  const own = state.documents.filter(mine), examples = state.documents.filter((d) => d.sample && d.result && !d.result.error).sort((a, b) => (b.language === "de") - (a.language === "de"));
  const list = own.length ? own : [], open = list.filter((d) => !d.done);
  const dates = open.flatMap((d) => (d.result?.deadlines ?? []).map((x) => ({ d, x, date: dateOf(d, x) })));
  const today = new Date().toLocaleDateString("sv"), soon = dates.filter((t) => t.date && t.date >= today).sort((a, b) => a.date.localeCompare(b.date));
  // A card that is valid for years must not bury what comes next month.
  const limit = new Date(Date.now() + 120 * 86400000).toLocaleDateString("sv"), next = soon.filter((t) => t.date <= limit), later = soon.filter((t) => t.date > limit);
  const asked = open.filter((d) => d.result?.asks && !d.result.warnings && !d.result.deadlines.some((x) => x.action !== "expire"));
  const unclear = dates.filter((t) => !t.date), past = dates.filter((t) => t.date && t.date < today).sort((a, b) => b.date.localeCompare(a.date));
  const add = h("a", { class: "button main big", href: "#/add" }, own.length ? "Add a letter" : "Add your first letter");
  return [
    h("div", { class: "head" }, h("h1", {}, own.length ? "My letters" : "Understand your letters"), own.length ? add : null),
    own.length ? null : h("section", { class: "panel welcome" },
      h("p", {}, "Take a photo of a letter or document. Helo tells you what it is about, what you need to know, and which dates matter."), h("div", {}, add),
      h("p", { class: "muted" }, "Your letters are read on your own computer and are not sent anywhere. Helo explains. It does not give legal advice.")),
    state.private_ready ? null : h("div", { class: "notice check" }, h("p", {}, "There is no safe place for your letters yet. "), h("div", {}, h("a", { href: "/" }, "Set it up in the workbench"))),
    state.default_reader ? null : h("div", { class: "notice bad" }, h("p", {}, CANNOT), h("p", {}, "Letters that were already read stay here.")),
    own.length ? h("section", { class: "block" }, h("h2", {}, "What to do next"),
      next.length || unclear.length || asked.length ? h("ul", { class: "todo" }, [...unclear, ...next].map(task), asked.map(request)) : h("div", { class: "notice" }, h("p", {}, "Helo found no coming dates in these letters. That does not mean that nothing is due.")),
      later.length ? h("details", {}, h("summary", {}, `${plural(later.length, "date")} more than four months away`), h("ul", { class: "todo" }, later.map(task))) : null,
      past.length ? h("details", {}, h("summary", {}, `${plural(past.length, "date")} already passed`), h("ul", { class: "todo" }, past.map(task))) : null,
      h("p", { class: "small muted" }, `Based on ${open.length === 1 ? "the 1 letter" : `the ${open.length} letters`} you added and have not marked as done. Helo does not know about other letters.`)) : null,
    own.length ? h("section", { class: "block" }, h("h2", {}, "All letters"), h("ul", { class: "letters" }, [...open].reverse().concat(list.filter((d) => d.done).reverse()).map(row))) : null,
    !own.length && examples.length ? h("section", { class: "block" }, h("h2", {}, "Or look at an example"), h("p", { class: "muted" }, "These letters are invented."), h("ul", { class: "letters" }, examples.slice(0, 6).map(row))) : null,
    settings(),
  ];
}

function task({ d, x, date }) {
  const careful = d.result.warnings > 0;
  return h("li", {}, h("a", { href: `#/letter/${d.id}` },
    h("span", { class: "what" }, TODO[x.action]),
    h("span", { class: "when num" }, date ? by(x, date) : "Date unclear"),
    h("span", { class: "muted" }, [date && daysLeft(date), d.result.sender].filter(Boolean).join(" · ")),
    careful ? mark("bad", "Suspicious letter") : sure(d, x) ? mark("good", "You confirmed this date") : mark("check", "Please confirm the date")));
}

/** The letter asks for something but names no day. */
const request = (d) => h("li", {}, h("a", { href: `#/letter/${d.id}` }, h("span", { class: "what" }, name(d)), h("span", { class: "asks" }, d.result.asks),
  h("span", { class: "muted" }, ["Helo found no date for this", d.result.sender].filter(Boolean).join(" · "))));

const headline = (d) => {
  const ends = d.result?.deadlines?.find((x) => x.action === "expire" && dateOf(d, x));
  return !d.result || d.result.warnings ? null : d.result.type === "identity_document" && ends ? `Valid until ${day(dateOf(d, ends))}` : d.result.headline;
};

function row(d) {
  const r = d.result, job = jobOf(d.id);
  const status = job && (!r || r.error) ? mark("off", "Being read") : d.done ? mark("good", "Done") : !r ? mark("off", "Not read yet") : r.error ? mark("bad", "Could not be read")
    : r.warnings ? mark("bad", "Suspicious") : r.deadlines.some((x) => !sure(d, x)) ? mark("check", "Please check") : mark("good", "Read");
  return h("li", { class: d.done ? "over" : null }, h("a", { href: `#/letter/${d.id}` }, h("span", { class: "what" }, name(d)), d.result?.sender ? h("span", { dir: "auto" }, d.result.sender) : null,
    headline(d) ? h("span", { class: "headline small", dir: "auto" }, headline(d)) : null,
    h("span", { class: "small muted" }, d.arrival_date ? `Arrived ${day(d.arrival_date)}` : `Added ${day(d.added)}`), status));
}

function settings() {
  const choose = (k, v) => { keep(k, v); show(true); };
  return h("details", { class: "settings" }, h("summary", {}, "Settings"), h("div", { class: "panel" },
    h("div", { class: "field" }, h("span", {}, "Explain new letters in"), h("div", {}, segments(Object.entries(LANGUAGE), kept("simple_language", "en"), (v) => choose("simple_language", v), "Language of the explanation"))),
    h("p", { class: "small" }, h("a", { href: "/" }, "Open the test workbench"))));
}

// --- Add a letter ----------------------------------------------------------------------------------

function add() {
  const files = [], today = new Date(), iso = (n) => { const x = new Date(today); x.setDate(x.getDate() - n); return x.toLocaleDateString("sv"); };
  // Nothing is chosen beforehand: a wrong "today" would make a deadline too late. Without an answer Helo uses the earliest date and asks.
  let language = "de", arrived = null, envelope = false;
  const pages = h("ol", { class: "pages" }), when = h("div", { class: "choice" }), tongue = h("div", {}), served = h("div", {});
  const other = h("input", { type: "date", max: iso(0), "aria-label": "Date the letter arrived", onchange: (e) => { arrived = e.target.value || null; } });
  const yellow = h("input", { type: "date", max: iso(0) });
  const send = h("button", { class: "main big", type: "submit", disabled: true }, "Explain this letter");
  const take = (list) => { files.push(...list); drawPages(); };
  const picker = (text, main, props) => {
    const input = h("input", { type: "file", class: "hidden", onchange: (e) => { take([...e.target.files]); e.target.value = ""; }, ...props });
    return h("label", { class: "button big " + (main ? "main" : "") }, input, text);
  };
  const buttons = h("div", { class: "row" });
  const drawPages = () => {
    pages.replaceChildren(...files.map((f, i) => {
      const url = f.type.startsWith("image/") ? URL.createObjectURL(f) : null;
      const picture = url ? h("img", { src: url, alt: `Page ${i + 1}`, onload: () => URL.revokeObjectURL(url), onerror: (e) => e.target.replaceWith(h("span", { class: "file" }, f.name)) }) : h("span", { class: "file" }, f.name);
      return h("li", {}, picture, h("button", { type: "button", "aria-label": `Remove page ${i + 1}`, onclick: () => { files.splice(i, 1); drawPages(); } }, "Remove"));
    }));
    const camera = matchMedia("(pointer: coarse)").matches;
    buttons.replaceChildren(...(camera ? [picker(files.length ? "Photograph the next page" : "Take a photo", !files.length, { accept: "image/*", capture: "environment" })] : []),
      picker(files.length ? "Add another file" : camera ? "Choose a photo or PDF" : "Choose photos or a PDF", !camera && !files.length, { accept: ".pdf,.jpg,.jpeg,.png,.heic,.tif,.tiff,image/*,application/pdf", multiple: true }));
    send.disabled = !files.length;
  };
  const drawWhen = (chosen) => {
    arrived = { today: iso(0), yesterday: iso(1), other: other.value || null }[chosen] ?? null;
    when.replaceChildren(segments([["today", "Today"], ["yesterday", "Yesterday"], ["other", "Another day"], ["unknown", "I don't know"]], chosen, drawWhen, "When the letter arrived"), ...(chosen === "other" ? [other] : []),
      ...(chosen === "unknown" ? [h("p", { class: "small muted" }, "That is fine. Helo then shows the earliest possible date.")] : []));
  };
  const drawTongue = () => tongue.replaceChildren(segments(Object.entries(LANGUAGE), language, (v) => { language = v; drawTongue(); }, "Language of the letter"));
  const drawServed = () => served.replaceChildren(...(envelope ? [field("Date written on the envelope", yellow)] : []));
  drawPages(); drawWhen(); drawTongue();
  return [
    h("a", { class: "back", href: "#/" }, "My letters"),
    h("h1", {}, "Add a letter"),
    h("form", { onsubmit: guard(async (e) => {
      e.preventDefault();
      send.disabled = true;
      send.textContent = "Adding the letter";
      try {
        const form = new FormData();
        files.forEach((f) => form.append("files", f));
        for (const [k, v] of Object.entries({ language, arrival_date: arrived ?? "", served_date: envelope ? yellow.value : "", set: "household" })) form.append(k, v);
        const { id } = await api("/documents", { method: "POST", form });
        await load();
        location.hash = `#/letter/${id}`;
        await read({ id, language });
        await load();
        await show(true);
      } catch (error) {
        const known = /already added as ([\w-]+)/.exec(error.message)?.[1];
        if (!known) throw error;
        toast("You already added this letter. Here it is.");
        location.hash = `#/letter/${known}`;
      } finally { send.disabled = false; send.textContent = "Explain this letter"; }
    }) },
      h("section", { class: "panel" }, h("h2", {}, "1. The pages"), h("p", { class: "muted" }, "Lay the letter flat in good light, with all four corners in the picture. Add every page, also the back if something is printed on it."), pages, buttons),
      h("section", { class: "panel" }, h("h2", {}, "2. When did it arrive?"), h("p", { class: "muted" }, "Some periods start on the day a letter arrives."), when,
        check("It came in a yellow envelope with a date written on it", false, { onchange: (e) => { envelope = e.target.checked; drawServed(); } }), served),
      h("section", { class: "panel" }, h("h2", {}, "3. Which language is it written in?"), tongue),
      h("div", {}, send)),
  ];
}

// --- One letter --------------------------------------------------------------------------------------

const STEP = { "Load the model": "Getting ready", "Read the pages": "Reading the pages", "Extract facts": "Finding names, dates and amounts", "Check facts": "Comparing them with the letter",
  "Calculate deadlines": "Working out the dates", "Explain": "Writing the explanation", "Detailed explanation": "Explaining every point" };
const stepText = (job) => job.state === "waiting" ? "Waiting until another letter is finished" : Object.entries(STEP).find(([k]) => job.step.startsWith(k))?.[1] ?? "Working";

const working = (job) => h("div", { class: "working", role: "status" }, h("span", { class: "spin", "aria-hidden": "true" }), h("div", {}, h("strong", { id: "step" }, stepText(job)),
  h("p", { class: "muted" }, job.detail ? "This takes one to two minutes for each page. You can close this page and come back." : "A short letter takes about a minute, a long one several. You can close this page and come back.")));

async function letter(id) {
  const d = await api(`/documents/${id}`), r = d.reading, job = jobOf(id);
  const { paper, point } = viewer(d);
  const top = h("a", { class: "back", href: "#/" }, "My letters");
  const bottom = d.sample ? null : h("div", { class: "row end" },
    r && !r.error ? h("button", { class: d.done ? "" : "main", onclick: guard(async () => { await change(id, { done: !d.done }); if (!d.done) { toast("Marked as done."); location.hash = "#/"; } }) }, d.done ? "Not done after all" : "I am done with this letter") : null,
    h("button", { class: "danger", disabled: !!job, onclick: guard(async () => {
      if (!(await ask("Delete this letter?", "The pages and everything Helo wrote about them are deleted. This cannot be undone.", "Delete the letter", true))) return;
      await api(`/documents/${id}`, { method: "DELETE" });
      location.hash = "#/";
    }) }, "Delete"));
  const again = h("button", { class: "main", onclick: guard(async () => { await read(d); await load(); await show(true); }) }, r ? "Try again" : "Explain this letter");
  let left;
  if (job && !job.detail && (!r || r.error || r.old)) left = [h("h1", {}, "Helo is reading your letter"), working(job)];
  else if (!r) left = [h("h1", {}, "Not read yet"), h("div", {}, again), bottom];
  else if (r.error) left = [h("h1", {}, "Helo could not read this letter"), h("div", { class: "notice bad" }, h("p", {}, r.error), h("p", {}, "A new photo in better light often helps.")), h("div", {}, again), bottom];
  else left = [...result(d, r, point, job), bottom];
  return [top, h("div", { class: "two" }, h("div", { class: "block" }, left), paper)];
}

const change = async (id, body) => { await api(`/documents/${id}`, { method: "PATCH", body }); await load(); await show(true); };

function result(d, r, point, job) {
  const summary = { ...d, result: { type: r.type, sender: r.facts.find((f) => f.kind === "sender")?.value } };
  const warnings = r.facts.filter((f) => f.kind === "warning"), language = Object.keys(r.explanations).find((l) => !r.explanations[l].missing) ?? Object.keys(r.explanations)[0], e = r.explanations[language];
  const text = { lang: language, dir: language === "ar" ? "rtl" : "ltr", class: "text" };
  const amounts = r.facts.filter((f) => f.kind === "amount" && f.value && ["payment_due", "refund", "new_price"].includes(f.detail));
  const AMOUNT = { payment_due: "To pay", refund: "You get back", new_price: "New price" };
  const notices = r.facts.filter((f) => f.kind === "notice_period");
  const doubts = r.facts.filter((f) => !f.certain && ["sender", "recipient", "printed_date", "amount", "choice"].includes(f.kind));
  return [
    h("div", { class: "title" }, h("h1", {}, name(summary)), summary.result.sender ? h("p", { class: "from" }, ["identity_document", "certificate"].includes(r.type) ? "Issued by " : "From ", h("bdi", {}, summary.result.sender)) : null),
    d.sample ? h("p", { class: "muted" }, "This is an example. The letter is invented.") : d.done ? h("div", {}, mark("good", "You are done with this letter")) : null,
    job && !job.detail ? h("div", { class: "working", role: "status" }, h("span", { class: "spin", "aria-hidden": "true" }), h("div", {}, h("strong", {}, "Helo is reading this letter again"),
      h("p", { class: "muted" }, "Until then you see the earlier result. This page updates by itself."))) : null,
    !job && !d.sample && state.default_reader && (r.old || r.reader.id !== state.default_reader) ? h("div", { class: "notice" }, h("p", {}, "Helo reads better now than when it read this letter."),
      h("div", {}, h("button", { onclick: guard(async () => { await read(d); await load(); await show(true); }) }, "Read it again"))) : null,
    warnings.length ? h("div", { class: "notice bad" }, h("h2", {}, "Be careful with this letter"), h("ul", {}, warnings.map((w) => h("li", {}, w.value, " ", showIt(w, point)))),
      h("p", {}, "Helo cannot tell whether a letter is genuine. Before you pay or answer, contact the sender through an address or number you already know, not the one in this letter.")) : null,
    r.help_reasons.length ? h("div", { class: "notice check" }, h("h2", {}, "Talk to a person about this one"), h("p", {}, r.help_reasons.join(" "), " An advice centre or a lawyer can help.")) : null,
    r.deadlines.length || r.also_found?.length ? h("section", { class: "block" }, h("h2", {}, "Dates that matter"),
      r.deadlines.map((x) => deadline(d, r, x, point, warnings.length)),
      r.also_found?.length ? h("div", { class: "notice check" }, h("p", {}, "Helo read this letter twice. The other reading also found:"),
        h("ul", {}, r.also_found.map((x) => h("li", {}, `${TODO[x.action]}: ${by(x, x.date)}`))), h("p", {}, "Please look in the letter whether this date matters.")) : null) : null,
    h("section", { class: "panel" }, h("h2", {}, "In short"),
      e?.missing ? h("p", { class: "muted" }, e.missing) : e ? h("div", text, h("p", {}, e.summary), h("p", {}, e.request)) : null,
      e?.problems?.length ? h("div", { class: "notice check" }, h("p", {}, "Parts of this text may be wrong: " + e.problems.join(" "))) : null,
      r.explained?.left_out?.length ? h("div", { class: "notice check" }, h("p", {}, `This text leaves out page ${r.explained.left_out.join(", ")}. Please look at it yourself.`)) : null,
      amounts.length ? h("dl", { class: "sums" }, amounts.map((f) => h("div", {}, h("dt", {}, AMOUNT[f.detail]), h("dd", { class: "num" }, money(f.value), " ", f.certain ? null : mark("check", "Please check"), showIt(f, point))))) : null),
    toKnow(e, text, point, warnings.length),
    notices.length ? h("div", { class: "notice" }, h("p", {}, "The document names a notice period (Kündigungsfrist). It counts from the day somebody cancels, so there is no fixed date."),
      h("ul", {}, notices.map((f) => h("li", {}, h("span", { class: "quote", dir: "auto" }, f.source_text), " ", showIt(f, point))))) : null,
    r.deadlines.length ? null : h("div", { class: "notice" }, h("p", {}, "Helo found no date by which something must happen. That does not mean that nothing is due.")),
    doubts.length ? h("details", { class: "panel" }, h("summary", {}, `${plural(doubts.length, "detail")} Helo is not sure about`), h("ul", { class: "plain-list" }, doubts.map((f) => h("li", {},
      h("strong", { dir: "auto" }, f.kind === "choice" ? f.detail : f.kind === "amount" ? money(f.value) : f.kind.endsWith("date") ? (f.value ? day(f.value) : "Date of the letter") : f.value ?? "Sender"), " ", showIt(f, point), h("div", { class: "small muted" }, f.reasons.join(" ")))))) : null,
    everything(d, r, language, point, job),
  ];
}

/** What matters besides dates. Helo chose these points, so the list never claims to be complete. */
function toKnow(e, text, point, careful) {
  if (!e?.important) return null; // read before Helo looked for this
  const { points, left_out } = e.important;
  return h("section", { class: "panel" }, h("h2", {}, careful ? "What the letter claims" : "What you need to know"),
    points.length ? h("ul", { class: "know" }, points.map((p) => h("li", { class: p.kind === "do" || p.kind === "danger" ? "first" : null },
      ABOUT[p.kind] ? h("div", { class: "about small" }, ABOUT[p.kind]) : null, h("span", text, p.text), " ", showIt(p, point),
      p.doubts.length ? h("div", { class: "small" }, mark("check", "Please check"), " ", p.doubts.join(" ")) : null)))
      : h("p", { class: "muted" }, left_out.length ? "Helo could not pick out the important points this time. Please read the letter itself." : "Helo found no further points. Please look at the letter yourself."),
    points.length && left_out.length ? h("div", { class: "notice check" }, h("p", {}, `Helo could not search page ${left_out.join(", ")} for this. Please look at it yourself.`)) : null,
    points.length ? h("p", { class: "small muted" }, "Helo picked these points. The letter may say more that matters to you.") : null);
}

const money = (value) => { const [n, c] = value.split(" "); return Number(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + (c === "EUR" ? " €" : c ? " " + c : ""); };
const showIt = (f, point) => f.page ? h("button", { class: "plain", onclick: () => point(f) }, "Show in the letter") : null;

/** The user confirms every date. Until then it counts as Helo's reading only. */
function deadline(d, r, x, point, careful) {
  const fact = r.facts.find((f) => x.facts.includes(f.id)), yes = sure(d, x), date = dateOf(d, x), box = h("div", { class: "answer" });
  const save = (value) => guard(() => change(d.id, { confirmed: { ...(d.confirmed ?? {}), [key(x)]: value } }));
  const other = () => {
    const input = h("input", { type: "date", value: date ?? "" });
    box.replaceChildren(field("Which date does the letter name?", input), h("div", { class: "row" }, h("button", { class: "main", onclick: (e) => input.value ? save(input.value)(e) : toast("Choose a date.") }, "Save this date"), h("button", { onclick: draw }, "Cancel")));
  };
  const draw = () => box.replaceChildren(...(d.sample ? [] : yes
    ? [h("div", { class: "row" }, mark("good", date === x.date ? "You confirmed this date" : `You set this date${x.date ? `. Helo had read ${day(x.date)}` : ""}`), h("button", { class: "plain", onclick: save(null) }, "Undo"))]
    : [h("p", {}, h("strong", {}, x.date ? "Is this date right?" : "Helo could not read the date.")), h("div", { class: "row" },
      x.date ? h("button", { class: "main", onclick: save(x.date) }, "Yes, it is right") : null, h("button", { onclick: other }, x.date ? "No, change it" : "Enter the date"))]));
  draw();
  const missing = d.sample ? null : x.questions.some((q) => /arrive/i.test(q)) ? ["arrival_date", "When did the letter arrive?"] : x.questions.some((q) => /envelope/i.test(q)) ? ["served_date", "Which date is written on the envelope?"] : null;
  const input = h("input", { type: "date" });
  return h("article", { class: "due" + (yes && !careful ? "" : " open") }, h("div", {},
    h("div", { class: "what" }, TODO[x.action], german(x.action) ? h("span", { class: "muted" }, ` (${german(x.action)})`) : null),
    h("div", { class: "when num" }, date ? by(x, date) : "Date unclear"),
    date ? h("div", { class: "muted" }, daysLeft(date)) : null,
    careful ? h("div", {}, mark("bad", "From a suspicious letter")) : x.certain || yes ? null : h("div", {}, mark("check", "Helo is not sure about this date"), h("p", { class: "small muted" }, x.reasons[0])),
    h("div", {}, showIt(fact ?? {}, point)),
    missing ? h("div", { class: "answer" }, field(missing[1], input, "Then Helo works the date out again. It takes about a minute, longer for a long letter."), h("div", {}, h("button", { onclick: guard(async () => {
      if (!input.value) return toast("Choose a date.");
      await api(`/documents/${d.id}`, { method: "PATCH", body: { [missing[0]]: input.value } });
      await read(d); await load(); await show(true);
    }) }, "Save and work it out again"))) : null,
    box,
    x.steps.length || x.reasons.length ? h("details", {}, h("summary", {}, "How Helo found this date"), h("ul", { class: "plain-list small" }, [...x.reasons, ...x.steps].map((t) => h("li", {}, t)),
      x.possible.length > 1 ? h("li", {}, `Possible dates: ${x.possible.map((p) => day(p)).join(", ")}. Helo shows the earliest.`) : null,
      x.rule ? h("li", {}, "This uses a legal rule that no lawyer has reviewed yet. Compare it with the letter.") : null)) : null));
}

/** The detailed explanation: the usual questions first, then every point. What was left out is always listed. */
function everything(d, r, language, point, job) {
  const kept_ = r.detailed?.[language], x = kept_?.error ? null : kept_;
  const write = h("button", { class: x ? "" : "big", onclick: guard(async () => { await api(`/documents/${d.id}/detail`, { method: "POST", body: { reader: r.reader.id, language } }); await load(); await show(true); }) }, x ? "Write it again" : "Explain everything in detail");
  if (job) return job.detail ? working(job) : null;
  if (!x) return h("section", { class: "panel" }, h("h2", {}, "Want to know more?"), h("p", { class: "muted" }, "Helo can go through the whole letter point by point. That takes one to two minutes for each page."),
    kept_ ? h("div", { class: "notice bad" }, h("p", {}, kept_.error)) : null, h("div", {}, write));
  const text = { lang: language, dir: language === "ar" ? "rtl" : "ltr" }, points = x.sections.flatMap((s) => s.points);
  const told = (p) => h("div", text, p.text, " ", showIt(p, point), p.doubts.length ? h("div", { class: "small", lang: "en", dir: "ltr" }, mark("check", "Please check"), " ", p.doubts.join(" ")) : null);
  const groups = new Map();
  for (const q of x.questions ?? []) { const k = q.state === "explained" ? q.points.join() : q.state === "in_letter" ? q.question : "open"; groups.set(k, [...(groups.get(k) ?? []), q]); }
  const open = groups.get("open") ?? [];
  groups.delete("open");
  return h("section", { class: "block" }, h("h2", {}, "In detail"),
    groups.size ? h("dl", { class: "panel qa" }, [...groups.values()].map((qs) => h("div", {}, qs.map((q) => h("dt", {}, q.question)), h("dd", {}, qs[0].state === "explained" ? qs[0].points.map((i) => told(points[i]))
      : [h("div", { class: "small muted" }, "The letter says:"), ...qs[0].quotes.map((p) => h("div", {}, h("span", { class: "quote", dir: "auto" }, p.source_text), " ", showIt(p, point)))])))) : null,
    open.length ? h("div", { class: "notice check" }, h("strong", {}, "Helo did not find an answer to:"), h("ul", {}, open.map((q) => h("li", {}, q.question))), h("p", { class: "small" }, "The letter may still say it.")) : null,
    x.left_out.length ? h("div", { class: "notice check" }, h("p", {}, `Helo could not explain everything on page ${x.left_out.join(", ")}. Please look at it yourself.`)) : null,
    ...x.sections.map((s, i) => h("details", { class: "panel" }, h("summary", text, s.title || `Part ${i + 1}`), h("ul", { class: "plain-list" }, s.points.map((p) => h("li", {}, told(p)))))),
    x.missed.length ? h("details", { class: "panel" }, h("summary", {}, `${plural(x.missed.length, "line")} that Helo did not explain`), h("ul", { class: "plain-list" }, x.missed.map((m) => h("li", {}, h("span", { dir: "auto" }, m.text), " ", showIt(m, point))))) : null,
    h("div", { class: "row small" }, write, h("span", { class: "muted" }, "Compare important points with the letter.")));
}

// --- The pages of the letter: beside the text on a wide screen, in a window of their own on a phone ----------------

function viewer(d) {
  const sheets = h("div", { class: "sheets" }, d.page_error ? h("div", { class: "notice bad" }, "The pages cannot be shown.") : d.pages.map((p) => h("div", { class: "sheet", "data-page": p.number, style: { "aspect-ratio": `${p.width} / ${p.height}` } },
    h("img", { src: `/api/documents/${d.id}/pages/${p.number}`, alt: `Page ${p.number} of the letter`, width: p.width, height: p.height }))));
  const wide = () => matchMedia("(min-width: 1000px)").matches;
  const window_ = h("dialog", { class: "viewer", "aria-label": "The letter", onclose: () => paper.append(sheets) }, h("div", { class: "bar-top" }, h("button", { onclick: () => window_.close() }, "Back to the explanation")));
  const paper = h("aside", { class: "side-paper", "aria-label": "The letter" }, sheets);
  const open = () => { if (!wide() && !window_.open) { document.body.querySelectorAll("dialog.viewer").forEach((x) => x !== window_ && x.remove()); if (!window_.isConnected) document.body.append(window_); window_.append(sheets); window_.showModal(); } };
  const point = (f) => {
    open();
    sheets.querySelectorAll(".spot").forEach((e) => e.remove());
    const sheet = sheets.querySelector(`[data-page="${f.page}"]`);
    if (!sheet) return;
    const spots = f.boxes.map(([x, y, w, hh]) => h("div", { class: "spot", style: { left: `${x * 100 - 0.4}%`, top: `${y * 100 - 0.2}%`, width: `${w * 100 + 0.8}%`, height: `${hh * 100 + 0.4}%` } }));
    sheet.append(...spots);
    spots[0]?.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  };
  const look = h("button", { class: "big only-narrow", onclick: open }, "See the letter");
  return { paper: h("div", { class: "paper-place" }, look, paper), point };
}

// --- Moving around ------------------------------------------------------------------------------------

let showing = 0;
async function show(keepPlace = false) {
  const [page = "", id] = location.hash.replace(/^#\/?/, "").split("/"), turn = ++showing, place = scrollY;
  const opened = keepPlace ? [...main.querySelectorAll("details")].map((x) => x.open) : [];
  const content = page === "letter" ? await letter(id) : page === "add" ? add() : home();
  if (turn !== showing) return; // another page was opened meanwhile
  document.querySelectorAll("dialog.viewer").forEach((x) => x.remove());
  main.classList.toggle("wide", page === "letter");
  main.replaceChildren(...content.flat(Infinity).filter(Boolean));
  if (opened.length) main.querySelectorAll("details").forEach((x, i) => { if (opened.length === main.querySelectorAll("details").length) x.open = opened[i]; });
  document.title = page ? `${main.querySelector("h1")?.textContent} · Helo` : PAGE;
  scrollTo({ top: keepPlace ? place : 0, behavior: "instant" });
  if (!keepPlace) main.focus({ preventScroll: true });
}

let stale = false; // a result arrived while somebody was typing
async function tick() {
  try {
    if (state?.jobs.length) {
      const before = state.jobs.map((j) => j.id).join();
      await load();
      const id = location.hash.replace(/^#\/?/, "").split("/")[1], job = id && jobOf(id), step = document.getElementById("step");
      if (step && job) step.textContent = stepText(job);
      stale ||= before !== state.jobs.map((j) => j.id).join();
    }
    const typing = document.querySelector("dialog[open]") || (main.contains(document.activeElement) && document.activeElement.matches("input"));
    if (stale && !typing) {
      stale = false;
      if (!location.hash.startsWith("#/add")) await show(true);
    }
  } catch (e) { toast(e.message); }
  setTimeout(tick, 1500);
}

addEventListener("hashchange", guard(async () => { await load(); await show(); }));
guard(async () => { await load(); await show(); tick(); })();
