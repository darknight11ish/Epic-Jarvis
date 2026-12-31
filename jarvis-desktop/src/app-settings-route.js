/**
 * "Turn off the floating face", "switch to the light theme", "turn on the
 * sound when I finish speaking" - asked in the Atlas bar, typed or in Live.
 *
 * These settings are kept by THIS computer, not by the PC's Atlas, so the PC
 * changes nothing: it names the change in X-Jarvis-Route's `app_setting`
 * (backend/jarvis_settings_registry.py `APP_SETTINGS`, docs/JARVIS-API.md) and
 * the app that asked applies it - the same shape as `face_tuning` and
 * `menu_visibility`. The PC's own answer already says what changed and how to
 * undo it, so this file says nothing unless applying FAILS.
 *
 * Only a fixed list of keys and values is acted on. A key this app does not
 * keep (the phone's App lock, the phone's floating bubble) is ignored here: the
 * PC never sends one to the PC app, and a route that did would change nothing.
 */

import { nextGlassLevel, readGlassLevel, saveGlass, saveGlassLevel } from "./glass-look.js";
import { readClear, readLiquid, saveClear, saveLiquid, stepClear } from "./liquid.js";
import {
  saveAnimationSpeed, saveFrameRate, saveMotionArea, saveMotionStyle, saveThemeColours,
} from "./motion.js";
import { setFont } from "./font-choice.js";
import { saveSwitchStyle } from "./switch-style.js";
import { CARD_KEY, saveCardSetting } from "./needs-you-card.js";
import { saveThumbs } from "./answer-thumbs.js";
import { saveSteps } from "./answer-steps.js";
import { saveUsage } from "./answer-usage.js";
import { BOARD_KEY, saveBoard } from "./task-board.js";
import { saveJob } from "./job-card.js";
import { saveColour, saveSpeed, saveStartup } from "./startup-anim.js";

/** The PC app's own keys, and what each may be set to. */
export const PC_KEYS = Object.freeze({
  floating_face: ["on", "off"],
  floating_click_through: ["on", "off"],
  floating_size: ["small", "medium", "large", "huge", "bigger", "smaller"],
  progress_box: ["on", "off"],
  follow_system: ["on", "off"],
  heard_sound: ["on", "off"],
  tidy_speech: ["on", "off"],
  open_bar_button: ["on", "off"],
  theme: ["reactor", "daylight", "contrast"],
  // The one Motion setting (2026-12-21) and its Custom areas: motion.js.
  motion: ["still", "calm", "standard", "lively", "liquid", "scifi", "custom"],
  animation_speed: ["half", "three_quarters", "full", "faster", "slower"],
  animation_rate: ["screen", "60"],
  animation_theme_colours: ["on", "off"],
  // The start-up animation (2026-12-31): startup-anim.js.
  startup_animation: ["ribbon", "sky", "map", "pleiades", "off"],
  startup_colour: ["theme", "change"],
  startup_speed: ["x025", "x030", "x050", "x075", "x100", "x125", "x150", "x175", "x200",
    "faster", "slower", "default"],
  motion_faces: ["on", "off"],
  motion_switches: ["on", "off"],
  motion_pages: ["on", "off"],
  motion_cards: ["on", "off"],
  motion_hourglass: ["on", "off"],
  motion_checkmark: ["on", "off"],
  motion_plane: ["on", "off"],
  motion_fill: ["on", "off"],
  motion_padlock: ["on", "off"],
  motion_moon: ["on", "off"],
  // How switches move (2026-12-20): this computer's own, in switch-style.js.
  toggle_style: ["importance", "charge", "drop", "plain"],
  // The glass look (2026-12-19): this computer's own, in glass-look.js.
  // low/medium/high/more/less set how see-through it is, and turn it on.
  glass: ["off", "on", "low", "medium", "high", "more", "less"],
  // The Liquid Glass theme (2026-12-30): liquid.js. more/less move
  // its slider a step, and turn it on.
  liquid_glass: ["off", "on", "more", "less"],
  aurora_glass: ["off", "on", "more", "less"],
  // The floating "Atlas needs you" card (2026-12-19): needs-you-card.js.
  needs_you_card: ["on", "off"],
  // "A new conversation starts after ..." (2026-12-20, the settings review):
  // chat-history.js's five ids, the same as the phone's.
  idle_new: ["30m", "10m", "1h", "4h", "never"],
  // Text size (2026-12-22): a percent of normal, or one step from here.
  text_size: ["90", "100", "120", "130", "150", "bigger", "smaller"],
  // Font (2026-12-22): this computer's own, in font-choice.js.
  text_font: ["atlas", "system", "easy"],
  // Thumbs under answers (2026-12-19): answer-thumbs.js.
  answer_thumbs: ["on", "off"],
  answer_steps: ["on", "off"],
  answer_usage: ["on", "off"],
  task_board: ["on", "off"],
  job_card: ["on", "off"],
  // The glass look and job cards together (2026-12-24).
  visual_extras: ["on", "off"],
});

