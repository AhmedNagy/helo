// Small helpers. Text from documents only ever becomes text nodes, never HTML.
export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props ?? {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") for (const [p, x] of Object.entries(v)) el.style.setProperty(p, x);
    else if (["value", "checked", "disabled", "selected", "htmlFor"].includes(k)) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...children.flat(Infinity).filter((c) => c != null && c !== false));
  return el;
}

export async function api(path, { method = "GET", body, form } = {}) {
  const response = await fetch("/api" + path, {
    method, headers: { "X-Helo": "1", ...(body ? { "Content-Type": "application/json" } : {}) }, body: form ?? (body ? JSON.stringify(body) : undefined),
  }).catch(() => { throw new Error("The workbench is not running any more. Start it again in the terminal."); });
  if (response.status === 401) location.replace("/sign-in");
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That did not work. Please try again.");
  return data;
}

let timer;
export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  clearTimeout(timer);
  timer = setTimeout(() => (box.textContent = ""), 7000);
}
export const guard = (fn) => async (event) => { try { await fn(event); } catch (e) { toast(e.message); } };

export const mark = (kind, text) => h("span", { class: "mark " + kind, "data-sign": { good: "✓", check: "?", bad: "✕", off: "–" }[kind] ?? "" }, text);
export const tag = (text) => h("span", { class: "tag" }, text);

export const LANGUAGE = { de: "German", en: "English", ar: "Arabic" };
export const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;

export function day(iso, weekday = false) {
  if (!iso) return "–";
  return new Date(iso + "T12:00").toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", ...(weekday ? { weekday: "long" } : {}) });
}
export function daysLeft(iso) {
  const now = new Date(); now.setHours(12, 0, 0, 0);
  const n = Math.round((new Date(iso + "T12:00") - now) / 864e5);
  return n === 0 ? "today" : n === 1 ? "tomorrow" : n > 700 ? `in about ${Math.round(n / 365)} years` : n > 100 ? `in about ${Math.round(n / 30.4)} months` : n > 0 ? `in ${n} days` : n === -1 ? "yesterday" : `${-n} days ago`;
}

export function segments(options, current, choose, label) {
  return h("div", { class: "segments", role: "group", "aria-label": label },
    options.map(([value, text]) => h("button", { type: "button", "aria-pressed": String(value === current), onclick: () => choose(value) }, text)));
}
export const select = (options, value, props = {}) =>
  h("select", props, options.map(([v, text]) => h("option", { value: v, selected: v === value }, text)));
export const field = (text, input, help) => h("label", { class: "field" }, h("span", {}, text), input, help && h("span", { class: "small muted" }, help));
export const check = (text, checked, props = {}, help) =>
  h("label", { class: "check" }, h("input", { type: "checkbox", checked, ...props }), h("span", {}, text, help && h("span", { class: "small muted" }, " ", help)));

export function ask(title, text, action, danger = false) {
  return new Promise((resolve) => {
    const done = (answer) => { box.close(); box.remove(); resolve(answer); };
    const box = h("dialog", { "aria-label": title, oncancel: (e) => { e.preventDefault(); done(false); } },
      h("form", { onsubmit: (e) => { e.preventDefault(); done(true); } },
        h("h2", {}, title), h("p", {}, text),
        h("div", { class: "row" }, h("button", { class: danger ? "danger" : "main" }, action), h("button", { type: "button", onclick: () => done(false) }, "Keep it as it is"))));
    document.body.append(box);
    box.showModal();
  });
}
