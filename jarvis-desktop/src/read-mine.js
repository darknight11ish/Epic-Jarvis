/**
 * "Read aloud" under a message the OWNER sent, in the voice for their own
 * messages (Settings, "Voice for my messages"). One reader per window; a
 * second press stops.
 *
 * The sound comes from the same PC voice path as an answer's (`speak_reply`),
 * with `mine`: the PC first hides any password or code (`mine: "words"`, on the
 * whole message, before it is cut up) and then speaks each piece. Never a
 * browser speech voice.
 *
 * @module read-mine
 */

export const READ_MINE = "Read aloud";
export const STOP_MINE = "Stop reading";
export const READ_MINE_FAILED = "Jarvis's voice could not read this aloud.";
const PIECE_MAX = 500;

/** A message cut into pieces one request each, at sentence ends where it can. */
export function minePieces(text) {
  let rest = String(text == null ? "" : text).replace(/[*_`#]/g, " ").replace(/\s+/g, " ").trim();
  const out = [];
  while (rest) {
    let take = rest.length;
    if (take > PIECE_MAX) {
      const head = rest.slice(0, PIECE_MAX);
      const stop = Math.max(head.lastIndexOf(". "), head.lastIndexOf("! "), head.lastIndexOf("? "));
      const space = head.lastIndexOf(" ");
      take = stop >= 120 ? stop + 1 : space > 0 ? space : PIECE_MAX;
    }
    out.push(rest.slice(0, take).trim());
    rest = rest.slice(take).trim();
  }
  return out.filter(Boolean);
}

/**
 * @param {object} deps `invoke(cmd, args)` -> Promise, `play(uri)` -> {done, stop},
 *   `onFail(why)`, `beforeStart()` (silence anything else first).
 */
export function createMineReader({ invoke, play = playClip, onFail = () => {}, beforeStart = () => {} }) {
  let token = 0;
  let active = null; // { key, button, stopClip }

  function paint(button, reading) {
    if (!button) return;
    button.textContent = reading ? STOP_MINE : READ_MINE;
    button.setAttribute("aria-pressed", reading ? "true" : "false");
  }

  function stop() {
    token += 1;
    const was = active;
    active = null;
    if (!was) return;
    if (was.stopClip) was.stopClip();
    paint(was.button, false);
  }

  async function run(mine, now, text) {
    try {
      const words = await invoke("speak_reply", { text, mine: "words" });
      for (const piece of minePieces(words)) {
        if (token !== now) return;
        const uri = await invoke("speak_reply", { text: piece, mine: "say" });
        if (token !== now) return;
        const clip = play(uri);
        mine.stopClip = clip.stop;
        await clip.done;
      }
    } catch (error) {
      if (token !== now) return;
      const failed = mine.button;
      stop();
      if (failed) failed.textContent = READ_MINE_FAILED;
      onFail(READ_MINE_FAILED, error);
      return;
    }
    if (token === now) stop();
  }

  /** Read `text`, or stop when this same one (`key`) is being read. */
  function press(text, button, key = button) {
    const again = active && active.key === key;
    stop();
    if (again || !String(text || "").trim()) return Promise.resolve();
    beforeStart();
    const mine = { key, button, stopClip: null };
    active = mine;
    paint(button, true);
    return run(mine, token, String(text));
  }

  /** A redraw replaced the button of the one being read: paint the new one. */
  function adopt(button, key) {
    if (active && active.key === key) {
      active.button = button;
      paint(button, true);
    }
  }

  return { press, stop, adopt };
}

/** One clip on an `Audio` element. `stop` also settles `done`. */
export function playClip(uri) {
  const audio = new Audio(uri);
  let settle = () => {};
  const done = new Promise((resolve, reject) => {
    settle = resolve;
    audio.onended = () => resolve();
    audio.onerror = () => reject(new Error("the clip could not be played"));
    Promise.resolve(audio.play()).catch(reject);
  });
  return {
    done,
    stop() {
      audio.onended = null;
      audio.onerror = null;
      try { audio.pause(); } catch { /* already stopped */ }
      settle();
    },
  };
}

/** "Stop everything" silences it too (Rust emits it to every window). */
export function stopOnStopEverything(reader) {
  const events = globalThis.window && window.__TAURI__ && window.__TAURI__.event;
  if (!events || typeof events.listen !== "function") return;
  try {
    const pending = events.listen("stop-everything", () => reader.stop());
    if (pending && typeof pending.catch === "function") pending.catch(() => {});
  } catch { /* no events here */ }
}
