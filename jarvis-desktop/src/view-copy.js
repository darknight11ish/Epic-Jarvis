/**
 * "Make a view copy" (Brain, History; backend/jarvis_view_copy.py,
 * docs/SHARING-VIEW-ONLY-DESIGN.md): one locked file of the chat messages or
 * Story desk pages the person ticks, to send to someone themselves.
 *
 * Nothing is ticked for them and there is no "select all". The PC raises one
 * approval card listing every item; this page never answers it. The six-word
 * passphrase comes from the PC once, is shown until "I have them" is pressed,
 * and is kept nowhere.
 */

export const VIEW_COPY = {
  title: "Make a view copy",
  about: "Put chat messages or story pages you tick into one locked file, to send to someone yourself. They can read it and nothing else.",
  warning: "Once they have opened it you can't take it back: they can copy it, photograph it or pass it on.",
  open: "Choose what to include",
  close: "Close",
  read: "Read each one before you tick it: even an ordinary answer can repeat something private.",
  pick: "Pick a chat or a person",
  none: "Nothing to pick from yet.",
  forLabel: "Who is it for?",
  themselves: (name) => `This copy is for ${name} themselves`,
  agreed: (name) => `${name} has agreed to this person seeing it`,
  preview: "Show what they will see",
  make: "Make the locked file",
  waiting: "Waiting for your yes on the approval card.",
  words: "The six words that open it. They are shown only now. Write them down, and send them a different way from the file (say them on the phone).",
  done: "I have them",
  lost: "The six words are gone, so that file cannot be opened. Make the copy again.",
  copies: "Copies made",
};

/** What the person ticked and typed, as the PC reads it. Pure, for tests. */
export function bodyOf(verb, state) {
  const body = {
    do: verb,
    for: String(state.forName || "").trim(),
    kind: state.kind,
    id: state.id,
    picks: [...state.picks],
  };
  if (state.kind === "person") {
    if (state.toThem) body.to_them = true;
    else if (state.agreed) body.agreed = true;
  }
  return body;
}

/** The PC's answer: the body, or an Error with the PC's own words. */
export function read(answer) {
  const body = answer && answer.body;
  if (body && body.ok) return body;
  throw new Error((body && body.said) || "Atlas did not answer in a way this app can read.");
}

/** The tickable rows of one chat or person. Pure, for tests. */
export function rowsOf(kind, body) {
  if (kind === "chat") {
    return (body.lines || []).map((l) => ({
      key: l.n,
      title: l.who,
      text: l.locked ? "" : l.text,
      locked: l.locked || "",
      warnings: l.warnings || [],
    }));
  }
  return (body.pages || []).map((p) => ({
    key: p.id,
    title: `${p.title} (${p.state_name})`,
    text: p.text || "",
    locked: p.locked || "",
    warnings: p.warnings || [],
  }));
}

