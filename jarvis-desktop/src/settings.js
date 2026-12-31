/**
 * Settings.
 *
 * Two things are writable here and nothing else: where the backend is, and
 * whether Jarvis Desktop may start one. Everything the desktop will show in
 * build order step 5 — models, memory, the enforced config, skills — is
 * read-only by design, and `POST /api/config` answers 501 on purpose, so this
 * page is deliberately not the beginning of a control panel. (The one narrow
 * exception since 2026-09-26 is "What asks first", asks-first-settings.js:
 * seven named tier lines through their own route and card, never
 * /api/config.)
 *
 * The token field is write-only. `get_api_settings` reports whether one is
 * set, and where it came from, and never returns it, so a blank field means
 * "keep what you have".
 *
 * One deliberate exception, on a click: "Show the token for my phone" asks
 * `reveal_pairing_token` for it, because the phone has to be given the same
 * token and before this the only way was to go and find a file. It is shown
 * in a read-only box, hidden again after a minute, and never logged or
 * stored by this page.
 *
 * Not into any page: the HUD window is the exception. `hud_bootstrap.js`
 * injects the live token so the vendored page can reach the backend, where a
 * script in that page can read it. This comment used to say "no path by which
 * the secret comes back into a webview", full stop, which was false and made
 * the storage look stronger than it is.
 */

import { revealAdvanced } from "./settings-more.js";
import {
  announce,
  applyTheme,
  APPROVE_WHERE,
  currentZoom,
  followTheme,
  followZoom,
  linkWords,
  onEvent,
  onLink,
  onQueue,
  reconnect,
  setZoom,
  start as startLink,
  THEME_INFO,
  THEMES,
  openCardInBar,
} from "./jarvis-link.js";
import { INTERRUPT_CHOICES_NOTE } from "./barge-in.js";
import {
  BARGE_STYLE,
  BARGE_STYLE_KEY,
  BARGE_TITLE,
  INTERRUPT,
  INTERRUPT_KEY,
  INTERRUPT_TITLE,
  loadBargeStyle,
  loadInterrupt,
  OLD_BARGE_IN_KEY,
  OLD_LIVE_INTERRUPT_KEY,
  saveBargeStyle,
  saveInterrupt,
} from "./live-rules.js";
import { mountCardLink } from "./card-link.js";
import { CARD_KEY, cardOn, mountNeedsYouCard, saveCardSetting } from "./needs-you-card.js";
import { saveThumbs, thumbsOn } from "./answer-thumbs.js";
import { saveSteps, stepsOn } from "./answer-steps.js";
import { FONT_KEY, FONTS, currentFont, setFont } from "./font-choice.js";
import { saveUsage, usageOn } from "./answer-usage.js";
import { boardOn, saveBoard } from "./task-board.js";
import { jobOn, saveJob } from "./job-card.js";
import { menuManager, showForVisit } from "./menu-visibility-settings.js";
import {
  describeHeard,
  describeMoment,
  HEARD_KEY,
  loadHeard,
  loadMoment,
  MOMENT_KEY,
  readOneMoment,
  saveHeard,
  saveMoment,
} from "./voice-flow.js";
import { liveRow } from "./settings-live.js";
import {
  checkLine as voiceCheckLine,
  isTrained as voiceIsTrained,
  lastTrainingLine,
  printLines as voicePrintLines,
  speechDetectorLine,
  stopWordLine,
  summaryLine as voiceSummaryLine,
  talkLine as voiceTalkLine,
  turnLine as voiceTurnLine,
  verifierLine as voiceVerifierLine,
  wakeInfo,
} from "./voice-settings.js";
import { paintVoicePanel, startVoicePanel } from "./voice-panel.js";
import { phraseOf } from "./voice-training.js";
import {
  APPROVAL_CHOICES,
  appLockDetail,
  approvalsNote,
  helloLine,
  needsHello,
  normalise as normaliseSecurity,
  privateDetail,
  RELOCK_CHOICES,
  relockNote,
  savedLine,
} from "./security-settings.js";
import {
  FACE_TUNING_KEY,
  FRAME_RATES,
  FRAME_RATE_NOTE,
  loadFaceTuning,
  QUALITIES,
  saveFaceTuning,
  SPEEDS,
} from "./face-tuning.js";
import { SETTINGS_PLACE_KEY, START_PLACE } from "./plain-errors.js";
import {
  placeFromHash,
  placeFromStored,
  SETTINGS_PLACE_EVENT,
} from "./settings-place.js";
import {
  COLOUR_LABELS, COLOURS, readColour, readSpeed, readStartup, saveColour, saveSpeed,
  saveStartup, speedText, STARTUP_LABELS, STARTUP_STYLES,
} from "./startup-anim.js";
import { withBudget } from "./invoke-budget.js";
import { readSwitchStyle, saveSwitchStyle, isStill, STILL_NOTE, SWITCH_INFO, SWITCH_MODES } from "./switch-style.js";
import {
  AREA_LABELS, MOTION_AREAS, MOTION_INFO, MOTION_STYLES, SYSTEM_NOTE,
  readMotion, saveMotionArea, saveMotionStyle, systemAsksStill,
  ANIMATION_SPEEDS, ANIMATION_RATES, ANIMATION_RATE_INFO, SPEED_INFO,
  saveAnimationSpeed, saveFrameRate, saveThemeColours,
} from "./motion.js";
import {
  GLASS_INFO, GLASS_LEVEL_LABELS, GLASS_LEVELS, GLASS_MODES, HIGH_CONTRAST_NOTE, readGlass,
  readGlassLevel, saveGlass, saveGlassLevel,
} from "./glass-look.js";
import {
  LIQUID_CONTRAST_NOTE, LIQUID_INFO, LIQUID_MODES, readClear, readLiquid, saveClear,
  saveLiquid,
} from "./liquid.js";
// The pilot's ONE generated binding call (2026-11-16). It is a module of its
// own because the page is plain JavaScript: nothing reads the generated JSDoc
// types unless a type-checked file calls them, and this file is far too big to
// put under `tsc --checkJs`. See src/hotkeys-bindings.js.
import { saveHotkeys } from "./hotkeys-bindings.js";
import { setFill, statusArt } from "./status-art.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);

const $ = (id) => document.getElementById(id);

const dom = {
  base: $("base"),
  token: $("token"),
  tokenState: $("token-state"),
  bindAddress: $("bind-address"),
  saveConnection: $("save-connection"),
  clearToken: $("clear-token"),
  revealToken: $("reveal-token"),
  pairingShown: $("pairing-shown"),
  pairingToken: $("pairing-token"),
  pairingTokenDisplay: $("pairing-token-display"),
  hideToken: $("hide-token"),
  showBrowserQr: $("show-browser-qr"),
  browserQrPanel: $("browser-qr-panel"),
  browserQrImage: $("browser-qr-image"),
  browserQrUrl: $("browser-qr-url"),
  browserQrCountdown: $("browser-qr-countdown"),
  browserQrNote: $("browser-qr-note"),
  hideBrowserQr: $("hide-browser-qr"),
  satelliteOn: $("satellite-on"),
  satelliteCheck: $("satellite-check"),
  satelliteStatus: $("satellite-status"),
  keepAwake: $("keep-awake"),
  keepAwakeStatus: $("keep-awake-status"),
  connectionStatus: $("connection-status"),
  linkState: $("link-state"),
  linkText: $("link-text"),
  linkTech: $("link-tech"),
  linkDetail: $("link-detail"),
  reconnect: $("reconnect"),

  supervise: $("supervise"),
  program: $("program"),
  args: $("args"),
  cwd: $("cwd"),
  saveBackend: $("save-backend"),
  startBackend: $("start-backend"),
  stopBackend: $("stop-backend"),
  backendStatus: $("backend-status"),
  backendState: $("backend-state"),
  backendTech: $("backend-tech"),
  backendDetail: $("backend-detail"),
  findPython: $("find-python"),
  findPythonStatus: $("find-python-status"),
  appearanceStatus: $("appearance-status"),

  autostart: $("autostart"),
  autostartNote: $("autostart-note"),
  openLogs: $("open-logs"),
  logsStatus: $("logs-status"),
  logsState: $("logs-state"),

  crashNotesList: $("crash-notes-list"),
  crashNotesState: $("crash-notes-state"),
  refreshCrashNotes: $("refresh-crash-notes"),
  showBackendLog: $("show-backend-log"),
  backendLogNote: $("backend-log-note"),
  backendLog: $("backend-log"),

  updateAuto: $("update-auto"),
  updateQuiet: $("update-quiet"),
  updateState: $("update-state"),
  updateCheck: $("update-check"),
  updateInstall: $("update-install"),
  updateRestart: $("update-restart"),
  updateStatus: $("update-status"),
  updateProgress: $("update-progress"),
  updateProgressFill: $("update-progress-fill"),
  updateIntroOff: $("update-intro-off"),
  updateIntroOn: $("update-intro-on"),
  updateNotes: $("update-notes"),
  updateNotesBody: $("update-notes-body"),
  // The version handshake (2026-11-03): this executable against the backend's
  // own `backend.version`, read back from GET /api/self. Its own line, because
  // it is about BOTH halves - the two cards above each describe one.
  updateSync: $("update-sync"),
  // The top banner (2026-11-21): the SAME handshake, where the owner cannot miss
  // it. It is the card's two-halves state raised to the top of the page.
  updateBanner: $("settings-update-banner"),
  updateBannerWords: $("settings-update-banner-words"),
  // The backend half's phase line, from the runner's own `PROOF: Step N/M …`
  // lines (2026-11-21). Empty/hidden until one arrives and a run is in flight.
  updatePhase: $("update-phase"),

  // "Update both halves" (2026-10-13). Its own ids, because it is its own
  // control: the halves it drives are the same two the two cards above drive,
  // but the thing it does - both at once, in a fixed order - is not either of
  // them.
  ubRepo: $("ub-repo"),
  ubBackend: $("ub-backend"),
  ubSave: $("ub-save"),
  ubSaveStatus: $("ub-save-status"),
  ubFound: $("ub-found"),
  ubState: $("ub-state"),
  ubGo: $("ub-go"),
  ubYes: $("ub-yes"),
  ubNo: $("ub-no"),
  ubStatus: $("ub-status"),
  ubProblems: $("ub-problems"),
  ubFallback: $("ub-fallback"),
  ubSteps: $("ub-steps"),
  ubLog: $("ub-log"),
  ubLogBody: $("ub-log-body"),
  // The pace choice and the real progress bar (2026-10-18). The bar is painted
  // only from the update tool's own events - see `paintProgressBar`.
  ubModes: $("ub-modes"),
  ubModeButtons: $("ub-mode-buttons"),
  ubModeCancel: $("ub-mode-cancel"),
  ubModeStatus: $("ub-mode-status"),
  ubProgress: $("ub-progress"),
  ubProgressTrack: $("ub-progress-track"),
  ubProgressFill: $("ub-progress-fill"),
  ubProgressPhase: $("ub-progress-phase"),
  ubProgressCount: $("ub-progress-count"),
  ubProgressEta: $("ub-progress-eta"),
  ubProgressMode: $("ub-progress-mode"),
  ubProgressPass: $("ub-progress-pass"),

  hotkeyRows: $("hotkey-rows"),
  saveHotkeys: $("save-hotkeys"),
  resetHotkeys: $("reset-hotkeys"),
  hotkeyStatus: $("hotkey-status"),
  checkShortcuts: $("check-shortcuts"),
  shortcutCheckStatus: $("shortcut-check-status"),
  shortcutCheckResults: $("shortcut-check-results"),
  altSpaceState: $("alt-space-state"),
  altSpaceHint: $("alt-space-hint"),
  reclaimAltSpace: $("reclaim-alt-space"),
  altSpaceStatus: $("alt-space-status"),

  aboutVersion: $("about-version"),

  storePath: $("store-path"),
};

/* ── Every request this page makes is unbounded by default ────────────
   `TAURI.core.invoke` has no timeout, and this page asks Rust for a dozen
   things as it opens. Rust bounds its own work (every backend call it makes
   has a total timeout except the two chat streams), but if a command never
   answers at all - a wedged helper, or the app's own main thread busy - the
   promise never settles, and the row sits on "working…"/"Checking…" for ever
   with nothing to tell the owner. These are the reads THIS module makes while
   the window opens: each one either reads the local settings store or makes a
   single small backend read, so 30 s is above every one of their own limits
   (the longest is `get_backend_capabilities`, 10 s) and can only fire when a
   request is never coming back.

   Deliberately NOT here: anything the owner starts with a button - a backup,
   a voice-training run, an update download, a Windows Hello prompt for a
   security change. Those take as long as they take, and bounding them would
   report a failure that never happened. They keep their own waits. */
const OPEN_READS = new Set([
  "get_api_settings",
  "get_theme_prefs",
  "get_appearance",
  "get_floating",
  "get_log_info",
  "crash_notes",
  "backend_log_tail",
  "get_autostart",
  "get_hotkeys",
  "update_status",
  "backend_update_status",
  "get_update_care",
  "get_security_settings",
  "supervisor_status",
  "get_second_card",
  "get_big_model",
  "get_voice_status",
  "get_backend_capabilities",
  "satellite_status",
  "get_keep_awake",
]);

/** The budget and the sentence for a read that did not answer are NOT here: they
 * live in the ONE shared module (src/invoke-budget.js), so this page, the
 * Devices card and every card the sweep reaches next say the same thing and can
 * never drift apart. Before 2026-10-16 the read sentence had three declarations
 * - this one, `devices-words.js`'s and `invoke-budget.js`'s - and two of the
 * three disagreed. `OPEN_READS` above stays exactly as it was: it is this
 * page's own decision about WHICH commands get a budget, not a copy of anything. */
async function invoke(command, args = {}) {
  if (!IS_TAURI) throw new Error("no desktop backend");
  const sent = TAURI.core.invoke(command, args);
  return OPEN_READS.has(command) ? withBudget(sent) : sent;
}

/** Shows a one-line result next to the button that caused it. */
function report(target, text, tone) {
  target.textContent = text;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

/** An error in words, never a bridge error, JSON or a literal `null`.
 *
 * The same filter the other cards use (`account-secrets-settings.js`,
 * `animal-settings.js`, ...). Without it a raw `error.message` put
 * "Cannot read properties of null (reading 'found')" on screen from More
 * options in the click audit of 2026-10-08, which tells the owner nothing. */
function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

/** Runs an action, reporting whatever it says or throws in the same place. */
let busy = false;
/** True while an "Update both" run is in flight (set in runBoth). Declared
 *  here, before paintBackend, because that function reads it on every tick and
 *  a `let` declared later in this module would be in its temporal dead zone. */
let ubBusy = false;

/**
 * Runs one card action.
 *
 * `repaint` says which state the action just changed, and is called in the
 * FINALLY INSTEAD of the plain backend repaint - so the state is read back from
 * the PC even when the action failed. A refused supervision save used to leave
 * the tick on screen over a sentence saying the PC is not managing Atlas
 * (DESKTOP-STATE-DRIFT 3.5); the tick is now painted from the store by the same
 * read that paints the words.
 */
async function act(button, target, work, { repaint = null } = {}) {
  if (busy) return;
  const others = [dom.saveBackend, dom.startBackend, dom.stopBackend];
  const lock = others.includes(button) ? others : [button];
  busy = true;
  lock.forEach((b) => (b.disabled = true));
  report(target, "working…");
  try {
    const outcome = await work();
    report(target, outcome || "Saved.", "ok");
  } catch (error) {
    report(target, problemWords(error), "bad");
  } finally {
    busy = false;
    lock.forEach((b) => (b.disabled = false));
    await (repaint ? repaint() : paintBackend());
  }
}

/* ==========================================================================
   Connection
   ========================================================================== */

/** Where the token in use came from, in words. Never the token. */
const TOKEN_SOURCE = {
  "credential-manager": "set here, kept in Windows Credential Manager",
  "settings-file": "set here by an older version, still in the settings file as plain text",
  environment: "from the JARVIS_TOKEN / HUD_TOKEN environment variable",
  "backend-credential-manager": "Atlas's own, kept in Windows Credential Manager",
  "backend-file": "Atlas's own, still in its old plain-text file - update the backend (apply-patches.ps1) to move it",
};

async function loadConnection() {
  const settings = await invoke("get_api_settings");
  dom.base.value = settings.base || "";
  dom.tokenState.textContent = TOKEN_SOURCE[settings.tokenSource] ||
    (settings.hasToken ? "set" : "not set");
  // Only a token typed here can be cleared here. Clearing Atlas's own, or
  // one from the environment, is not something this button can do.
  dom.clearToken.disabled =
    !["credential-manager", "settings-file"].includes(settings.tokenSource);
  dom.bindAddress.value = settings.bindAddress || "";
  dom.storePath.textContent = settings.store || "";
  // Saved by an older version that checked less; the backend is not started
  // with it, so say so instead of letting the field look like it works.
  // The same for the Atlas address (own networks only, CLAUDE.md
  // 2026-09-26): Rust never sends anything to a refused one, and the link
  // stays offline saying the same sentence.
  const problems = [];
  if (settings.baseProblem) {
    problems.push(`The Atlas address above is not being used. ${settings.baseProblem} ` +
      "Nothing is sent to it, and nothing is sent to this PC instead: until you change " +
      "it, Atlas does nothing over the network - no chat, no reads - and approving is " +
      "blocked.");
  }
  if (settings.bindAddressProblem) {
    problems.push(`The phone address above is not being used: ${settings.bindAddressProblem}`);
  }
  if (problems.length) report(dom.connectionStatus, problems.join(" "), "bad");
}

dom.saveConnection.addEventListener("click", () =>
  act(dom.saveConnection, dom.connectionStatus, async () => {
    const base = dom.base.value.trim();
    const token = dom.token.value;
    // An untouched token field means "keep the current one" — passing "" would
    // clear it, which is not what leaving a field alone should ever mean.
    const note = await invoke("set_api_settings", {
      base,
      token: token.length ? token : null,
      bindAddress: dom.bindAddress.value.trim(),
    });
    dom.token.value = "";
    await loadConnection();
    // A code showing the old address cannot be allowed to stay on screen
    // beside the new one.
    hideBrowserQr();
    // The stream is pointed at the old base until it reconnects.
    reconnect();
    return note ? `Saved. ${note} Reconnecting the event stream.`
      : "Saved. Reconnecting the event stream.";
  })
);

dom.clearToken.addEventListener("click", () =>
  act(dom.clearToken, dom.connectionStatus, async () => {
    await invoke("set_api_settings", { base: null, token: "" });
    const after = await invoke("get_api_settings");
    await loadConnection();
    reconnect();
    // Cleared means "forget the one typed here", not "use no token": the
    // app goes back to Atlas's own, and says so.
    return after.hasToken
      ? `Token cleared. Now using ${TOKEN_SOURCE[after.tokenSource] || "the token Atlas made"}.`
      : "Token cleared. No other token was found, so Atlas may refuse this app until it has one.";
  })
);

/* Showing the token for the phone. Hidden again after a minute. */
let hideTimer = null;

// Ease-of-use audit #18: shown in groups of 4 so a long random key is
// easier to read back and type correctly. Display only - the real
// `dom.pairingToken.value` (read by nothing else in this file, since there
// is deliberately no Copy button, CONN-6 above) always keeps the raw,
// unspaced key Atlas issued.
function groupInFours(value) {
  const groups = [];
  for (let i = 0; i < value.length; i += 4) groups.push(value.slice(i, i + 4));
  return groups.join(" ");
}

function hidePairingToken() {
  clearTimeout(hideTimer);
  dom.pairingToken.value = "";
  dom.pairingTokenDisplay.textContent = "";
  dom.pairingShown.hidden = true;
  dom.revealToken.hidden = false;
}

dom.revealToken.addEventListener("click", () =>
  act(dom.revealToken, dom.connectionStatus, async () => {
    const token = await invoke("reveal_pairing_token");
    dom.pairingToken.value = token;
    dom.pairingTokenDisplay.textContent = groupInFours(token);
    dom.pairingShown.hidden = false;
    dom.revealToken.hidden = true;
    // Focused so a screen reader reads it, and NOT selected: a selected
    // token is one Ctrl+C away from Windows' clipboard history. The
    // screen reader gets the real (off-screen) field, not the grouped
    // display, so it reads the exact characters to type.
    dom.pairingToken.focus();
    clearTimeout(hideTimer);
    hideTimer = setTimeout(hidePairingToken, 60_000);
    return "Shown below. Type it into the phone.";
  })
);

dom.hideToken.addEventListener("click", hidePairingToken);

/* The phone's browser (Settings -> Connection, 2026-11-13, landed 2026-11-25).
 *
 * The picture is drawn in Rust (`browser_qr.rs`) and arrives as finished SVG.
 * It carries THIS PC's own private-network address and nothing else - no token,
 * no key, no query string, never a public tunnel - and the page is handed the
 * address it points at, so the code can never hold something the page does not
 * also show. Scanning it opens Atlas's page; it signs nothing in.
 *
 * It is taken off the page after a minute, and the image source is removed
 * rather than merely hidden, because a hidden <img> still holds it.
 */
const BROWSER_QR_SECONDS = 60;
let browserQrTimer = null;
let browserQrLeft = 0;

function hideBrowserQr() {
  clearInterval(browserQrTimer);
  browserQrTimer = null;
  browserQrLeft = 0;
  dom.browserQrImage.removeAttribute("src");
  dom.browserQrUrl.textContent = "";
  dom.browserQrCountdown.textContent = "";
  dom.browserQrPanel.hidden = true;
}

function paintBrowserQrCountdown() {
  dom.browserQrCountdown.textContent = `Hides in ${browserQrLeft}s`;
}

dom.showBrowserQr.addEventListener("click", async () => {
  hideBrowserQr();
  dom.browserQrNote.hidden = true;
  dom.showBrowserQr.disabled = true;
  try {
    // No arguments: the saved address and the configured port are read in
    // Rust, so a page cannot point the code at an address of its choosing.
    const answer = await invoke("browser_qr");
    // btoa is safe here: the SVG is ASCII - digits, letters and punctuation.
    dom.browserQrImage.src = `data:image/svg+xml;base64,${btoa(answer.svg)}`;
    dom.browserQrUrl.textContent = answer.url;
    dom.browserQrPanel.hidden = false;
    browserQrLeft = BROWSER_QR_SECONDS;
    paintBrowserQrCountdown();
    browserQrTimer = setInterval(() => {
      browserQrLeft -= 1;
      if (browserQrLeft <= 0) {
        hideBrowserQr();
        return;
      }
      paintBrowserQrCountdown();
    }, 1000);
  } catch (error) {
    // A blank or unreachable "Let my phone reach this" address: the sentence
    // says what to do, and no picture is drawn - Rust refuses rather than
    // returning an empty one.
    report(dom.browserQrNote, problemWords(error), "bad");
    dom.browserQrNote.hidden = false;
  } finally {
    dom.showBrowserQr.disabled = false;
  }
});

dom.hideBrowserQr.addEventListener("click", hideBrowserQr);

/* Satellite mode (Settings -> Connection, 2026-12-12).
 *
 * This computer uses Atlas on the owner's PC instead of running it. Every
 * sentence comes from Rust (`satellite.rs`): what is missing, why turning it on
 * was refused, and who the PC says this computer is. The page never sees the
 * key; the check is the PC's own answer to this computer's key.
 */
function paintSatellite(state) {
  dom.satelliteOn.checked = Boolean(state && state.on);
  if (state && state.on && state.problem) {
    report(dom.satelliteStatus, state.problem, "bad");
  } else if (state && state.on) {
    report(dom.satelliteStatus, "On. Atlas runs on your PC, and nothing starts here.");
  } else {
    report(dom.satelliteStatus, "");
  }
}

async function loadSatellite() {
  if (!IS_TAURI) return;
  try {
    paintSatellite(await invoke("satellite_status"));
  } catch (error) {
    report(dom.satelliteStatus, problemWords(error), "bad");
  }
}

dom.satelliteOn.addEventListener("change", async () => {
  const wanted = dom.satelliteOn.checked;
  dom.satelliteOn.disabled = true;
  try {
    paintSatellite(await invoke("set_satellite", { on: wanted }));
    loadKeepAwake();
  } catch (error) {
    dom.satelliteOn.checked = !wanted;
    report(dom.satelliteStatus, problemWords(error), "bad");
  } finally {
    dom.satelliteOn.disabled = false;
  }
});

dom.satelliteCheck.addEventListener("click", async () => {
  dom.satelliteCheck.disabled = true;
  report(dom.satelliteStatus, "Asking your PC…");
  try {
    report(dom.satelliteStatus, await invoke("satellite_check"), "ok");
  } catch (error) {
    report(dom.satelliteStatus, problemWords(error), "bad");
  } finally {
    dom.satelliteCheck.disabled = false;
  }
});

/* Keep the PC awake (Settings -> Connection, 2026-12-12). The sentence comes
 * from Rust (`keep_awake.rs`): kept awake, Windows decides, or "this computer
 * is a satellite", where the choice does nothing. */
function paintKeepAwake(state) {
  if (!state) return;
  dom.keepAwake.value = state.mode === "sleep" ? "sleep" : "awake";
  dom.keepAwake.disabled = Boolean(state.satellite);
  report(dom.keepAwakeStatus, state.words || "");
}

async function loadKeepAwake() {
  if (!IS_TAURI) return;
  try {
    paintKeepAwake(await invoke("get_keep_awake"));
  } catch (error) {
    report(dom.keepAwakeStatus, problemWords(error), "bad");
  }
}

dom.keepAwake.addEventListener("change", async () => {
  dom.keepAwake.disabled = true;
  try {
    paintKeepAwake(await invoke("set_keep_awake", { mode: dom.keepAwake.value }));
  } catch (error) {
    report(dom.keepAwakeStatus, problemWords(error), "bad");
    dom.keepAwake.disabled = false;
  }
});
loadKeepAwake();

// A saved address can clear (or raise) the "what is missing" sentence.
dom.saveConnection.addEventListener("click", () => setTimeout(loadSatellite, 500));
loadSatellite();

// No Copy button for the token (CONN-6). Anything copied on Windows is kept
// in Clipboard History, and with cloud clipboard on it is sent to the
// owner's other devices - a secret that outlives this window by days. The
// phone needs it typed in anyway. The second card's Copy (`pin_command`) is
// not a secret and keeps its button.

dom.reconnect.addEventListener("click", () => {
  reconnect();
  report(dom.connectionStatus, "Reconnecting…");
});

/* ==========================================================================
   Backend
   ========================================================================== */

/**
 * Repaints the backend section.
 *
 * `fields` is false for the polled refresh. The poll used to rewrite the inputs
 * unconditionally, so anything half-typed was reverted within five seconds, and
 * it re-enabled Start while a start was still in flight — long enough to issue
 * a second one.
 */
async function paintBackend({ fields = false, syncSwitch = false } = {}) {
  let status;
  try {
    status = await invoke("supervisor_status");
  } catch (error) {
    dom.backendState.textContent = String((error && error.message) || error);
    return;
  }

  // Never overwrite a field the user is editing.
  const editing = [dom.program, dom.args, dom.cwd].includes(document.activeElement);
  // The tick is a state claim in its own right. On a save of the supervision
  // setting it is repainted from THIS read whatever `fields` says - a refused
  // save must not leave it ticked over words saying the PC is not managing
  // Atlas (DESKTOP-STATE-DRIFT 3.5). `syncSwitch` is set by the save, never by
  // the five-second poll, so a tick the owner has changed but not saved is not
  // reverted underneath them.
  if ((fields || syncSwitch) && !editing) {
    dom.supervise.checked = Boolean(status.supervise);
  }
  if (fields && !editing) {
    dom.program.value = status.backend.program || "";
    dom.args.value = (status.backend.args || []).join("\n");
    dom.cwd.value = status.backend.cwd || "";
  }

  // While `act()` holds the button lock, it owns the disabled state. While an
  // "Update both" run is in flight, starting the backend is refused for real by
  // Rust (S5); disabling the button says so before it is pressed.
  if (!busy) {
    dom.startBackend.disabled = status.owned || !status.supervise || ubBusy;
    dom.stopBackend.disabled = !status.owned;
  }

  // Plain words first; the process id and the address sit behind
  // "Technical detail", the way the phone's checks do it.
  const detail = [];
  if (status.owned) {
    const up = Number(status.uptime_seconds || 0);
    dom.backendState.textContent =
      `Atlas Desktop started Atlas, and it has been running for ${formatUptime(up)}.`;
    detail.push(`pid ${status.pid}`);
    if (status.launcher_exited) detail.push("launcher exited, process tree still supervised");
  } else if (!status.supervise) {
    dom.backendState.textContent =
      "Atlas Desktop is not managing Atlas. It will not start or stop it.";
  } else if (!status.configured) {
    dom.backendState.textContent =
      "Turned on, but no program is set, so there is nothing to start yet.";
  } else {
    dom.backendState.textContent =
      "Turned on. Atlas is not running from here right now — it was not started by Atlas Desktop.";
  }
  if (status.base) detail.push(status.base);
  dom.backendTech.hidden = !detail.length;
  dom.backendDetail.textContent = detail.join(" · ");
}

function formatUptime(seconds) {
  if (seconds < 60) return `${seconds}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m`;
}

dom.saveBackend.addEventListener("click", () =>
  act(
    dom.saveBackend,
    dom.backendStatus,
    async () => {
      await invoke("set_supervision", {
        supervise: dom.supervise.checked,
        backend: {
          program: dom.program.value.trim(),
          args: dom.args.value
            .split("\n")
            .map((line) => line.trim())
            .filter(Boolean),
          cwd: dom.cwd.value.trim() || null,
        },
      });
      // Saving never starts or stops anything: a preference change is not the
      // moment to take down a running process.
      return "Saved.";
    },
    // Whether it saved or refused, repaint the tick from the PC's store: the
    // tick and the sentence beside it are one state, and a failed save is
    // exactly when the old code let them disagree.
    { repaint: () => paintBackend({ syncSwitch: true }) },
  )
);

dom.startBackend.addEventListener("click", () =>
  act(dom.startBackend, dom.backendStatus, () => invoke("start_backend"))
);

dom.stopBackend.addEventListener("click", () =>
  act(dom.stopBackend, dom.backendStatus, () => invoke("stop_backend"))
);

// "Find it for me" (ease-of-use audit row 19). Read-only: it never saves
// anything and never touches the on/off switch above - the owner still
// checks the box and presses Save, same as if they had typed the path
// themselves. Filling the field here is safe against the 5-second poll:
// paintBackend() only overwrites the fields on the page's first load
// (`fields: true` at boot, above), never on its later ticks.
dom.findPython.addEventListener("click", () =>
  act(dom.findPython, dom.findPythonStatus, async () => {
    const result = await invoke("find_python");
    // Guarded: an answer with no shape at all used to throw inside `act`, and
    // the raw "Cannot read properties of null (reading 'found')" went on
    // screen (click audit, 2026-10-08).
    if (result && result.found) {
      dom.program.value = result.path;
      return `Found Python ${result.version}, from ${result.source}. Check it, then press Save.`;
    }
    return (result && result.hint) || "Couldn't find a working Python on this PC.";
  })
);

/* ==========================================================================
   Boot
   ========================================================================== */

/* ==========================================================================
   Appearance
   --------------------------------------------------------------------------
   The picker writes through `set_theme`, which persists to the store and fans
   a `theme-changed` event out to every open window. This page is one of the
   listeners, so the select stays correct when the change came from the Brain.
   ========================================================================== */

/*
 * Three rows, the phone's ThemeRow: a swatch, the phone's name for it and its
 * one-line description. Radios rather than the old <select>, so a screen
 * reader says which is chosen with no extra wiring, and the descriptions are
 * on screen rather than squeezed into an option label.
 *
 * "Match Windows light or dark mode" is the phone's "Follow the system": with
 * it on, Windows picks between Daylight and the dark theme chosen here, and
 * the list becomes "Theme for dark mode" (dark themes only). Rust reads
 * Windows' setting and holds a switch while an approval is waiting - see
 * system_theme.rs for why the pages cannot ask for it themselves.
 */
const themeList = $("theme-list");
const themeLegend = $("theme-legend");
const followSystem = $("follow-system");
const followDetail = $("follow-system-detail");
const FOLLOW_DETAIL = followDetail ? followDetail.textContent.trim() : "";
let themePrefs = null;

function buildThemeRows() {
  for (const id of THEMES) {
    const info = THEME_INFO[id];
    const row = document.createElement("label");
    row.className = "theme-row";
    // `data-choice`, not `data-theme`: theme.css keys every palette on
    // `[data-theme="..."]`, so a row carrying that attribute would repaint
    // itself in the theme it names.
    row.dataset.choice = id;
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "theme";
    radio.value = id;
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.dataset.swatch = id;
    swatch.setAttribute("aria-hidden", "true");
    const text = document.createElement("span");
    text.className = "theme-text";
    const name = document.createElement("span");
    name.className = "theme-name";
    name.textContent = info.label;
    const blurb = document.createElement("span");
    blurb.className = "theme-blurb";
    blurb.textContent = info.blurb;
    text.append(name, blurb);
    const check = document.createElement("span");
    check.className = "theme-check";
    check.setAttribute("aria-hidden", "true");
    check.textContent = "✓";
    row.append(radio, swatch, text, check);
    radio.addEventListener("change", () => pickTheme(id));
    themeList.append(row);
  }
}

/** Ticks the row for the theme the owner chose (not what Windows forced). */
function paintThemeRows(current) {
  const following = Boolean(themePrefs && themePrefs.follow_system);
  const chosen = themePrefs
    ? following ? themePrefs.dark_theme : themePrefs.theme
    : current;
  themeLegend.textContent = following ? "Theme for dark mode" : "Theme";
  for (const row of themeList.querySelectorAll(".theme-row")) {
    const id = row.dataset.choice;
    // Daylight is never "the theme for dark mode".
    row.hidden = following && !THEME_INFO[id].dark;
    const picked = id === chosen;
    row.querySelector("input").checked = picked;
    // The chosen row wears the shared `.is-chosen` rectangle and says
    // aria-current (Q13, 2026-11-09). One class for one state in Settings, the
    // Brain and the HUD - the label itself never grows "(current)"/"Applied".
    // The rule is in settings.css, never built at run time: the packaged CSP
    // refuses a run-time stylesheet (tests/csp.mjs).
    row.classList.toggle("is-chosen", picked);
    if (picked) row.setAttribute("aria-current", "true");
    else row.removeAttribute("aria-current");
  }
  if (followSystem) followSystem.checked = following;
  if (followDetail) {
    followDetail.textContent =
      following && themePrefs && themePrefs.system_light === null
        ? "Windows' light or dark setting could not be read, so the theme below is used."
        : FOLLOW_DETAIL;
  }
}

async function readThemePrefs() {
  try {
    const prefs = await invoke("get_theme_prefs");
    if (prefs && typeof prefs === "object") themePrefs = prefs;
  } catch (error) {
    /* an older shell: the rows still work from the theme alone */
  }
  paintThemeRows(document.documentElement.getAttribute("data-theme"));
}

async function pickTheme(id) {
  // Paint at once when it will show, so the control feels connected; the
  // fan-out from set_theme corrects it either way. If the save is REFUSED the
  // paint has to come back off: `applyTheme` writes `data-theme` and the
  // anti-flash cache, so leaving it would show a theme the PC never took -
  // every other window on the old one, the tick on the new one, and nothing
  // said (settings-audit, 2026-10-08).
  const before = document.documentElement.getAttribute("data-theme");
  if (!themePrefs || !themePrefs.follow_system) applyTheme(id);
  try {
    const shown = await invoke("set_theme", { theme: id });
    if (typeof shown === "string") applyTheme(shown);
    if (dom.appearanceStatus) report(dom.appearanceStatus, "");
  } catch (error) {
    if (before) applyTheme(before);
    if (dom.appearanceStatus) {
      report(dom.appearanceStatus,
        `Could not change the theme, so it is still ${before || "the one you had"}. `
        + problemWords(error), "bad");
    }
    console.error("[settings] could not save the theme:", error);
  }
  await readThemePrefs();
}

if (themeList) buildThemeRows();

if (followSystem) {
  followSystem.addEventListener("change", async () => {
    const before = themePrefs;
    // The PC announces the new theme before it answers, which repaints this
    // page: hold the new value, or the switch goes back and on again.
    if (themePrefs) themePrefs = { ...themePrefs, follow_system: followSystem.checked };
    try {
      const prefs = await invoke("set_theme_follow_system", { follow: followSystem.checked });
      if (prefs && typeof prefs === "object") {
        themePrefs = prefs;
        applyTheme(prefs.effective);
      }
    } catch (error) {
      themePrefs = before;
      followSystem.checked = !followSystem.checked;
      // The box goes back on its own - say so as well, or the owner watches a
      // switch snap back with no words at all (settings-audit, 2026-10-08).
      if (dom.appearanceStatus) {
        report(dom.appearanceStatus,
          `Could not save "Match Windows", so the theme is unchanged. ${problemWords(error)}`,
          "bad");
      }
      console.error("[settings] could not save Match Windows:", error);
    }
    paintThemeRows(document.documentElement.getAttribute("data-theme"));
  });
}

followTheme((theme) => {
  paintThemeRows(theme);
  readThemePrefs();
  // The glass note says when High Contrast is holding it back. Runs after
  // this module has finished loading (an event or an invoke answer), so the
  // glass row below already exists.
  paintGlassRow();
});
readThemePrefs();

/* Text size: the phone's control, for the zoom Ctrl+= / Ctrl+- already walk.
   Five sizes as buttons; the keyboard reaches the rest. */
const TEXT_SIZES = [0.9, 1, 1.15, 1.3, 1.5];
const textSize = $("text-size");
const textSizeNote = $("text-size-note");
const TEXT_SIZE_NOTE = textSizeNote ? textSizeNote.textContent.trim() : "";

function paintTextSize() {
  if (!textSize) return;
  const now = currentZoom();
  for (const b of textSize.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(Number(b.dataset.zoom) === now));
  }
  textSizeNote.textContent = TEXT_SIZES.includes(now)
    ? TEXT_SIZE_NOTE
    : `Now ${Math.round(now * 100)}%. ${TEXT_SIZE_NOTE}`;
}