/**
 * Atlas's own keyboard shortcuts that may be changed by asking (hotkeys.rs
 * `ACTIONS`). Stop everything is left out on purpose: only Settings moves it.
 */
export const SHORTCUT_IDS = Object.freeze([
  "toggle_quickbar", "ingest_clipboard", "capture_screen", "quick_note", "toggle_widget",
  "toggle_floating", "talk_to_type", "toggle_watch", "toggle_live", "clipboard_time_machine",
]);

const SHORTCUT_WORD =
  /^(on|off|(?:(?:Control|Alt|Shift|Super)-){1,4}(?:[A-Z]|[0-9]|F(?:[1-9]|1[0-9]|2[0-4])|Space))$/;

/** "toggle_quickbar:Control-Shift-Space" to {id, keys}, or null. */
export function parseShortcut(value) {
  const [id, word, extra] = String(value).split(":");
  if (extra !== undefined || !SHORTCUT_IDS.includes(id) || !SHORTCUT_WORD.test(word || "")) return null;
  return { id, keys: word.replaceAll("-", "+") };
}

/** Settings' own Text size buttons, smallest first (settings.js TEXT_SIZES). */
export const TEXT_SIZES = Object.freeze([0.9, 1, 1.15, 1.3, 1.5]);

/**
 * The text size after `value`, given the size `now`, or null when nothing
 * would change. `now` may be a Ctrl+= size that is not one of the buttons.
 */
export function nextTextSize(value, now) {
  const at = Number(now) || 1;
  if (value === "bigger") return TEXT_SIZES.find((z) => z > at) ?? null;
  if (value === "smaller") return [...TEXT_SIZES].reverse().find((z) => z < at) ?? null;
  const want = Number(value) / 100;
  const near = TEXT_SIZES.reduce((a, b) => (Math.abs(b - want) < Math.abs(a - want) ? b : a));
  return near === at ? null : near;
}

/** The theme names the PC uses (the phone's ids) to this app's own ids. */
export const THEME_IDS = Object.freeze({
  reactor: "deep-space",
  daylight: "paper",
  contrast: "high-contrast",
});

/** Where the theme from before the last asked-for change is kept. */
export const THEME_BEFORE_KEY = "atlas.themeBeforeAsk";

export const NO_THEME_BEFORE =
  "This computer does not know which theme you had before, so nothing changed.";
export const THEME_MOVED_ON =
  "The theme has been changed since, so it was left as it is.";

function themeStorage(deps) {
  return deps.storage || globalThis.localStorage || null;
}

function readThemeBefore(deps) {
  try {
    return JSON.parse(themeStorage(deps).getItem(THEME_BEFORE_KEY));
  } catch {
    return null;
  }
}

function writeThemeBefore(deps, before) {
  try {
    if (before) themeStorage(deps).setItem(THEME_BEFORE_KEY, JSON.stringify(before));
    else themeStorage(deps).removeItem(THEME_BEFORE_KEY);
  } catch {
    /* no storage: "undo that" then says it does not know the old theme */
  }
}

