/**
 * "Subscriptions and posts" (Brain, Work; backend/jarvis_my_lists.py): the
 * subscription list and the Facebook drafts, to see and change with buttons.
 * The same changes can be said in chat or to Atlas Live on either app.
 *
 * Every change is the PC's own (its words come back and are shown). Removing
 * takes two presses. Nothing is posted and no company is contacted.
 */

export const MY_LISTS = {
  open: "Show my lists",
  close: "Close",
  subs: "Subscriptions",
  posts: "Facebook drafts",
  noSubs: "None yet. Say or type: add a subscription: Netflix, £10.99 a month, renews on the 5th.",
  noPosts: "None yet. Say or type: draft a facebook post for Garden Club on Saturday at 10 saying your words.",
  lead: "Remind me before a subscription renews",
  off: "Off",
  again: "Press again to remove",
  say: "You can also change these by saying it, on either app: \"change the price of Netflix to £12\", \"stop reminding me about Netflix\", \"change the Garden Club post to say ...\".",
};

export const LEADS = [-1, 0, 1, 3, 5, 7, 14, 30];

/** How a number of days reads in the list. Pure, for tests. */
export function leadName(n) {
  if (n < 0) return MY_LISTS.off;
  if (n === 0) return "On the day";
  return `${n} day${n === 1 ? "" : "s"} before`;
}

/** The PC's answer: the body, or an Error with the PC's own words. */
export function read(answer) {
  const body = answer && answer.body;
  if (body && body.ok) return body;
  throw new Error((body && body.said) || "Atlas did not answer in a way this app can read.");
}

function el(doc, tag, text, cls) {
  const node = doc.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(doc, text, onClick) {
  const b = el(doc, "button", text, "btn small");
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

/** A button that only acts on its second press. */
function twice(doc, text, act) {
  let armed = false;
  const b = button(doc, text, () => {
    if (armed) { act(); return; }
    armed = true;
    b.textContent = MY_LISTS.again;
  });
  return b;
}

/** A box with its own button: the box's words are sent when pressed. */
function field(doc, label, value, verb, send, tag = "input") {
  const wrap = el(doc, "div", undefined, "row-actions");
  const box = el(doc, tag, undefined, "field");
  if (tag === "input") box.type = "text";
  else box.rows = 4;
  box.value = value;
  box.setAttribute("aria-label", label);
  box.placeholder = label;
  wrap.append(box, button(doc, verb, () => send(box.value)));
  return wrap;
}

function leadSelect(doc, value, label, onPick) {
  const select = el(doc, "select", undefined, "field");
  select.setAttribute("aria-label", label);
  const choices = LEADS.includes(value) ? LEADS : [...LEADS, value].sort((a, b) => a - b);
  for (const n of choices) {
    const o = el(doc, "option", leadName(n));
    o.value = String(n);
    select.appendChild(o);
  }
  select.value = String(value);
  select.addEventListener("change", () => onPick(select.value));
  return select;
}

/** Draws both lists. `change(do, id, value)` sends one change. */
export function paintLists(host, view, change, doc = globalThis.document) {
  host.replaceChildren();
  host.appendChild(el(doc, "h3", MY_LISTS.subs, "subhead"));
  const lead = el(doc, "label", MY_LISTS.lead, "lbl");
  lead.appendChild(leadSelect(doc, view.default_lead, MY_LISTS.lead,
    (v) => change("default_lead", "", v)));
  // "Off" is a choice for one entry, not for all of them.
  const all = lead.children[lead.children.length - 1];
  if (all.children[0] && all.children[0].value === "-1") all.children[0].hidden = true;
  host.appendChild(lead);
  if (!view.subscriptions.length) host.appendChild(el(doc, "p", MY_LISTS.noSubs, "empty"));
  for (const s of view.subscriptions) {
    const box = el(doc, "div", undefined, "my-list-entry");
    box.appendChild(el(doc, "p", `${s.line}${s.cancelled ? " (cancelled)" : ""}`));
    if (s.signin) box.appendChild(el(doc, "p", s.signin, "note"));
    if (s.cancel) box.appendChild(el(doc, "p", `To cancel: ${s.cancel}`, "note"));
    box.append(
      field(doc, `Price of ${s.name}`, s.price, "Save price", (v) => change("sub_price", s.id, v)),
      field(doc, `Renewal date of ${s.name}`, s.renews, "Save date", (v) => change("sub_date", s.id, v)),
      field(doc, `Name of ${s.name}`, s.name, "Rename", (v) => change("sub_name", s.id, v)),
    );
    const actions = el(doc, "div", undefined, "row-actions");
    if (!s.cancelled) {
      actions.append(
        leadSelect(doc, s.lead, `Reminder for ${s.name}`, (v) => change("sub_lead", s.id, v)),
        button(doc, "I cancelled it", () => change("sub_cancelled", s.id, "")),
      );
    }
    actions.append(twice(doc, "Remove", () => change("sub_remove", s.id, "")));
    box.appendChild(actions);
    host.appendChild(box);
  }
  host.appendChild(el(doc, "h3", MY_LISTS.posts, "subhead"));
  if (!view.posts.length) host.appendChild(el(doc, "p", MY_LISTS.noPosts, "empty"));
  for (const p of view.posts) {
    const box = el(doc, "div", undefined, "my-list-entry");
    box.appendChild(el(doc, "p", `${p.group}${p.when ? ` (${p.when})` : " (no reminder)"}`));
    if (p.picture) box.appendChild(el(doc, "p", `Picture to attach: ${p.picture}`, "note"));
    box.append(
      field(doc, `Words for ${p.group}`, p.body, "Save words", (v) => change("post_words", p.id, v), "textarea"),
      field(doc, "When, like Saturday at 10", "", "Set time", (v) => change("post_time", p.id, v)),
      field(doc, `Group for ${p.group}`, p.group, "Rename", (v) => change("post_group", p.id, v)),
    );
    const actions = el(doc, "div", undefined, "row-actions");
    actions.append(twice(doc, "Delete", () => change("post_remove", p.id, "")));
    box.appendChild(actions);
    host.appendChild(box);
  }
}

/** Mounts the card into `host`. `deps`: invoke, toast. */
export function mountMyLists(host, deps, doc = globalThis.document) {
  if (!host) return null;
  const panel = el(doc, "div");
  panel.hidden = true;
  const start = el(doc, "div", undefined, "row-actions");
  const openButton = button(doc, MY_LISTS.open, () => (panel.hidden ? open() : close()));
  start.append(openButton);
  host.replaceChildren(el(doc, "p", MY_LISTS.say, "note"), start, panel);
  const say = (error, tone = "bad") => deps.toast(String((error && error.message) || error), tone);
  let busy = false;

  function close() {
    panel.hidden = true;
    panel.replaceChildren();
    openButton.textContent = MY_LISTS.open;
  }

  async function open() {
    try {
      paintLists(panel, read(await deps.invoke("my_lists_get")), change, doc);
    } catch (error) {
      say(error);
      return;
    }
    panel.hidden = false;
    openButton.textContent = MY_LISTS.close;
  }

  async function change(verb, id, value) {
    if (busy) return;
    busy = true;
    try {
      const got = read(await deps.invoke("my_lists_do", { body: { do: verb, id, value } }));
      paintLists(panel, got, change, doc);
      say(got.said, "good");
    } catch (error) {
      say(error);
    } finally {
      busy = false;
    }
  }

  return { open, close };
}