if (textSize) {
  for (const z of TEXT_SIZES) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.zoom = String(z);
    b.textContent = `${Math.round(z * 100)}%`;
    b.addEventListener("click", () => {
      setZoom(z);
      paintTextSize();
      announce(`Text size ${Math.round(z * 100)} percent.`);
    });
    textSize.append(b);
  }
}

/* Font (font-choice.js): three buttons, like Text size. */
const textFont = $("text-font");

function paintTextFont() {
  if (!textFont) return;
  for (const b of textFont.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.font === currentFont()));
  }
}

if (textFont) {
  for (const f of FONTS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.font = f.id;
    b.textContent = f.label;
    b.addEventListener("click", () => {
      setFont(f.id);
      paintTextFont();
      announce(`Font: ${f.label}.`);
    });
    textFont.append(b);
  }
}
// A change asked for in the chat window arrives as a storage event.
window.addEventListener("storage", (event) => {
  if (event.key === FONT_KEY) paintTextFont();
});
paintTextFont();

// This window is user-resizable, so nothing needs to re-measure after a step
// - only the buttons need to show the new size.
followZoom(() => paintTextSize());
paintTextSize();

/* The glass look (glass-look.js, 2026-12-19): Off or On, this
   computer's own. The page itself already follows other windows' changes
   (the module script in settings.html); these buttons only show and save. */
const glassBox = $("glass-look");
const glassNote = $("glass-note");
const GLASS_NOTE = glassNote ? glassNote.textContent.trim().replace(/\s+/g, " ") : "";

const glassLevelBox = $("glass-level");

function paintGlassRow() {
  const level = readGlassLevel();
  for (const b of glassLevelBox?.querySelectorAll("button") ?? []) {
    b.setAttribute("aria-pressed", String(b.dataset.glassLevel === level));
  }
  if (!glassBox) return;
  const now = readGlass();
  for (const b of glassBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.glass === now));
  }
  if (!glassNote) return;
  const contrast = document.documentElement.getAttribute("data-theme") === "high-contrast";
  glassNote.textContent = contrast && now !== "off"
    ? HIGH_CONTRAST_NOTE
    : (now === "off" ? GLASS_NOTE : GLASS_INFO[now].line);
}

if (glassBox) {
  for (const mode of GLASS_MODES) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.glass = mode;
    b.textContent = GLASS_INFO[mode].label;
    b.title = GLASS_INFO[mode].line;
    b.addEventListener("click", () => {
      if (!saveGlass(mode)) {
        if (glassNote) glassNote.textContent = "This computer would not save that. Nothing changed.";
        return;
      }
      paintGlassRow();
      announce(`Glass look ${GLASS_INFO[mode].label}.`);
    });
    glassBox.append(b);
  }
}

if (glassLevelBox) {
  for (const level of GLASS_LEVELS) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.glassLevel = level;
    b.textContent = GLASS_LEVEL_LABELS[level];
    b.addEventListener("click", () => {
      if (!saveGlassLevel(level)) {
        if (glassNote) glassNote.textContent = "This computer would not save that. Nothing changed.";
        return;
      }
      paintGlassRow();
      announce(`Glass transparency ${GLASS_LEVEL_LABELS[level]}.`);
    });
    glassLevelBox.append(b);
  }
}

/* The two glass themes (liquid.js, 2026-12-30): one choice and one
   slider. The page follows other windows' changes through liquid-follow.js. */
const liquidBox = $("liquid-look");
const liquidNote = $("liquid-note");
const liquidSlider = $("liquid-clear");
const liquidValue = $("liquid-clear-value");
const LIQUID_NOTE = liquidNote ? liquidNote.textContent.trim().replace(/\s+/g, " ") : "";
const NOT_SAVED = "This computer would not save that. Nothing changed.";

function paintLiquidRow() {
  const now = readLiquid();
  const clear = readClear();
  if (liquidSlider) liquidSlider.value = String(clear);
  if (liquidValue) liquidValue.textContent = `${clear}%`;
  for (const b of liquidBox?.querySelectorAll("button") ?? []) {
    b.setAttribute("aria-pressed", String(b.dataset.liquid === now));
  }
  if (!liquidNote) return;
  const contrast = document.documentElement.getAttribute("data-theme") === "high-contrast";
  liquidNote.textContent = contrast && now !== "off" ? LIQUID_CONTRAST_NOTE : LIQUID_NOTE;
}

if (liquidBox) {
  for (const mode of LIQUID_MODES) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.liquid = mode;
    b.textContent = LIQUID_INFO[mode].label;
    b.title = LIQUID_INFO[mode].line;
    b.addEventListener("click", () => {
      if (!saveLiquid(mode)) {
        if (liquidNote) liquidNote.textContent = NOT_SAVED;
        return;
      }
      paintLiquidRow();
      announce(`Glass theme ${LIQUID_INFO[mode].label}.`);
    });
    liquidBox.append(b);
  }
}
if (liquidSlider) {
  // Painted as the slider moves, so the owner sees what each step looks like.
  liquidSlider.addEventListener("input", () => {
    if (!saveClear(liquidSlider.value)) {
      if (liquidNote) liquidNote.textContent = NOT_SAVED;
      return;
    }
    paintLiquidRow();
  });
}
new MutationObserver(paintLiquidRow).observe(document.documentElement, {
  attributes: true,
  attributeFilter: ["data-theme", "data-liquid", "style"],
});
paintLiquidRow();

/* The floating "Atlas needs you" card (needs-you-card.js): Off or On. Saving
   tells this window's card and "Open the card" line at once - the browser's
   own storage event only reaches the OTHER windows. */
const needsYouBox = $("needs-you-choice");
function paintNeedsYouRow() {
  if (!needsYouBox) return;
  const on = cardOn();
  for (const b of needsYouBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (needsYouBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveCardSetting(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      window.dispatchEvent(new StorageEvent("storage", { key: CARD_KEY }));
      paintNeedsYouRow();
      announce(`Floating needs-you card ${label}.`);
    });
    needsYouBox.append(b);
  }
}
window.addEventListener("storage", paintNeedsYouRow);
window.addEventListener("focus", paintNeedsYouRow);
paintNeedsYouRow();

/* Thumbs under answers (answer-thumbs.js): Off or On, this computer's own. */
const thumbsBox = $("thumbs-choice");
function paintThumbsRow() {
  if (!thumbsBox) return;
  const on = thumbsOn();
  for (const b of thumbsBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (thumbsBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveThumbs(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      paintThumbsRow();
      announce(`Thumbs under answers ${label}.`);
    });
    thumbsBox.append(b);
  }
}
window.addEventListener("storage", paintThumbsRow);
window.addEventListener("focus", paintThumbsRow);
paintThumbsRow();

/* Steps under answers (answer-steps.js): Off or On, this computer's own. */
const stepsBox = $("steps-choice");
function paintStepsRow() {
  if (!stepsBox) return;
  const on = stepsOn();
  for (const b of stepsBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (stepsBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveSteps(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      paintStepsRow();
      announce(`Steps under answers ${label}.`);
    });
    stepsBox.append(b);
  }
}
window.addEventListener("storage", paintStepsRow);
window.addEventListener("focus", paintStepsRow);
paintStepsRow();

/* Tokens and speed under answers (answer-usage.js): Off or On, this computer's own. */
const usageBox = $("usage-choice");
function paintUsageRow() {
  if (!usageBox) return;
  const on = usageOn();
  for (const b of usageBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (usageBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveUsage(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      paintUsageRow();
      announce(`Tokens and speed under answers ${label}.`);
    });
    usageBox.append(b);
  }
}
window.addEventListener("storage", paintUsageRow);
window.addEventListener("focus", paintUsageRow);
paintUsageRow();

/* Job cards under answers (job-card.js): Off or On, this computer's own. */
const jobCardBox = $("job-card-choice");
function paintJobCardRow() {
  if (!jobCardBox) return;
  const on = jobOn();
  for (const b of jobCardBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (jobCardBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveJob(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      paintJobCardRow();
      announce(`Job cards under answers ${label}.`);
    });
    jobCardBox.append(b);
  }
}
window.addEventListener("storage", paintJobCardRow);
window.addEventListener("focus", paintJobCardRow);
paintJobCardRow();

/* The task board (task-board.js): Off or On, this computer's own. */
const boardBox = $("board-choice");
function paintBoardRow() {
  if (!boardBox) return;
  const on = boardOn();
  for (const b of boardBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String((b.dataset.value === "on") === on));
  }
}
if (boardBox) {
  for (const [value, label] of [["off", "Off"], ["on", "On"]]) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = value;
    b.textContent = label;
    b.addEventListener("click", () => {
      if (!saveBoard(value)) {
        announce("This computer would not save that. Nothing changed.");
        return;
      }
      paintBoardRow();
      announce(`Task board ${label}.`);
    });
    boardBox.append(b);
  }
}
window.addEventListener("storage", paintBoardRow);
window.addEventListener("focus", paintBoardRow);
paintBoardRow();
window.addEventListener("focus", paintGlassRow);
window.addEventListener("storage", paintGlassRow);
paintGlassRow();

/* The one Motion setting (motion.js, 2026-12-21), this computer's own. */
const motionBox = $("motion-style");
const motionAreas = $("motion-areas");
const motionNote = $("motion-note");

function paintMotionRows() {
  if (!motionBox) return;
  const now = readMotion();
  for (const b of motionBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.motionStyle === now.style));
  }
  if (motionAreas) {
    motionAreas.hidden = now.style !== "custom";
    for (const b of motionAreas.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", String(!now.off.includes(b.dataset.motionArea)));
    }
  }
  if (motionNote) motionNote.textContent = systemAsksStill() ? SYSTEM_NOTE : MOTION_INFO[now.style].line;
  for (const b of document.querySelectorAll("button[data-anim-pick]")) {
    const [kind, value] = b.dataset.animPick.split(":");
    const mine = kind === "speed" ? now.speed
      : kind === "rate" ? now.rate : (now.themeColours ? "on" : "off");
    b.setAttribute("aria-pressed", String(value === mine));
  }
}

function motionButton(label, title, save, said) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "choice";
  b.textContent = label;
  if (title) b.title = title;
  b.addEventListener("click", () => {
    if (!save()) {
      if (motionNote) motionNote.textContent = "This computer would not save that. Nothing changed.";
      return;
    }
    paintMotionRows();
    paintSwitchStyleRow();
    announce(said());
  });
  return b;
}

if (motionBox) {
  for (const style of MOTION_STYLES) {
    const b = motionButton(MOTION_INFO[style].label, MOTION_INFO[style].line,
      () => saveMotionStyle(style), () => `Motion ${MOTION_INFO[style].label}.`);
    b.dataset.motionStyle = style;
    motionBox.append(b);
  }
}
if (motionAreas) {
  for (const area of MOTION_AREAS) {
    const b = motionButton(AREA_LABELS[area], "Pressed means this part moves.",
      () => saveMotionArea(area, readMotion().off.includes(area)),
      () => `${AREA_LABELS[area]} ${readMotion().off.includes(area) ? "held still" : "move"}.`);
    b.dataset.motionArea = area;
    motionAreas.append(b);
  }
}
for (const [id, kind, values, label, save] of [
  ["anim-speed", "speed", ANIMATION_SPEEDS, (v) => SPEED_INFO[v].label, saveAnimationSpeed],
  ["anim-rate", "rate", ANIMATION_RATES, (v) => ANIMATION_RATE_INFO[v].label, saveFrameRate],
  ["anim-colours", "colours", ["on", "off"], (v) => (v === "on" ? "On" : "Off"),
    (v) => saveThemeColours(v === "on")],
]) {
  const box = $(id);
  if (!box) continue;
  for (const value of values) {
    const b = motionButton(label(value), "", () => save(value), () => `${label(value)}.`);
    b.dataset.animPick = `${kind}:${value}`;
    box.append(b);
  }
}
paintMotionRows();

/* The start-up animation (startup-anim.js): read when Atlas next opens. */
const startupSpeed = $("startup-speed");
function paintStartupRow() {
  for (const [id, now] of [["startup-anim", readStartup()], ["startup-colour", readColour()]]) {
    for (const b of $(id)?.querySelectorAll("button") ?? []) {
      b.setAttribute("aria-pressed", String(b.dataset.startup === now));
    }
  }
  if (!startupSpeed) return;
  startupSpeed.value = String(readSpeed());
  $("startup-speed-value").textContent = speedText(readSpeed());
}
for (const [id, name, values, labels, save] of [
  ["startup-anim", "Start-up animation", STARTUP_STYLES, STARTUP_LABELS, saveStartup],
  ["startup-colour", "Start-up colour", COLOURS, COLOUR_LABELS, saveColour],
]) {
  for (const value of $(id) ? values : []) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.startup = value;
    b.textContent = labels[value];
    b.addEventListener("click", () => {
      if (!save(value)) return;
      paintStartupRow();
      announce(`${name} ${labels[value]}.`);
    });
    $(id).append(b);
  }
}
if (startupSpeed) {
  startupSpeed.addEventListener("input", () => {
    $("startup-speed-value").textContent = speedText(Number(startupSpeed.value));
  });
  startupSpeed.addEventListener("change", () => saveSpeed(Number(startupSpeed.value)));
}
paintStartupRow();
// Changed by asking in another window.
window.addEventListener("storage", paintStartupRow);

/* How switches move (switch-style.js, 2026-12-20), this computer's own. */
const switchBox = $("switch-style");
const switchNote = $("switch-style-note");

function paintSwitchStyleRow() {
  if (!switchBox) return;
  const now = readSwitchStyle();
  for (const b of switchBox.querySelectorAll("button")) {
    b.setAttribute("aria-pressed", String(b.dataset.switchStyle === now));
  }
  if (switchNote) switchNote.textContent = isStill() ? STILL_NOTE : SWITCH_INFO[now].line;
}

if (switchBox) {
  for (const mode of SWITCH_MODES) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.switchStyle = mode;
    b.textContent = SWITCH_INFO[mode].label;
    b.title = SWITCH_INFO[mode].line;
    b.addEventListener("click", () => {
      if (!saveSwitchStyle(mode)) {
        if (switchNote) switchNote.textContent = "This computer would not save that. Nothing changed.";
        return;
      }
      paintSwitchStyleRow();
      announce(`Switch animation: ${SWITCH_INFO[mode].label}.`);
    });
    switchBox.append(b);
  }
}
window.addEventListener("focus", paintSwitchStyleRow);
window.addEventListener("storage", paintSwitchStyleRow);
window.addEventListener("storage", paintMotionRows);
paintSwitchStyleRow();

/* The face on THIS computer (face-tuning.js). Per computer, never sent to the
   phone. The face frames in the widget and the HUD read the same key. */
let faceTuning = loadFaceTuning();
const faceAuto = $("face-auto");
// "Keep the animal still" moved to "Animal options" (animal-settings.js,
// 2026-09-28): it is shared with the phone now, kept on the PC.
const faceStatus = $("face-status");

function choiceRow(box, options, label, onPick) {
  if (!box) return;
  for (const option of options) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.dataset.value = String(option.id ?? option);
    b.textContent = label(option);
    b.addEventListener("click", () => onPick(option));
    box.append(b);
  }
}

function paintFaceTuning() {
  if (faceAuto) faceAuto.checked = faceTuning.autoAdjust;
  const mark = (id, value) => {
    const box = $(id);
    if (!box) return;
    for (const b of box.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", String(b.dataset.value === String(value)));
    }
  };
  // While Auto is on, it is picking these; neither row claims a choice.
  mark("face-quality", faceTuning.autoAdjust ? "" : faceTuning.quality);
  mark("face-fps", faceTuning.autoAdjust ? "auto" : faceTuning.frameRate);
  mark("face-speed", faceTuning.speed);
  const note = $("face-quality-note");
  if (note) {
    note.textContent = faceTuning.autoAdjust
      ? "Auto adjust is choosing. Picking one turns Auto adjust off."
      : "High matches the reactor kit. Lower is easiest on the graphics chip.";
  }
  // The closed fold reads its own value (2026-10-08): the summary line above
  // the controls, so sharpness and frame rate can be read without opening it.
  // Auto adjust is written as itself: while it is on, these two are what it
  // starts from, not what is being drawn.
  const now = $("face-tuning-now");
  if (now) {
    const rate = FRAME_RATES.find((f) => f.id === faceTuning.frameRate) || FRAME_RATES[0];
    const quality = QUALITIES.find((q) => q.id === faceTuning.quality) || QUALITIES[0];
    const fps = rate.id === "auto" || rate.id === "max"
      ? `frame rate ${rate.label}`
      : `${rate.label} fps`;
    now.textContent = faceTuning.autoAdjust
      ? "Now: Auto adjust is choosing."
      : `Now: ${quality.label}, ${fps}.`;
  }
}

// The level notes and the frame-rate note, written once: they never change.
{
  const levels = $("face-quality-levels");
  if (levels) {
    for (const q of QUALITIES) {
      const li = document.createElement("li");
      const b = document.createElement("strong");
      b.textContent = q.label;
      li.append(b, ` - ${q.note}`);
      levels.append(li);
    }
  }
  const fpsNote = $("face-fps-note");
  if (fpsNote) fpsNote.textContent = FRAME_RATE_NOTE;
}

function setFaceTuning(next, said) {
  faceTuning = saveFaceTuning(next);
  paintFaceTuning();
  if (faceStatus) report(faceStatus, said || "Saved on this computer.", "ok");
}

choiceRow($("face-quality"), QUALITIES, (q) => q.label, (q) =>
  // An explicit choice is not overridden: Auto goes off, as on the phone.
  setFaceTuning({ ...faceTuning, quality: q.id, autoAdjust: false }));
choiceRow($("face-fps"), FRAME_RATES, (f) => f.label, (f) =>
  setFaceTuning({ ...faceTuning, frameRate: f.id, autoAdjust: false }));
choiceRow($("face-speed"), SPEEDS, (s) => `${s}×`, (s) =>
  setFaceTuning({ ...faceTuning, speed: s }));
if (faceAuto) {
  faceAuto.addEventListener("change", () =>
    setFaceTuning({ ...faceTuning, autoAdjust: faceAuto.checked }));
}
paintFaceTuning();
// Changed in another window - "make the animal sharper" asked in the Atlas
// bar (main.js applies it here) - so these rows never show an old choice.
window.addEventListener("storage", (event) => {
  if (event.key !== FACE_TUNING_KEY && event.key !== null) return;
  faceTuning = loadFaceTuning();
  paintFaceTuning();
});

/* Shared with your phone: whether the face and state colours actually reach
   the phone, from get_appearance's own answer. Read on open and when the
   window comes back into view - never from an `appearance-changed` listener,
   because get_appearance broadcasts that event itself. */
const appearanceShared = $("appearance-shared");

async function paintShared() {
  if (!appearanceShared || !IS_TAURI) return;
  try {
    const loaded = await invoke("get_appearance");
    appearanceShared.dataset.tone = loaded && loaded.shared ? "ok" : "";
    appearanceShared.textContent = loaded && loaded.shared
      ? "Shared with your phone."
      : `Not shared yet: ${String((loaded && loaded.note) || "Atlas could not be asked.")} For now they stay on this computer.`;
  } catch (error) {
    appearanceShared.textContent =
      `Could not check whether they are shared: ${String((error && error.message) || error)}`;
  }
}
paintShared();
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) paintShared();
});

/* Floating face: a small, always-on-top window with just Atlas's face -
   no chat box, voice only (2026-09-27). Off by default; read and written
   through get_floating/set_floating (windows::FloatingState, Rust side).

   Two boxes on the same command: this one, and "Click through to what is
   behind" below it (2026-10-10, the integration evaluation). `set_floating`
   sets what it is told and leaves the other half alone, so the page keeps
   what it last read and hands BOTH halves back on every click - otherwise
   changing one box would quietly reset the other. */
const floatingEnabled = $("floating-enabled");
const floatingClickThrough = $("floating-click-through");

