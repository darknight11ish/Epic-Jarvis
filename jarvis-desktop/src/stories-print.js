/**
 * stories-print.js - "Print family copies", after Finish. What to sort out, how big the book
 * will be, and a message to copy to a printer. ATLAS ORDERS AND PAYS NOTHING, and sends nothing.
 * window.StoriesPrint.node() is one element the Finish screen puts at the bottom.
 */
const S = window.Stories;
const { el, state } = S;

const body = el("div", { class: "st-print-body" });
const root = el("section", { class: "st-card st-print", "aria-labelledby": "st-print-title" },
  el("h3", { id: "st-print-title" }, "Print family copies"), body);

let owner = "";
let asked = 0;

async function load() {
  const person = state.personId;
  if (!person) return;
  const ask = ++asked;
  const res = await S.do({ do: "publish_check", person });
  if (ask !== asked || person !== state.personId) return;
  owner = person;
  draw(res);
}

async function set(change) {
  const res = await S.do({ do: "publish_set", person: owner, ...change });
  if (!res.ok) S.say(res);
  await load();
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    S.toast("Message copied. Paste it into an email to a printer.");
  } catch {
    S.toast("It could not be copied. Select the words and press Ctrl and C.", true);
  }
}

function pick(key, label, list, value, change) {
  const select = el("select", { "data-k": `pr-${key}`, id: `st-pr-${key}` },
    list.map((o) => el("option", { value: o.id }, o.name)));
  select.value = value;
  select.addEventListener("change", () => set(change(select.value)));
  return S.box(label, select);
}

function draw(res) {
  if (!res.ok) return body.replaceChildren(el("p", { class: "st-quiet-text" }, res.said));
  const d = state.desk || {};
  const kept = res.kept;
  const answers = [{ id: "", name: "Not asked yet" }, ...(d.people_answers || [])];
  const art = [{ id: "", name: "Pick one" }, ...(d.cover_art_from || [])];
  const about = (list, id) => ((list || []).find((x) => x.id === id) || {}).about || "";
  const copies = el("input", { type: "number", min: 1, max: 2000, value: kept.copies, "data-k": "pr-copies",
    id: "st-pr-copies" });
  copies.addEventListener("change", () => set({ copies: Math.round(Number(copies.value)) }));
  const tick = (key, label, on, change) => el("label", { class: "st-check" },
    el("input", { type: "checkbox", checked: on, "data-k": `pr-${key}`,
      onchange: (e) => set(change(e.target.checked)) }), el("span", {}, label));
  const at = document.activeElement;
  const focus = at && body.contains(at) ? at.dataset.k : "";
  body.replaceChildren(...[
    el("p", { class: "st-quiet-text" }, res.said),
    el("ul", { class: "st-checks" }, res.rows.map((r) => el("li", { class: r.ok ? "ok" : "warn" },
      el("span", { class: "st-mark", "aria-hidden": "true" }, r.ok ? "✓" : "!"),
      el("div", {}, el("p", {}, el("span", { class: "st-sr" }, r.ok ? "Done: " : "Still to do: "), r.say),
        r.do ? el("p", { class: "st-quiet-text" }, r.do) : null)))),
    el("div", { class: "st-cols" },
      el("div", { class: "st-stack-col" },
        pick("size", "Book size", d.print_sizes || [], kept.size, (v) => ({ size: v })),
        el("p", { class: "st-quiet-text" }, about(d.print_sizes, kept.size)),
        pick("binding", "How it is held together", d.bindings || [], kept.binding, (v) => ({ binding: v })),
        el("p", { class: "st-quiet-text" }, about(d.bindings, kept.binding)),
        S.box("How many copies", copies),
        pick("art", "Where the cover picture comes from", art, kept.art, (v) => ({ art: v }))),
      el("div", { class: "st-stack-col" },
        el("h4", {}, "People named in it"),
        res.people.length ? res.people.map((p, i) => pick(`who-${i}`, p.name, answers, p.answer,
          (v) => ({ name: p.name, answer: v }))) : el("p", { class: "st-quiet-text" }, "No names found.")),
      el("div", { class: "st-stack-col" },
        res.photos.length ? el("h4", {}, "Photos that may be printed") : null,
        res.photos.map((p, i) => tick(`photo-${i}`, p.name, p.ok, (ok) => ({ photo: p.id, ok }))),
        tick("own", "No songs, poems or long passages from someone else's book are copied into it.",
          kept.own_words, (v) => ({ own_words: v })))),
    res.notices.length ? el("ul", { class: "st-before" }, res.notices.map((n) => el("li", {}, n))) : null,
    el("h4", {}, "A message for a printer"),
    el("p", { class: "st-tip" }, res.quote),
    el("div", { class: "st-row" }, el("button", { type: "button", class: "st-btn st-primary", "data-k": "pr-copy",
      onclick: () => copy(res.quote) }, "Copy the message")),
    el("ul", { class: "st-how-tips" }, res.tips.map((t) => el("li", {}, t)))].filter(Boolean));
  if (focus) {
    const back = body.querySelector(`[data-k="${CSS.escape(focus)}"]`);
    if (back) back.focus({ preventScroll: true });
  }
}

S.on("open", () => {
  asked++;
  owner = "";
  body.replaceChildren();
});
S.on("tab", (tab) => tab === "finish" && load());
S.on("person", () => state.tab === "finish" && load());

window.StoriesPrint = { node: () => root };