/**
 * The floating face's sizes, smallest first - windows.rs `FLOATING_SIZES`,
 * which the Rust side snaps any other number to. Named sizes are the four
 * steps; "bigger" and "smaller" move one step from where the face is now.
 */
export const FLOATING_SIZES = Object.freeze([160, 200, 240, 300]);
const FLOATING_NAMED = Object.freeze({ small: 160, medium: 200, large: 240, huge: 300 });

/**
 * The size the face should be after `value`, given its size `now`, or null
 * when nothing would change (already the smallest or the biggest).
 */
export function nextFloatingSize(value, now) {
  if (Object.prototype.hasOwnProperty.call(FLOATING_NAMED, value)) return FLOATING_NAMED[value];
  const sizes = FLOATING_SIZES;
  let at = sizes.indexOf(Number(now));
  if (at < 0) at = 1; // an unknown size reads as the default, as Rust snaps it
  const next = value === "bigger" ? at + 1 : value === "smaller" ? at - 1 : at;
  if (next < 0 || next >= sizes.length || next === at) return null;
  return sizes[next];
}

/** Said when "bigger" or "smaller" has nowhere left to go. */
export function floatingEndLine(value) {
  return value === "bigger"
    ? "The floating face is already as big as it goes. Nothing changed."
    : "The floating face is already as small as it goes. Nothing changed.";
}

/**
 * The change the route asks for, or null. Anything outside the fixed list -
 * a key the PC app does not keep, an odd value, a non-object - is null.
 */
export function parseAppSetting(route) {
  const raw = route && typeof route === "object" ? route.app_setting : null;
  if (!raw || typeof raw !== "object") return null;
  const key = typeof raw.key === "string" ? raw.key : "";
  const value = typeof raw.value === "string" ? raw.value : "";
  // Keyboard shortcuts: a shortcut and its new state, or "check for clashes".
  if (key === "shortcut") return parseShortcut(value) ? { key, value } : null;
  if (key === "shortcut_check") return value === "run" ? { key, value } : null;
  // "Undo that" after a theme was asked for (2026-12-29): not a theme name, so
  // not in the list above; this computer puts back the one it had.
  if (key === "theme" && value === "previous") return { key, value };
  const allowed = Object.prototype.hasOwnProperty.call(PC_KEYS, key) ? PC_KEYS[key] : null;
  if (!allowed || !allowed.includes(value)) return null;
  return { key, value };
}

/** The line said when the change could not be made. */
export function failedLine(error) {
  const why = error && error.message ? error.message : String(error || "");
  return `That setting could not be changed on this computer${why ? `: ${why}` : ""}. `
    + "Nothing changed - you can change it in Settings.";
}

/**
 * Applies one parsed change. `deps`:
 *   invoke(command, args) - a Tauri call that REJECTS on failure;
 *   saveHeard(on), saveOpenBarShown(on) - return whether they saved.
 *   textSize(), setTextSize(factor) - this computer's Text size.
 *   saveGlass(mode), saveGlassLevel(level), readGlassLevel() - optional,
 *     glass-look.js's own by default; the saves return whether they saved.
 *   saveSwitchStyle(mode) - optional, switch-style.js's own by default.
 *   saveMotionStyle(style), saveMotionArea(area, on) - optional, motion.js.
 *   saveHeard(on), saveOpenBarShown(on) - return whether they saved;
 *   saveIdleNew(id) - chat-history.js saveIdleNewChoice, answers what it saved.
 *   showShortcutCheck() - opens Settings, Shortcuts and runs the clash check.
 * Resolves to "" when it worked, or to the line to announce when it did not.
 */
