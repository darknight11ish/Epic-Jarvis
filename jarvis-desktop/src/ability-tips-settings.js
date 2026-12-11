/**
 * Settings -> "Gentle tips": the off switch, and a "start again" button.
 * This computer only (localStorage, `ability-tips.js` TIPS_KEY); no PC call,
 * no card. The line under the switch is painted from what was really saved,
 * never from the click.
 *
 * @module ability-tips-settings
 */
import {
  WORDS, loadCatalogue, loadState, progressLine, saveState, setEnabled, startOver,
} from "./ability-tips.js";

const $ = (id) => document.getElementById(id);
const sw = $("ability-tips-switch");
if (sw) {
  const storage = globalThis.localStorage;
  const detail = $("ability-tips-detail");
  const progress = $("ability-tips-progress");
  const status = $("ability-tips-status");
  const reset = $("ability-tips-reset");
  let catalogue = null;
  if (detail) detail.textContent = WORDS.SETTINGS_DETAIL;
  if (reset) reset.textContent = WORDS.SETTINGS_RESET;

  const paint = () => {
    const st = loadState(storage);
    sw.checked = st.enabled;
    if (progress) progress.textContent = progressLine(catalogue, st);
  };
  sw.addEventListener("change", () => {
    const want = sw.checked;
    const ok = saveState(storage, setEnabled(loadState(storage), want));
    paint();
    if (status) {
      status.textContent = !ok
        ? "Not saved: this window could not keep the choice."
        : loadState(storage).enabled === want
          ? (want ? "Tips are on." : "Tips are off.")
          : "Not saved.";
    }
  });
  if (reset) {
    reset.addEventListener("click", () => {
      const ok = saveState(storage, startOver(loadState(storage)));
      paint();
      if (status) status.textContent = ok ? "Done. Tips will start from the beginning." : "Not saved.";
    });
  }
  paint();
  loadCatalogue().then((c) => { catalogue = c; paint(); });
}