/** Both of the floating face's switches, as this page last read them. */
let floatingPrefs = { enabled: false, clickThrough: false };

async function paintFloating() {
  if (!IS_TAURI) return;
  try {
    const prefs = await invoke("get_floating");
    floatingPrefs = {
      enabled: Boolean(prefs && prefs.enabled),
      clickThrough: Boolean(prefs && prefs.clickThrough),
    };
    if (floatingEnabled) floatingEnabled.checked = floatingPrefs.enabled;
    if (floatingClickThrough) floatingClickThrough.checked = floatingPrefs.clickThrough;
  } catch (error) {
    console.error("[settings] could not read the floating face setting:", error);
  }
}
paintFloating();

/** One of those two boxes was clicked. `key` says which half of
 *  `floatingPrefs` it changes; the other half goes back as it was. Both
 *  apply at once and neither asks for an approval card - they change how
 *  Atlas's own face is shown, not anything Atlas does. */
async function setFloating(key, box, what) {
  const want = box.checked;
  const next = { ...floatingPrefs, [key]: want };
  try {
    await invoke("set_floating", {
      enabled: next.enabled,
      clickThrough: next.clickThrough,
    });
    floatingPrefs = next;
  } catch (error) {
    // The checkbox is the only record of intent here - put it back so it
    // never claims a state the window is not actually in - and say so, or the
    // switch just snaps back with no words (settings-audit, 2026-10-08).
    box.checked = !want;
    if (dom.appearanceStatus) {
      report(dom.appearanceStatus,
        `Could not ${what}. ${problemWords(error)}`,
        "bad");
    }
    console.error("[settings] could not change the floating face:", error);
  }
}

if (floatingEnabled) {
  floatingEnabled.addEventListener("change", () => {
    setFloating("enabled", floatingEnabled, `show or hide the floating face`);
  });
}
if (floatingClickThrough) {
  floatingClickThrough.addEventListener("change", () => {
    setFloating("clickThrough", floatingClickThrough,
      "change whether clicks pass through the floating face");
  });
}

// The tray, the hotkey and closing the floating window itself all change
// the same on/off state without going through this checkbox - without this,
// the box could disagree with the screen until it was clicked once, itself
// sending the wrong state (bug audit 2026-09-27, desktop-rust finding #5).
if (IS_TAURI) {
  TAURI.event.listen("floating-changed", (event) => {
    floatingPrefs.enabled = Boolean(event.payload);
    if (floatingEnabled) floatingEnabled.checked = floatingPrefs.enabled;
  });
}

$("open-faces").addEventListener("click", async () => {
  try {
    await invoke("open_faces");
    report($("faces-status"), "Opened.", "ok");
  } catch (error) {
    report($("faces-status"), String((error && error.message) || error), "bad");
  }
});

// "Everything Atlas can do" (docs/FEATURES-LIST-DESIGN.md, the owner's request
// of 2026-10-08) used to be opened from a button in this window, in the "Help
// and FAQ" card. Both moved to the Brain's "Tutorials and the FAQ" on
// 2026-10-08: the card was the second way in to help, and the owner chose to
// fold it. `open_features` is now called by tutorials.js - the same three
// lines, in the window that draws the button.

/**
 * "Show me where" (plain-errors.js), and, since 2026-09-27, "open <a
 * settings section>" by voice or chat (jarvis_settings_registry.py,
 * main.js's own openSettingsFromRoute): the quickbar left a place under
 * SETTINGS_PLACE_KEY - any element id this page has, not only
 * START_PLACE's "Starting Atlas for you". Taken once, and only while
 * fresh; a closed <details> ancestor (only "More options" folds a card
 * away) is opened first, then the place is scrolled to. Nothing is
 * changed - the owner still makes the change, or presses Start, themselves.
 *
 * The tray's update row used this road for the Updates card (2026-10-27) and
 * stopped using it on 2026-11-03, when that row began installing instead. The
 * road is still how a named destination arrives, through one of two doors: a
 * NEW window is built at `settings.html#updates`, and an OPEN one hears
 * SETTINGS_PLACE_EVENT. `settings-place.js` is the pure half that reads both;
 * `applyPlace` is the half that moves the page.
 */

/** The controls a place lands the keyboard on, in the order they are drawn. */
const FOCUSABLE =
  "button:not([disabled]), input:not([disabled]), select:not([disabled]), " +
  "textarea:not([disabled]), summary, a[href]";

/**
 * Put the keyboard on the place's own first usable control, so Tab continues
 * from there - falling back to the place itself (given a tabindex, as it
 * always was) when it holds no control this page can use.
 */
function focusPlace(target) {
  const first = target.matches(FOCUSABLE) ? target : target.querySelector(FOCUSABLE);
  const on = first && typeof first.focus === "function" ? first : target;
  if (on !== target) {
    on.focus({ preventScroll: true });
    return;
  }
  if (typeof target.focus === "function") {
    if (!target.hasAttribute("tabindex")) target.setAttribute("tabindex", "-1");
    target.focus({ preventScroll: true });
  }
}

/**
 * Apply one place: reveal its menu if the owner hid it, unfold its card,
 * scroll it to the top and put the keyboard on its first control.
 *
 * Returns true when the page really has that id; false - and nothing happens -
 * when it does not, so a stale place can never break the page.
 */
function applyPlace(place) {
  const target = $(place);
  if (!target) return false;
  // A search filters the page, and a place names ONE card. Let the filter go
  // first: otherwise the card is hidden and the scroll and the focus land on
  // nothing the owner can see (the tray's update row can be clicked while a
  // search is still in the box). This is the page's own box and the page's own
  // listener - nothing is clicked and no setting is touched, only cleared.
  const searchBox = $("settings-search-input");
  if (searchBox && searchBox.value) {
    searchBox.value = "";
    searchBox.dispatchEvent(new Event("input", { bubbles: true }));
  }
  const card = target.closest("section.card");
  const menuId = card?.dataset?.menuId || (card ? `settings.${card.id}` : null);
  if (menuId && menuManager.isHidden(menuId)) {
    showForVisit(menuId, card);
  }
  const details = target.closest("details");
  if (details && !details.open) details.open = true;
  // Behind "More settings": open it, or there is nothing to scroll to.
  revealAdvanced(place);
  // After the page has loaded and laid out: a scroll made earlier is undone
  // by the browser putting the page back where it was.
  const go = () => requestAnimationFrame(() => {
    window.atlasRevealSetting?.(target);
    target.scrollIntoView({ block: "start" });
    if (place === START_PLACE) {
      // "Starting Atlas for you": land on its own first useful control,
      // as before "open <a section>" existed for anywhere else.
      const first = dom.startBackend && !dom.startBackend.disabled ? dom.startBackend : dom.supervise;
      if (first) first.focus({ preventScroll: true });
    } else {
      focusPlace(target);
    }
  });
  if (document.readyState === "complete") go();
  else window.addEventListener("load", go, { once: true });
  return true;
}

/** A place the quickbar/voice left behind, taken once and only while fresh. */
function goToPlace() {
  let left = null;
  try {
    left = localStorage.getItem(SETTINGS_PLACE_KEY);
    if (left) localStorage.removeItem(SETTINGS_PLACE_KEY);
  } catch {
    return;
  }
  const place = placeFromStored(left);
  if (place) applyPlace(place);
}

/** A place Rust named in the URL of a NEW window - taken once, then cleared. */
function goToHashPlace() {
  const place = placeFromHash(location.hash);
  if (!place) return;
  // Clear it before applying: otherwise the fragment stays on the address and
  // every later `focus` would yank the page back to it. A jump-link click sets
  // its own fragment, and nothing here reads the address after this.
  try {
    history.replaceState(null, "", location.pathname + location.search);
  } catch {
    // A fragment this page cannot clear is not a reason to open nowhere.
  }
  applyPlace(place);
}

goToPlace();
goToHashPlace();
window.addEventListener("storage", (e) => {
  if (e.key === SETTINGS_PLACE_KEY && e.newValue) goToPlace();
});
window.addEventListener("focus", goToPlace);
if (IS_TAURI && TAURI.event) {
  // An OPEN window: Rust showed, unminimised and focused it, then said where.
  // The payload is the place alone - never markup, never a URL.
  TAURI.event.listen(SETTINGS_PLACE_EVENT, (event) => {
    if (typeof event.payload === "string") applyPlace(event.payload);
  });
}

startLink();
// "Open the card": one line while an approval card waits (card-link.js).
mountCardLink(document.getElementById("card-link"));
// The floating "Atlas needs you" card (needs-you-card.js), when it is on.
mountNeedsYouCard(document, { onQueue, openCard: openCardInBar });

onLink((link) => {
  // The same words every other window uses (jarvis-link.js linkWords), plus
  // what the quickbar cannot fit: where it is connected, and - behind
  // "Technical detail" - the whole reason when it is not.
  const words = linkWords(link);
  dom.linkState.dataset.connected = String(link.connected);
  dom.linkState.dataset.tone = words.tone;
  if (words.canAct) {
    const bits = ["Connected, and updates are arriving."];
    if (link.approvals === 1) bits.push("1 approval waiting.");
    else if (link.approvals > 1) bits.push(`${link.approvals} approvals waiting.`);
    dom.linkText.textContent = bits.join(" ");
  } else {
    dom.linkText.textContent = words.text;
  }
  const detail = [link.base ? `Address: ${link.base}` : "", link.error || ""]
    .filter(Boolean)
    .join(" · ");
  dom.linkTech.hidden = !detail;
  dom.linkDetail.textContent = detail;
});

/* ==========================================================================
   Startup and logs
   --------------------------------------------------------------------------
   Two small things that were the difference between "it broke and I have no
   idea why" and a file you can read. The log did not exist at all: a released
   Windows build has no console, so every print in the Rust and every traceback
   from the Python child went to a dead handle.
   ========================================================================== */

