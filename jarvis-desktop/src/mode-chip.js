/**
 * The mode label on the Atlas bar (2026-12-27): which mode is on, in its
 * colour. A click opens Brain -> Modes. Hidden when no mode is on, or the PC
 * cannot say. Reads again when the PC says the modes changed.
 *
 * @module mode-chip
 */

const TAURI = globalThis.__TAURI__;
const chip = typeof document === "undefined" ? null : document.getElementById("mode-chip");

/** What the chip shows for one `GET /api/modes` answer, or null to hide it. */
export function chipFor(data) {
  const on = data && data.active;
  if (!on || !on.title) return null;
  return { label: on.title, colour: on.colour || "grey" };
}

function paint(data) {
  const got = chipFor(data);
  chip.hidden = !got;
  if (!got) return;
  chip.dataset.colour = got.colour;
  chip.title = `${got.label} mode is on. Open Modes.`;
  chip.setAttribute("aria-label", chip.title);
  document.getElementById("mode-chip-label").textContent = got.label;
}

async function read() {
  try {
    paint(await TAURI.core.invoke("get_modes"));
  } catch {
    paint(null);
  }
}

if (chip && TAURI && TAURI.core && TAURI.event) {
  chip.addEventListener("click", () => TAURI.core.invoke("open_fix_place", { place: "modes" }));
  TAURI.event.listen("jarvis-event", (event) => {
    if (event && event.payload && event.payload.kind === "modes") read();
  });
  TAURI.event.listen("jarvis-resync", read);
  read();
}
