/**
 * The beat of what this PC plays, for a face that can move to it (the owner,
 * 2026-12-24; docs/CRITTERS.md "Moving to music"; music.rs).
 *
 * The face is a `faces.html?mode=display&feed=parent` frame, which holds no
 * command of its own. While it could dance it says so every couple of seconds
 * (`jarvis-face-music-want`); the window around it then asks Rust for the beat
 * and passes the answer in. No word from the frame - another face, asleep, an
 * approval, the switch off, the window hidden - and the asking stops, and Rust
 * closes the PC's sound by itself five seconds later.
 *
 * What passes is a speed, how long ago a beat fell and how lively the song is:
 * never sound, never a title.
 *
 * @module face-music
 */

export const WANT = "jarvis-face-music-want";
export const BEAT = "jarvis-face-music";
export const COMMAND = "follow_music";
/** How often the beat is asked for, and how long the frame's word counts. */
export const ASK_MS = 1000, WORD_MS = 4000;

/** What Rust answered, as the frame takes it: {bpm, ago, energy}, bpm 0 for no music. */
export function beatOf(answer) {
  const n = (v, a, b) => (typeof v === "number" && v >= a && v <= b ? v : null);
  const a = answer && typeof answer === "object" ? answer : {}, bpm = n(a.bpm, 40, 240), ago = n(a.ago, 0, 60), energy = n(a.energy, 0, 1);
  return bpm === null || ago === null ? { bpm: 0, ago: 0, energy: 0 } : { bpm, ago, energy: energy === null ? 0.5 : energy };
}

/**
 * `frame`: the face's iframe; `invoke`: the window's Tauri invoke, or null (a
 * browser: the PC's sound cannot be heard there, so nothing is asked).
 */
export function relayFaceMusic(frame, invoke) {
  if (!frame || typeof invoke !== "function") return;
  let word = -1e9, timer = null, wrong = 0;
  const stop = () => { clearInterval(timer); timer = null; };
  async function ask() {
    if (performance.now() - word > WORD_MS) { stop(); return; }
    try {
      const m = beatOf(await invoke(COMMAND)), w = frame.contentWindow;
      wrong = 0;
      // "/" = this page's own origin - the only sender faces.html accepts.
      if (w) w.postMessage({ type: BEAT, ...m }, "/");
    } catch { if (++wrong >= 3) stop(); }   // an older app: the face stays as it was
  }
  window.addEventListener("message", (event) => {
    if (event.source !== frame.contentWindow || event.origin !== location.origin) return;
    if (!event.data || event.data.type !== WANT) return;
    word = event.data.on === true ? performance.now() : -1e9;
    if (event.data.on === true && !timer && wrong < 3) { timer = setInterval(ask, ASK_MS); ask(); }
  });
}