/** Human bytes. A log size nobody can read is not information. */
function size(bytes) {
  const n = Number(bytes);
  if (!Number.isFinite(n) || n <= 0) return "empty";
  if (n < 1024) return `${n} bytes`;
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

async function paintLogs() {
  let info;
  try {
    info = await invoke("get_log_info");
  } catch (error) {
    dom.logsState.textContent = String((error && error.message) || error);
    dom.openLogs.disabled = true;
    return;
  }
  if (!info || info.available === false) {
    dom.logsState.textContent = String(info?.note || "No log directory.");
    dom.openLogs.disabled = true;
    return;
  }
  dom.openLogs.disabled = false;
  // The folder path is rendered as text as well as being openable, because
  // Explorer can be refused on a locked-down machine and a path you can
  // select and copy is the difference between sending a log and giving up.
  dom.logsState.textContent =
    `${info.dir} · this app ${size(info.app?.bytes)} · backend ${size(info.backend?.bytes)}`;
}

/** `2026-09-15 14:03` from a Unix-seconds timestamp, in the viewer's own
 * time zone - the notes are for the owner reading this screen, not a log
 * file another machine will parse. */
function crashNoteWhen(seconds) {
  const n = Number(seconds);
  if (!Number.isFinite(n) || n <= 0) return "unknown time";
  const d = new Date(n * 1000);
  if (Number.isNaN(d.getTime())) return "unknown time";
  return d.toLocaleString();
}

const CRASH_NOTE_SOURCE_WORDS = { desktop: "This app", backend: "Atlas (the backend)" };
const CRASH_NOTE_KIND_WORDS = {
  panic: "panicked", crash: "crashed", hang: "stopped answering", bad_shutdown: "had a problem",
};

/** Feasibility I99: the newest hang/crash notes, newest last (the same order
 * `crash_notes()` serves them in, which is oldest-first - see its own doc
 * comment), so the list reads top-to-bottom as oldest-to-newest and a fresh
 * one appears at the bottom, the same direction the log files grow in. */
async function paintCrashNotes() {
  let notes;
  try {
    notes = await invoke("crash_notes");
  } catch (error) {
    dom.crashNotesState.textContent = String((error && error.message) || error);
    dom.crashNotesList.replaceChildren();
    return;
  }
  dom.crashNotesList.replaceChildren();
  if (!Array.isArray(notes) || notes.length === 0) {
    dom.crashNotesState.textContent = "None yet.";
    return;
  }
  dom.crashNotesState.textContent = `${notes.length} of the newest ${notes.length === 1 ? "one" : notes.length}.`;
  for (const note of notes) {
    const li = document.createElement("li");
    li.className = "crash-note";
    const who = CRASH_NOTE_SOURCE_WORDS[note?.source] || String(note?.source || "Something");
    const what = CRASH_NOTE_KIND_WORDS[note?.kind] || String(note?.kind || "had a problem");
    const when = document.createElement("span");
    when.className = "crash-note-when";
    when.textContent = crashNoteWhen(note?.when);
    const detail = document.createElement("span");
    detail.className = "crash-note-detail";
    detail.textContent = `${who} ${what}: ${String(note?.detail || "").trim() || "(no detail)"}`;
    li.append(when, detail);
    dom.crashNotesList.append(li);
  }
}

dom.refreshCrashNotes.addEventListener("click", () => paintCrashNotes());

/** The newest lines the backend printed, so a problem can be read here instead
 * of hunted for in a folder. Read only; the words are scrubbed by the app. */
async function paintBackendLog() {
  dom.backendLogNote.hidden = false;
  dom.backendLog.hidden = false;
  dom.backendLog.textContent = "Reading...";
  try {
    const text = await invoke("backend_log_tail");
    dom.backendLog.textContent = String(text || "").trim() || "The backend log is empty.";
    dom.backendLog.scrollTop = dom.backendLog.scrollHeight;
  } catch (error) {
    dom.backendLog.textContent = String((error && error.message) || error);
  }
}

dom.showBackendLog.addEventListener("click", () => paintBackendLog());

async function paintAutostart() {
  let info;
  try {
    info = await invoke("get_autostart");
  } catch (error) {
    dom.autostartNote.textContent = String((error && error.message) || error);
    dom.autostart.disabled = true;
    return;
  }
  // Read back from the registry every time, never remembered here: the owner
  // can turn this off in Task Manager's Startup tab, and a checkbox still
  // showing ticked after that would be a lie about the machine.
  dom.autostart.checked = Boolean(info.enabled);
  dom.autostart.disabled = !info.supported;
  if (!info.supported) {
    dom.autostartNote.textContent =
      "Starting with the computer is a Windows feature. This build is not Windows.";
  }
}

dom.autostart.addEventListener("change", async () => {
  const wanted = dom.autostart.checked;
  dom.autostart.disabled = true;
  try {
    const out = await invoke("set_autostart", { enabled: wanted });
    // Render what came back, not what was asked for. A registry write that
    // silently did nothing must show as off.
    dom.autostart.checked = Boolean(out && out.enabled);
    report(
      dom.logsStatus,
      out && out.enabled ? "Atlas will start with Windows." : "Atlas will not start with Windows.",
      "ok"
    );
  } catch (error) {
    report(dom.logsStatus, String((error && error.message) || error), "bad");
    await paintAutostart();
  } finally {
    dom.autostart.disabled = false;
  }
});

dom.openLogs.addEventListener("click", async () => {
  try {
    await invoke("open_log_folder");
    report(dom.logsStatus, "Opened.", "ok");
  } catch (error) {
    report(dom.logsStatus, String((error && error.message) || error), "bad");
  }
});

(async () => {
  if (!IS_TAURI) {
    report(dom.connectionStatus, "No desktop backend — browser preview.", "bad");
    return;
  }
  try {
    await loadConnection();
  } catch (error) {
    report(dom.connectionStatus, String((error && error.message) || error), "bad");
  }
  await paintBackend({ fields: true });
  // The ONE refresh rule for the registry row: Task Manager (or Windows
  // itself) can change this while the page is open, and a tick that is read
  // once and never again is a stale claim about the machine. It re-reads when
  // this window comes back into view and on a bounded steady poll.
  liveRow({ read: paintAutostart });
  await paintLogs();
  await paintCrashNotes();
  // Cheap, and only while the window is actually on screen — a settings page
  // nobody is looking at has no reason to poll.
  let timer = null;
  const poll = () => {
    if (timer) clearInterval(timer);
    timer = document.hidden
      ? null
      : setInterval(() => {
          paintBackend();
          // The backend log grows while the backend runs, so the size on
          // screen should move. Autostart is refreshed by its own rule above.
          paintLogs();
        }, 5000);
  };
  document.addEventListener("visibilitychange", poll);
  poll();
})();


/* ==========================================================================
   Shortcuts
   --------------------------------------------------------------------------
   The five global accelerators were constants in `lib.rs` until the first
   machine this ran on refused `Alt+Space`, at which point the spotlight had no
   shortcut and nothing could be done about it short of editing Rust.

   Recorded rather than typed. "Alt+Space" spelled by hand invites a string
   nothing accepts, and the combination someone wants is the one their fingers
   already know — so the field listens instead of reading.
   ========================================================================== */

/** The bindings as last read from Rust, keyed by action id. */
let hotkeys = [];

/* == alt-space settings begin ==
   R6 (2026-10-21): the honest Alt+Space state and its one-click re-claim.

   The startup retry (hotkeys.rs) tries the summon key at 2 s / 6 s / 15 s
   after login; if another program still holds it, this row says so in plain
   words and offers ONE button that asks Rust to try once more. It never
   rebinds anything, and it never blames "another app" for a key the owner
   simply left off.

   The functions below are PURE on purpose (no DOM, no invoke) so
   `tests/hotkeys.mjs` can drive the words and the command seam; the page
   supplies the real elements and the real invoke. */

/** The words + button for one status from `alt_space_status`. */
function altSpaceView(status) {
  if (!status || typeof status !== "object") {
    return {
      line: "Alt+Space: Atlas could not check what holds it. You can try claiming it back.",
      button: "Re-claim Alt+Space",
      canReclaim: true,
    };
  }
  if (status.off) {
    return {
      line: "The Atlas bar shortcut is turned off. The tray still opens the Atlas bar.",
      button: "Re-claim Alt+Space",
      canReclaim: false,
    };
  }
  if (status.registered) {
    return {
      line: "Alt+Space is working. Atlas is listening for it from anywhere.",
      button: "Re-claim Alt+Space",
      canReclaim: false,
    };
  }
  const tries = Number(status.attempts) || 0;
  const retried = tries > 0
    ? ` Atlas retried ${tries} time${tries === 1 ? "" : "s"} after logon.`
    : "";
  return {
    line: "Alt+Space is currently held by another program on this PC."
      + retried + " The tray still opens the Atlas bar.",
    button: "Re-claim Alt+Space",
    canReclaim: true,
  };
}

/** Paints one status into the row's elements and returns the view used. */
function paintAltSpace(status, ui) {
  const view = altSpaceView(status);
  ui.state.textContent = view.line;
  ui.button.textContent = view.button;
  ui.button.hidden = !view.canReclaim;
  return view;
}

/**
 * The button's seam: ONE command call, then paint what Rust answered.
 * `call` and `render` are injected so a test proves the wiring without a
 * window: the button must ask `reclaim_alt_space` exactly once and show the
 * status it got back - including when it is still refused.
 */
async function reclaimAltSpace(call, render) {
  const status = await call("reclaim_alt_space");
  render(status);
  return status;
}

/* == alt-space settings end == */
/** The row currently listening, if any. */
let recording = null;

/** Windows names the Super key differently from the accelerator syntax. */
const MOD_LABEL = { Super: "Win", Control: "Ctrl" };

/**
 * A `keydown` as an accelerator string Rust can parse, or `null` while the
 * user is still only holding modifiers.
 *
 * Tauri's parser wants `Super`, `Control`, `Alt`, `Shift` and a `KeyX` /
 * `Digit1` / `F5` code, so this speaks in `event.code` rather than `event.key`:
 * `key` is layout-dependent and reports "S" for whatever key sits there, which
 * is not what the OS binds.
 */
function accelerator(event) {
  const mods = [];
  if (event.ctrlKey) mods.push("Control");
  if (event.altKey) mods.push("Alt");
  if (event.shiftKey) mods.push("Shift");
  if (event.metaKey) mods.push("Super");

  const code = event.code;
  // A modifier on its own is not a binding yet — the user is mid-chord.
  if (/^(Control|Alt|Shift|Meta|OS)(Left|Right)?$/.test(code)) return null;

  let key = null;
  if (/^Key[A-Z]$/.test(code)) key = code.slice(3);
  else if (/^Digit[0-9]$/.test(code)) key = code.slice(5);
  else if (/^F([1-9]|1[0-9]|2[0-4])$/.test(code)) key = code;
  else if (code === "Space") key = "Space";
  else if (code === "Enter") key = "Enter";
  else if (code === "Backquote") key = "Backquote";
  else if (code === "Minus") key = "Minus";
  else if (code === "Equal") key = "Equal";
  else if (code === "BracketLeft") key = "BracketLeft";
  else if (code === "BracketRight") key = "BracketRight";
  else if (code === "Semicolon") key = "Semicolon";
  else if (code === "Quote") key = "Quote";
  else if (code === "Comma") key = "Comma";
  else if (code === "Period") key = "Period";
  else if (code === "Slash") key = "Slash";
  else if (code === "Backslash") key = "Backslash";
  else if (/^Arrow(Up|Down|Left|Right)$/.test(code)) key = code;
  else return null;

  // Refused here as well as in Rust. Rust is the authority — a page cannot be
  // trusted with a rule this consequential — but stopping it at the keystroke
  // means the user sees why immediately instead of after a save.
  if (!mods.length) return { error: "That needs a modifier — hold Ctrl, Alt, Shift or Win." };

  return { accelerator: [...mods, key].join("+") };
}

/** The accelerator as a person reads it. */
function prettyKey(accel) {
  // An action that ships OFF (the Atlas Live key, until the owner picks one).
  if (!accel) return "Off - pick a key";
  // Picked but not saved yet (hotkeys.rs `set_hotkeys` reads both words).
  if (accel === "off") return "Off";
  if (accel === "on") return "On once saved";
  return String(accel)
    .split("+")
    .map((part) => MOD_LABEL[part] || part.replace(/^Key|^Digit/, ""))
    .join(" + ");
}

function renderHotkeys() {
  dom.hotkeyRows.textContent = "";
  for (const row of hotkeys) {
    const wrap = document.createElement("div");
    wrap.className = "hotkey";
    // Off (by default or by the owner) is not a refusal, so no warning edge.
    const isOff = !row.registered && !row.error && (!row.accelerator || row.accelerator === "off");
    wrap.dataset.bound = isOff ? "off" : String(Boolean(row.registered));

    const name = document.createElement("div");
    name.className = "hotkey-name";
    name.textContent = row.label;

    const hint = document.createElement("div");
    hint.className = "hotkey-hint";
    hint.textContent = row.hint;

    const key = document.createElement("button");
    key.type = "button";
    key.className = "hotkey-key";
    key.textContent = prettyKey(row.accelerator);
    // The accessible name has to carry the action, or every one of these is
    // announced as the bare combination with no clue what it does.
    key.setAttribute("aria-label", `${row.label}: ${prettyKey(row.accelerator)}. Press to change.`);
    key.addEventListener("click", () => startRecording(row.id, key));

    const state = document.createElement("div");
    state.className = "hotkey-state";
    // A blank `row.accelerator` with an error is Atlas's OWN doing (its
    // default lost to another action's saved key, hotkeys.rs's own
    // `apply`) - "in use by another app" would blame the wrong thing here,
    // the exact wrong blame bug audit 2026-09-27 finding #7 already fixed
    // in the startup toast but missed on this row (Opus 5.5 re-check,
    // 2026-09-27). A real OS-level refusal still names "another app",
    // since that one really is one.
    // An action that ships OFF (row.default is empty - the Atlas Live key,
    // the owner's decision of 2026-09-28) and has no key yet is simply
    // "off": nothing is wrong, and nothing blames another app.
    const offByDefault = !row.default;
    state.textContent = row.registered
      ? "working"
      : isOff
        ? "off"
        : row.error
          ? row.accelerator ? "in use by another app" : "needs a different key"
          : "not bound";
    if (!row.registered && row.error) state.title = row.error;

    wrap.append(name, key, hint, state);
    // A key picked for an off-by-default action can be taken off again
    // (Save shortcuts applies it, like every other change here).
    if (offByDefault && row.accelerator) {
      const off = document.createElement("button");
      off.type = "button";
      off.className = "btn ghost hotkey-off";
      off.textContent = "Turn off";
      off.setAttribute("aria-label", `${row.label}: turn the key off`);
      off.addEventListener("click", () => {
        stopRecording();
        row.accelerator = "";
        renderHotkeys();
        report(dom.hotkeyStatus, "Not saved yet — press Save shortcuts.", "");
      });
      wrap.append(off);
    }
    // Any other key can be switched off too, and back on. Not Stop
    // everything: that one only moves.
    const canSwitch = !offByDefault && row.id !== "stop_everything";
    const word = !canSwitch ? "" : isOff ? "on" : row.accelerator && !row.error ? "off" : "";
    if (word) {
      const flip = document.createElement("button");
      flip.type = "button";
      flip.className = "btn ghost hotkey-switch";
      flip.textContent = word === "on" ? "Turn on" : "Turn off";
      flip.setAttribute("aria-label", `${row.label}: turn the shortcut ${word}`);
      flip.addEventListener("click", () => pickKey(row, word));
      wrap.append(flip);
    }
    dom.hotkeyRows.append(wrap);
  }
}

/** A key chosen on the page, shown at once and kept by Save shortcuts. */
function pickKey(row, accel) {
  stopRecording();
  row.accelerator = accel;
  row.registered = false;
  row.error = null;
  renderHotkeys();
  report(dom.hotkeyStatus, "Not saved yet — press Save shortcuts.", "");
}

/* "Check for clashes" (shortcut_check.rs): reads this PC, changes nothing. A
   suggested key is only filled in; Save shortcuts is what keeps it. */

/** The flag the Atlas bar leaves when the owner asks for a check. */
const CHECK_ASKED_KEY = "atlas.shortcutCheck";

/** The lines and buttons for one check, from Rust's own report. */
function renderShortcutCheck(result) {
  dom.shortcutCheckResults.textContent = "";
  const rows = (result && result.rows) || [];
  const worth = rows.filter((r) => r.state === "taken" || r.state === "free" || r.users.length);
  const said = {
    working: "works, but may clash",
    taken: "another program holds it",
    free: "free now - press Save shortcuts to claim it",
  };
  for (const found of worth) {
    const item = document.createElement("li");
    const line = document.createElement("span");
    const users = found.users.length ? ` (${found.users.join("; ")})` : "";
    line.textContent = `${found.label}, ${prettyKey(found.accelerator)}: ${said[found.state] || found.state}${users}. `;
    item.append(line);
    for (const other of found.try_instead) {
      const use = document.createElement("button");
      use.type = "button";
      use.className = "btn ghost";
      use.textContent = `Use ${prettyKey(other)}`;
      use.setAttribute("aria-label", `${found.label}: use ${prettyKey(other)} instead`);
      use.addEventListener("click", () => {
        const row = hotkeys.find((h) => h.id === found.id);
        if (row) pickKey(row, other);
      });
      item.append(use);
    }
    dom.shortcutCheckResults.append(item);
  }
  const head = worth.length
    ? "Change the key here, or change it in the other program."
    : "No clashes found.";
  report(dom.shortcutCheckStatus, `${head} ${(result && result.limit) || ""}`.trim(), "");
}

async function checkShortcuts() {
  dom.checkShortcuts.disabled = true;
  report(dom.shortcutCheckStatus, "Checking…", "");
  try {
    renderShortcutCheck(await invoke("check_shortcuts"));
    announce(dom.shortcutCheckStatus.textContent);
  } catch (error) {
    report(dom.shortcutCheckStatus, String(error.message || error), "bad");
  } finally {
    dom.checkShortcuts.disabled = false;
  }
}

/** Runs the check the owner just asked for in the bar or in Live, once. */
function runAskedCheck() {
  let at = 0;
  try {
    at = Number(localStorage.getItem(CHECK_ASKED_KEY)) || 0;
    if (at) localStorage.removeItem(CHECK_ASKED_KEY);
  } catch { /* no storage: the button still checks */ }
  if (at && Date.now() - at < 30000) loadHotkeys().then(checkShortcuts);
}

function startRecording(id, button) {
  stopRecording();
  recording = { id, button, previous: button.textContent };
  button.dataset.recording = "true";
  button.textContent = "press keys…";
  button.focus();
  announce(`Recording a shortcut for ${hotkeys.find((h) => h.id === id)?.label}. Press Escape to cancel.`);
}

function stopRecording() {
  if (!recording) return;
  recording.button.dataset.recording = "false";
  recording.button.textContent = recording.previous;
  recording = null;
}

// Capture phase, on the window: a recording field has to see the keystroke
// before anything else does, including this page's own Ctrl+= zoom handler.
window.addEventListener(
  "keydown",
  (event) => {
    if (!recording) return;
    event.preventDefault();
    event.stopPropagation();

    if (event.code === "Escape") {
      stopRecording();
      announce("Cancelled.");
      return;
    }

    const read = accelerator(event);
    if (!read) return; // still holding modifiers
    if (read.error) {
      report(dom.hotkeyStatus, read.error, "bad");
      return;
    }

    const row = hotkeys.find((h) => h.id === recording.id);
    if (row) row.accelerator = read.accelerator;
    stopRecording();
    renderHotkeys();
    report(dom.hotkeyStatus, "Not saved yet — press Save shortcuts.", "");
  },
  true
);

async function loadHotkeys() {
  try {
    hotkeys = (await invoke("get_hotkeys")) || [];
    renderHotkeys();
  } catch (error) {
    report(dom.hotkeyStatus, String(error.message || error), "bad");
  }
}

dom.saveHotkeys.addEventListener("click", async () => {
  stopRecording();
  const bindings = Object.fromEntries(hotkeys.map((h) => [h.id, h.accelerator]));
  try {
    // Generated from `hotkeys.rs` and type-checked (THE PILOT, 2026-11-16):
    // see src/hotkeys-bindings.js. Every other call on this page is still a
    // hand-written `invoke(...)`, on purpose.
    hotkeys = await saveHotkeys(bindings);
    renderHotkeys();
    loadAltSpace();
    // A key left off on purpose is not "held by another application".
    const refused = hotkeys.filter((h) => !h.registered && h.accelerator);
    if (refused.length) {
      // Saved is not the same as working, and saying "Saved" alone is how the
      // old build left someone believing a shortcut was live when it was not.
      report(
        dom.hotkeyStatus,
        `Saved. ${refused.length} still held by another application.`,
        "bad"
      );
    } else {
      report(dom.hotkeyStatus, "Saved, and all of them bound.", "ok");
    }
    announce(dom.hotkeyStatus.textContent);
  } catch (error) {
    // Rust validated the whole set before writing or unbinding anything, so
    // nothing changed and the old shortcuts are still live.
    report(dom.hotkeyStatus, `${error.message || error} Nothing was changed.`, "bad");
    announce(dom.hotkeyStatus.textContent, "assertive");
  }
});

dom.resetHotkeys.addEventListener("click", async () => {
  stopRecording();
  try {
    hotkeys = await invoke("reset_hotkeys");
    renderHotkeys();
    loadAltSpace();
    report(dom.hotkeyStatus, "Back to the shipped combinations.", "ok");
  } catch (error) {
    report(dom.hotkeyStatus, String(error.message || error), "bad");
  }
});

loadHotkeys();

dom.checkShortcuts.addEventListener("click", checkShortcuts);
window.addEventListener("storage", (event) => {
  if (event.key === CHECK_ASKED_KEY && event.newValue) runAskedCheck();
});
// A shortcut changed by asking: read the list again, so Save does not undo it.
if (IS_TAURI && TAURI.event) {
  TAURI.event.listen("hotkeys-changed", () => {
    loadHotkeys();
    loadAltSpace();
  });
}
runAskedCheck();

/* R6: the Alt+Space row above the shortcut list. Read once when Settings
   opens (the startup retries may still have been running when the window was
   created), and repaint on the event the watcher emits while this page is
   open. The button is the only thing here that changes anything. */
async function loadAltSpace() {
  try {
    paintAltSpace(await invoke("alt_space_status"), {
      state: dom.altSpaceState,
      button: dom.reclaimAltSpace,
    });
  } catch (error) {
    report(dom.altSpaceStatus, String(error.message || error), "bad");
  }
}

dom.reclaimAltSpace.addEventListener("click", async () => {
  dom.reclaimAltSpace.disabled = true;
  try {
    const status = await reclaimAltSpace(
      (command) => invoke(command),
      (next) => paintAltSpace(next, {
        state: dom.altSpaceState,
        button: dom.reclaimAltSpace,
      }),
    );
    report(
      dom.altSpaceStatus,
      status && status.registered
        ? "Alt+Space claimed. Atlas is listening for it from anywhere."
        : "Still held by another program. The tray still opens the Atlas bar.",
      status && status.registered ? "ok" : "bad",
    );
  } catch (error) {
    report(dom.altSpaceStatus, String(error.message || error), "bad");
  } finally {
    dom.reclaimAltSpace.disabled = false;
  }
});

if (IS_TAURI && TAURI.event) {
  TAURI.event.listen("alt-space-state", (event) => {
    paintAltSpace(event.payload, {
      state: dom.altSpaceState,
      button: dom.reclaimAltSpace,
    });
  });
}

loadAltSpace();

/* ==========================================================================
   Security - Windows Hello
   --------------------------------------------------------------------------
   The app lock, Windows Hello for approvals and for the Brain's private
   lists. Nothing is decided here: set_security_settings (lock.rs) asks
   Windows Hello before anything is loosened, refuses a lock this PC could
   never unlock, and answers with what is now stored - which is what this
   paints, never what was asked for. A refused change therefore puts the
   switch straight back.
   ========================================================================== */

const secDom = {
  hello: $("sec-hello"),
  appLock: $("sec-app-lock"),
  appLockDetail: $("sec-app-lock-detail"),
  relock: $("sec-relock"),
  relockNote: $("sec-relock-note"),
  approvals: $("sec-approvals"),
  approvalsNote: $("sec-approvals-note"),
  privateAnswers: $("sec-private"),
  privateDetail: $("sec-private-detail"),
  hideCapture: $("sec-hide-capture"),
  status: $("sec-status"),
};
const sec = { settings: null, hello: null, busy: false };

function paintSecurity() {
  if (!secDom.hello) return;
  const known = sec.settings !== null;
  const s = normaliseSecurity(sec.settings);
  secDom.hello.textContent = known
    ? helloLine(sec.hello, s)
    : "Could not read these settings, so nothing here can be changed right now.";
  secDom.hello.dataset.tone = sec.hello === "ready" ? "ok" : "";
  secDom.appLock.checked = s.appLock;
  secDom.privateAnswers.checked = s.privateAnswers;
  secDom.hideCapture.checked = s.hideFromCapture;
  secDom.appLockDetail.textContent = appLockDetail();
  secDom.privateDetail.textContent = privateDetail();
  secDom.relockNote.textContent = relockNote(s);
  secDom.approvalsNote.textContent = approvalsNote(APPROVE_WHERE);
  const mark = (box, value) => {
    for (const b of box.querySelectorAll("button")) {
      b.setAttribute("aria-pressed", String(known && b.dataset.value === String(value)));
      b.disabled = !known || sec.busy;
    }
  };
  mark(secDom.relock, s.relockAfterSecs);
  mark(secDom.approvals, s.approvals);
  secDom.appLock.disabled = !known || sec.busy;
  secDom.privateAnswers.disabled = !known || sec.busy;
  secDom.hideCapture.disabled = !known || sec.busy;
}

async function loadSecurity() {
  try {
    const out = await invoke("get_security_settings");
    sec.settings = normaliseSecurity(out && out.settings);
    sec.hello = String((out && out.hello) || "");
  } catch (error) {
    sec.settings = null;
    report(secDom.status, String((error && error.message) || error), "bad");
  }
  paintSecurity();
}

async function changeSecurity(patch) {
  if (sec.busy || sec.settings === null) return;
  const before = sec.settings;
  const next = { ...before, ...patch };
  sec.busy = true;
  paintSecurity();
  report(secDom.status,
    needsHello(before, next) ? "Waiting for Windows Hello…" : "Saving…");
  try {
    const saved = normaliseSecurity(await invoke("set_security_settings", { settings: next }));
    sec.settings = saved;
    report(secDom.status, savedLine(before, saved), "ok");
    announce(savedLine(before, saved));
  } catch (error) {
    // Refused (Windows Hello said no, or is not set up): nothing changed,
    // and the switch goes back to what is stored.
    const said = String((error && error.message) || error);
    report(secDom.status, /[.!?]$/.test(said) ? `${said} Nothing changed.` : `${said}. Nothing changed.`, "bad");
    announce(said, "assertive");
  } finally {
    sec.busy = false;
    paintSecurity();
  }
}

if (secDom.hello) {
  choiceRow(secDom.relock, RELOCK_CHOICES, (c) => c.label,
    (c) => changeSecurity({ relockAfterSecs: c.id }));
  choiceRow(secDom.approvals, APPROVAL_CHOICES, (c) => c.label,
    (c) => changeSecurity({ approvals: c.id }));
  secDom.appLock.addEventListener("change", () =>
    changeSecurity({ appLock: secDom.appLock.checked }));
  secDom.privateAnswers.addEventListener("change", () =>
    changeSecurity({ privateAnswers: secDom.privateAnswers.checked }));
  secDom.hideCapture.addEventListener("change", () =>
    changeSecurity({ hideFromCapture: secDom.hideCapture.checked }));
  paintSecurity();
  loadSecurity();
}


/* ==========================================================================
   Updates
   --------------------------------------------------------------------------
   Check, report, and install only on a press. There is deliberately no path
   through this file that installs without one — `check_for_update` and
   `install_update` are separate commands in Rust for the same reason, so that
   no later edit can turn a check into an install by passing a flag.

   THE FOUR STATES (Task-50, Wave 12). `update.rs`'s `Status.state` is one of
   `unknown`, `cannot_check`, `up_to_date` and `update_available`, computed
   there from what a check actually recorded, and this file only renders it.
   The card used to say "Version X — the newest published" whenever
   `available` was null — including on a fresh launch where no check had run
   at all, so the screen claimed something it could not know. Now:
     * `unknown`          — no check yet: say so and offer Check;
     * `cannot_check`     — say it failed, with the reason the PC gave;
     * `up_to_date`       — only after a check answered, with its time;
     * `update_available` — the version, and its time.
   `checked_at` is the PC's own wall clock ("YYYY-MM-DD HH:MM"), written at the
   moment a check finished — never a time this page made up.
   ========================================================================== */

/** The four words `update.rs` sends, in one list. */
const UPDATE_STATES = ["unknown", "cannot_check", "up_to_date", "update_available"];

/**
 * The state of one status, from the PC's own field.
 *
 * The field is authoritative: `update.rs` computes it in one place so this
 * page cannot disagree with the tray. The fallback below is only for a status
 * that arrived WITHOUT one (an old cached answer, or a test double) — and it
 * errs toward "unknown", because a missing field is not a licence to say
 * "up to date". `up_to_date` needs a real checked time behind it.
 */
function updateStateOf(status) {
  if (!status) return "unknown";
  // A version that is known to exist IS an available update, whatever a stale
  // field says - the same precedence `update.rs`'s `state_of` uses.
  if (status.available) return "update_available";
  const given = String(status.state || "");
  if (UPDATE_STATES.includes(given)) return given;
  if (status.error || status.supported === false) return "cannot_check";
  return String(status.checked_at || "").trim() ? "up_to_date" : "unknown";
}

/** "14:32" for a check today, "2026-11-08 09:05" for an older one. */
function checkedWords(checkedAt, now = new Date()) {
  const stamp = String(checkedAt || "").trim();
  if (!stamp) return "";
  const [day, time] = stamp.split(" ");
  if (!time) return stamp;
  const pad = (n) => String(n).padStart(2, "0");
  const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  return day === today ? time : `${day} ${time}`;
}

/**
 * The last answers the two reads gave, so ONE line can be composed from both.
 *
 * WHY BOTH. The owner's report of 2026-11-21: *"when i go to updates in
 * settings it says none available when i click check for updates"* - correct
 * about a NEWER release, and misleading while the two halves differed, because
 * the card then implied there was nothing to do. So the card's state line is
 * the release check AND the version handshake together, never either alone: a
 * check that finds no newer release must never hide a backend half that still
 * needs finishing.
 */
let lastUpdateStatus = null;
let lastVersionSync = null;

/**
 * What the release check alone says - the four states of `update.rs`'s
 * `Status.state`, in the words this card has always used. Unchanged from
 * before 2026-11-21; the handshake is laid over it by [`updateStateWords`].
 */
function updateCheckWords(status) {
  const state = updateStateOf(status);
  const when = checkedWords(status.checked_at);
  // The time is said only when a check really ran. `up_to_date` without one
  // cannot happen on the PC (Rust computes both), but if a status ever
  // arrives that way this page must not invent the time either.
  const checked = when ? ` Last checked ${when}.` : "";
  if (state === "update_available" && status.available) {
    return `Version ${status.available} is available. You are running ${status.current}` +
      (status.date ? ` · published ${status.date}` : "") + "." + checked;
  }
  if (state === "cannot_check") {
    return status.error
      ? `Version ${status.current}. ${status.error}${checked}`
      : `Version ${status.current}. The last check could not run, so whether ` +
        `this is the newest is unknown.` + checked;
  }
  if (state === "up_to_date") {
    return `Version ${status.current} — the newest published.` + checked;
  }
  // `unknown`: no check has run, so the card says exactly that instead of
  // claiming this build is the newest.
  return `Version ${status.current}. Not checked yet — press Check now to compare ` +
    `with the newest release.`;
}

/**
 * ONE line for the card's state, from the release check AND the two versions.
 *
 * The three states the owner asked for on 2026-11-21 sound like this:
 *
 *   - the two halves are equal, and nothing newer is published ->
 *     **"Up to date."** followed by the check's own line, so the Check button
 *     still has its answer on screen;
 *   - the backend is older (the measured case: Desktop 0.2.492 installed,
 *     backend 0.2.491) -> "Jarvis Desktop 0.2.492 is installed; the backend is
 *     0.2.491 - press Update everything to finish the backend half." The check's
 *     own line is APPENDED, never substituted, so a check that found no newer
 *     release cannot make the card look finished while a half is behind;
 *   - a backend half is running now -> "Finishing the backend half now. ... - the
 *     card updates when it ends." (a stale MISMATCH is never left standing).
 *
 * A backend that is NEWER, or two version schemes that cannot be compared, are
 * left to the handshake's own sentence (#update-sync) plus the check's line:
 * neither is something "Update everything" would fix, so this line does not ask
 * for it. Pure: the caller stores the two answers and this composes the words.
 */
function updateStateWords(status, sync) {
  const check = updateCheckWords(status);
  if (!sync || typeof sync !== "object") return check;
  const older = sync.state === "backend-older";
  const inSync = sync.state === "in-sync";
  const desktop = String(sync.desktop || status.current || "the version this app is running");
  const backend = String(sync.backend || "an older one");
  if (sync.running && inSync) {
    // A RUN IN FLIGHT WITH THE FILE HALF ALREADY WRITTEN (measured 2026-11-21:
    // the 0.2.492 proof run, ended by the 3-hour ceiling at 20:32:11Z). The
    // VERSION file is updated the moment the file half lands, so the version
    // read-back already says IN SYNC while the run's own checks are still
    // going - and "Up to date." would be a claim the run has not yet earned.
    // Say exactly what is true, and name the read-back that settles it if the
    // check cannot finish (the same sentence `bound_ending_words` uses).
    return `Finishing the update's checks now. Atlas Desktop ${desktop} and the backend ` +
      `${backend} read the same version, but the run has not finished its own checks, so ` +
      `the two halves are not claimed to match yet. If the check cannot finish, Restart ` +
      `Atlas and it will read IN SYNC.`;
  }
  if (!older) {
    // "Up to date." is a claim about BOTH halves and the check: only the equal
    // pair with a finished check that found nothing newer may say it.
    if (inSync && updateStateOf(status) === "up_to_date") {
      return `Up to date. ${check}`;
    }
    return check;
  }
  if (sync.running) {
    return `Finishing the backend half now. Atlas Desktop ${desktop} is installed; ` +
      `the backend is ${backend} - the card updates when it ends.`;
  }
  return `Atlas Desktop ${desktop} is installed; the backend is ${backend} - ` +
    `press Update everything to finish the backend half. ${check}`;
}

/**
 * The banner at the top of the page (2026-11-21, Gemini ruling 5.4): shown
 * while the backend half is BEHIND or a backend half is being finished right
 * now - the two states in which the halves are not in step, and the only two
 * the owner has to act on. It is hidden once a read-back says the halves are
 * IN SYNC with no run in flight - with no reload and no restart:
 * `paintVersionBanner` is called by every version read, and a finished run, a
 * visible poll and a returning window all trigger one. It names both halves and
 * links to the card whose buttons fix it.
 */
function versionBannerWords(sync) {
  const desktop = String(sync.desktop || "this app");
  const backend = String(sync.backend || "an older one");
  if (sync.state === "backend-newer" && !sync.running) {
    return `Out of step: the backend is ${backend} but Atlas Desktop on this PC is ` +
      `still ${desktop}. A newer version is ready - press Update everything on the ` +
      `Updates card to finish the update.`;
  }
  if (sync.running) {
    const head = sync.state === "backend-older"
      ? "Finishing the backend half now."
      : "Updating now.";
    return `${head} Atlas Desktop ${desktop} is installed and the backend is ` +
      `${backend} - this line clears itself when the read-back says IN SYNC.`;
  }
  return `Updates: Atlas Desktop ${desktop} is installed and the backend is ` +
    `${backend} - the two halves do not match yet. Press Update everything on ` +
    `the Updates card to finish the backend half.`;
}

function paintVersionBanner(sync) {
  if (!dom.updateBanner) return;
  const state = String((sync && sync.state) || "");
  // Behind, or a backend half being finished right now. A backend that is
  // NEWER, two schemes that cannot be compared, and a backend that cannot be
  // reached are the card's business, not a banner's: "Update everything" is not
  // what fixes any of them.
  const behind = state === "backend-older";
  // Half an update, the other way round (field test 2026-12-25: backend new,
  // this app not, and nothing on screen said so). Only when a newer version is
  // really on offer, so the press the banner names does something.
  const appBehind = state === "backend-newer" &&
    Boolean(lastUpdateStatus && lastUpdateStatus.available);
  // MID-UPDATE IS NOT A CLAIM OF SYNC, even when the version read-back already
  // says IN SYNC: the file half writes VERSION before the run's own checks
  // finish (measured 2026-11-21), so a run in flight still clears only when it
  // ends and a fresh read-back says IN SYNC with nothing running. That is the
  // ruling's own clearing condition, and `bannerPoll` below re-reads it.
  const midUpdate = Boolean(sync && sync.running);
  if (!sync || (!behind && !appBehind && !midUpdate)) {
    dom.updateBanner.hidden = true;
    delete dom.updateBanner.dataset.tone;
    stopBannerPoll();
    return;
  }
  if (dom.updateBannerWords) dom.updateBannerWords.textContent = versionBannerWords(sync);
  dom.updateBanner.dataset.tone = midUpdate ? "warn" : "bad";
  dom.updateBanner.hidden = false;
  // While this banner is on screen, keep reading the two versions back: the
  // run that fixes them is happening in the next window (or was started at
  // launch), and it publishes no event this page can rely on when a BOUND ends
  // it. The read-back is what clears the banner, so a visible banner is exactly
  // when one is worth taking - and it stops as soon as the banner hides.
  startBannerPoll();
}

/** Re-read the handshake while the banner is visible, and only then. */
const BANNER_POLL_MS = 8000;
let bannerPoll = null;
function startBannerPoll() {
  if (bannerPoll || !IS_TAURI) return;
  bannerPoll = setInterval(() => loadVersionSync(), BANNER_POLL_MS);
}
function stopBannerPoll() {
  if (bannerPoll) {
    clearInterval(bannerPoll);
    bannerPoll = null;
  }
}

/** The latest `PROOF: Step N/M - <phase> - x of y` line the runner printed:
 *  "Step N/M: <Phase> - x of y…", or "" for anything that is not one. Only the
 *  bounded-proof lane prints that shape. A legacy full sweep prints no such
 *  line (its `PROOF: still running - ...` heartbeat is a liveness sign, not a
 *  step), so it keeps the card's own "Finishing the backend half now" words. */
function proofPhaseWords(text) {
  const m = String(text || "").match(
    /PROOF:\s*Step\s+(\d+)\s*\/\s*(\d+)\s*-\s*(.+?)\s*-\s*(\d+)\s+of\s+(\d+)/i);
  if (!m) return "";
  const phase = m[3].trim();
  const shown = phase.charAt(0).toUpperCase() + phase.slice(1);
  return `Step ${m[1]}/${m[2]}: ${shown} - ${m[4]} of ${m[5]}…`;
}

/** The card's clean phase+count line (Gemini ruling 5.2).
 *
 *  Fed from ONE source: `backend-update-progress` events, which only exist
 *  while the backend patch program is running - so this line can never stand
 *  over a card with nothing running. The newest step line wins; a later
 *  heartbeat line leaves it standing. The 5-minute heartbeat and the 15-minute
 *  silence guard underneath are untouched - they are the runner's and
 *  `update.rs`'s own defence against a real hang, and this line is drawn from
 *  the same output, never a replacement for them. Cleared by the run's own
 *  ending event, by the run starting/ending on this page, and by a version
 *  read-back that says no backend half is running. */
let backendPhaseWords = "";
function paintBackendPhase(line) {
  const words = proofPhaseWords(line);
  if (words) backendPhaseWords = words;
  if (!dom.updatePhase) return;
  if (!backendPhaseWords) {
    dom.updatePhase.hidden = true;
    return;
  }
  dom.updatePhase.textContent = backendPhaseWords;
  dom.updatePhase.hidden = false;
}

function clearBackendPhase() {
  backendPhaseWords = "";
  if (dom.updatePhase) {
    dom.updatePhase.textContent = "";
    dom.updatePhase.hidden = true;
  }
}

/**
 * Paint the card's ONE state line, from both reads. Split out so `paintUpdate`
 * and `paintVersionSync` can land in any order and the last answer always wins,
 * instead of one read painting over the other's truth.
 *
 * It deliberately does NOT touch the buttons: the Install button's visibility is
 * the release check's answer (`paintUpdate`), and a version-sync repaint after a
 * finished install must not put the Install button back beside the Restart one.
 */
function paintUpdateState() {
  const status = lastUpdateStatus;
  if (!status) return;
  if (!status.supported) {
    // A Check button that can only ever fail invites someone to keep pressing
    // it, so say what is actually true about this build instead.
    dom.updateState.textContent =
      `Version ${status.current}. This build has no update key, so it cannot ` +
      `verify a download and will not offer one.`;
    return;
  }
  dom.updateState.textContent = updateStateWords(status, lastVersionSync);
}

function paintUpdate(status) {
  if (!status) return;
  lastUpdateStatus = status;
  // The banner needs both reads, and they land in either order.
  if (lastVersionSync) paintVersionBanner(lastVersionSync);
  // About's version, from the same read as everything else here - never a
  // second, separately-maintained copy of the number that could drift from
  // the one actually running.
  dom.aboutVersion.textContent = status.current || "—";
  dom.updateAuto.checked = Boolean(status.check_on_start);
  dom.updateAuto.disabled = !status.supported;
  dom.updateQuiet.checked = Boolean(status.auto_install);
  dom.updateQuiet.disabled = !status.supported;
  // "Not set up yet" until this build carries the update key, and not a
  // moment longer: the same `supported` that greys the buttons.
  const setUp = Boolean(status.supported);
  if (dom.updateIntroOff) dom.updateIntroOff.hidden = setUp;
  if (dom.updateIntroOn) dom.updateIntroOn.hidden = !setUp;

  const notes = String(status.notes || "").trim();
  dom.updateNotes.hidden = !notes;
  dom.updateNotesBody.textContent = notes;

  if (!status.supported) {
    dom.updateCheck.disabled = true;
    dom.updateInstall.hidden = true;
    paintUpdateState();
    return;
  }
  dom.updateCheck.disabled = false;
  // The Install button is the release check's alone. A version handshake that
  // arrives later only rewrites the words (paintUpdateState), so a finished
  // install's "Install" is never put back after the page has swapped it for
  // Restart.
  const state = updateStateOf(status);
  if (state === "update_available" && status.available) {
    dom.updateInstall.hidden = false;
    dom.updateInstall.textContent = `Install ${status.available}`;
  } else {
    dom.updateInstall.hidden = true;
  }
  paintUpdateState();
}

/** The update choice and the last failed check (JARVIS-API 158.6). */
function paintUpdateCare(care) {
  const box = $("update-care");
  if (!box) return;
  if (!care || typeof care !== "object" || !care.on_failed_check) {
    box.hidden = true;
    $("update-care-more").hidden = true;
    return;
  }
  box.hidden = false;
  $("update-care-more").hidden = false;
  $("update-care-choice").value = care.on_failed_check === "undo" ? "undo" : "warn";
  const problem = care.problem && care.problem.plain ? care.problem : null;
  $("update-care-problem").hidden = !problem;
  $("update-care-problem").textContent = problem ? problem.plain : "";
  $("update-care-report").hidden = !problem;
  $("update-care-report-text").textContent = problem ? String(problem.report || problem.plain) : "";
  $("update-care-stop-trim").hidden = care.trim_backups !== true;
}

async function loadUpdateCare(change) {
  try {
    paintUpdateCare(await invoke(change ? "set_update_care" : "get_update_care", change));
  } catch (error) {
    if (change) report($("update-care-status"), String(error.message || error), "bad");
  }
}

$("update-care-choice")?.addEventListener("change", (event) =>
  loadUpdateCare({ onFailedCheck: event.target.value }));
$("update-care-stop-trim")?.addEventListener("click", () =>
  loadUpdateCare({ stopTrimming: true }));

async function loadUpdate() {
  loadUpdateCare();
  try {
    paintUpdate(await invoke("update_status"));
  } catch (error) {
    report(dom.updateStatus, String(error.message || error), "bad");
  }
  // The other half of the owner's 2026-11-03 requirement: the two versions,
  // read back from both sides, on the same card as the Install button.
  loadVersionSync();
}

/** The version handshake's answer, drawn. `sync` is `backend_self.rs`'s
 *  VersionSync: desktop, backend, state and one plain sentence. A backend that
 *  is down is a sentence, not an error card - the rest of Settings still
 *  works. */
function paintVersionSync(sync) {
  if (!dom.updateSync || !sync || typeof sync !== "object") return;
  lastVersionSync = sync;
  paintVersionBanner(sync);
  const state = String(sync.state || "");
  dom.updateSync.textContent = String(sync.words || "");
  // "in-sync" is the only state allowed to paint green. Everything else is
  // either a warning (older) or neutral information (newer/different/unknown);
  // an unreachable backend is a warning, because a version it cannot report
  // must not be presented as if it were fine.
  const tone = state === "in-sync"
    ? "ok"
    : state === "backend-older" || state === "unreachable" || state === "unavailable"
      ? "bad"
      : "";
  dom.updateSync.dataset.tone = tone;
  dom.updateSync.hidden = false;
  // ...and the card's own state line is recomposed from both reads, so a
  // no-newer-release check cannot hide the backend half this handshake just
  // reported (the owner's 2026-11-21 complaint).
  paintUpdateState();
  // A read-back that says no backend half is running takes the phase line
  // down: the latest PROOF step is not left standing after the run ended. A
  // read that catches the run in flight leaves it where it is.
  if (!sync.running) clearBackendPhase();
}

/** Reads the two versions back. Never throws: a backend that is down has its
 *  own sentence, so the Updates card can never be blocked by it. */
async function loadVersionSync() {
  if (!dom.updateSync) return;
  if (!IS_TAURI) {
    dom.updateSync.hidden = true;
    return;
  }
  try {
    paintVersionSync(await invoke("shell_version_sync"));
  } catch (error) {
    // The handshake could not answer at all: the card must not keep drawing a
    // pair from the last answer as if it were current.
    lastVersionSync = null;
    dom.updateSync.textContent =
      "Could not compare the two versions: " + String((error && error.message) || error);
    dom.updateSync.dataset.tone = "bad";
    dom.updateSync.hidden = false;
    // No answer is no licence to keep a banner (or a phase line) about a pair
    // of versions this page can no longer read.
    paintVersionBanner(null);
    clearBackendPhase();
    paintUpdateState();
  }
}

dom.updateCheck.addEventListener("click", async () => {
  report(dom.updateStatus, "Checking…", "");
  try {
    const status = await invoke("check_for_update");
    paintUpdate(status);
    const said = status.available
      ? `Version ${status.available} is available.`
      : status.error || "Nothing newer.";
    report(dom.updateStatus, said, status.available ? "ok" : "");
    announce(said);
  } catch (error) {
    report(dom.updateStatus, String(error.message || error), "bad");
  }
});

/** Bytes to a short human string. `formatBytes(0)` reads as "0 B", not "". */
function formatBytes(n) {
  if (!Number.isFinite(n)) return "";
  const units = ["B", "KB", "MB", "GB"];
  let value = n;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  return `${i === 0 ? value : value.toFixed(1)} ${units[i]}`;
}

/** The orb beside the update's progress bar (status-art.js). It shows exactly
 *  while the bar does, and fills to the same real number. */
function watchUpdateArt() {
  const slot = document.getElementById("update-art");
  if (!slot || !dom.updateProgress || typeof MutationObserver === "undefined") return;
  const svg = statusArt("fill", { size: 24 });
  slot.append(svg);
  const paint = () => {
    slot.hidden = dom.updateProgress.hidden;
    const percent = parseFloat(dom.updateProgressFill.style.width);
    setFill(svg, dom.updateProgress.dataset.indeterminate === "true" ? null : percent / 100);
  };
  const observer = new MutationObserver(paint);
  observer.observe(dom.updateProgress, { attributes: true });
  observer.observe(dom.updateProgressFill, { attributes: true, attributeFilter: ["style"] });
  paint();
}
watchUpdateArt();

function paintProgress({ downloaded, total }) {
  dom.updateProgress.hidden = false;
  if (total) {
    dom.updateProgress.dataset.indeterminate = "false";
    dom.updateProgressFill.style.width = `${Math.min(100, (downloaded / total) * 100)}%`;
    report(dom.updateStatus,
      `Downloading… ${formatBytes(downloaded)} of ${formatBytes(total)}`, "");
  } else {
    // No Content-Length reported — say so honestly rather than a percentage
    // that would be invented.
    dom.updateProgress.dataset.indeterminate = "true";
    report(dom.updateStatus, `Downloading… ${formatBytes(downloaded)} so far`, "");
  }
}

dom.updateInstall.addEventListener("click", async () => {
  // No confirmation dialog, because the button is the confirmation: it only
  // appears once a check has found something, and it names the version.
  //
  // BOTH OR NEITHER (the owner's standing rule, stated 2026-11-20 21:12 PT:
  // *"when I update Atlas the HUD and backend should always update at the same
  // time"*). This ONE press runs the both-halves runner when the backend half
  // can run. When the backend half cannot - the two folders are not set, or the
  // patch program is missing - it installs NOTHING: it says in one plain line
  // which folder or thing is missing, and never claims Atlas was updated. The
  // Rust `install_update` command refuses the same case before downloading a
  // byte, so this page is a second witness rather than the only guard.
  report(dom.updateStatus, "Checking both halves…", "");
  dom.updateInstall.disabled = true;
  dom.updateCheck.disabled = true;
  dom.updateProgress.hidden = false;
  dom.updateProgress.dataset.indeterminate = "true";
  dom.updateProgressFill.style.width = "";
  let where = null;
  try {
    where = await invoke("backend_update_status");
  } catch (error) {
    where = null;
  }
  const bothPossible = Boolean(where && !where.blocked);
  try {
    if (bothPossible) {
      report(
        dom.updateStatus,
        "Updating both halves. The backend is patched first, then Atlas Desktop. " +
          "This can take several minutes; Atlas closes and starts again when the " +
          "desktop half installs.",
        ""
      );
      // Through the SAME runner the "Update both halves" control uses - the
      // one place that starts an update - so the press cannot take a second
      // path with its own order. This card has no pace picker, so it takes the
      // default pace; the run reports in the both-halves card above and is
      // mirrored here in one sentence.
      const outcome = await runBoth("responsive");
      const steps = (outcome && outcome.steps) || [];
      const updated = Boolean(outcome && outcome.updatedBoth);
      report(
        dom.updateStatus,
        steps.map((s) => s.detail).filter(Boolean).join(" ") ||
          (dom.ubState && dom.ubState.textContent) ||
          (updated ? "Both halves are updated." : "Not everything updated."),
        updated ? "ok" : "bad"
      );
      if (outcome && outcome.restartNeeded) dom.updateRestart.hidden = false;
      announce(dom.updateStatus.textContent, "assertive");
      dom.updateInstall.hidden = true;
      dom.updateProgress.hidden = true;
      dom.updateRestart.hidden = false;
    } else {
      // BOTH OR NEITHER: nothing is installed, and the one line names what is
      // missing. "Both are always updated" is only promised where both CAN be;
      // the one thing this card must never do is install half of Atlas and call
      // it an update.
      const why =
        (where && where.blocked) ||
        "this app could not read where the backend folder is, so it cannot update it";
      const said =
        `Atlas Desktop was NOT installed. The update moves both halves, and the ` +
        `backend half cannot run on this PC: ${why}`;
      report(dom.updateStatus, said, "bad");
      announce(said, "assertive");
      dom.updateProgress.hidden = true;
    }
  } catch (error) {
    // A signature that does not verify lands here, and it is the one failure
    // that must not read as a routine network problem.
    dom.updateProgress.hidden = true;
    report(dom.updateStatus, String(error.message || error), "bad");
    announce(dom.updateStatus.textContent, "assertive");
  } finally {
    dom.updateCheck.disabled = false;
    if (!bothPossible) {
      // Nothing was installed, so the button the owner just pressed stays
      // offered - and no Restart button appears for an install that did not
      // happen.
      dom.updateInstall.disabled = false;
      dom.updateRestart.hidden = true;
    }
    // The two versions, read back: whichever half just moved, the line says
    // whether the two are in step now. Never a second read that could fail
    // silently - `loadVersionSync` has its own words for every failure.
    loadVersionSync();
  }
});

dom.updateRestart.addEventListener("click", () => {
  // No confirmation here either, same reasoning as Install: the button only
  // appears once an install has already finished, and it says what it does.
  dom.updateRestart.disabled = true;
  report(dom.updateStatus, "Restarting…", "");
  invoke("restart_app").catch((error) => {
    // Reachable only if the restart itself could not even be requested — the
    // process is gone by the time this would normally resolve.
    dom.updateRestart.disabled = false;
    report(dom.updateStatus, String(error.message || error), "bad");
  });
});

dom.updateQuiet.addEventListener("change", async () => {
  try {
    await invoke("set_update_auto_install", { enabled: dom.updateQuiet.checked });
    report(
      dom.updateStatus,
      dom.updateQuiet.checked
        ? "Atlas will check every few hours and tell you. It installs nothing by itself."
        : "Atlas will not check every few hours any more.",
      "ok"
    );
  } catch (error) {
    report(dom.updateStatus, String(error.message || error), "bad");
    dom.updateQuiet.checked = !dom.updateQuiet.checked;
  }
});

dom.updateAuto.addEventListener("change", async () => {
  try {
    await invoke("set_update_check_on_start", { enabled: dom.updateAuto.checked });
    report(
      dom.updateStatus,
      dom.updateAuto.checked
        ? "Atlas will look once at startup."
        : "Atlas will not look on its own.",
      "ok"
    );
  } catch (error) {
    report(dom.updateStatus, String(error.message || error), "bad");
    dom.updateAuto.checked = !dom.updateAuto.checked;
  }
});

// The startup check finishes after this window may already be open.
if (IS_TAURI) TAURI.event.listen("update-status", (event) => paintUpdate(event.payload));
// Emitted only while `install_update` is downloading — see `paintProgress`.
if (IS_TAURI) TAURI.event.listen("update-progress", (event) => paintProgress(event.payload));
// The two versions are read back when this window comes forward again: a
// backend half finished while the page sat behind another window must clear the
// top banner the moment the owner looks at it, with no reload and no restart.
window.addEventListener("focus", () => loadVersionSync());
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") loadVersionSync();
});

