import { api, day, h, LANGUAGE, mark, tag } from "./ui.js";
import { privateSetup } from "./overview.js";

const STEPS = [
  ["Read the pages", "Turns a PDF or photo into text, puts the answers and ticked boxes of forms beside their questions, and remembers where every line stands.", "Text recognition"],
  ["Extract facts", "Copies sender, dates, amounts and deadlines out of the letter, word for word. It may not calculate or add anything.", "AI model"],
  ["Check facts", "Looks for every copied passage in the letter and reads its value again. What does not match is marked uncertain. On scans and photos, a model that can see reads dates, amounts and ticks a second time, straight from the picture. Then it searches the letter for deadlines the model missed.", "Plain code"],
  ["Calculate deadlines", "Applies the rules below to the checked dates. If two dates are possible, it shows the earlier one and asks you.", "Plain code"],
  ["Explain", "Describes the letter and picks out what one needs to know besides deadlines, such as a danger, a price change or until when a card is valid. In English, and also in German or Arabic if you choose them at the top. Sentences about deadlines are written by code, so the model cannot get them wrong. A long letter is first turned into notes, part by part, and the result says which pages it covers.", "AI model, checked"],
  ["Explain in detail", "Only when you ask for it. Goes through the whole letter point by point, shows what such a letter normally answers, and lists what was not found or not explained.", "AI model, then code"],
];
const PHASES = [
  ["1. Proof", "January 2027", "Does Helo read real letters reliably enough? This workbench answers that."],
  ["2. First version", "February to April 2027", "One household uses Helo for its post: photo in, explanation and reminder out."],
  ["3. Real use", "April to May 2027", "Two testers rely on it."],
  ["4. First families", "May to July 2027", "3 to 5 other families, after a legal and privacy review. Then decide whether to go on."],
];
const STARTS = { deemed: "4th day after posting", notification: "day it counts as received", service: "date on the envelope", arrival: "day it arrived" };
const UNITS = { months: ["month", "months"], weeks: ["week", "weeks"], days: ["day", "days"] };

export async function how(app) {
  const s = app.state, rules = await api("/rules"), safe = s.safety;
  return [
    h("div", { class: "head" }, h("div", {}, h("h1", {}, "How it works"), h("p", { class: "muted" }, "Helo helps families understand every letter and act on it in time. It explains and never advises."))),
    h("section", { class: "panel" }, h("h2", {}, "What happens to a letter"),
      h("ol", { class: "how" }, STEPS.map(([name, text, who]) => h("li", {}, h("strong", {}, name), h("p", {}, text), h("span", {}, tag(who)))))),
    h("div", { class: "columns" },
      h("section", { class: "panel" }, h("h2", {}, "Models"),
        s.readers.length ? h("ul", { class: "list" }, s.readers.map((r) => h("li", {}, h("div", {}, h("strong", {}, r.name), r.id === s.default_reader ? " reads every letter, unless you choose another one at the top" : null, h("div", { class: "small muted" }, `${r.version} · ${r.languages.map((l) => LANGUAGE[l]).join(", ")}`)),
          r.local ? mark("good", "On your computer or network") : mark("check", "Outside, no real letters")))) : h("p", {}, "No model was found."),
        h("details", {}, h("summary", {}, "Where Helo looked"), h("ul", { class: "list small" }, s.checked.map((c) => h("li", {}, c.name, h("span", { class: "muted" }, c.note))))),
        h("p", { class: "small muted" }, "Qwen through Strata appears once it is installed, and models downloaded with the Unsloth app appear by themselves. Helo loads them without a network connection, and the app can stay closed. Close a model in the app first if it is open there, because both together may not fit in memory. Ollama and LM Studio models appear while those programs run. For another computer in your network, set ", h("code", {}, "HELO_MODEL_SERVERS"), " to its numbered address.")),
      h("section", { class: "panel" }, h("h2", {}, "Keeping real letters private"),
        s.private_ready ? h("ul", { class: "list" },
          h("li", {}, h("div", {}, "Folder outside the project", h("div", { class: "small" }, s.demo ? "Demo: an empty folder that is deleted afterwards" : h("code", {}, s.private_folder))), mark("good", "Yes")),
          h("li", {}, "Not inside a cloud folder", safe.in_cloud ? mark("bad", "It is. Move it") : mark("good", "Yes")),
          h("li", {}, "Disk is encrypted", safe.disk_encrypted == null ? mark("check", "Unknown") : safe.disk_encrypted ? mark("good", "Yes") : mark("bad", "No. Turn it on")),
          h("li", {}, "Real letters go to local models only", mark("good", "Enforced")),
          s.network ? h("li", {}, h("div", {}, "Other devices in your network need the access code", h("div", { class: "small muted" }, `${s.network}. The connection is not encrypted, so use it only in a network you trust.`)), mark("good", "Enforced"))
            : h("li", {}, "Workbench reachable from this computer only", mark("good", "Enforced"))) : privateSetup(app))),
    h("section", { class: "panel" }, h("h2", {}, "Deadline rules"),
      h("div", { class: "notice check" }, h("p", {}, "No lawyer has reviewed these rules yet. Use them for testing, and check every real deadline yourself.")),
      h("div", { class: "scroll" }, h("table", {}, h("thead", {}, h("tr", {}, ["Letter", "Time to react", "Counts from", "If it ends on a weekend or holiday", "Source"].map((t) => h("th", {}, t)))),
        h("tbody", {}, rules.map((r) => h("tr", {}, h("td", {}, r.letter),
          h("td", {}, r.unit === "calendar_months" ? "Until the end of the 2nd month after" : `${r.number} ${UNITS[r.unit][r.number === 1 ? 0 : 1]}`),
          h("td", {}, STARTS[r.starts_with]),
          h("td", {}, r.weekend_moves === true ? "Moves to the next working day" : r.weekend_moves === false ? "Stays" : "Not settled. Earlier date shown"),
          h("td", {}, h("a", { href: r.source, target: "_blank", rel: "noreferrer" }, "Law or official page"), h("div", { class: "small muted" }, `checked ${day(r.checked)}`))))))),
      h("p", { class: "small muted" }, "Only the nine holidays that apply in every state are used. Leaving out a state holiday can make a deadline earlier, never later.")),
    h("section", { class: "panel" }, h("h2", {}, "Where this is going"),
      h("ol", { class: "how" }, PHASES.map(([name, when, text], i) => h("li", { "aria-current": i === 0 ? "step" : null }, h("strong", {}, name), h("p", {}, text), h("span", { class: "small muted" }, when)))),
      h("p", {}, "The goal after that: one product for families in Germany, usable online, on a device in an office, or on your own computer.")),
  ];
}
