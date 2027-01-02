/* Loose ends (JARVIS-API.md section 267; jarvis_loose_ends.py): one quiet list
   of things that stopped half way, under Coming up. The PC gathers it; this
   only draws it. Nothing here runs or approves anything: "Copy what to say"
   puts a sentence on the clipboard for the owner to send themselves. Words from
   the PC go in as text only. */

export const WARN_FALLBACK = "These may be wrong. Atlas will look through your saved chats on this PC.";
export const EMPTY = "No loose ends right now.";
export const CATCH_UP = "Catch me up on a chat when I ask";
export const OLD_CARDS = "Delete old approval cards after that time too";

/** The lines in their four groups. */
export function groups(view) {
  const items = Array.isArray(view && view.items) ? view.items : [];
  return {
    sure: items.filter((i) => !i.guess && !i.older),
    guesses: items.filter((i) => i.guess && !i.older),
    older: items.filter((i) => i.older),
  };
}

export function createLooseEnds({ root, invoke, isTauri, toast, canAct, live, errorText }) {
  let view = null;
  let error = "";
  let showAll = false;
  let busy = false;
  let mine = []; // controls on screen, so a repaint lets go of the old ones

  const acting = (node) => {
    mine.push(node);
    live.add(node);
  };

  const make = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  };

  const button = (label, onClick, acts) => {
    const b = make("button", "btn small", label);
    b.type = "button";
    b.addEventListener("click", onClick);
    if (acts) acting(b);
    return b;
  };

  async function load() {
    if (!root || !isTauri) return;
    try {
      view = await invoke("get_loose_ends");
      error = "";
    } catch (e) {
      view = null;
      error = errorText(e);
    }
    paint();
  }

  /** One change. A 409 "are you sure?" is asked here and sent again. */
  async function change(body) {
    if (busy || !canAct()) return;
    busy = true;
    try {
      let out = await invoke("change_loose_ends", { body });
      if (out && out.needs_confirm) {
        if (!window.confirm(out.message)) return;
        out = await invoke("change_loose_ends", { body: { ...body, confirm: true } });
      }
      if (out && out.said) toast(out.said, "ok");
      const off = out && out.ask_off;
      if (off && window.confirm(off.question)) {
        await invoke("change_loose_ends", { body: { set: { types: { [off.type]: false } } } });
      }
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      busy = false;
      await load();
    }
  }

  async function copy(text) {
    try {
      await navigator.clipboard.writeText(text);
      toast("Copied. Paste it in the chat box and send it if you want to.", "ok");
    } catch (e) {
      toast(errorText(e), "bad");
    }
  }

  function line(item) {
    const row = make("div", "loose-end");
    const when = item.at ? new Date(item.at * 1000).toLocaleDateString() : "";
    row.append(make("p", "loose-end-title", item.title));
    row.append(make("p", "note", [item.why, when, item.where].filter(Boolean).join(" · ")));
    const bar = make("div", "loose-end-buttons");
    if (item.say) bar.append(button("Copy what to say", () => copy(item.say)));
    bar.append(button("Pick a time", async () => {
      await copy(item.remind_say);
      await change({ do: "keep", key: item.key });
    }, true));
    bar.append(button(item.pinned ? "Stop keeping" : "Keep",
      () => change({ do: item.pinned ? "unkeep" : "keep", key: item.key }), true));
    if (item.guess) {
      bar.append(button("Not unfinished", () => change({ do: "not_unfinished", key: item.key }), true));
    } else {
      bar.append(button("Done", () => change({ do: "done", key: item.key }), true));
      bar.append(button("Drop it", () => change({ do: "drop", key: item.key }), true));
    }
    row.append(bar);
    return row;
  }

  function choice(label, choices, value, key) {
    const wrap = make("label", "lbl", `${label} `);
    const select = make("select", "field");
    for (const c of choices || []) {
      const option = make("option", "", c.label);
      option.value = String(c.value);
      select.append(option);
    }
    select.value = String(value);
    select.addEventListener("change", () => {
      const raw = select.value;
      change({ set: { [key]: key === "show" ? raw : Number(raw) } });
    });
    acting(select);
    wrap.append(select);
    return wrap;
  }

  function toggle(label, checked, set) {
    const wrap = make("label", "lbl");
    const box = make("input", "switch");
    box.type = "checkbox";
    box.checked = checked;
    box.addEventListener("change", () => change({ set: set(box.checked) }));
    acting(box);
    wrap.append(box, make("span", "", label));
    return wrap;
  }

  function controls() {
    const box = make("details", "loose-end-settings");
    box.append(make("summary", "", "Loose ends settings"));
    box.append(toggle("Keep a list of loose ends", view.on, (on) => ({ on })));
    if (typeof view.catch_up === "boolean") {
      box.append(toggle(CATCH_UP, view.catch_up, (catch_up) => ({ catch_up })));
    }
    box.append(choice("What Loose ends shows", view.show_choices, view.show, "show"));
    box.append(make("p", "note", view.guess_warning || WARN_FALLBACK));
    box.append(choice("Fade after", view.fade_choices, view.fade_days, "fade_days"));
    box.append(choice("Delete after", view.delete_choices, view.delete_days, "delete_days"));
    if (typeof view.cards === "boolean") {
      box.append(toggle(OLD_CARDS, view.cards, (cards) => ({ cards })));
    }
    for (const t of view.types || []) {
      if (t.guess && view.show !== "guesses") continue;
      box.append(toggle(t.label, t.on, (on) => ({ types: { [t.id]: on } })));
    }
    box.append(button("Clear the list", () => change({ do: "clear" }), true));
    return box;
  }

  function paint() {
    for (const node of mine) live.remove(node);
    mine = [];
    root.replaceChildren();
    if (error) {
      root.append(make("p", "note", error));
      return;
    }
    if (!view) return;
    if (view.why) root.append(make("p", "note", view.why));
    const g = groups(view);
    const shown = view.shown || 5;
    if (view.on && !view.hidden) {
      if (!g.sure.length) root.append(make("p", "empty", EMPTY));
      for (const item of showAll ? g.sure : g.sure.slice(0, shown)) root.append(line(item));
      if (g.sure.length > shown) {
        root.append(button(showAll ? "Show fewer" : `Show all ${g.sure.length}`, () => {
          showAll = !showAll;
          paint();
        }));
      }
      for (const [title, list] of [["May be unfinished", g.guesses], ["Older", g.older]]) {
        if (!list.length) continue;
        const part = make("details", "loose-end-group");
        part.open = title !== "Older";
        part.append(make("summary", "", `${title} (${list.length})`));
        for (const item of list) part.append(line(item));
        root.append(part);
      }
    } else if (view.hidden && view.count) {
      root.append(make("p", "note", `${view.count} still open.`));
    }
    if (view.types && view.types.length) root.append(controls());
  }

  return { load };
}