/* ==========================================================================
   Update both halves
   --------------------------------------------------------------------------
   The owner asked for this directly (2026-10-13): one control that updates
   the desktop program AND the Python backend. Before it, the backend moved
   only by hand — `scripts/apply-patches.ps1` in a PowerShell window — and
   this app answered "run apply-patches.ps1 on the PC" in about eighty places
   whenever the two had drifted apart.

   Three things this file is careful about:

   1. **It asks first, and says what will happen.** Both halves in one press is
      a bigger thing than either half, so the press opens a question naming the
      backend folder, the fact that the backend step writes into the folder
      Atlas runs from, and the backup it keeps first. Cancel changes nothing.

   2. **It cannot reorder anything.** There is ONE command here, `update_both`,
      and the order lives in Rust (`update.rs`): backend first, this app's own
      signed update second, and the second not at all when the first did not
      finish. A page that called three commands could get that wrong in a later
      edit; a page that calls one cannot.

   3. **It never paints a half-done run as done.** The green words are gated on
      Rust's own `updatedBoth`, which is true only when BOTH steps came back
      `ok` — a backend that patched but could not prove its tests is `partial`,
      and a desktop half that was not attempted is `skipped`, and neither of
      those is a pass in this project.
   ========================================================================== */

/** The last `backend_update_status` answer, so the question can name the
 *  folders without asking Rust again mid-press. */
let ubWhere = null;

/** The two folders, in the words the owner can act on. */
function ubFoundLine(where) {
  if (!where) return "";
  if (where.blocked) return where.blocked;
  const source = where.backendSource ? ` — read from ${where.backendSource}` : "";
  return `Backend folder: ${where.backend}${source}. Patch program: ${where.script}.`;
}

function paintBoth(where, { keepState = false } = {}) {
  if (!where || !dom.ubState) return;
  ubWhere = where;
  // Never overwrite what is being typed: this paints on open and after a save,
  // and both can land while the cursor is in one of the two boxes.
  if (dom.ubRepo && document.activeElement !== dom.ubRepo) {
    dom.ubRepo.value = where.repo || "";
  }
  if (dom.ubBackend && document.activeElement !== dom.ubBackend) {
    dom.ubBackend.value = where.backendTyped || "";
  }
  if (dom.ubFound) dom.ubFound.textContent = ubFoundLine(where);
  // A folder that is missing has to be typed in, so its box must be in sight.
  if (where.blocked) $("update-advanced").open = true;

  const ready = !where.blocked;
  if (dom.ubGo) dom.ubGo.disabled = !ready || ubBusy;
  // `keepState` is for the re-read that happens the moment a run ends: it may
  // update the folders and the button, and it must NOT touch the two lines the
  // outcome has just written. Repainting "Nothing has been changed yet" over
  // "NOT fully updated" is exactly how a card would look like it had not run.
  if (keepState) return;
  hideModes();
  if (dom.ubProgress) dom.ubProgress.hidden = true;
  if (!ready) {
    report(dom.ubState, "Cannot update the backend on this PC yet — see the line above.",
      "bad");
    return;
  }
  report(dom.ubState, "Both folders are in place. Nothing has been changed yet.", "");
  delete dom.ubState.dataset.tone;
}

async function loadBoth(keepState = false) {
  try {
    paintBoth(await invoke("backend_update_status"), { keepState });
  } catch (error) {
    // A re-read that fails after a run must not overwrite what the run said.
    if (!keepState) report(dom.ubState, problemWords(error), "bad");
  }
}

/** One half of the run, as a list row. */
function fillStep(li, step) {
  const label = step.step === "backend" ? "The backend" : "Atlas Desktop";
  li.textContent = `${label}: ${step.detail}`;
  li.dataset.step = step.step;
  if (step.state === "ok") li.dataset.tone = "ok";
  else if (step.state === "running") delete li.dataset.tone;
  // `partial`, `failed` and `skipped` all read as NOT a pass — the same
  // decision the project makes everywhere else: a check that could not run is
  // never a pass.
  else li.dataset.tone = "bad";
}

/** Paints one step while it runs, and again when it ends. */
function paintStep(step) {
  if (!dom.ubSteps || !step || !step.step) return;
  const existing = dom.ubSteps.querySelector(`[data-step="${step.step}"]`);
  const li = existing || document.createElement("li");
  fillStep(li, step);
  if (!existing) dom.ubSteps.append(li);
  report(dom.ubStatus, li.textContent, step.state === "failed" ? "bad" : "");
}

/* ── Where the updater has got to, as it goes ───────────────────────────────
   The owner's own words (2026-10-16): "user should have visibility in where the
   updater is currently at and if its checking anything." Two silences were the
   complaint, and this is both halves of the answer:

   1. The line below the buttons was BLANK from the press until the first thing
      the patch program printed — about forty seconds of a card that looks
      broken. `runBoth` writes UPDATE_STARTING before it invokes anything, so the
      gap is never empty.
   2. After that first line there was still nothing until the whole run ended.
      `update_progress.rs` reads the log the patch program is writing anyway and
      emits one `backend-update-progress` event per new line;
      `paintBackendProgress` turns each one into that same one line.

   Counts and a real bar, never a faked percentage: the counts are the update
   tool's own, and the bar is painted only from its `fraction` - completed
   items, then finished suites weighted by their recorded times. Nothing in
   this file advances it on a timer, and a missing event leaves it where it was. */

/** The word the card shows before anything has said anything. */
const UPDATE_STARTING = "Starting the update…";

/** Seconds -> plain words. Never a single invented number: always the range. */
function durationWords(seconds) {
  const value = Math.max(0, Math.round(Number(seconds) || 0));
  if (value < 90) return `${value} second${value === 1 ? "" : "s"}`;
  const minutes = Math.max(1, Math.round(value / 60));
  return `${minutes} minute${minutes === 1 ? "" : "s"}`;
}

/** One honest phrase for an ETA range, saying where the numbers came from. */
function etaRangeWords(low, high, measured) {
  const hasLow = Number.isFinite(low);
  const hasHigh = Number.isFinite(high);
  if (!hasLow && !hasHigh) return "";
  const span = hasLow && hasHigh && Math.round(low) !== Math.round(high)
    ? `${durationWords(low)} to ${durationWords(high)}`
    : durationWords(hasLow ? low : high);
  const source = measured === true
    ? "from this PC's own times"
    : measured === false ? "not measured for this pace yet" : "";
  return `about ${span}${source ? ` · ${source}` : ""}`;
}

/** The pace table from the last backend_update_status answer. */
function ubModes() {
  return (ubWhere && Array.isArray(ubWhere.modes)) ? ubWhere.modes : [];
}

function ubModeRow(modeId) {
  return ubModes().find((row) => row && row.id === modeId) || null;
}

/** The three pace buttons, each with its plain words and its own ETA range.
 *  All three run the SAME checks; only the worker count and the time differ. */
function paintModeChoices() {
  if (!dom.ubModeButtons) return;
  dom.ubModeButtons.replaceChildren();
  ubModes().forEach((row) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn ub-mode";
    button.dataset.mode = row.id;
    if (row.recommended) button.dataset.recommended = "true";
    const label = document.createElement("strong");
    label.textContent = row.recommended ? `${row.label} (recommended)` : row.label;
    const eta = document.createElement("span");
    eta.className = "ub-mode-eta";
    eta.textContent = etaRangeWords(row.etaLowSeconds, row.etaHighSeconds, row.measured)
      || "time not known yet";
    const plain = document.createElement("small");
    plain.textContent = row.plain || "";
    button.append(label, eta, plain);
    button.addEventListener("click", () => chooseMode(row));
    dom.ubModeButtons.append(button);
  });
}

function showModes() {
  if (!dom.ubModes) return false;
  if (!ubModes().length) {
    report(dom.ubStatus,
      (ubWhere && ubWhere.modesNote)
        || "The update paces could not be worked out on this PC, so nothing was run.",
      "bad");
    return false;
  }
  paintModeChoices();
  dom.ubModes.hidden = false;
  if (dom.ubModeStatus) report(dom.ubModeStatus, "", "");
  report(dom.ubStatus, "Choose how hard the update should work.", "");
  const recommended = dom.ubModeButtons
    && (dom.ubModeButtons.querySelector('[data-recommended="true"]')
      || dom.ubModeButtons.querySelector("button"));
  if (recommended) recommended.focus();
  return true;
}

function hideModes() {
  if (dom.ubModes) dom.ubModes.hidden = true;
}

/** The bar's state. `shown` is the widest REAL fraction this pass has
 *  reported. It never moves backwards, and 100% is painted only by the final
 *  verdict. A fallback is the one event allowed to start a new pass, and it is
 *  labelled "second pass (safe mode)". */
const ubBar = { shown: 0, fractionSeen: false, done: false, pass: 0, fallback: false,
  mode: "" };

function resetProgressBar(row, modeId) {
  ubBar.shown = 0;
  ubBar.fractionSeen = false;
  ubBar.done = false;
  ubBar.pass = 0;
  ubBar.fallback = false;
  ubBar.mode = modeId || "";
  if (dom.ubProgress) {
    // Hidden until a real fraction arrives: a bar at 0% while an older updater
    // (which sends no fraction) runs would be decoration pretending to be work.
    dom.ubProgress.hidden = true;
    dom.ubProgress.dataset.phase = "reading";
    delete dom.ubProgress.dataset.tone;
    dom.ubProgress.dataset.fallback = "false";
  }
  if (dom.ubProgressFill) dom.ubProgressFill.style.width = "0%";
  if (dom.ubProgressTrack) dom.ubProgressTrack.setAttribute("aria-valuenow", "0");
  if (dom.ubProgressPhase) dom.ubProgressPhase.textContent = "Working out what to update…";
  if (dom.ubProgressCount) dom.ubProgressCount.textContent = "";
  if (dom.ubProgressEta) dom.ubProgressEta.textContent = "";
  const label = row ? row.label : modeId;
  const workers = row ? row.workers : 1;
  if (dom.ubProgressMode) {
    dom.ubProgressMode.textContent =
      `Pace: ${label} · ${workers} check${workers === 1 ? "" : "s"} at a time`;
  }
  if (dom.ubProgressPass) {
    dom.ubProgressPass.hidden = true;
    dom.ubProgressPass.textContent = "";
  }
}

function progressPhaseWords(p) {
  if (!p || typeof p.phase !== "string") return "";
  switch (p.phase) {
    case "reading": return "Working out what to update…";
    case "plan": return "Ready to start";
    case "rehearsing":
    case "applying":
    case "patching": return "Patching the backend";
    case "verifying": return "Checking the patched files";
    case "testing": return "Checking the backend";
    case "fallback": return "Quick check hit a problem - re-running the safe way, new ETA";
    case "done": return verdictWords(p.verdict);
    default: return "";
  }
}

function progressCountWords(p) {
  if (!p || typeof p.phase !== "string") return "";
  const done = Number.isInteger(p.done) ? p.done : 0;
  const failed = Number.isInteger(p.failed) ? p.failed : 0;
  if (p.phase === "patching" || p.phase === "rehearsing" || p.phase === "applying") {
    return Number.isInteger(p.total) ? `${done} of ${p.total} items` : `${done} items done`;
  }
  if (p.phase === "testing") {
    const count = Number.isInteger(p.total) ? `${done} of ${p.total} checks`
      : `${done} checks done`;
    return failed ? `${count}, ${failed} failed` : count;
  }
  return "";
}

function progressEtaWords(p) {
  if (!p || p.phase === "done") return "";
  const range = etaRangeWords(p.etaLowSeconds, p.etaHighSeconds, p.measured);
  return range ? `${range} left` : "";
}

/** Paint the bar from ONE tool event. A field the event does not carry is
 *  "not said": the last real value stands, and nothing guesses forward. */
function paintProgressBar(p) {
  if (!dom.ubProgress || !p) return;
  if (p.phase === "fallback") {
    // The only reset, and it is visible: a new labelled pass starts at zero.
    ubBar.shown = 0;
    ubBar.pass += 1;
    ubBar.fallback = true;
    ubBar.fractionSeen = false;
    ubBar.done = false;
  }
  if (Number.isFinite(p.fraction) && p.phase !== "done") {
    // The done event's own `fraction` is not used: 100% is decided by the
    // VERDICT below, so a run that ends with problems cannot be painted full.
    ubBar.fractionSeen = true;
    ubBar.shown = Math.max(ubBar.shown,
      Math.round(Math.min(1, Math.max(0, p.fraction)) * 100));
  }
  if (typeof p.mode === "string" && p.mode) ubBar.mode = p.mode;
  if (p.phase === "done") {
    ubBar.done = true;
    if (p.verdict === "ok" || p.verdict === "unproven") ubBar.shown = 100;
  }
  // 100% belongs to the tool's final verdict, never to a fraction event.
  if (!ubBar.done) ubBar.shown = Math.min(99, ubBar.shown);
  ubBar.shown = Math.max(0, Math.min(100, ubBar.shown));
  if (!ubBar.fractionSeen) return;    // no honest number yet: stay hidden
  dom.ubProgress.hidden = false;
  dom.ubProgress.dataset.phase = p.phase || "reading";
  if (p.verdict === "problems") dom.ubProgress.dataset.tone = "bad";
  else delete dom.ubProgress.dataset.tone;
  const fellBack = Boolean(p.fallback) || ubBar.fallback;
  dom.ubProgress.dataset.fallback = fellBack ? "true" : "false";
  if (dom.ubProgressFill) dom.ubProgressFill.style.width = `${ubBar.shown}%`;
  if (dom.ubProgressTrack) {
    dom.ubProgressTrack.setAttribute("aria-valuenow", String(ubBar.shown));
  }
  if (dom.ubProgressPass) {
    dom.ubProgressPass.hidden = !fellBack;
    dom.ubProgressPass.textContent = fellBack
      ? (p.passLabel || "second pass (safe mode)")
      : "";
  }
  if (dom.ubProgressPhase) dom.ubProgressPhase.textContent = progressPhaseWords(p);
  if (dom.ubProgressCount) dom.ubProgressCount.textContent = progressCountWords(p);
  if (dom.ubProgressEta) dom.ubProgressEta.textContent = progressEtaWords(p);
}

/** One event payload -> the one line below the buttons. `""` means "nothing
 *  readable in this event", and the caller then leaves the line alone rather
 *  than blanking it. Phases are the Rust side's own (`update_progress.rs`). */
function progressLine(p) {
  if (!p || typeof p.phase !== "string") return "";
  const head = progressPhaseWords(p);
  if (!head) return "";
  const count = progressCountWords(p);
  const eta = progressEtaWords(p);
  const scope = (p.mode === "safe" && p.fallback) ? " (safe mode)" : "";
  const first = count ? `${head}${scope} — ${count}` : `${head}${scope}`;
  return eta ? `${first} · ${eta}` : first;
}

/** The verdict in the card's own words. `ok` is the quiet one on purpose: a
 *  run with nothing wrong does not need a sentence that shouts. */
function verdictWords(verdict) {
  if (verdict === "problems") return "Done with problems — do not trust this update yet.";
  if (verdict === "unproven") return "Applied, but not proven.";
  return "Done. No problems.";
}

/** `Title:` then one line per check, each with the patcher's own reason kept
 *  word for word — a reason tidied up is a reason that no longer matches the
 *  log the owner can open. */
function checkList(title, checks) {
  const box = document.createElement("p");
  box.textContent = title;
  const list = document.createElement("ul");
  checks.forEach((c) => {
    const li = document.createElement("li");
    li.textContent = c.reason ? `${c.name} — ${c.reason}` : c.name;
    list.append(li);
  });
  box.append(list);
  return box;
}

/** The loud verdict, and the reason this feature is not only cosmetic.
 *
 *  On 2026-10-16 the owner's own run ended "DONE WITH PROBLEMS - do not trust
 *  this update yet" and three of its four failures were not real: one
 *  impossible on Windows, one its own `__pycache__`, one a suite walking
 *  scratch. A screen that cries wolf is ignored on the day it is right, so
 *  `ranHere` (from `update_progress.rs`'s `could_not_run`) splits the two apart
 *  and only the first list is a real failure. The second is a check this PC
 *  could not run, which is NOT a pass either — it is its own sentence, and
 *  neither is allowed to hide behind the other.
 *
 *  `p.failed` is the real count and `bad` is capped at 20, so when they
 *  disagree the heading says so rather than quietly reporting the smaller
 *  number. */
function paintProblems(p) {
  const box = dom.ubProblems;
  if (!box) return;
  const verdict = p && p.verdict;
  const bad = Array.isArray(p && p.bad) ? p.bad : [];
  if (verdict !== "problems" && verdict !== "unproven") {
    box.hidden = true;
    box.replaceChildren();
    delete box.dataset.tone;
    return;
  }
  const ran = bad.filter((c) => c && c.ranHere !== false);
  const couldNot = bad.filter((c) => c && c.ranHere === false);
  const failed = Number.isInteger(p.failed) ? p.failed : ran.length;

  box.replaceChildren();
  box.dataset.tone = "bad";
  const head = document.createElement("p");
  head.textContent = verdict === "problems"
    ? "The patch program finished with problems. Do not trust this update yet."
    : "The backend is patched, but the patch program could not prove every check. " +
      "That is not the same as a proven update.";
  box.append(head);
  // The two headings count what each list HOLDS. The first is "the patch
  // program reported it as failed" and NOT "it ran and failed", because that is
  // all the payload supports: `ran_here` is `true` both for a check that ran and
  // failed and for a failure line that carried no reason at all - and in the
  // owner's own log of 2026-10-16 every failing suite line is a bare
  // "  FAIL  test_x.py" with no reason. "Ran" is the Rust side's claim to make,
  // not this card's. `failed` is the patcher's own count of FAIL lines, which
  // includes lines that are not one named check (its summary line, and a suite's
  // inner check names) and is capped at 20 in the payload - so it is reported
  // separately, and only when it is bigger than the lists can show.
  if (ran.length) {
    box.append(checkList(
      ran.length === 1
        ? "1 check the patch program reported as failed:"
        : `${ran.length} checks the patch program reported as failed:`,
      ran));
  }
  if (couldNot.length) {
    box.append(checkList(
      couldNot.length === 1
        ? "1 check could not run on this PC:"
        : `${couldNot.length} checks could not run on this PC:`,
      couldNot));
  }
  if (failed > bad.length) {
    const counted = document.createElement("p");
    counted.textContent = `The patch program counted ${failed} failing check(s) in this ` +
      `phase; ${bad.length} of them are named above.`;
    box.append(counted);
  }
  box.hidden = false;
}

/** One `backend-update-progress` event: the line and the bar.
 *
 *  Named for the BACKEND run on purpose: `paintProgress` above is the desktop
 *  half's own download bar (downloaded/total), a different feature with a
 *  different source, and the two must not be confused in a later edit. */
function paintBackendProgress(p) {
  paintProgressBar(p);
  const line = progressLine(p);
  if (p && p.phase === "done") {
    paintProblems(p);
    // The run is over: take the step line down NOW, and read the two versions
    // back so the top banner clears in place when they are IN SYNC - no reload,
    // no restart (the ruling's clearing condition).
    clearBackendPhase();
    loadVersionSync();
  }
  // The bounded proof prints `PROOF: Step N/M - <phase> - x of y` lines and
  // `update_progress.rs` carries the newest verbatim as `proof`. That exact
  // shape is the ONLY thing that paints the card's clean step line. A run that
  // prints none - the legacy full sweep - leaves every field empty, the line
  // hidden, and the card keeps its existing "Finishing the backend half now"
  // words, which is the fallback. A later heartbeat line carries no `proof`, so
  // it never blanks or replaces the step the card already shows.
  if (p && typeof p.proof === "string") paintBackendPhase(p.proof);
  // Nothing readable: leave the last line standing. Blanking it here would put
  // the card back to the silence this exists to remove.
  if (line) report(dom.ubStatus, line, p && p.verdict && p.verdict !== "ok" ? "bad" : "");
}

/** The Windows-uninstall warning, shown for the length of a run and never
 *  otherwise — see the note in `settings.html`. */
function showFallback(on) {
  if (dom.ubFallback) dom.ubFallback.hidden = !on;
}

/** The ending, in words that cannot be read as "updated" unless both halves
 *  really are. */
function paintBothOutcome(outcome) {
  const steps = (outcome && outcome.steps) || [];
  if (dom.ubSteps) {
    dom.ubSteps.replaceChildren();
    steps.forEach((step) => {
      const li = document.createElement("li");
      fillStep(li, step);
      dom.ubSteps.append(li);
    });
  }

  const tail = steps.map((s) => s.tail || "").filter(Boolean).join("\n\n").trim();
  if (dom.ubLog) {
    dom.ubLog.hidden = !tail;
    if (dom.ubLogBody) dom.ubLogBody.textContent = tail;
  }

  const updated = Boolean(outcome && outcome.updatedBoth);
  const failed = steps.some((s) => s.state === "failed");
  const said = updated
    ? "Both halves are updated, and the backend's own tests proved it. " +
      "Press Restart now so Atlas starts again on the new files."
    : failed
      ? "NOT fully updated. Read what each half said above before doing anything else."
      : "Patched, but NOT proven — see what the backend half said above. " +
        "This is not reported as a clean update.";
  report(dom.ubState, said, updated ? "ok" : "bad");
  report(dom.ubStatus, steps.map((s) => s.detail).join(" "), updated ? "ok" : "bad");
  announce(said, "assertive");
  // The bar's last state: 100% only now, and only when the run really proved
  // both halves. A run with problems ends below full and in the warning colour.
  hideModes();
  if (ubBar.fractionSeen) {
    paintProgressBar({
      phase: "done",
      verdict: updated ? "ok" : failed ? "problems" : "unproven",
      fraction: 1,
      mode: ubBar.mode,
      fallback: ubBar.fallback,
      passLabel: ubBar.fallback ? "second pass (safe mode)" : undefined,
    });
  }
  // The same Restart button the desktop-only install uses: either the new
  // executable is on disk, or Atlas was stopped for the backend half.
  if (outcome && outcome.restartNeeded && dom.updateRestart) {
    dom.updateRestart.hidden = false;
    // A Restart that failed earlier left the button disabled with no way to try
    // again; a finished run is a fresh reason to offer it.
    dom.updateRestart.disabled = false;
  }
}

/** The question, in as many words. Every line of it is a fact the run will
 *  make true, so nobody has to find out afterwards. The chosen pace is named
 *  here, with its ETA range, because that is the thing that was just chosen. */
