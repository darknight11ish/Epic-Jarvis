/**
 * The one "Glass" setting on this computer (2026-12-30: "Glass look",
 * "Glass transparency", "Glass theme" and "How see-through" became one choice
 * and one slider, with the same words as the phone).
 *
 *   off      solid panels
 *   frosted  the bar and the widget are see-through (glass-look.js)
 *   aurora   that, and see-through panels and cards over soft colour (liquid.js)
 *   liquid   that, and clear glass on the bars and tabs (liquid.js)
 *
 * It adds no storage of its own: the choice is read from, and written to, the
 * two keys those modules already keep, so what the owner had picked carries
 * over. The slider is liquid.js's; glass-look.js's Low/Medium/High follows it.
 *
 * Pure apart from the storage and root it is handed (tests/liquid-glass.mjs).
 */

import {
  GLASS_LEVEL_KEY, readGlass, readGlassLevel, saveGlass, saveGlassLevel,
} from "./glass-look.js";
import {
  LIQUID_CLEAR_KEY, readClear, readLiquid, saveClear, saveLiquid, stepClear,
} from "./liquid.js";

export const GLASS_CHOICES = Object.freeze(["off", "frosted", "aurora", "liquid"]);

export const GLASS_CHOICE_INFO = Object.freeze({
  off: Object.freeze({ label: "Off", line: "Solid panels everywhere." }),
  frosted: Object.freeze({ label: "Frosted", line: "The bar and the widget are see-through." }),
  aurora: Object.freeze({
    label: "Aurora",
    line: "Also see-through panels and cards over soft colour.",
  }),
  liquid: Object.freeze({
    label: "Liquid",
    line: "Also clear glass on the bars and tabs, which bends what is under it. Drag the tab marker.",
  }),
});

/** Said under the control while High Contrast is the theme. */
export const GLASS_CONTRAST_NOTE =
  "High Contrast keeps everything solid, so the glass waits until you pick another theme.";

/** Where the widget's three strengths sit on the 0-100 slider. */
const SEE_THROUGH = Object.freeze({ low: 20, medium: 50, high: 80 });
const levelAt = (value) => (value < 34 ? "low" : value > 66 ? "high" : "medium");

export function readGlassChoice(storage = globalThis.localStorage) {
  const look = readLiquid(storage);
  if (look !== "off") return look;
  return readGlass(storage) === "off" ? "off" : "frosted";
}

export function saveGlassChoice(choice, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!GLASS_CHOICES.includes(choice)) return false;
  const floating = saveGlass(choice === "off" ? "off" : "on", storage, root);
  const theme = saveLiquid(choice === "aurora" || choice === "liquid" ? choice : "off", storage, root);
  return floating && theme;
}

/** The slider's value. An older Low or High, picked with no glass theme on, wins. */
export function readSeeThrough(storage = globalThis.localStorage) {
  const value = readClear(storage);
  try {
    if (readLiquid(storage) !== "off" || !storage?.getItem(GLASS_LEVEL_KEY)) return value;
  } catch {
    return value;
  }
  const level = readGlassLevel(storage);
  return levelAt(value) === level ? value : SEE_THROUGH[level];
}

export function saveSeeThrough(value, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!saveClear(value, storage, root)) return false;
  return saveGlassLevel(levelAt(readClear(storage)), storage, root);
}

/**
 * The PC's `app_setting` for "glass", "liquid_glass" and "aurora_glass".
 * Returns false only when this computer would not save it.
 */
export function applyGlassChange(key, value, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  const now = readGlassChoice(storage);
  const named = key === "liquid_glass" ? "liquid" : key === "aurora_glass" ? "aurora" : null;
  const step = () => saveSeeThrough(stepClear(readSeeThrough(storage), value), storage, root);
  const stepped = value === "more" || value === "less";
  if (named) {
    if (value === "on") return saveGlassChoice(named, storage, root);
    // "Turn off" one glass leaves another one alone.
    if (value === "off") return now === named ? saveGlassChoice("frosted", storage, root) : true;
    return step() && saveGlassChoice(named, storage, root);
  }
  if (GLASS_CHOICES.includes(value)) return saveGlassChoice(value, storage, root);
  // "On", or a strength, keeps the glass already picked.
  const shown = now === "off" ? saveGlassChoice("frosted", storage, root) : true;
  if (!shown) return false;
  if (value === "on") return true;
  if (stepped) return step();
  return value in SEE_THROUGH ? saveSeeThrough(SEE_THROUGH[value], storage, root) : false;
}
