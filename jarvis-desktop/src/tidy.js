/**
 * "Tidy up" (2026-12-27; docs/JARVIS-API.md section 72): the PC's model fixes
 * the spelling, grammar and punctuation of one box's words. This shows what
 * changed and offers Undo. Nothing is sent or saved by it.
 */

const SHOWN = 12;

/** The last word of kept text, so "a comma was added" has something to sit on. */
function lastWord(text) {
  const found = String(text || "").match(/\S+\s*$/);
  return found ? found[0] : "";
}

/** The PC's parts as a short list of {before, after}. Pure. */
export function changeList(parts) {
  const out = [];
  let lead = "";
  for (const part of Array.isArray(parts) ? parts : []) {
    if (typeof part.t === "string") {
      lead = lastWord(part.t);
      continue;
    }
    const before = String(part.o || "");
    const after = String(part.n || "");
    // A change with no letters (a comma, a full stop) is shown with the word before it.
    const bare = !/[\p{L}\p{N}]/u.test(before + after);
    out.push({
      before: ((bare ? lead : "") + before).trim(),
      after: ((bare ? lead : "") + after).trim(),
    });
  }
  return out;
}

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

/**
 * `box` is the textarea, `strip` an empty element near it. `invoke` calls the
 * app; `say` reads a short line out; `onChange` runs after the words change.
 */
export function createTidy({ invoke, box, strip, say = () => {}, onChange = () => {} }) {
  let kept = null; // { before, after }
  let busy = false;

  function reset() {
    kept = null;
    strip.hidden = true;
    strip.replaceChildren();
  }

  function show(reply) {
    strip.replaceChildren();
    const changes = changeList(reply.parts);
    if (changes.length) {
      const list = make("ul", "tidy-changes");
      for (const change of changes.slice(0, SHOWN)) {
        const item = make("li", "tidy-change");
        if (change.before) item.append(make("del", "", change.before), " ");
        if (change.after) item.append(make("ins", "", change.after));
        list.append(item);
      }
      strip.append(list);
      if (changes.length > SHOWN) {
        strip.append(make("p", "tidy-more", `and ${changes.length - SHOWN} more`));
      }
    }
    if (reply.said) strip.append(make("p", "tidy-said", reply.said));
    if (kept) {
      const back = make("button", "tidy-undo", "Undo");
      back.type = "button";
      back.addEventListener("click", undo);
      strip.append(back);
    }
    strip.hidden = !strip.childElementCount;
  }

  function set(text) {
    box.value = text;
    onChange();
  }

  function undo() {
    if (!kept || box.value !== kept.after) {
      say("There is nothing to undo.");
      return;
    }
    const { before } = kept;
    reset();
    set(before);
    say("Put back as it was.");
  }

  /** Tidy the box, or change it the way a spoken command asked (`how`). */
  async function run(how = "") {
    if (how === "undo") {
      undo();
      return;
    }
    if (busy) return;
    const text = box.value;
    if (!text.trim()) {
      say("There is nothing written to tidy.");
      return;
    }
    busy = true;
    reset();
    strip.append(make("p", "tidy-said", how ? "Changing it…" : "Tidying…"));
    strip.hidden = false;
    try {
      const reply = await invoke("tidy_text", { text, how: how || null });
      reset();
      if (box.value !== text) {
        say("You changed the words while Atlas was working, so nothing was replaced.");
        return;
      }
      if (reply.text !== text) {
        kept = { before: text, after: reply.text };
        set(reply.text);
      }
      show(reply);
      say(reply.said || (kept ? "Tidied. Undo is below." : "Nothing changed."));
    } catch (error) {
      reset();
      const why = String((error && error.message) || error);
      strip.append(make("p", "tidy-said", why));
      strip.hidden = false;
      say(why);
    } finally {
      busy = false;
    }
  }

  // Once the words move on, the old Undo no longer means anything.
  box.addEventListener("input", () => {
    if (kept && box.value !== kept.after) reset();
  });

  return { run, undo, reset };
}