function el(doc, tag, text, cls) {
  const node = doc.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function button(doc, text, onClick, cls = "btn small") {
  const b = el(doc, "button", text, cls);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

function tickRow(doc, label, checked, onChange) {
  const wrap = el(doc, "label", undefined, "view-copy-tick");
  const box = el(doc, "input");
  box.type = "checkbox";
  box.checked = checked;
  box.addEventListener("change", () => onChange(box.checked));
  wrap.append(box, el(doc, "span", label));
  return wrap;
}

/** Draws the rows with their ticks. `picks` is the live Set. */
export function paintRows(host, rows, picks, doc = globalThis.document) {
  host.replaceChildren();
  for (const row of rows) {
    const wrap = el(doc, "div", undefined, "view-copy-line");
    if (row.locked) {
      wrap.append(el(doc, "p", `${row.title}: not allowed in a copy. ${row.locked}`, "note"));
    } else {
      wrap.append(tickRow(doc, row.title, picks.has(row.key), (on) => {
        if (on) picks.add(row.key);
        else picks.delete(row.key);
      }));
      wrap.append(el(doc, "div", row.text, "view-copy-text"));
      for (const w of row.warnings) wrap.append(el(doc, "p", `Check: ${w}.`, "note view-copy-warn"));
    }
    host.appendChild(wrap);
  }
}

/** Mounts the card into `host`. `deps`: invoke, toast, showing(), wait(ms). */
export function mountViewCopy(host, deps, doc = globalThis.document) {
  if (!host) return null;
  const wait = deps.wait || ((ms) => new Promise((r) => setTimeout(r, ms)));
  const state = { kind: "", id: "", name: "", forName: "", picks: new Set(), toThem: false, agreed: false };
  const get = async (query) => read(await deps.invoke("view_copy_get", { query }));
  const post = async (body) => read(await deps.invoke("view_copy_do", { body }));
  const say = (error) => deps.toast(String((error && error.message) || error), "bad");

  const start = el(doc, "div", undefined, "row-actions");
  const panel = el(doc, "div");
  const passwords = el(doc, "div");
  panel.hidden = true;
  const openButton = button(doc, VIEW_COPY.open, () => (panel.hidden ? open() : close()));
  start.append(openButton);
  host.replaceChildren(
    el(doc, "p", VIEW_COPY.about, "note"),
    el(doc, "p", VIEW_COPY.warning, "note"),
    start,
    panel,
    passwords,
  );

  function close() {
    panel.hidden = true;
    panel.replaceChildren();
    state.picks.clear();
    openButton.textContent = VIEW_COPY.open;
  }

  async function open() {
    let home;
    try {
      home = await get({ what: "home" });
    } catch (error) {
      say(error);
      return;
    }
    panel.hidden = false;
    openButton.textContent = VIEW_COPY.close;
    state.kind = "";
    state.picks.clear();

    const select = el(doc, "select", undefined, "field");
    select.setAttribute("aria-label", VIEW_COPY.pick);
    const choices = [{ value: "", label: VIEW_COPY.pick }]
      .concat(home.chats.map((c) => ({ value: `chat:${c.id}`, label: `Chat: ${c.title}`, name: c.title })))
      .concat(home.people.map((p) => ({ value: `person:${p.id}`, label: `Story desk: ${p.name}`, name: p.name })));
    for (const choice of choices) {
      const o = el(doc, "option", choice.label);
      o.value = choice.value;
      select.appendChild(o);
    }
    const rows = el(doc, "div");
    const form = el(doc, "div");
    const preview = el(doc, "div", undefined, "view-copy-preview");
    select.addEventListener("change", () => choose(select.value, choices, rows, form, preview));
    panel.replaceChildren(select, rows, form, preview);
    if (choices.length === 1) panel.appendChild(el(doc, "p", VIEW_COPY.none, "empty"));
    for (const note of home.notes || []) panel.appendChild(el(doc, "p", note, "note"));
    paintCopies(panel, home.copies || []);
  }

  function paintCopies(into, copies) {
    if (!copies.length) return;
    into.appendChild(el(doc, "h3", VIEW_COPY.copies));
    const list = el(doc, "ul");
    for (const c of copies.slice(0, 20)) {
      const day = new Date((c.at || 0) * 1000).toLocaleDateString();
      list.appendChild(el(doc, "li", `${day}: ${c.what}, ${c.count} for ${c.for} (${c.file})`));
    }
    into.appendChild(list);
  }

  async function choose(value, choices, rows, form, preview) {
    rows.replaceChildren();
    form.replaceChildren();
    preview.replaceChildren();
    state.picks.clear();
    state.toThem = false;
    state.agreed = false;
    const [kind, ...rest] = value.split(":");
    state.kind = kind;
    state.id = rest.join(":");
    if (!kind) return;
    let body;
    try {
      body = await get({ what: kind, id: state.id });
    } catch (error) {
      say(error);
      return;
    }
    // Another choice was made while the PC was answering.
    if (state.kind !== kind || state.id !== rest.join(":")) return;
    paintRows(rows, rowsOf(kind, body), state.picks, doc);
    const careful = el(doc, "p", VIEW_COPY.read, "note");
    rows.replaceChildren(careful, ...rows.children);

    const who = el(doc, "input", undefined, "field");
    who.type = "text";
    who.maxLength = 60;
    who.placeholder = VIEW_COPY.forLabel;
    who.setAttribute("aria-label", VIEW_COPY.forLabel);
    who.value = state.forName;
    who.addEventListener("input", () => { state.forName = who.value; });
    form.appendChild(who);
    if (kind === "person") {
      form.appendChild(tickRow(doc, VIEW_COPY.themselves(body.name), false, (on) => { state.toThem = on; }));
      form.appendChild(tickRow(doc, VIEW_COPY.agreed(body.name), false, (on) => { state.agreed = on; }));
    }
    const actions = el(doc, "div", undefined, "row-actions");
    actions.append(
      button(doc, VIEW_COPY.preview, () => show(preview)),
      button(doc, VIEW_COPY.make, () => make(preview)),
    );
    form.appendChild(actions);
  }

  async function show(preview) {
    preview.replaceChildren();
    let got;
    try {
      got = await post(bodyOf("preview", state));
    } catch (error) {
      say(error);
      return;
    }
    preview.append(el(doc, "h3", got.title), el(doc, "p", `For ${got.to}.`), el(doc, "p", got.opening));
    for (const item of got.items) {
      preview.append(el(doc, "h4", item.heading), el(doc, "div", item.text, "view-copy-text"));
    }
    if (got.warnings.length) preview.appendChild(el(doc, "p", `Check: some of it ${got.warnings.join("; ")}.`, "note view-copy-warn"));
    if (got.names.length) preview.appendChild(el(doc, "p", `Names noticed (some may be missed): ${got.names.join(", ")}.`, "note"));
  }

  let making = false;
  async function make(preview) {
    if (making) return;
    making = true;
    try {
      const got = await post(bodyOf("make", state));
      close();
      passwords.replaceChildren(el(doc, "p", got.said || VIEW_COPY.waiting, "note"));
      await follow();
    } catch (error) {
      preview.replaceChildren();
      say(error);
    } finally {
      making = false;
    }
  }

  // Waits for the card, then shows the passphrase once. The PC forgets it as it
  // hands it over, so it is only asked for while this card can show it.
  async function follow() {
    for (let i = 0; i < 1800; i += 1) {
      await wait(2000);
      if (deps.showing && !deps.showing()) continue;
      let got;
      try {
        got = await get({ what: "result" });
      } catch {
        continue;
      }
      if (got.busy) continue;
      passwords.replaceChildren(el(doc, "p", got.said, "note"));
      if (got.passphrase) {
        const words = el(doc, "p", got.passphrase, "view-copy-words");
        passwords.append(
          el(doc, "p", VIEW_COPY.words),
          words,
          el(doc, "p", `Saved in ${got.folder}`, "note"),
          button(doc, VIEW_COPY.done, () => passwords.replaceChildren()),
        );
      } else if (got.file) {
        // Read too late, or already handed over: never a file with no way in, unsaid.
        passwords.append(el(doc, "p", VIEW_COPY.lost, "note view-copy-warn"));
      }
      return;
    }
  }

  return { open, close };
}
