/**
 * "Needs input" (2026-12-21): the kept chats whose last message is Atlas asking
 * something, across all conversations, each with the same question card the
 * chat showed. The PC works the list out (backend/jarvis_answer_buttons.py,
 * `GET /api/needs-input`); nothing here is stored.
 *
 * Answering from the list carries that chat on in the Jarvis bar and sends the
 * words as if typed (brain_continue_chat with `reply`), so the task goes on
 * without retyping. A card only sends words: anything the answer leads to still
 * raises its own approval card.
 */
import { drawButtons } from "./answer-buttons.js";

export const NEEDS_INPUT = {
  title: "Needs input",
  none: "Nothing is waiting on you.",
  note: "Chats where Atlas asked you something and is waiting. Answer here and the chat carries on.",
  poll: 20000,
};

/** The words of one entry, as the list draws them. Pure, for tests. */
export function itemsOf(view) {
  const raw = view && Array.isArray(view.items) ? view.items : [];
  return raw
    .filter((i) => i && typeof i.id === "string" && i.buttons && typeof i.buttons === "object")
    .map((i) => ({ id: i.id, title: String(i.title || "A chat"), buttons: i.buttons }));
}

export function paintNeedsInput(host, view, answer, doc = globalThis.document) {
  host.replaceChildren();
  const items = itemsOf(view);
  if (!items.length) {
    const p = doc.createElement("p");
    p.className = "empty";
    p.textContent = view && view.why ? String(view.why) : NEEDS_INPUT.none;
    host.appendChild(p);
    return 0;
  }
  for (const it of items) {
    const wrap = doc.createElement("div");
    wrap.className = "needs-input-item";
    const t = doc.createElement("p");
    t.className = "needs-input-title";
    t.textContent = it.title;
    const box = doc.createElement("div");
    box.className = "answer-choices";
    wrap.append(t, box);
    drawButtons(box, it.buttons, (words) => answer(it.id, String(words)), doc);
    host.appendChild(wrap);
  }
  return items.length;
}

/** Mounts the list into `host`. `deps`: invoke, toast, showing(). */
export function mountNeedsInput(host, deps) {
  if (!host) return null;
  let busy = false;
  const answer = async (id, words) => {
    try {
      await deps.invoke("brain_continue_chat", { id, reply: words });
      setTimeout(refresh, 1500);
    } catch (error) {
      deps.toast(String((error && error.message) || error), "bad");
    }
  };
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const view = await deps.invoke("get_needs_input");
      if (view) paintNeedsInput(host, view, answer);
    } catch (error) {
      host.replaceChildren();
      const p = document.createElement("p");
      p.className = "empty failed";
      p.textContent = `Could not read what is waiting on you: ${String((error && error.message) || error)}`;
      host.appendChild(p);
    } finally {
      busy = false;
    }
  }
  refresh();
  setInterval(() => { if (deps.showing()) refresh(); }, NEEDS_INPUT.poll);
  return { refresh };
}