function ubQuestion(where, modeRow) {
  const backend = (where && where.backend) || "your backend folder";
  const script = (where && where.script) || "scripts\\apply-patches.ps1";
  const pace = modeRow
    ? `   Pace: ${modeRow.label} (${modeRow.id}) - ${modeRow.workers} check` +
      `${modeRow.workers === 1 ? "" : "s"} at a time` +
      (Number.isFinite(modeRow.etaLowSeconds) || Number.isFinite(modeRow.etaHighSeconds)
        ? `, about ${etaRangeWords(modeRow.etaLowSeconds, modeRow.etaHighSeconds,
          modeRow.measured)}.`
        : ".")
    : "";
  return [
    "Update both halves of Atlas?",
    "",
    `1. The backend. ${script} is run against:`,
    `   ${backend}`,
    "   It writes patches into that folder - the folder Atlas runs from - and",
    "   copies every file it is about to change into a _jarvis-backup-<date>",
    "   folder inside it first, so there is a way back. Atlas is stopped while",
    "   this runs, and it can take several minutes.",
    "2. Atlas Desktop. The newest signed release is downloaded, checked",
    "   against this copy's signing key, and installed over this one.",
    "3. How hard the update works.",
    pace,
    "   Every pace runs the same checks; a quick one falls back to the safe",
    "   pace if a check goes wrong, and you are told when it does.",
    "",
    "The backend goes first. If it does not finish, Atlas Desktop is NOT",
    "updated, and you are told so. Nothing happens on its own.",
    "",
    "Continue?",
  ].join("\n");
}

/** A pace button was pressed: ask, then run that pace. */
function chooseMode(row) {
  hideModes();
  if (!row) return;
  if (!window.confirm(ubQuestion(ubWhere, row))) {
    report(dom.ubStatus, "Cancelled. Nothing was changed.", "");
    return;
  }
  runBoth(row.id);
}

async function runBoth(modeId) {
  if (ubBusy) return;
  const row = ubModeRow(modeId);
  ubBusy = true;
  if (dom.ubGo) dom.ubGo.disabled = true;
  if (dom.ubYes) dom.ubYes.hidden = true;
  if (dom.ubNo) dom.ubNo.hidden = true;
  if (dom.ubSteps) dom.ubSteps.replaceChildren();
  if (dom.ubLog) dom.ubLog.hidden = true;
  hideModes();
  resetProgressBar(row, modeId);
  // NOT an empty line. The patch program takes about forty seconds to boot and
  // print its first line, and an empty line through that is indistinguishable
  // from a hang — which is the owner's actual complaint ("if its checking
  // anything"). Written here, before the invoke, because the first progress
  // event may be the thing that never arrives.
  // A backend half was just started or just ended: the phase line belongs to
  // the run, not to the page, so it starts empty and is taken down at the end.
  clearBackendPhase();
  report(dom.ubStatus, UPDATE_STARTING, "");
  // Last run's verdict list must not stand as this run's: the new run has not
  // failed at anything yet.
  paintProblems(null);
  // The Windows-uninstall question is asked DURING the desktop half, so the
  // warning is on screen for as long as the run can ask it — and gone
  // afterwards, so it never becomes something the eye skips.
  showFallback(true);
  report(dom.ubState, "Working. Do not close this window.", "");
  let outcome = null;
  try {
    // THE one place that starts an update. Both the "Update both halves"
    // control and the Updates card's Install press come through here, so
    // there is a single call site and no second way to start one
    // (tests/update-both.mjs's CONTROL pins exactly that). The outcome is
    // returned so a caller with its OWN card (the Updates card) can report the
    // same ending without a second run.
    outcome = await invoke("update_both", { mode: modeId });
    paintBothOutcome(outcome);
  } catch (error) {
    // The command itself refused — a build with no update key, a pace this
    // build does not have, or a bridge that would not answer. Say so, and
    // never as an update.
    report(dom.ubState, problemWords(error), "bad");
    report(dom.ubStatus, "Nothing was installed.", "bad");
  } finally {
    ubBusy = false;
    showFallback(false);
    clearBackendPhase();
    // Re-read WHICH folders there are, and leave the ending it just wrote on
    // screen alone — see `keepState` above.
    loadBoth(true);
    // ...and re-read the two versions: the run has just moved one or both
    // halves, so the card line and the top banner may both be out of date.
    // A read-back that says IN SYNC is what clears the banner, in place.
    loadVersionSync();
    // The Start-backend button was disabled for the duration; repaint it now.
    paintBackend();
  }
  return outcome;
}

if (dom.ubGo) {
  dom.ubGo.addEventListener("click", () => {
    if (ubBusy || !ubWhere) return;
    // The press is the ask, and the ask is now a real choice: three paces with
    // their own ETA ranges, the recommended one preselected. Nothing runs until
    // a pace is chosen and the question after it is answered.
    if (showModes()) return;
    // A program folder older than this feature has no pace table. It can still
    // update - the older one-at-a-time path - and it may only take the default
    // pace: a pace this build cannot check is never silently accepted.
    const fallback = {
      id: "responsive", label: "Balanced", workers: 1, measured: false,
      etaLowSeconds: null, etaHighSeconds: null,
    };
    if (!window.confirm(ubQuestion(ubWhere, fallback))) {
      report(dom.ubStatus, "Cancelled. Nothing was changed.", "");
      return;
    }
    runBoth("responsive");
  });
}

if (dom.ubModeCancel) {
  dom.ubModeCancel.addEventListener("click", () => {
    hideModes();
    report(dom.ubStatus, "Cancelled. Nothing was changed.", "");
  });
}

if (dom.ubSave) {
  dom.ubSave.addEventListener("click", async () => {
    dom.ubSave.disabled = true;
    report(dom.ubSaveStatus, "Saving…");
    try {
      const where = await invoke("set_update_folders", {
        repo: (dom.ubRepo && dom.ubRepo.value.trim()) || "",
        backend: (dom.ubBackend && dom.ubBackend.value.trim()) || "",
      });
      paintBoth(where);
      report(
        dom.ubSaveStatus,
        where.blocked
          ? "Saved, but the backend half cannot run yet — see the line above."
          : "Saved. Both folders are in place.",
        where.blocked ? "bad" : "ok"
      );
    } catch (error) {
      report(dom.ubSaveStatus, problemWords(error), "bad");
    } finally {
      dom.ubSave.disabled = false;
    }
  });
}

// Emitted by `update_both` as each half starts and ends. Nothing that receives
// this starts, resumes or approves anything — it is `update-status`'s shape,
// one step at a time, so a card is not silent for the minutes a patch run takes.
if (IS_TAURI) {
  TAURI.event.listen("update-step", (event) => {
    paintStep(event.payload);
    // A step is the run changing the halves underneath this page: re-read the
    // two versions so the top banner and the card line are never a stale pair.
    // On the ending step this is what clears the banner in place.
    loadVersionSync();
  });
}

// The same run, in much finer steps: `update_progress.rs` tails the log the
// patch program is writing and emits one of these per new line, so the line
// below the buttons says which patch of how many, and whether the checks are
// running. Also read-only, also starts nothing.
if (IS_TAURI) {
  TAURI.event.listen("backend-update-progress", (event) => paintBackendProgress(event.payload));
}

// About's source link opens in the real OS browser, never inside the
// WebView - same reasoning and the same `data-external`/`open_external_url`
// pattern main.js already uses for the quickbar's own linkified text.
document.addEventListener("click", (event) => {
  const anchor = event.target.closest("a[data-external]");
  if (!anchor) return;
  event.preventDefault();
  if (IS_TAURI) {
    invoke("open_external_url", { url: anchor.href }).catch(() => {});
  } else {
    window.open(anchor.href, "_blank", "noopener");
  }
});

/* ==========================================================================
   Second graphics card
   --------------------------------------------------------------------------
   Everything built for a second graphics card, all OFF (docs/SECOND-CARD.md).
   Read from `get_second_card` (GET /api/second-card, the backend's
   jarvis_second_card.status() - its real shape is
   tests/fixtures/second-card-cases.json), written one switch at a time with
   `set_second_card`.

   Turning a switch ON approves nothing: the backend raises ONE approval card
   and answers `pending: true`, and the switch stays off until the owner says
   yes on that card, in the Atlas bar, on the widget or on the phone. There
   is no event for the card being decided, so this re-reads when the approval
   queue changes (the "approvals-changed" signal every window gets), when the
   window comes back into view, and gently every few seconds while a card is
   waiting. Turning a switch OFF is immediate.

   Every word about the cards comes from the backend's own sentences (`why`,
   `pin_note`); nothing here guesses what a card can do.
   ========================================================================== */

const sc = {
  card: $("second-card"),
  state: $("sc-state"),
  body: $("sc-body"),
  found: $("sc-found"),
  cards: $("sc-cards"),
  blocked: $("sc-blocked"),
  switches: $("sc-switches"),
  status: $("sc-status"),
  lane: $("sc-lane"),
  pinned: $("sc-pinned"),
  where: $("sc-chat-where"),
  choices: $("sc-chat-choices"),
  analysisToggle: $("sc-analysis-toggle"),
  analysis: $("sc-analysis"),
  analysisCards: $("sc-analysis-cards"),
  analysisSuggestion: $("sc-analysis-suggestion"),
  pinProblem: $("sc-pin-problem"),
  pinProblemWords: $("sc-pin-problem-words"),
  pin: $("sc-pin"),
  pinCommand: $("sc-pin-command"),
  pinCopy: $("sc-pin-copy"),
  pinStatus: $("sc-pin-status"),
  combined: $("sc-combined"),
  combinedStatus: $("sc-combined-status"),
  // The owner's own choice between the two ways the cards can be used
  // (2026-10-05). Hidden whole when the backend has no `mode`.
  modeSection: $("sc-mode-section"),
  modeTitle: $("sc-mode-title"),
  modeNote: $("sc-mode-note"),
  modeConflict: $("sc-mode-conflict"),
  modeOptions: $("sc-mode-options"),
  modeStatus: $("sc-mode-status"),
  thirdSection: $("sc-third-section"),
  thirdFound: $("sc-third-found"),
  third: $("sc-third"),
  thirdStatus: $("sc-third-status"),
  suggestTitle: $("sc-suggest-title"),
  suggestDetail: $("sc-suggest-detail"),
  suggestSignals: $("sc-suggest-signals"),
  suggestStatus: $("sc-suggest-status"),
};

/** The same words the Brain's model install uses while its card waits. */
const SC_WAITING =
  `Waiting for your approval. Approve it ${APPROVE_WHERE} — nothing changes until you do.`;
const SC_UPDATE =
  "This PC's Atlas does not have the second graphics card part yet. Update the backend by running apply-patches.ps1, then open this again.";
/** The main switch has no row in `features`; these are its words. */
const SC_MASTER = {
  id: "master",
  name: "Use the second graphics card",
  what: "The main switch. None of the switches below can be turned on until this one is on.",
};
const SC_ROLE = {
  primary: "the one chat runs on",
  second: "the second card",
  unused: "not used",
};
const SC_LANE = { off: "Off", starting: "Starting", running: "Running", failed: "Failed" };
/** How often, and for how long, to re-read while a card waits. */
const SC_POLL_MS = 5000;
const SC_POLL_FOR_MS = 10 * 60 * 1000;

/* "Everyday chat runs on" (the owner's decision, 2026-10-05)
   ---------------------------------------------------------------------------
   Two choices, and the line under them says where the model really is:

     leave   - the default. Atlas pins no card and says so. Immediate.
     pin     - an explicit choice, so it raises ONE approval card
               (action `chat_card_pin`, tier "ask"); the setting is written
               on the PC only after the owner says yes there or on the phone.

   `status.chat_card` is the backend's own shape: `chosen` (the card id, or
   null), `chosen_name`, `where` (the measured sentence plus the card it was
   read from), `cards` (each card's own facts, and the owner's measured
   lines), `suggestion` (Atlas's own, labelled as a suggestion), and
   `problem` (a sentence when the pin Atlas remembers is not what Ollama is
   actually set to). A backend older than this sends no `chat_card` at all,
   and the whole subsection hides itself - it never invents a card. */
const SC_CHAT_LEAVE = "leave";
const SC_CHAT_PIN = "pin";

let scLast = null;
let scReadSeq = 0;
let scBusy = false;
let scPollTimer = null;
/** The switch id a toggle function is mid-request for, captured before it
 * disables the checkbox - disabling it blurs it to <body> at once in
 * Chromium, so by the time the repaint after the request runs,
 * `document.activeElement` is already <body> and cannot say what to
 * refocus. Read once by the next repaint's focus-restore, then cleared. */
let scRestoreFocusId = null;
/** When the gentle re-reading stops; 0 while no card waits. */
let scPollUntil = 0;
/** Switches with a card waiting at the last read, to say how each ended. */
let scWaiting = new Set();
/** When this page first saw each of those cards waiting, in seconds. */
const scWaitingSince = new Map();
/** Whether "Show the analysis" is open - kept across repaints, and false at
 *  the start so nothing is shown until the owner asks for it. */
let scAnalysisOpen = false;

/**
 * How a switch's card ended, in words, for the second card and the big
 * model alike.
 *
 * A backend with the `last` field (`status().last`: `{feature, outcome,
 * why, at}`) says what really happened; without it - an older backend -
 * the page can only see that the switch is still off, and says the old
 * "denied or ran out of time". `last` is used only when it is about THIS
 * switch and ended after the page started waiting on it, so an older card's
 * ending is never reported as this one's. Every field is read defensively:
 * a missing, renamed or odd value falls back to the old words, never to a
 * guess.
 */
const CARD_OUTCOMES = {
  enabled: "enabled", approved: "enabled", on: "enabled",
  denied: "denied", rejected: "denied",
  expired: "expired", timed_out: "expired", timeout: "expired",
  refused: "refused",
  failed: "failed", error: "failed",
  withdrawn: "withdrawn", cancelled: "withdrawn", canceled: "withdrawn",
};

/** Seconds since the epoch from a number (seconds or ms) or a date string. */
function cardSeconds(at) {
  if (typeof at === "number" && Number.isFinite(at)) return at > 1e12 ? at / 1000 : at;
  if (typeof at === "string" && at.trim()) {
    const n = Number(at);
    if (Number.isFinite(n)) return n > 1e12 ? n / 1000 : n;
    const parsed = Date.parse(at);
    if (Number.isFinite(parsed)) return parsed / 1000;
  }
  return null;
}

/** `last`, when it is about switch `id` and ended after `since` (seconds). */
function cardLast(status, id, since) {
  const last = status && status.last;
  if (!last || typeof last !== "object") return null;
  const which = String(last.feature ?? last.switch ?? "").trim();
  if (which !== id) return null;
  const outcome = CARD_OUTCOMES[String(last.outcome || "").trim().toLowerCase()];
  if (!outcome) return null;
  const at = cardSeconds(last.at);
  // A few seconds of slack: the page's clock and the backend's are the same
  // PC's, but the page noted `since` when it READ the card as waiting.
  if (at !== null && Number.isFinite(since) && at < since - 5) return null;
  return { outcome, why: String(last.why ?? last.reason ?? "").trim() };
}

/** The sentence for switch `name`, which was waiting and no longer is. */
function cardEndedWords(name, on, last) {
  if (on) return `"${name}" is on.`;
  const why = scSentence(last && last.why);
  const because = why ? ` ${why}` : "";
  switch (last && last.outcome) {
    case "denied":
      return `"${name}" was not turned on: the card was denied.`;
    case "expired":
      return `"${name}" was not turned on: the card ran out of time before anyone answered it.`;
    case "refused":
      return `"${name}" was not turned on: Atlas refused it.${because || " It did not say why."}`;
    case "failed":
      return `"${name}" was approved, but turning it on failed.${because || " Atlas did not say why."}`;
    case "withdrawn":
      return `"${name}" was not turned on: the card was withdrawn before it was answered.${because}`;
    case "enabled":
      // Approved, yet off by this read: turned off again since.
      return `"${name}" was approved and turned on, but it is off again now.${because}`;
    default:
      return `"${name}" was not turned on: the card was denied or ran out of time.`;
  }
}

/** A backend sentence as a sentence: first letter up, one full stop. */
function scSentence(text) {
  const s = String(text || "").trim().replace(/[.\s]+$/, "");
  return s ? `${s.charAt(0).toUpperCase()}${s.slice(1)}.` : "";
}

/** A backend sentence after a colon: as it was written, with one full stop. */
function scClause(text) {
  const s = String(text || "").trim().replace(/[.\s]+$/, "");
  return s ? `${s}.` : "";
}

/** An error in words. The Rust side only ever rejects with a sentence; if
 *  anything else arrives (a bridge error, JSON), it is not shown as is. */
function scProblemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 300) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function scNode(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function scGigabytes(mb) {
  const n = Number(mb);
  return Number.isFinite(n) && n > 0 ? `${Math.round(n / 1024)} GB` : "";
}

/** The model a feature uses, and whether it is installed - with the exact
 *  name to type when it is not. There is no catalogue: the Brain's Install
 *  box is the existing way, a typed name and an approval card. */
function scModelLine(feature, capable) {
  const model = typeof feature.model === "string" ? feature.model.trim() : "";
  // A switch that loads no model at all (Referee suggestions) has nothing to
  // say about one: on a capable PC a null model means "none", not "not chosen
  // yet". Only a PC without a capable card gets the "chosen once..." line.
  if (feature.model_free === true) return "";
  if (!model) {
    return capable === true
      ? "No model is chosen for this on your graphics cards right now (the switch's line above says why)."
      : "The model is chosen once a capable second card is found.";
  }
  if (feature.model_installed === true) return `Model: ${model}, installed.`;
  if (feature.model_installed === false) {
    return `Model: ${model}, not installed yet. To install it, open the Brain window, go to ` +
      `Model, then Models, type ${model} in the Install box and press Install. ` +
      "Nothing downloads until you approve that card too.";
  }
  return `Model: ${model}. Atlas could not check whether it is installed.`;
}

function scMemoryLine(feature) {
  const gib = Number(feature.memory_gib);
  if (feature.memory_gib === null || feature.memory_gib === undefined || !Number.isFinite(gib)) {
    return "";
  }
  return `Uses about ${gib.toFixed(1)} GB of the second card's memory.`;
}

/**
 * Whether a switch may be changed now, and if not, why - in words.
 * Only turning ON is ever held back: OFF only narrows what runs, so a switch
 * that is on can always be turned off, even with the card gone.
 */
function scHeld(sw, status, names) {
  if (sw.pending) return SC_WAITING;
  if (sw.enabled) return "";
  const detected = status.detected || {};
  if (detected.capable !== true) {
    return `Can't be turned on yet: ${scClause(detected.why) || "no capable second graphics card was found."}`;
  }
  if (sw.id !== "master" && status.enabled !== true) {
    return `Turn on "${SC_MASTER.name}" first.`;
  }
  const missing = (sw.needs || []).filter((need) => !names.enabled.has(need));
  if (missing.length) {
    return `Needs ${missing.map((m) => `"${names.byId[m] || m}"`).join(" and ")} on first.`;
  }
  return "";
}

function scSwitchRow(sw, status, names) {
  const row = scNode("div", "sc-switch");
  row.dataset.id = sw.id;
  row.dataset.state = sw.pending ? "waiting" : sw.enabled ? "on" : "off";

  const label = scNode("label", "toggle");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = `sc-switch-${sw.id}`;
  input.checked = Boolean(sw.enabled);
  const held = scHeld(sw, status, names);
  input.disabled = Boolean(held);
  const text = scNode("span", "", sw.name);
  text.append(scNode("span", "toggle-detail", sw.what || ""));
  label.append(input, text);
  row.append(label);

  const lines = scNode("div", "sc-lines");
  const describedBy = [];
  const addLine = (className, words) => {
    if (!words) return;
    const line = scNode("p", className, words);
    line.id = `sc-${sw.id}-${className.split(" ").pop()}`;
    describedBy.push(line.id);
    lines.append(line);
  };
  addLine("sc-why", sw.why);
  const capable = (status.detected || {}).capable === true;
  if (sw.pending) addLine("sc-held sc-waiting", SC_WAITING);
  // With no capable card, the one line above the switches says why for all
  // of them, rather than the same sentence under each.
  // Nor twice when the backend's own line already says it ("Off. Needs
  // Longer conversations on first.").
  else if (held && capable && !String(sw.why || "").includes(held.replace(/"/g, ""))) {
    addLine("sc-held", held);
  }
  if (held && !capable) describedBy.push("sc-blocked");
  if (sw.id !== "master") {
    addLine("sc-model", scModelLine(sw, capable));
    addLine("sc-memory", scMemoryLine(sw));
  }
  if (describedBy.length) input.setAttribute("aria-describedby", describedBy.join(" "));
  row.append(lines);

  input.addEventListener("change", () => scToggle(sw, input));
  return row;
}

function scCardItem(card) {
  const item = scNode("li", "sc-gpu");
  item.dataset.role = String(card.role || "unused");
  const size = scGigabytes(card.total_mb);
  item.append(scNode("span", "sc-gpu-name", `${card.name || "A graphics card"}${size ? ` (${size})` : ""}`));
  const role = SC_ROLE[card.role] || SC_ROLE.unused;
  item.append(scNode("span", "sc-gpu-role", `${role.charAt(0).toUpperCase()}${role.slice(1)}. ${scSentence(card.why)}`.trim()));
  return item;
}

/** The master switch in the same shape as a feature row. */
function scMasterSwitch(status) {
  const detected = status.detected || {};
  const pending = (status.pending || []).includes("master");
  let why = "Off.";
  if (status.enabled && status.active) why = "On.";
  else if (status.enabled) {
    why = `On, but it cannot run: ${scClause(detected.why) || "no capable second card was found."} Your choice is kept.`;
  }
  return { ...SC_MASTER, enabled: status.enabled === true, pending, needs: [], why };
}

/**
 * "One bigger model on both cards" - the third mode (2026-09-26). Not one of
 * `status.features`: it does not compose with them (it ties up both cards),
 * so it gets its own row and its own toggle, right in this same section,
 * reading `status.combined` (the same shape jarvis_second_card.status()
 * gives each feature, plus `capable`/`capable_why`/`conflict`).
 */
function scCombinedHeld(status) {
  const c = status.combined || {};
  if (c.pending) return SC_WAITING;
  if (c.enabled) return "";
  if (c.capable !== true) {
    return `Can't be turned on yet: ${scClause(c.capable_why) || "needs two capable graphics cards."}`;
  }
  if (c.conflict) return "Turn off the switches above first.";
  return "";
}

function scCombinedRow(status) {
  const c = status.combined || {};
  const row = scNode("div", "sc-switch");
  row.dataset.id = "combined";
  row.dataset.state = c.pending ? "waiting" : c.enabled ? "on" : "off";

  const label = scNode("label", "toggle");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = "sc-switch-combined";
  input.checked = Boolean(c.enabled);
  const held = scCombinedHeld(status);
  input.disabled = Boolean(held);
  const text = scNode("span", "", c.name || "One bigger model on both cards");
  text.append(scNode("span", "toggle-detail", c.what || ""));
  label.append(input, text);
  row.append(label);

  const lines = scNode("div", "sc-lines");
  const describedBy = [];
  const addLine = (className, words) => {
    if (!words) return;
    const line = scNode("p", className, words);
    line.id = `sc-combined-${className.split(" ").pop()}`;
    describedBy.push(line.id);
    lines.append(line);
  };
  addLine("sc-why", c.why);
  if (c.pending) addLine("sc-held sc-waiting", SC_WAITING);
  else if (held) addLine("sc-held", held);
  addLine("sc-model", scModelLine(c));
  addLine("sc-memory", scMemoryLine(c));
  if (describedBy.length) input.setAttribute("aria-describedby", describedBy.join(" "));
  row.append(lines);

  input.addEventListener("change", () => scCombinedToggle(input));
  return row;
}

/** One request, the same shape as scToggle, for the single "combined" switch. */
async function scCombinedToggle(input) {
  const turnOn = input.checked;
  if (scBusy) {
    input.checked = !turnOn;
    return;
  }
  scBusy = true;
  // Before disabling blurs it: see `scRestoreFocusId`.
  scRestoreFocusId = input.id;
  input.disabled = true;
  const label = "\"One bigger model on both cards\"";
  report(sc.combinedStatus, turnOn ? `Asking to turn on ${label}…` : `Turning off ${label}…`);
  try {
    const out = await invoke("set_second_card", { feature: "combined", enabled: turnOn });
    if (turnOn && out && out.pending === true) {
      report(sc.combinedStatus, SC_WAITING, "ok");
      announce(`${label}: ${SC_WAITING}`);
    } else if (out && typeof out.message === "string" && out.message) {
      report(sc.combinedStatus, out.message, "ok");
    } else {
      report(sc.combinedStatus, turnOn ? `${label} is on.` : `${label} is off.`, "ok");
    }
  } catch (error) {
    report(sc.combinedStatus, scProblemWords(error), "bad");
    announce(sc.combinedStatus.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  await loadSecondCard();
}

/**
 * A third graphics card (2026-09-28): moving one of the switches above onto
 * it, or moving it back off. Reads `status.third` - the same "row" shape as
 * `status.combined`, plus `card`/`assigned`/`assignable`. A capable third
 * card that nothing is assigned to does nothing ("no default winner" -
 * docs/GPU-SUPPORT-RESEARCH-2026-09-27.md section 1.3): the switch never
 * picks a feature by itself, and this section shows a plain "not used" state
 * rather than a pre-filled choice.
 *
 * A `<select>` plus its own "Move" button, not a checkbox: this is a choice
 * among several options (one of `assignable`, or "Not used"), not an on/off
 * switch, and a separate button means picking an option in the list is never
 * itself the approval - the owner presses Move once they mean it.
 */
function scThirdRow(status, names) {
  const t = status.third || {};
  sc.thirdSection.hidden = t.capable !== true && !t.assigned;
  sc.thirdFound.textContent = t.card
    ? `Found: ${t.card.name || "a graphics card"}${scGigabytes(t.card.total_mb) ? ` (${scGigabytes(t.card.total_mb)})` : ""}.`
    : "";
  const row = scNode("div", "sc-switch");
  row.dataset.id = "third";
  row.dataset.state = t.pending ? "waiting" : t.assigned ? "on" : "off";
  const label = scNode("label", "", "Which switch runs here");
  const select = document.createElement("select");
  select.id = "sc-third-select";
  select.className = "field";
  const noneOpt = document.createElement("option");
  noneOpt.value = "";
  noneOpt.textContent = "Not used";
  select.append(noneOpt);
  for (const id of t.assignable || []) {
    const opt = document.createElement("option");
    opt.value = id;
    opt.textContent = names.byId[id] || id;
    select.append(opt);
  }
  // An assigned feature that fell out of `assignable` (turned off since) is
  // shown anyway, so the select never silently shows the wrong thing.
  if (t.assigned && !(t.assignable || []).includes(t.assigned)) {
    const opt = document.createElement("option");
    opt.value = t.assigned;
    opt.textContent = names.byId[t.assigned] || t.assigned;
    select.append(opt);
  }
  select.value = t.assigned || "";
  const held = t.capable !== true ? "Can't be moved yet: no capable third graphics card was found."
    : t.pending ? SC_WAITING : "";
  select.disabled = Boolean(held);
  label.append(select);
  row.append(label);
  const move = scNode("button", "btn small", "Move");
  move.type = "button";
  move.id = "sc-third-move";
  move.disabled = Boolean(held);
  move.addEventListener("click", () => scThirdMove(select));
  row.append(move);
  const lines = scNode("div", "sc-lines");
  const addLine = (className, words) => { if (words) lines.append(scNode("p", className, words)); };
  addLine("sc-why", t.why);
  if (t.pending) addLine("sc-held sc-waiting", SC_WAITING);
  else if (held) addLine("sc-held", held);
  if (t.assigned) {
    addLine("sc-model", scModelLine(t));
    addLine("sc-memory", scMemoryLine(t));
  }
  row.append(lines);
  const focused = scRestoreFocusId || (document.activeElement && document.activeElement.id);
  sc.third.replaceChildren(row);
  if (focused === "sc-third-select") {
    const again = document.getElementById("sc-third-select");
    if (again) again.focus();
  }
}

async function scThirdMove(select) {
  if (scBusy) return;
  const assign = select.value || null;
  const name = assign ? `"${select.options[select.selectedIndex].textContent}"` : "Not used";
  scBusy = true;
  scRestoreFocusId = "sc-third-select";
  select.disabled = true;
  report(sc.thirdStatus, assign ? `Asking to move ${name} here…` : "Moving it back off…");
  try {
    const out = await invoke("set_third_card", { assign });
    if (assign && out && out.pending === true) {
      report(sc.thirdStatus, SC_WAITING, "ok");
      announce(`${name}: ${SC_WAITING}`);
    } else if (out && typeof out.message === "string" && out.message) {
      report(sc.thirdStatus, out.message, "ok");
    } else {
      report(sc.thirdStatus, assign ? `${name} is moved here.` : "Not used.", "ok");
    }
  } catch (error) {
    report(sc.thirdStatus, scProblemWords(error), "bad");
    announce(sc.thirdStatus.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  await loadSecondCard();
}

/**
 * "When to suggest the bigger model" (2026-09-27): whether Atlas may OFFER
 * "One bigger model on both cards" on its own - never what it may do
 * without a person's yes, so NEITHER switch here raises an approval card,
 * exactly like Humour on the "How Atlas talks" screen. Reads
 * `status.suggest` (folded into the same GET /api/second-card poll as
 * everything else in this section); an older backend sends none, and the
 * whole subsection hides itself.
 */
function scSuggestRow(sig) {
  const row = scNode("label", "toggle");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = `sc-suggest-${sig.id}`;
  input.checked = Boolean(sig.enabled);
  input.dataset.signal = sig.id;
  const text = scNode("span", "", sig.label || sig.id);
  text.append(scNode("span", "toggle-detail", sig.why || ""));
  row.append(input, text);
  input.addEventListener("change", () => scSuggestToggle(input));
  return row;
}

function scPaintSuggest(status) {
  if (!sc.suggestSignals) return;
  const suggest = status.suggest;
  const have = suggest && suggest.available === true && Array.isArray(suggest.signals);
  if (sc.suggestTitle) sc.suggestTitle.hidden = !have;
  if (sc.suggestDetail) {
    sc.suggestDetail.hidden = !have;
    sc.suggestDetail.textContent = have ? scSentence(suggest.detail) || "" : "";
  }
  sc.suggestSignals.hidden = !have;
  if (!have) {
    sc.suggestSignals.replaceChildren();
    return;
  }
  const focused = scRestoreFocusId || (document.activeElement && document.activeElement.id);
  sc.suggestSignals.replaceChildren(...suggest.signals.map(scSuggestRow));
  if (focused && focused.startsWith("sc-suggest-")) {
    const again = document.getElementById(focused);
    if (again) again.focus();
  }
}

/** One switch, no card either way (set_second_card_suggest, held on a stale
 * link by the Rust side like every other change sent to the PC). */
async function scSuggestToggle(input) {
  const signal = input.dataset.signal;
  const turnOn = input.checked;
  if (scBusy) {
    input.checked = !turnOn;
    return;
  }
  scBusy = true;
  // Before disabling blurs it: see `scRestoreFocusId`.
  scRestoreFocusId = input.id;
  input.disabled = true;
  try {
    await invoke("set_second_card_suggest", { signal, enabled: turnOn });
    report(sc.suggestStatus, turnOn ? "Atlas may now offer this on its own." :
      "Atlas will not offer this on its own.", "ok");
  } catch (error) {
    report(sc.suggestStatus, scProblemWords(error), "bad");
    announce(sc.suggestStatus.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  // Re-read, the same as every other switch here: the checkbox above shows
  // what the PC now reports, not just what was tapped (scCombinedToggle's
  // own pattern) - so a refusal puts it back without this function having
  // to know the old value.
  await loadSecondCard();
}

/**
 * The two choices of "Everyday chat runs on" (2026-10-05), as radio buttons:
 * leaving it to Ollama (the default, immediate) and pinning one card (one
 * approval card). Each card the machine reports gets its own radio, so the
 * choice names the real card rather than a slot.
 */
function scChatChoices(chat) {
  const chosen = typeof chat.chosen === "string" && chat.chosen ? chat.chosen : "";
  const cards = (Array.isArray(chat.cards) ? chat.cards : [])
    .filter((c) => c && typeof c.uuid === "string" && c.uuid);
  const rows = [];
  const row = (id, value, label, detail, checked) => {
    const wrap = scNode("label", "toggle");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "sc-chat-card";
    input.id = id;
    input.value = value;
    input.checked = checked;
    const text = scNode("span", "", label);
    text.append(scNode("span", "toggle-detail", detail));
    wrap.append(input, text);
    input.addEventListener("change", () => scChatChoose(input.value, label));
    rows.push(wrap);
  };
  row("sc-chat-leave", SC_CHAT_LEAVE, "Let Ollama decide",
    typeof chat.leave_words === "string" && chat.leave_words
      ? chat.leave_words : "Atlas does not pin a card, and Ollama picks one by itself.",
    !chosen);
  for (const card of cards) {
    const size = scGigabytes(card.total_mb);
    row(`sc-chat-pin-${card.index}`, card.uuid,
      `Always use the ${card.name}${size ? ` (${size})` : ""}`,
      "Pins everyday chat to this card. One approval card, because it changes where every "
      + `answer runs. ${card.display === true
        ? "A monitor is plugged into it." : "No monitor is plugged into it."}`,
      chosen === card.uuid);
  }
  // A pin whose card is no longer in this PC: the choice is still shown, so
  // the owner can see what is saved and put it back.
  if (chosen && !cards.some((c) => c.uuid === chosen)) {
    row("sc-chat-pin-missing", chosen,
      `Always use the card you pinned (${chat.chosen_name || chosen})`,
      "That card is not in this PC right now. Pinning it again will ask for a card that is.",
      true);
  }
  return rows;
}

/** One card's own entry under "Show the analysis". Every line is the
 *  backend's, read from the machine or quoted from the owner's own
 *  measurement - this only puts them on screen. */
function scAnalysisCard(card) {
  const item = scNode("div", "sc-analysis-card");
  const size = scGigabytes(card.total_mb);
  item.append(scNode("p", "sc-gpu-name",
    `${card.name || "A graphics card"}${size ? ` (${size})` : ""}`));
  const list = scNode("ul", "sc-analysis-facts");
  for (const line of (Array.isArray(card.facts) ? card.facts : [])) {
    list.append(scNode("li", "", String(line)));
  }
  for (const line of (Array.isArray(card.measured) ? card.measured : [])) {
    list.append(scNode("li", "sc-measured", String(line)));
  }
  item.append(list);
  return item;
}

/** Paint the whole "Everyday chat runs on" subsection, or hide it on a
 *  backend that does not send `chat_card` yet. */
function scPaintChat(status) {
  const chat = status.chat_card;
  const have = chat && typeof chat === "object" && Array.isArray(chat.cards);
  if (sc.choices) {
    sc.choices.hidden = !have;
    if (have) sc.choices.replaceChildren(...scChatChoices(chat));
    else sc.choices.replaceChildren();
  }
  if (sc.analysisToggle) sc.analysisToggle.hidden = !have;
  if (sc.analysis) sc.analysis.hidden = !have || sc.analysisOpen !== true;
  if (sc.analysisCards) {
    sc.analysisCards.replaceChildren(...(have
      ? chat.cards.map(scAnalysisCard) : []));
  }
  if (sc.analysisSuggestion) {
    const words = have && chat.suggestion && typeof chat.suggestion.words === "string"
      ? chat.suggestion.words : "";
    sc.analysisSuggestion.textContent = words;
    sc.analysisSuggestion.hidden = !words;
  }
  if (!have) return;

  const chosen = typeof chat.chosen === "string" && chat.chosen ? chat.chosen : "";
  // Where the model really is - the backend's own reading, never a guess.
  if (sc.where) {
    sc.where.textContent = chat.where && typeof chat.where.words === "string"
      ? chat.where.words
      : "Atlas could not read where the model is right now.";
    sc.where.dataset.tone = chat.where && chat.where.card ? "ok" : "";
  }
  // A pin Atlas remembers that Ollama is not actually using must never look
  // done: the backend's own sentence says so when it is not.
  const problem = typeof chat.problem === "string" ? chat.problem.trim() : "";
  if (sc.pinProblem) sc.pinProblem.hidden = !problem;
  if (sc.pinProblemWords) sc.pinProblemWords.textContent = problem;
  const command = typeof chat.pin_command === "string" ? chat.pin_command.trim() : "";
  sc.pin.hidden = !command;
  sc.pinCommand.value = command;
}

/** One of the two choices was picked. Going back to "Let Ollama decide" is
 *  immediate and needs no card; pinning a card raises one approval card. */
async function scChatChoose(value, label) {
  if (scBusy) {
    await loadSecondCard();
    return;
  }
  scBusy = true;
  scRestoreFocusId = value === SC_CHAT_LEAVE ? "sc-chat-leave" : null;
  if (sc.choices) {
    for (const input of sc.choices.querySelectorAll("input")) input.disabled = true;
  }
  const pinning = value !== SC_CHAT_LEAVE;
  report(sc.status, pinning ? `Asking to pin everyday chat to the ${label.replace(/^Always use the /, "")}…`
    : "Going back to leaving it to Ollama…");
  try {
    if (pinning) {
      const out = await invoke("set_chat_card", { action: "pin", card: value });
      if (out && out.pending === true) {
        report(sc.status, SC_WAITING, "ok");
        announce(SC_WAITING);
      } else if (out && typeof out.message === "string" && out.message) {
        report(sc.status, out.message, "ok");
      } else {
        report(sc.status, "Pinned. Quit Ollama and start it again for it to take effect.", "ok");
      }
    } else {
      const out = await invoke("set_chat_card", { action: "leave" });
      report(sc.status, (out && typeof out.words === "string" && out.words)
        || "Atlas leaves the choice to Ollama again.", "ok");
    }
  } catch (error) {
    report(sc.status, scProblemWords(error), "bad");
    announce(sc.status.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  await loadSecondCard();
}

function scShowProblem(words) {
  scLast = null;
  sc.body.hidden = true;
  sc.state.hidden = false;
  sc.state.dataset.tone = "bad";
  sc.state.textContent = words;
  scStopPoll();
  // One-shot, the same as scPaint's own consumption of it (Opus 5.5
  // re-check, 2026-09-27): a toggle sets this just before its re-read, and
  // if that re-read lands here instead of in scPaint, leaving it set means
  // the NEXT successful repaint - a poll, an approval signal, the window
  // coming back into view - yanks keyboard focus back to that switch from
  // wherever the owner is by then.
  scRestoreFocusId = null;
}

/* ── The owner's own choice (2026-10-05) ───────────────────────────────────
   One decision between the two ways two graphics cards can be used, instead
   of leaving the owner to work it out from the switches below: "One model
   across both cards" (the split) or "Two models at once, one on each card".

   BOTH CHOICES *ARE* THE SWITCHES BELOW - the split is the "combined" switch
   - and the backend DERIVES the choice from them
   (jarvis_second_card.current_mode), so nothing here has to keep two things
   in step: this reads `status.mode` and writes the "combined" switch through
   the SAME set_second_card command the switch below already uses. That is
   also why no new Rust command was needed.

   Every word comes from the backend (`status.mode`, built by
   mode_status). An older backend with no `mode` hides this whole block,
   exactly the way a missing `suggest` hides its own.                        */

/** What picking `id` sends to the "combined" switch: the split is it, on. */
function scModeWanted(id) {
  return id === "split";
}

function scModeRow(option, pending) {
  const row = scNode("div", "sc-switch");
  row.dataset.id = option.id;
  // The split IS the "combined" switch, so its card waiting is read from the
  // same `pending` list the switch's own row reads. The backend derives its
  // own `option.pending` from exactly that list, so the two always agree -
  // reading it here too means the choice cannot show a stale waiting state.
  const waiting = Boolean(option.pending || (scModeWanted(option.id) && pending.has("combined")));
  row.dataset.state = waiting ? "waiting" : option.selected ? "on" : "off";

  const label = scNode("label", "toggle");
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "sc-mode";
  input.id = `sc-mode-${option.id}`;
  input.checked = Boolean(option.selected);
  // A choice already made is not a choice any more, one whose card is waiting
  // must not be asked for twice, and one that cannot be made right now says
  // why in the line under it.
  input.disabled = Boolean(waiting || option.selected || option.available !== true);
  const text = scNode("span", "", option.name || option.id);
  text.append(scNode("span", "toggle-detail", option.detail || ""));
  label.append(input, text);
  row.append(label);

  const lines = scNode("div", "sc-lines");
  const describedBy = [];
  const addLine = (className, words) => {
    if (!words) return;
    const line = scNode("p", className, words);
    line.id = `sc-mode-${option.id}-${className.split(" ").pop()}`;
    describedBy.push(line.id);
    lines.append(line);
  };
  // Why it cannot be picked right now, then its card waiting, then what is
  // still missing before it is really running - each the backend's own words.
  addLine("sc-held", option.blocked);
  addLine("sc-held sc-waiting", waiting ? SC_WAITING : "");
  addLine("sc-why", option.hint);
  if (describedBy.length) input.setAttribute("aria-describedby", describedBy.join(" "));
  row.append(lines);

  input.addEventListener("change", () => scModePick(option.id, input));
  return row;
}

/** One request, through the command the "combined" switch already uses. */
async function scModePick(id, input) {
  if (scBusy) {
    input.checked = !input.checked;
    return;
  }
  scBusy = true;
  // Before disabling blurs it: see `scRestoreFocusId`.
  scRestoreFocusId = input.id;
  input.disabled = true;
  const wanted = scModeWanted(id);
  report(sc.modeStatus, wanted
    ? "Asking to use one model across both cards…"
    : "Switching back to two models, one on each card…");
  try {
    const out = await invoke("set_second_card", { feature: "combined", enabled: wanted });
    if (wanted && out && out.pending === true) {
      report(sc.modeStatus, SC_WAITING, "ok");
      announce(SC_WAITING);
    } else if (out && typeof out.message === "string" && out.message) {
      report(sc.modeStatus, out.message, "ok");
    } else {
      report(sc.modeStatus, wanted ? "Done." : "Switched back. The switches below say what is on.",
        "ok");
    }
  } catch (error) {
    report(sc.modeStatus, scProblemWords(error), "bad");
    announce(sc.modeStatus.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  // The choice shows what Atlas says, never what was clicked.
  await loadSecondCard();
}

function scModePaint(status) {
  if (!sc.modeSection) return;
  const mode = status && status.mode;
  if (!mode || !Array.isArray(mode.options) || !mode.options.length) {
    // An older backend, or an answer that cannot be read: nothing is drawn,
    // rather than an empty box that looks like a broken setting.
    sc.modeSection.hidden = true;
    return;
  }
  sc.modeSection.hidden = false;
  sc.modeTitle.textContent = mode.title || "How should Atlas use your two graphics cards?";
  sc.modeNote.textContent = typeof mode.note === "string" ? mode.note : "";
  const conflict = typeof mode.conflict_why === "string" ? mode.conflict_why.trim() : "";
  sc.modeConflict.hidden = !conflict;
  sc.modeConflict.textContent = conflict;
  const focused = scRestoreFocusId || (document.activeElement && document.activeElement.id);
  const pending = new Set(Array.isArray(status.pending) ? status.pending : []);
  sc.modeOptions.replaceChildren(...mode.options.map((o) => scModeRow(o, pending)));
  if (focused && focused.startsWith("sc-mode-") && document.getElementById(focused)) {
    document.getElementById(focused).focus();
  }
}

function scPaint(status) {
  const previous = scLast;
  scLast = status;
  const detected = status.detected || {};
  const features = status.features.filter((f) => f && typeof f.id === "string");
  const pending = new Set(Array.isArray(status.pending) ? status.pending : []);

  sc.state.hidden = true;
  delete sc.state.dataset.tone;
  sc.body.hidden = false;

  // What was found, in the backend's own words.
  sc.found.textContent = scSentence(detected.why) || "Atlas did not say what it found.";
  const cards = Array.isArray(detected.cards) ? detected.cards : [];
  sc.cards.replaceChildren(...cards.map(scCardItem));
  sc.cards.hidden = !cards.length;

  sc.blocked.hidden = detected.capable === true;
  sc.blocked.textContent = detected.capable === true ? ""
    : `Nothing here can be turned on until Atlas finds a capable second graphics card ` +
      `(an RTX 20 series or newer, with 8 GB or more): ${scClause(detected.why)} ` +
      "The switches are shown so you can see what is coming.";

  const names = {
    byId: Object.fromEntries(features.map((f) => [f.id, String(f.name || f.id)])),
    enabled: new Set(features.filter((f) => f.enabled === true).map((f) => f.id)),
  };
  const rows = [scMasterSwitch(status)].concat(features.map((f) => ({
    ...f, enabled: f.enabled === true, pending: pending.has(f.id),
    needs: Array.isArray(f.needs) ? f.needs : [],
  })));
  // Keep the keyboard where it was across a repaint.
  const focused = scRestoreFocusId || (document.activeElement && document.activeElement.id);
  sc.switches.replaceChildren(...rows.map((sw) => scSwitchRow(sw, status, names)));
  if (focused && focused.startsWith("sc-switch-")) {
    const again = document.getElementById(focused);
    if (again) again.focus();
  }

  // "One bigger model on both cards": its own row, its own toggle.
  if (sc.combined) {
    const focusedCombined = scRestoreFocusId || (document.activeElement && document.activeElement.id);
    sc.combined.replaceChildren(scCombinedRow(status));
    if (focusedCombined === "sc-switch-combined") {
      const again = document.getElementById("sc-switch-combined");
      if (again) again.focus();
    }
  }

  // A third graphics card (2026-09-28): shown only once one is capable, or
  // something is still assigned to it (an old choice, kept, even if the
  // card is gone for the moment).
  if (sc.thirdSection) scThirdRow(status, names);

  // "When to suggest the bigger model": its own subsection, no card either way.
  scPaintSuggest(status);
  // The owner's own choice between the two ways the cards can be used
  // (2026-10-05): the front door to the switches below, drawn from the
  // backend's own words. Before the one-shot focus marker is cleared, so its
  // own block gets the same keyboard-restore as the switches.
  scModePaint(status);

  // "Everyday chat runs on" (2026-10-05): the two choices, where the model
  // really is, and the analysis behind the choice. Hides itself on a backend
  // that does not send `chat_card` yet. Both blocks read the backend's own
  // words and touch disjoint elements, so the two orderings agree; this one
  // is last because its section sits below the switches in settings.html.
  scPaintChat(status);
  // One-shot: consumed by whichever block above matched it.
  scRestoreFocusId = null;

  // The second Ollama.
  const lane = status.lane || {};
  const laneWord = SC_LANE[lane.state] || "Unknown";
  sc.lane.textContent = `${laneWord}. ${scSentence(lane.why)}`.trim();
  sc.lane.dataset.tone = lane.state === "running" ? "ok" : lane.state === "failed" ? "bad" : "";

  // Everyday Ollama pinned to the main card.
  sc.pinned.textContent = scSentence(status.pin_note) ||
    "Atlas could not tell whether your everyday Ollama is kept on the main card.";
  sc.pinned.dataset.tone = status.main_ollama_pinned === true ? "ok"
    : status.main_ollama_pinned === false ? "warn" : "";
  const command = typeof status.pin_command === "string" ? status.pin_command.trim() : "";
  sc.pin.hidden = !command;
  sc.pinCommand.value = command;

  // How each card that was waiting ended.
  if (previous) {
    for (const id of scWaiting) {
      if (pending.has(id)) continue;
      const combined = status.combined || {};
      const third = status.third || {};
      const name = id === "master" ? SC_MASTER.name
        : id === "combined" ? (combined.name || "One bigger model on both cards")
        : id === "third" ? (third.assigned ? `"${names.byId[third.assigned] || third.assigned}" on the third card`
                            : "the third card")
        : names.byId[id] || id;
      const on = id === "master" ? status.enabled === true
        : id === "combined" ? combined.enabled === true
        : id === "third" ? Boolean(third.assigned)
        : names.enabled.has(id);
      report(sc.status, cardEndedWords(name, on, cardLast(status, id, scWaitingSince.get(id))),
        on ? "ok" : null);
      announce(sc.status.textContent);
    }
  }
  for (const id of [...scWaitingSince.keys()]) if (!pending.has(id)) scWaitingSince.delete(id);
  for (const id of pending) if (!scWaitingSince.has(id)) scWaitingSince.set(id, Date.now() / 1000);
  scWaiting = pending;
  if (pending.size) scStartPoll();
  else scStopPoll();
}

async function loadSecondCard() {
  if (!IS_TAURI || !sc.card) return;
  const seq = ++scReadSeq;
  let answer;
  try {
    answer = await invoke("get_second_card");
  } catch (error) {
    if (seq !== scReadSeq) return;
    scShowProblem(`Atlas could not be asked about your graphics cards. ${scProblemWords(error)}`);
    return;
  }
  if (seq !== scReadSeq) return;
  if (answer && answer.available === false) {
    scShowProblem(typeof answer.why === "string" && answer.why ? answer.why : SC_UPDATE);
    return;
  }
  if (!answer || typeof answer !== "object" || !answer.detected || !Array.isArray(answer.features)) {
    scShowProblem(`Atlas's answer about your graphics cards could not be read. ${SC_UPDATE}`);
    return;
  }
  scPaint(answer);
}

function scStartPoll() {
  if (!scPollUntil) scPollUntil = Date.now() + SC_POLL_FOR_MS;
  clearTimeout(scPollTimer);
  scPollTimer = null;
  // Gently, and not forever: after ten minutes a card nobody has answered is
  // left to the approval-queue signal and to the window coming back into view.
  if (Date.now() > scPollUntil) return;
  scPollTimer = setTimeout(() => {
    scPollTimer = null;
    // Not while the window is hidden; coming back into view re-reads.
    if (!document.hidden) loadSecondCard();
  }, SC_POLL_MS);
}

function scStopPoll() {
  clearTimeout(scPollTimer);
  scPollTimer = null;
  scPollUntil = 0;
}

/** One switch, one request. ON raises a card and nothing more. */
async function scToggle(sw, input) {
  const turnOn = input.checked;
  if (scBusy) {
    input.checked = !turnOn;
    return;
  }
  scBusy = true;
  // Before disabling blurs it: see `scRestoreFocusId`.
  scRestoreFocusId = input.id;
  input.disabled = true;
  report(sc.status, turnOn ? `Asking to turn on "${sw.name}"…` : `Turning off "${sw.name}"…`);
  try {
    const out = await invoke("set_second_card", { feature: sw.id, enabled: turnOn });
    if (turnOn && out && out.pending === true) {
      report(sc.status, SC_WAITING, "ok");
      announce(`"${sw.name}": ${SC_WAITING}`);
    } else if (out && typeof out.message === "string" && out.message) {
      report(sc.status, out.message, "ok");
    } else {
      report(sc.status, turnOn ? `"${sw.name}" is on.` : `"${sw.name}" is off.`, "ok");
    }
  } catch (error) {
    report(sc.status, scProblemWords(error), "bad");
    announce(sc.status.textContent, "assertive");
  } finally {
    scBusy = false;
  }
  // The switch shows what Atlas says, never what was clicked: ON stays off
  // until the card is approved.
  await loadSecondCard();
}

if (sc.pinCopy) {
  sc.pinCopy.addEventListener("click", async () => {
    sc.pinCommand.select();
    let copied = false;
    try {
      await navigator.clipboard.writeText(sc.pinCommand.value);
      copied = true;
    } catch {
      try { copied = document.execCommand("copy"); } catch { copied = false; }
    }
    report(sc.pinStatus, copied ? "Copied. Paste it into PowerShell and press Enter." : "Select it and press Ctrl+C.",
      copied ? "ok" : null);
  });
}

// "Show the analysis" (2026-10-05): the owner's own look at what Atlas
// knows about each card before choosing one. Nothing here is measured by
// this page: every line comes from the backend's `chat_card.cards`.
if (sc.analysisToggle) {
  sc.analysisToggle.addEventListener("click", () => {
    scAnalysisOpen = !scAnalysisOpen;
    sc.analysisToggle.setAttribute("aria-expanded", scAnalysisOpen ? "true" : "false");
    sc.analysisToggle.textContent = scAnalysisOpen ? "Hide the analysis" : "Show the analysis";
    if (sc.analysis) sc.analysis.hidden = !scAnalysisOpen;
  });
}

// The approval-decided signal: the queue changes when a card is answered
// (or expires). Only worth a read while one of these cards is waiting.
onQueue(() => {
  if (scWaiting.size) loadSecondCard();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) loadSecondCard();
});
loadSecondCard();

/* ==========================================================================
   Big model (slow)
   --------------------------------------------------------------------------
   colibri, a separate program, runs a model far bigger than a graphics card
   holds, on the processor and the SSD, for background jobs only: the wiki
   builder and deep questions - never chat, voice or approvals
   (docs/BIG-MODEL.md). Read from `get_big_model` (GET /api/big-model, the
   backend's jarvis_big_model.status() - its real shape is
   tests/fixtures/big-model-cases.json), written one switch at a time with
   `set_big_model`.

   The same shape as the second graphics card above, on purpose: every
   switch is OFF until the owner turns it on, and none can be turned on until
   the backend says everything was found (`detected.capable`). Turning one ON
   approves nothing - the backend raises ONE approval card and answers
   `pending: true`, and the switch stays off until the owner says yes on that
   card. So this re-reads when the approval queue changes, when the window
   comes back into view, and gently every few seconds while a card waits (or
   while colibri is loading, which takes minutes). Turning OFF is immediate.

   Every sentence about what was found comes from the backend (`why`,
   `note`, `key_where`, `unverified`); nothing here guesses. The key colibri
   is started with never reaches this page - only where it is kept.
   ========================================================================== */

const bm = {
  card: $("big-model"),
  state: $("bm-state"),
  body: $("bm-body"),
  found: $("bm-found"),
  parts: $("bm-parts"),
  models: $("bm-models"),
  blocked: $("bm-blocked"),
  switches: $("bm-switches"),
  status: $("bm-status"),
  engine: $("bm-engine"),
  address: $("bm-address"),
  cuda: $("bm-cuda"),
  key: $("bm-key"),
  measured: $("bm-measured"),
  unverified: $("bm-unverified"),
};

const BM_UPDATE =
  "This PC's Atlas does not have the big model part yet. Update the backend by running apply-patches.ps1, then open this again.";
/** The main switch has no row in `switches`; these are its words. */
const BM_MASTER = {
  id: "master",
  name: "Use the big model",
  what: "The main switch. Neither job below can be turned on until this one is on.",
};
const BM_ENGINE = { off: "Off", loading: "Loading", ready: "Ready", failed: "Failed" };
const BM_KIND = { medium: "medium model", giant: "giant model" };
/** Said even when the backend's own sentence is missing - the owner's rule. */
const BM_UNVERIFIED =
  "None of colibri's speed claims have been checked on this PC. The numbers here, from your own jobs, are the first real ones.";

let bmReadSeq = 0;
let bmBusy = false;
let bmPollTimer = null;
/** When the gentle re-reading stops; 0 while nothing is waiting. */
let bmPollUntil = 0;
/** Switches with a card waiting at the last read, to say how each ended. */
let bmWaiting = new Set();
/** When this page first saw each of those cards waiting, in seconds. */
const bmWaitingSince = new Map();
let bmPainted = false;

/** `scSentence`, except that colibri keeps its own lower-case name. */
function bmSentence(text) {
  return /^\s*colibri\b/.test(String(text || "")) ? scClause(text) : scSentence(text);
}

/** A number of gigabytes as the owner reads it: "3,100 GB", "25.3 GB". */
function bmGb(value) {
  const n = Number(value);
  if (value === null || value === undefined || !Number.isFinite(n)) return "";
  return `${n.toLocaleString("en-US", { maximumFractionDigits: 1 })} GB`;
}

function bmSeconds(value) {
  const s = Math.round(Number(value));
  if (!Number.isFinite(s) || s < 0) return "";
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min ${s % 60} s`;
  return `${Math.floor(s / 3600)} h ${Math.round((s % 3600) / 60)} min`;
}

/** One entry in a list: a name, and lines under it. */
function bmItem(name, lines, { tone, state } = {}) {
  const item = scNode("li", "sc-gpu");
  if (state) item.dataset.state = state;
  item.append(scNode("span", "sc-gpu-name", name));
  for (const line of lines) {
    if (!line) continue;
    const text = typeof line === "string" ? line : line.text;
    const node = scNode("span", "sc-gpu-role", text);
    if (typeof line === "object" && line.warn) node.classList.add("bm-warn");
    item.append(node);
  }
  if (tone) item.dataset.tone = tone;
  return item;
}

function bmParts(detected) {
  const colibri = detected.colibri || {};
  const python = detected.python || {};
  const ram = detected.ram || {};
  // Python is looked for only once colibri is found; the backend says "not
  // checked" then, which is not the same as missing.
  const found = (thing) => (thing.found === true ? "found"
    : /^\s*not checked/i.test(String(thing.why || "")) ? "not checked yet" : "not found");
  const memory = [bmGb(ram.total_gb) && `${bmGb(ram.total_gb)} in total`,
    bmGb(ram.available_gb) && `${bmGb(ram.available_gb)} free right now`].filter(Boolean);
  return [
    bmItem(`colibri: ${found(colibri)}`, [bmSentence(colibri.why)],
      { state: colibri.found === true ? "ok" : "missing" }),
    bmItem(`Python 3: ${found(python)}`, [bmSentence(python.why)],
      { state: python.found === true ? "ok" : "missing" }),
    bmItem("Memory", [memory.length ? `${memory.join(", ")}.` : "Atlas could not read this PC's memory."]),
  ];
}

function bmModelItem(model) {
  const kind = BM_KIND[model.kind] || "model";
  const drive = String(model.drive || "").trim();
  const type = model.drive_type && model.drive_type !== "unknown" ? model.drive_type : "drive type unknown";
  const free = bmGb(model.free_gb);
  const lines = [
    model.dir ? `Folder: ${model.dir}` : "",
    drive ? `On ${drive} (${type}), ${free ? `${free} free` : "free space unknown"}.` : "",
    bmGb(model.need_gb) ? `Needs about ${bmGb(model.need_gb)} of free memory to run.` : "",
    bmSentence(model.why),
    model.note ? { text: bmSentence(model.note), warn: true } : "",
  ];
  return bmItem(`${model.name || model.id || "A model"} (${kind})`, lines,
    { state: model.usable === true ? "ok" : "missing" });
}

/**
 * Whether a switch may be changed now, and if not, why - in words. Only
 * turning ON is ever held back: a switch that is on can always be turned off.
 */
function bmHeld(sw, status) {
  if (sw.pending) return SC_WAITING;
  if (sw.enabled) return "";
  const detected = status.detected || {};
  if (detected.capable !== true) {
    return `Can't be turned on yet: ${scClause(detected.why) || "Atlas has not found everything the big model needs."}`;
  }
  if (sw.id !== "master" && status.enabled !== true) return `Turn on "${BM_MASTER.name}" first.`;
  return "";
}

function bmMasterSwitch(status) {
  const detected = status.detected || {};
  let why = "Off.";
  if (status.enabled && status.active) why = "On.";
  else if (status.enabled) {
    why = `On, but it cannot run: ${scClause(detected.why) || "something it needs is missing."} Your choice is kept.`;
  }
  return { ...BM_MASTER, enabled: status.enabled === true,
    pending: (status.pending || []).includes("master"), why };
}

function bmSwitchRow(sw, status) {
  const row = scNode("div", "sc-switch");
  row.dataset.id = sw.id;
  row.dataset.state = sw.pending ? "waiting" : sw.enabled ? "on" : "off";

  const label = scNode("label", "toggle");
  const input = document.createElement("input");
  input.type = "checkbox";
  input.id = `bm-switch-${sw.id}`;
  input.checked = Boolean(sw.enabled);
  const held = bmHeld(sw, status);
  input.disabled = Boolean(held);
  const text = scNode("span", "", sw.name);
  text.append(scNode("span", "toggle-detail", sw.what || ""));
  label.append(input, text);
  row.append(label);

  const lines = scNode("div", "sc-lines");
  const describedBy = [];
  const addLine = (className, words) => {
    if (!words) return;
    const line = scNode("p", className, words);
    line.id = `bm-${sw.id}-${className.split(" ").pop()}`;
    describedBy.push(line.id);
    lines.append(line);
  };
  addLine("sc-why", bmSentence(sw.why));
  const capable = (status.detected || {}).capable === true;
  if (sw.pending) addLine("sc-held sc-waiting", SC_WAITING);
  // With nothing found, the one line above the switches says why for all of
  // them. Nor twice when the backend's own line already says it ("Off. Turn
  // on the big model itself first.").
  else if (held && capable && !/\bfirst\b/i.test(String(sw.why || ""))) addLine("sc-held", held);
  if (held && !capable) describedBy.push("bm-blocked");
  if (sw.id !== "master") {
    const model = String(sw.model_name || sw.model || "").trim();
    addLine("sc-model", model ? `Model: ${model}.` : "No model is chosen for this job yet.");
  }
  if (describedBy.length) input.setAttribute("aria-describedby", describedBy.join(" "));
  row.append(lines);

  input.addEventListener("change", () => bmToggle(sw, input));
  return row;
}

function bmMeasuredItem(sw, m, names) {
  if (!m || typeof m !== "object") return bmItem(sw.name, ["Not measured on this PC yet."], { state: "none" });
  const model = names[m.model] || m.model || "the big model";
  const when = Number(m.at) > 0
    ? new Date(Number(m.at) * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })
    : "";
  const lines = [
    `${m.words_per_s} words a second (${m.tokens_per_s} tokens a second).`,
    `${m.tokens} tokens in ${bmSeconds(m.seconds)}, by ${model}${when ? `, ${when}` : ""}.`,
  ];
  return bmItem(sw.name, lines, { state: "measured" });
}

function bmShowProblem(words) {
  bm.body.hidden = true;
  bm.state.hidden = false;
  bm.state.dataset.tone = "bad";
  bm.state.textContent = words;
  bmPainted = false;
  bmStopPoll();
}

function bmPaint(status) {
  const detected = status.detected || {};
  const jobs = status.switches.filter((s) => s && typeof s.id === "string");
  const pending = new Set(Array.isArray(status.pending) ? status.pending : []);
  const models = Array.isArray(detected.models) ? detected.models : [];
  const names = Object.fromEntries(models.map((m) => [m.id, String(m.name || m.id)]));

  bm.state.hidden = true;
  delete bm.state.dataset.tone;
  bm.body.hidden = false;

  bm.found.textContent = bmSentence(detected.why) || "Atlas did not say what it found.";
  bm.parts.replaceChildren(...bmParts(detected));
  bm.models.replaceChildren(...(models.length ? models.map(bmModelItem)
    : [bmItem("No models set up", ["Add them to jarvis-framework.toml, [big_model] - docs/BIG-MODEL.md, step 3, says how."])]));

  bm.blocked.hidden = detected.capable === true;
  bm.blocked.textContent = detected.capable === true ? ""
    : `Nothing here can be turned on until Atlas finds colibri, Python 3, a model and enough ` +
      `memory and disk: ${scClause(detected.why)} The switches are shown so you can see what is there.`;

  const rows = [bmMasterSwitch(status)].concat(jobs.map((s) => ({
    ...s, enabled: s.enabled === true, pending: pending.has(s.id) })));
  const focused = document.activeElement && document.activeElement.id;
  bm.switches.replaceChildren(...rows.map((sw) => bmSwitchRow(sw, status)));
  if (focused && focused.startsWith("bm-switch-")) {
    const again = document.getElementById(focused);
    if (again) again.focus();
  }

  const engine = status.engine || {};
  bm.engine.textContent = `${BM_ENGINE[engine.state] || "Unknown"}. ${bmSentence(engine.why)}`.trim() +
    (engine.busy === true ? " It is working on a job right now." : "");
  bm.engine.dataset.tone = engine.state === "ready" ? "ok" : engine.state === "failed" ? "bad" : "";
  const idle = Number(engine.idle_minutes);
  bm.address.textContent = [
    engine.listens_on ? `Listens on ${engine.listens_on} - this computer only.` : "",
    Number.isFinite(idle) && idle > 0 ? `Stops ${idle} minute${idle === 1 ? "" : "s"} after its last job.` : "",
  ].filter(Boolean).join(" ");
  bm.address.hidden = !bm.address.textContent;

  const cuda = status.cuda || {};
  bm.cuda.textContent = bmSentence(cuda.why) || "Atlas did not say whether a graphics card is used.";
  bm.cuda.dataset.tone = cuda.setting === "on" && cuda.usable === false ? "bad" : "";

  const where = String(status.key_where || "").trim();
  const lead = { "not-made-yet": "Not made yet. It is ", "credential-manager": "Kept in ",
    "this-run-only": "Kept for this run only: " }[status.key_kept] || "Where it is kept: ";
  bm.key.textContent = where
    ? `${lead}${scClause(where)} The key itself is never shown here, and only colibri on this PC is given it.`
    : "Atlas did not say where the key is kept.";

  const measured = status.measured && typeof status.measured === "object" ? status.measured : {};
  bm.measured.replaceChildren(...jobs.map((sw) => bmMeasuredItem(sw, measured[sw.id], names)));
  bm.unverified.textContent = String(status.unverified || "").trim() || BM_UNVERIFIED;

  // How each card that was waiting ended.
  if (bmPainted) {
    const byId = Object.fromEntries(jobs.map((s) => [s.id, s]));
    for (const id of bmWaiting) {
      if (pending.has(id)) continue;
      const name = id === "master" ? BM_MASTER.name : (byId[id] && byId[id].name) || id;
      const on = id === "master" ? status.enabled === true : Boolean(byId[id] && byId[id].enabled);
      report(bm.status, cardEndedWords(name, on, cardLast(status, id, bmWaitingSince.get(id))),
        on ? "ok" : null);
      announce(bm.status.textContent);
    }
  }
  bmPainted = true;
  for (const id of [...bmWaitingSince.keys()]) if (!pending.has(id)) bmWaitingSince.delete(id);
  for (const id of pending) if (!bmWaitingSince.has(id)) bmWaitingSince.set(id, Date.now() / 1000);
  bmWaiting = pending;
  if (pending.size || engine.state === "loading") bmStartPoll();
  else bmStopPoll();
}

async function loadBigModel() {
  if (!IS_TAURI || !bm.card) return;
  const seq = ++bmReadSeq;
  let answer;
  try {
    answer = await invoke("get_big_model");
  } catch (error) {
    if (seq !== bmReadSeq) return;
    bmShowProblem(`Atlas could not be asked about the big model. ${scProblemWords(error)}`);
    return;
  }
  if (seq !== bmReadSeq) return;
  if (answer && answer.available === false) {
    bmShowProblem(typeof answer.why === "string" && answer.why ? answer.why : BM_UPDATE);
    return;
  }
  if (!answer || typeof answer !== "object" || !answer.detected || !Array.isArray(answer.switches)) {
    bmShowProblem(`Atlas's answer about the big model could not be read. ${BM_UPDATE}`);
    return;
  }
  bmPaint(answer);
}

function bmStartPoll() {
  if (!bmPollUntil) bmPollUntil = Date.now() + SC_POLL_FOR_MS;
  clearTimeout(bmPollTimer);
  bmPollTimer = null;
  if (Date.now() > bmPollUntil) return;
  bmPollTimer = setTimeout(() => {
    bmPollTimer = null;
    if (!document.hidden) loadBigModel();
  }, SC_POLL_MS);
}

function bmStopPoll() {
  clearTimeout(bmPollTimer);
  bmPollTimer = null;
  bmPollUntil = 0;
}

/** One switch, one request. ON raises a card and nothing more. */
async function bmToggle(sw, input) {
  const turnOn = input.checked;
  if (bmBusy) {
    input.checked = !turnOn;
    return;
  }
  bmBusy = true;
  input.disabled = true;
  report(bm.status, turnOn ? `Asking to turn on "${sw.name}"…` : `Turning off "${sw.name}"…`);
  try {
    const out = await invoke("set_big_model", { switch: sw.id, enabled: turnOn });
    if (turnOn && out && out.pending === true) {
      report(bm.status, SC_WAITING, "ok");
      announce(`"${sw.name}": ${SC_WAITING}`);
    } else if (out && typeof out.message === "string" && out.message) {
      report(bm.status, out.message, "ok");
    } else {
      report(bm.status, turnOn ? `"${sw.name}" is on.` : `"${sw.name}" is off.`, "ok");
    }
  } catch (error) {
    report(bm.status, scProblemWords(error), "bad");
    announce(bm.status.textContent, "assertive");
  } finally {
    bmBusy = false;
  }
  // The switch shows what Atlas says, never what was clicked.
  await loadBigModel();
}

onQueue(() => {
  if (bmWaiting.size) loadBigModel();
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) loadBigModel();
});
loadBigModel();

/* ==========================================================================
   Voice
   --------------------------------------------------------------------------
   What the PC says about listening to the owner: `get_voice_status` (GET
   /api/voice/status, jarvis_speech.status() - its real shape is
   tests/fixtures/voice-status-cases.json). The same facts the phone shows on
   Platform checks under "Your voice" and the wake word, in the phone's words
   where it has them (voice-settings.js). Training this PC's microphone, how
   strict the check is, private answers, the guided test and custom voices
   are drawn by voice-panel.js from the same status (and, for the voices,
   GET /api/voice/voices).

   The one thing it changes is the PC's "hey Atlas" switch (`set_wake_word`,
   POST /api/voice/wake), as the phone's wake-word card does. Turning it OFF
   is immediate, is never held, and stops this PC's own listening too.
   Turning it ON approves nothing: the server raises ONE approval card, and
   the Rust holds the request while the event stream is stale. The switch
   shows what Atlas last said, never what was clicked.

   Re-read when the window comes back into view, when the approval queue
   changes while a voice card waits (there is no event for the decision), and
   on the `voice` doorbell.
   ========================================================================== */

const vc = {
  card: $("voice"),
  state: $("voice-state"),
  body: $("voice-body"),
  summary: $("voice-summary"),
  prints: $("voice-prints"),
  check: $("voice-check"),
  last: $("voice-last"),
  talk: $("voice-talk"),
  untrained: $("voice-untrained"),
  untrainedNote: $("voice-untrained-note"),
  wake: $("voice-wake"),
  verifier: $("voice-verifier"),
  stopWord: $("voice-stop-word"),
  turn: $("voice-turn"),
  vad: $("voice-vad"),
  wakeOff: $("voice-wake-off"),
  wakeOn: $("voice-wake-on"),
  wakeOnNote: $("voice-wake-on-note"),
  wakeStatus: $("voice-wake-status"),
  wakeTitle: $("voice-wake-title"),
};

const VC_UPDATE =
  "This PC's Atlas does not report its voice settings yet. Update the backend by running apply-patches.ps1, then open this again.";

let vcReadSeq = 0;
let vcBusy = false;
/** The phrase the PC last reported, for the switch's own on/off line. It is
 *  the PC's (`wake.title` / `wake.phrase`), never a fixed word, and reads as
 *  the shipped phrase only before the first answer (2026-11-25). */
let vcPhrase = phraseOf(null);
/** A voice card (the wake word's, or a training) was waiting at the last read. */
let vcWaiting = false;

/** A `{text, tone}` line, or hidden when there is nothing to say. */
function vcLine(node, line) {
  if (!node) return;
  const text = line && typeof line === "object" ? line.text : line;
  node.hidden = !text;
  node.textContent = text || "";
  const tone = line && typeof line === "object" ? line.tone : "";
  if (tone) node.dataset.tone = tone;
  else delete node.dataset.tone;
}

function vcShowProblem(words) {
  vc.body.hidden = true;
  vc.state.hidden = false;
  vc.state.dataset.tone = "bad";
  vc.state.textContent = words;
  vcWaiting = false;
  // Nothing to switch when Atlas could not say what is on.
  vc.wakeOff.hidden = true;
  vc.wakeOn.hidden = true;
  vc.wakeOnNote.hidden = true;
}

function vcPrintItem(line) {
  const item = scNode("li", "sc-gpu");
  item.dataset.mic = line.id;
  if (line.tone) item.dataset.tone = line.tone;
  item.append(scNode("span", "sc-gpu-name", line.name));
  item.append(scNode("span", "sc-gpu-role", line.text.charAt(0).toUpperCase() + line.text.slice(1)));
  return item;
}

function vcPaint(status) {
  vc.state.hidden = true;
  delete vc.state.dataset.tone;
  vc.body.hidden = false;

  vcLine(vc.summary, { text: voiceSummaryLine(status, APPROVE_WHERE),
                       tone: voiceIsTrained(status) ? "ok" : "warn" });
  vc.prints.replaceChildren(...voicePrintLines(status).map(vcPrintItem));
  vcLine(vc.check, voiceCheckLine(status));
  vcLine(vc.last, lastTrainingLine(((status.gate || {}).training || {}).last, status));
  vcLine(vc.talk, voiceTalkLine(status));

  const wake = wakeInfo(status, APPROVE_WHERE);
  // The heading, the button and the status sentence all say the phrase THIS
  // PC reports. An existing PC keeps its own `wake_phrase` (the installer
  // never rewrites `jarvis-framework.toml`), so on one left on `hey_jarvis`
  // this section says "Hey Atlas" - the phrase its spotter can hear - and
  // moving it is the explicit switch in Settings (2026-11-25).
  vcPhrase = phraseOf(status);
  if (vc.wakeTitle) vc.wakeTitle.textContent = `Wake phrase: ${vcPhrase}.`;
  if (vc.wakeOn) vc.wakeOn.textContent = `Turn on "${vcPhrase}"`;
  vc.card.dataset.wake = wake.state;
  vcLine(vc.wake, { text: wake.text, tone: wake.state === "waiting" ? "warn" : "" });
  // The phone's buttons: off while it is on, on while it is off and no card
  // waits. While a card waits there is nothing to press here - the card is
  // the decision.
  vc.wakeOff.hidden = wake.state !== "on";
  vc.wakeOn.hidden = wake.state !== "off";
  vc.wakeOnNote.hidden = wake.state !== "off";
  vcLine(vc.verifier, voiceVerifierLine(status));
  vcLine(vc.stopWord, stopWordLine(status));
  vcLine(vc.turn, voiceTurnLine(status));
  vcLine(vc.vad, speechDetectorLine(status));

  const gate = status.gate || {};
  vcWaiting = wake.state === "waiting" || (gate.training || {}).pending === true;
  paintVoicePanel(status);
  // The PC's half of "Say One moment": the row above the voice card ANDs this
  // with its own localStorage, and must move when THIS answer moves it.
  pcMomentStatus = status;
  paintOneMoment();
}

/* "Use Atlas Live without voice training" (2026-12-30; live.rs
   `live_untrained`). The box shows only what the PC says: an ON still waiting
   for its card is not ticked. */
function paintUntrained(answer) {
  if (!vc.untrained) return;
  const known = Boolean(answer) && typeof answer.on === "boolean";
  if (known) vc.untrained.checked = answer.on;
  vc.untrained.disabled = !known;
  vcLine(vc.untrainedNote, answer && answer.waiting
    ? "Waiting for your approval on the card."
    : "");
}

async function loadUntrained() {
  if (!IS_TAURI || !vc.untrained) return;
  try {
    paintUntrained(await invoke("live_untrained", { enabled: null }));
  } catch (error) {
    vc.untrained.disabled = true;
    vcLine(vc.untrainedNote, scProblemWords(error));
  }
}

if (vc.untrained) {
  vc.untrained.addEventListener("change", async () => {
    const enabled = vc.untrained.checked;
    vc.untrained.disabled = true;
    try {
      const answer = await invoke("live_untrained", { enabled });
      if (answer && answer.waiting) {
        vc.untrained.checked = false;
        vc.untrained.disabled = false;
        vcLine(vc.untrainedNote, answer.message || "Waiting for your approval on the card.");
      } else {
        paintUntrained(answer);
        vcLine(vc.untrainedNote, (answer && answer.message) || "");
      }
    } catch (error) {
      await loadUntrained();
      vcLine(vc.untrainedNote, scProblemWords(error));
    }
  });
}

async function loadVoice() {
  if (!IS_TAURI || !vc.card) return;
  loadUntrained();
  const seq = ++vcReadSeq;
  let answer;
  try {
    answer = await invoke("get_voice_status");
  } catch (error) {
    if (seq !== vcReadSeq) return;
    vcShowProblem(`Atlas could not be asked about voice. ${scProblemWords(error)}`);
    return;
  }
  if (seq !== vcReadSeq) return;
  if (answer && answer.available === false) {
    vcShowProblem(typeof answer.why === "string" && answer.why ? answer.why : VC_UPDATE);
    return;
  }
  if (!answer || typeof answer !== "object" || !answer.gate || !answer.listening) {
    vcShowProblem(`Atlas's answer about voice could not be read. ${VC_UPDATE}`);
    return;
  }
  vcPaint(answer);
}

/** The PC's wake-word switch: one request, one direction. */
async function vcSetWake(enabled) {
  if (vcBusy) return;
  vcBusy = true;
  const button = enabled ? vc.wakeOn : vc.wakeOff;
  button.disabled = true;
  report(vc.wakeStatus, enabled ? "Asking…" : "Turning it off…");
  try {
    const out = await invoke("set_wake_word", { enabled });
    if (out && out.ok === false) {
      report(vc.wakeStatus, scSentence(out.error) || "Atlas did not change it.", "bad");
    } else if (enabled && out && out.pending === true) {
      report(vc.wakeStatus, SC_WAITING, "ok");
    } else if (out && typeof out.message === "string" && out.message) {
      report(vc.wakeStatus, out.message, "ok");
    } else {
      report(vc.wakeStatus, enabled ? `"${vcPhrase}" is on.` : `"${vcPhrase}" is off.`, "ok");
    }
    announce(vc.wakeStatus.textContent);
  } catch (error) {
    report(vc.wakeStatus, scProblemWords(error), "bad");
    announce(vc.wakeStatus.textContent, "assertive");
  } finally {
    vcBusy = false;
    button.disabled = false;
  }
  await loadVoice();
}

startVoicePanel({ reload: loadVoice });
if (vc.wakeOff) vc.wakeOff.addEventListener("click", () => vcSetWake(false));
if (vc.wakeOn) vc.wakeOn.addEventListener("click", () => vcSetWake(true));

/* "Interrupting Atlas" - this PC's own setting (live-rules.js), read by the
   Atlas bar each time the listener hears something while Atlas is
   talking, in Atlas Live and out of it. ONE setting since 2026-09-28 (the
   owner's answer): it replaced "Interrupt Atlas while it talks" and
   "Interrupting Atlas in Live", and an older choice carries over. Not the
   server's, so it works whatever Atlas answered above; no card either way,
   since it only changes when this PC listens. */
const interruptBox = $("voice-interrupt");
const interruptNote = $("voice-interrupt-note");

function paintInterrupt() {
  if (!interruptBox) return;
  const chosen = loadInterrupt();
  interruptBox.replaceChildren(...INTERRUPT.map((c) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.textContent = c.recommended ? `${c.label} (recommended)` : c.label;
    b.dataset.value = c.id;
    b.setAttribute("aria-pressed", String(c.id === chosen));
    b.addEventListener("click", () => {
      if (!saveInterrupt(c.id)) announce("That could not be saved on this PC.", "assertive");
      paintInterrupt();
      announce(`${INTERRUPT_TITLE}: ${c.label}.`);
    });
    return b;
  }));
  const picked = INTERRUPT.find((c) => c.id === chosen) || INTERRUPT[0];
  interruptNote.textContent = `${picked.detail} ${INTERRUPT_CHOICES_NOTE}`;
}

if (interruptBox) {
  // Kept right if the value is changed from another window.
  window.addEventListener("storage", (event) => {
    if ([INTERRUPT_KEY, OLD_BARGE_IN_KEY, OLD_LIVE_INTERRUPT_KEY].includes(event.key)) paintInterrupt();
  });
  paintInterrupt();
}

/* "When you talk over Atlas in Live" - this PC's own setting (live-rules.js):
   what Atlas does in the second the PC takes to check whose voice cut in.
   Pause at once is the default (the owner's answer of 2026-12-13); "Lower its
   voice first" is the older behaviour. Only matters under "Interrupt by
   voice"; no card either way, since it only changes how this PC sounds. */
const bargeStyleBox = $("voice-barge-style");
const bargeStyleNote = $("voice-barge-style-note");

function paintBargeStyle() {
  if (!bargeStyleBox) return;
  const chosen = loadBargeStyle();
  bargeStyleBox.replaceChildren(...BARGE_STYLE.map((c) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "choice";
    b.textContent = c.recommended ? `${c.label} (recommended)` : c.label;
    b.dataset.value = c.id;
    b.setAttribute("aria-pressed", String(c.id === chosen));
    b.addEventListener("click", () => {
      if (!saveBargeStyle(c.id)) announce("That could not be saved on this PC.", "assertive");
      paintBargeStyle();
      announce(`${BARGE_TITLE}: ${c.label}.`);
    });
    return b;
  }));
  const picked = BARGE_STYLE.find((c) => c.id === chosen) || BARGE_STYLE[0];
  bargeStyleNote.textContent = picked.detail;
}

if (bargeStyleBox) {
  window.addEventListener("storage", (event) => {
    if (event.key === BARGE_STYLE_KEY) paintBargeStyle();
  });
  paintBargeStyle();
}

/* "Say 'One moment' if I'm kept waiting" - TWO stores, ANDed at use time
   (voice-flow.js): this PC's localStorage, which this row writes, and the PC's
   own voice-flow.json, which a chat sentence writes. The behaviour only plays
   the clip when BOTH are on (main.js `momentFlow.toolStarted(loadMoment() &&
   voiceFlow.moment, …)`), so ONE reader (`readOneMoment`) computes the tick and
   the sentence from both - a chat sentence can no longer turn the feature off
   and leave the row saying On (the 2026-11-19 settings audit). */
const oneMoment = $("voice-one-moment");
const oneMomentDetail = $("voice-one-moment-detail");
/** The last `get_voice_status` answer: the PC's half. Null until one is read -
 *  which is not "off", it is "not confirmed yet". */
let pcMomentStatus = null;

function paintOneMoment() {
  if (!oneMoment) return;
  const reading = readOneMoment(loadMoment(), pcMomentStatus);
  oneMoment.checked = reading.on;
  if (oneMomentDetail) oneMomentDetail.textContent = reading.words;
}

if (oneMoment) {
  oneMoment.addEventListener("change", () => {
    if (!saveMoment(oneMoment.checked)) {
      announce("That could not be saved on this PC.", "assertive");
    }
    paintOneMoment();
    announce(oneMomentDetail.textContent);
  });
  window.addEventListener("storage", (event) => {
    if (event.key === MOMENT_KEY) paintOneMoment();
  });
  paintOneMoment();
}

/* "Play a short sound when I finish speaking" - this PC's own too
   (voice-flow.js), read by the Atlas bar each time it would play the
   "I heard you" sound. On by default (owner's decision, 2026-09-25). */
const heardSound = $("voice-heard-sound");
const heardSoundDetail = $("voice-heard-sound-detail");

function paintHeardSound() {
  if (!heardSound) return;
  const on = loadHeard();
  heardSound.checked = on;
  heardSoundDetail.textContent = describeHeard(on);
}

if (heardSound) {
  heardSound.addEventListener("change", () => {
    if (!saveHeard(heardSound.checked)) {
      announce("That could not be saved on this PC.", "assertive");
    }
    paintHeardSound();
    announce(heardSoundDetail.textContent);
  });
  window.addEventListener("storage", (event) => {
    if (event.key === HEARD_KEY) paintHeardSound();
  });
  paintHeardSound();
}

onQueue(() => {
  if (vcWaiting) loadVoice();
});
onEvent((frame) => {
  if (frame && frame.kind === "voice") loadVoice();
});
// The ONE refresh rule, for the ONE row whose other half is the PC's: a steady
// poll while this page is visible, plus the window coming back into view. Its
// first read is this section's first read (the queue and the `voice` doorbell
// above still reload only while a voice card was waiting).
liveRow({ read: loadVoice, queue: false });

/* ==========================================================================
   What this backend supports
   --------------------------------------------------------------------------
   `get_backend_capabilities`: GET /api/version's `capabilities`, as two
   sorted lists of NAMES - what the server says it has, and what it says it
   does not - decided the phone's way (ApiModels.kt `asCapabilityFlag`, ported
   to commands.rs `capability_present`). The phone shows the same list under
   "This backend". Names only; nothing a capability carries reaches the page.
   Read when the window opens, when it comes back into view, and when the
   link connects again (a restarted backend may have gained a part).
   ========================================================================== */

const caps = {
  state: $("caps-state"),
  body: $("caps-body"),
  server: $("caps-server"),
  serverRow: $("caps-server-row"),
  api: $("caps-api"),
  on: $("caps-on"),
  none: $("caps-none"),
  offHeading: $("caps-off-heading"),
  off: $("caps-off"),
};
let capsSeq = 0;

function capsNames(list) {
  return (Array.isArray(list) ? list : []).filter((n) => typeof n === "string" && n);
}

async function loadCapabilities() {
  if (!IS_TAURI || !caps.state) return;
  const seq = ++capsSeq;
  let answer;
  try {
    answer = await invoke("get_backend_capabilities");
  } catch (error) {
    if (seq !== capsSeq) return;
    caps.body.hidden = true;
    caps.state.hidden = false;
    caps.state.dataset.tone = "bad";
    caps.state.textContent = `Atlas could not be asked what it supports. ${scProblemWords(error)}`;
    return;
  }
  if (seq !== capsSeq) return;
  const on = capsNames(answer && answer.on);
  const off = capsNames(answer && answer.off);
  caps.state.hidden = true;
  delete caps.state.dataset.tone;
  caps.body.hidden = false;
  const server = answer && typeof answer.server === "string" ? answer.server.trim() : "";
  caps.serverRow.hidden = !server;
  caps.server.textContent = server;
  caps.api.textContent = answer && Number.isInteger(answer.api) ? String(answer.api) : "not reported";
  caps.on.replaceChildren(...on.map((n) => scNode("li", "", n)));
  caps.on.hidden = !on.length;
  caps.none.hidden = on.length > 0;
  caps.off.replaceChildren(...off.map((n) => scNode("li", "", n)));
  caps.off.hidden = !off.length;
  caps.offHeading.hidden = !off.length;
}

let capsConnected = null;
onLink((l) => {
  const connected = Boolean(l && l.connected);
  if (connected && capsConnected === false) loadCapabilities();
  capsConnected = connected;
});
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) loadCapabilities();
});
loadCapabilities();

loadUpdate();
loadBoth();