export async function applyAppSetting(change, deps) {
  if (!change) return "";
  const on = change.value === "on";
  try {
    switch (change.key) {
      case "shortcut": {
        const { id, keys } = parseShortcut(change.value);
        try {
          await deps.invoke("set_shortcut", { id, keys });
        } catch (error) {
          // Most often another program holds the key: show what else does.
          if (deps.showShortcutCheck) deps.showShortcutCheck();
          throw error;
        }
        return "";
      }
      case "shortcut_check":
        if (deps.showShortcutCheck) deps.showShortcutCheck();
        return "";
      case "floating_face":
      case "floating_click_through": {
        // set_floating takes both halves; the one not asked about goes back as it was.
        const prefs = (await deps.invoke("get_floating")) || {};
        const next = {
          enabled: Boolean(prefs.enabled),
          clickThrough: Boolean(prefs.clickThrough),
        };
        if (change.key === "floating_face") next.enabled = on;
        else next.clickThrough = on;
        await deps.invoke("set_floating", next);
        return "";
      }
      case "floating_size": {
        // set_floating takes on/off as well; it goes back as it was, so a
        // size asked for while the face is off is remembered for next time.
        const prefs = (await deps.invoke("get_floating")) || {};
        const size = nextFloatingSize(change.value, prefs.size);
        if (size === null) return floatingEndLine(change.value);
        await deps.invoke("set_floating", { enabled: Boolean(prefs.enabled), size });
        return "";
      }
      case "text_size": {
        const next = nextTextSize(change.value, deps.textSize());
        if (next === null) return "The text is already that size. Nothing changed.";
        deps.setTextSize(next);
        return "";
      }
      case "text_font": {
        const save = typeof deps.saveFont === "function" ? deps.saveFont : setFont;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "progress_box":
        await deps.invoke("set_progress_box", { on });
        return "";
      case "follow_system":
        await deps.invoke("set_theme_follow_system", { follow: on });
        return "";
      case "theme": {
        // A theme you name stops following Windows' light or dark mode, the
        // same way picking one in Settings would have shown nothing otherwise.
        const prefs = (await deps.invoke("get_theme_prefs")) || {};
        if (change.value === "previous") {
          const before = readThemeBefore(deps);
          if (!before || !Object.values(THEME_IDS).includes(before.theme)) return NO_THEME_BEFORE;
          if (prefs.theme !== before.to || prefs.follow_system) return THEME_MOVED_ON;
          await deps.invoke("set_theme", { theme: before.theme });
          if (before.follow) await deps.invoke("set_theme_follow_system", { follow: true });
          writeThemeBefore(deps, null);
          return "";
        }
        const to = THEME_IDS[change.value];
        if (prefs.follow_system) await deps.invoke("set_theme_follow_system", { follow: false });
        await deps.invoke("set_theme", { theme: to });
        const changed = prefs.theme !== to || Boolean(prefs.follow_system);
        writeThemeBefore(deps, changed && prefs.theme
          ? { theme: prefs.theme, follow: Boolean(prefs.follow_system), to } : null);
        return "";
      }
      case "tidy_speech":
        await deps.invoke("set_tidy_speech", { on });
        return "";
      case "heard_sound":
        return deps.saveHeard(on) ? "" : failedLine(new Error("this computer would not save it"));
      case "open_bar_button":
        return deps.saveOpenBarShown(on) ? "" : failedLine(new Error("this computer would not save it"));
      case "motion": {
        const save = typeof deps.saveMotionStyle === "function" ? deps.saveMotionStyle : saveMotionStyle;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "animation_speed": {
        const save = typeof deps.saveAnimationSpeed === "function" ? deps.saveAnimationSpeed : saveAnimationSpeed;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "animation_rate": {
        const save = typeof deps.saveFrameRate === "function" ? deps.saveFrameRate : saveFrameRate;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "animation_theme_colours": {
        const save = typeof deps.saveThemeColours === "function" ? deps.saveThemeColours : saveThemeColours;
        return save(on) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "startup_animation": {
        const save = typeof deps.saveStartup === "function" ? deps.saveStartup : saveStartup;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "startup_colour": {
        const save = typeof deps.saveColour === "function" ? deps.saveColour : saveColour;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "startup_speed": {
        const save = typeof deps.saveSpeed === "function" ? deps.saveSpeed : saveSpeed;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "motion_faces":
      case "motion_switches":
      case "motion_pages":
      case "motion_cards":
      case "motion_hourglass":
      case "motion_checkmark":
      case "motion_plane":
      case "motion_fill":
      case "motion_padlock":
      case "motion_moon": {
        const save = typeof deps.saveMotionArea === "function" ? deps.saveMotionArea : saveMotionArea;
        return save(change.key.slice("motion_".length), on)
          ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "toggle_style": {
        const save = typeof deps.saveSwitchStyle === "function" ? deps.saveSwitchStyle : saveSwitchStyle;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "needs_you_card": {
        const save = typeof deps.saveCardSetting === "function" ? deps.saveCardSetting : saveCardSetting;
        if (!save(change.value)) return failedLine(new Error("this computer would not save it"));
        // The bar's own window has no card; this tells any card in it anyway.
        if (typeof globalThis.dispatchEvent === "function" && typeof StorageEvent === "function") {
          globalThis.dispatchEvent(new StorageEvent("storage", { key: CARD_KEY }));
        }
        return "";
      }
      case "answer_thumbs": {
        const save = typeof deps.saveThumbs === "function" ? deps.saveThumbs : saveThumbs;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "task_board": {
        const save = typeof deps.saveBoard === "function" ? deps.saveBoard : saveBoard;
        if (!save(change.value)) return failedLine(new Error("this computer would not save it"));
        // Brain's own window repaints its jobs from this.
        if (typeof globalThis.dispatchEvent === "function" && typeof StorageEvent === "function") {
          globalThis.dispatchEvent(new StorageEvent("storage", { key: BOARD_KEY }));
        }
        return "";
      }
      case "job_card": {
        const save = typeof deps.saveJob === "function" ? deps.saveJob : saveJob;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "visual_extras": {
        const glass = typeof deps.saveGlass === "function" ? deps.saveGlass : saveGlass;
        const job = typeof deps.saveJob === "function" ? deps.saveJob : saveJob;
        const kept = [glass(change.value), job(change.value)];
        return kept.every(Boolean) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "answer_steps": {
        const save = typeof deps.saveSteps === "function" ? deps.saveSteps : saveSteps;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "answer_usage": {
        const save = typeof deps.saveUsage === "function" ? deps.saveUsage : saveUsage;
        return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "glass": {
        const save = typeof deps.saveGlass === "function" ? deps.saveGlass : saveGlass;
        if (change.value === "on" || change.value === "off") {
          return save(change.value) ? "" : failedLine(new Error("this computer would not save it"));
        }
        const level = typeof deps.saveGlassLevel === "function" ? deps.saveGlassLevel : saveGlassLevel;
        const readLevel = typeof deps.readGlassLevel === "function" ? deps.readGlassLevel : readGlassLevel;
        const want = nextGlassLevel(change.value, readLevel());
        return level(want) && save("on") ? "" : failedLine(new Error("this computer would not save it"));
      }
      case "liquid_glass":
      case "aurora_glass": {
        const look = change.key === "aurora_glass" ? "aurora" : "liquid";
        const save = typeof deps.saveLiquid === "function" ? deps.saveLiquid : saveLiquid;
        const refused = () => failedLine(new Error("this computer would not save it"));
        if (change.value === "on") return save(look) ? "" : refused();
        if (change.value === "off") {
          // "Turn off" one glass leaves the other alone.
          const now = typeof deps.readLiquid === "function" ? deps.readLiquid : readLiquid;
          if (now() !== look) return "";
          return save("off") ? "" : refused();
        }
        const clear = typeof deps.saveClear === "function" ? deps.saveClear : saveClear;
        const read = typeof deps.readClear === "function" ? deps.readClear : readClear;
        return clear(stepClear(read(), change.value)) && save(look) ? "" : refused();
      }
      case "idle_new":
        // saveIdleNewChoice answers with what was really saved.
        return deps.saveIdleNew && deps.saveIdleNew(change.value) === change.value
          ? "" : failedLine(new Error("this computer would not save it"));
      default:
        return "";
    }
  } catch (error) {
    return failedLine(error);
  }
}
