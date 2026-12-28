/**
 * The moon on the widget's own bar while quiet hours are on (the owner,
 * 2026-12-27; drawn by status-art.js). It reads the PC's own window through
 * `get_limits` - a read - and changes nothing. A window nobody could read
 * means no moon, never a guessed one.
 */
import { normaliseLimits } from "./limits.js";
import { quietNow, statusArt } from "./status-art.js";

const TAURI = globalThis.__TAURI__;
/** How often the PC is asked again, and how often the clock is looked at. */
const READ_MS = 5 * 60_000;
const TICK_MS = 30_000;

/** Whether it is quiet at `now`, from the last answer the PC gave. */
export function quietFrom(body, now = new Date()) {
  const rows = new Map(normaliseLimits(body).rows.map((r) => [r.key, r.value]));
  const until = Number(body?.quiet_until) || 0;
  if (until * 1000 > now.getTime()) return true;
  return quietNow(rows.get("notif_quiet_enabled") === true,
    rows.get("notif_quiet_start"), rows.get("notif_quiet_end"),
    now.getHours() * 60 + now.getMinutes());
}

const slot = globalThis.document?.getElementById("quiet-moon");
if (slot && TAURI?.core?.invoke) {
  let body = null;
  slot.append(statusArt("quiet", { size: 16 }));
  const paint = () => { slot.hidden = !quietFrom(body); };
  const read = async () => {
    try {
      body = await TAURI.core.invoke("get_limits");
    } catch {
      body = null;
    }
    paint();
  };
  read();
  setInterval(read, READ_MS);
  setInterval(paint, TICK_MS);
  globalThis.addEventListener?.("focus", read);
}
