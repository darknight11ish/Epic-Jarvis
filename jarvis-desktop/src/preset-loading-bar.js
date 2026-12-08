/**
 * The "Loading the ... preset" line in the desktop command bar.
 *
 * Shown while the PC loads a focus preset's model - the slow part of a first
 * answer after a preset change - and gone the moment the PC says it is ready or
 * it failed (a failure is still said by the preset picker's own line). The
 * event comes from progress_box.rs; this page asks the PC for nothing itself.
 * A stale link hides it, because a reading from before the link went stale
 * would say "loading" about something that may have finished.
 */
import { loadingLine } from "./preset-loading.js";
import { currentLink, onLink } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const node = document.getElementById("preset-loading");

if (node && TAURI && TAURI.event && TAURI.event.listen) {
  let item = null;

  const render = () => {
    const words = currentLink().stale ? "" : loadingLine(item);
    node.hidden = !words;
    node.textContent = words;
    node.title = words;
  };

  TAURI.event.listen("preset-loading", (event) => {
    item = event.payload || null;
    render();
  });
  onLink(render);
}
