/**
 * Settings, "When Atlas speaks up": whether it shows on this computer (kept
 * here, offers.js HERE_KEY), and the PC's two switches with how many a day
 * (GET/POST /api/offers). No card either way. Each switch is painted from what
 * was really saved, never from the click.
 *
 * @module offers-settings
 */
import { WORDS, perDayLine, setShownHere, shownHere } from "./offers.js";

const $ = (id) => document.getElementById(id);
const here = $("atlas-offers-here");
if (here) {
  const invoke = globalThis.__TAURI__?.core?.invoke;
  const status = $("atlas-offers-status");
  const count = $("atlas-offers-count");
  const pc = {
    questions: $("atlas-offers-questions"),
    ideas: $("atlas-offers-ideas"),
    notice_busy: $("atlas-offers-busy"),
  };
  const hints = $("atlas-offers-hints");
  const say = (text) => { if (status) status.textContent = text; };

  here.checked = shownHere();
  here.addEventListener("change", () => {
    const want = here.checked;
    const saved = setShownHere(want);
    here.checked = shownHere();
    say(!saved ? "Not saved: this window could not keep the choice."
      : want ? "On for this computer." : "Off for this computer.");
  });

  const paint = (st) => {
    const ok = Boolean(st && typeof st === "object" && typeof st.questions === "boolean");
    for (const [key, el] of Object.entries(pc)) {
      el.disabled = !ok;
      el.checked = ok && st[key] === true;
    }
    const mode = ok && typeof st.hints === "string" ? st.hints : "";
    hints.disabled = !mode;
    if (mode) {
      hints.value = mode;
      globalThis.localStorage?.setItem("atlas-hints", mode);
    }
    if (count) count.textContent = ok ? perDayLine(st.per_day) : WORDS.MISSING;
  };
  const read = async () => {
    try {
      paint(await invoke("offers_status"));
    } catch (e) {
      paint(null);
      if (count) count.textContent = String((e && e.message) || e || WORDS.MISSING);
    }
  };
  for (const [key, el] of Object.entries(pc)) {
    el.addEventListener("change", async () => {
      try {
        const st = await invoke("set_offers", { which: key, on: el.checked });
        paint(st);
        say(String(st.said || ""));
      } catch (e) {
        say(String((e && e.message) || e || "Not saved."));
        await read();
      }
    });
  }
  hints.addEventListener("change", async () => {
    try {
      const st = await invoke("set_offers", { which: `hints-${hints.value}`, on: true });
      paint(st);
      say(String(st.said || ""));
    } catch (e) {
      say(String((e && e.message) || e || "Not saved."));
      await read();
    }
  });
  paint(null);
  if (count) count.textContent = "";
  if (invoke) {
    read();
    globalThis.addEventListener("focus", read);
  }
}
