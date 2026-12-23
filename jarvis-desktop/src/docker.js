/**
 * Settings -> Docker: the containers Jarvis itself uses on this PC, start and
 * stop, and "Start web search by itself" (backend/jarvis_docker.py;
 * src-tauri/src/docker.rs `docker_containers`; docs/DOCKER-INTEGRATION-DESIGN.md).
 *
 * The PC refuses everything it must (a container that is not its own, a missing
 * image); this page only shows what the PC says, and offers no button the PC
 * would not honour. All words from the PC are written with textContent.
 *
 * @module docker
 */

import { currentLink, linkWords, onLink } from "./jarvis-link.js";
import {
  DOCKER_WORDS,
  autoEnabled,
  dockerView,
  rowButtons,
  stateWord,
} from "./docker-rules.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const el = {
  body: $("dk-body"),
  detail: $("dk-detail"),
  rows: $("dk-rows"),
  auto: $("dk-auto"),
  autoBox: $("dk-auto-box"),
  autoLabel: $("dk-auto-label"),
  autoDetail: $("dk-auto-detail"),
  autoLine: $("dk-auto-line"),
  line: $("dk-line"),
  waitingLink: $("dk-waiting-link"),
  say: $("dk-status"),
  state: $("dk-state"),
};

let view = null;
let busy = false;
let poll = null;

const live = () => linkWords(currentLink()).canAct;

function say(message, tone) {
  if (!el.say) return;
  el.say.textContent = message;
  if (tone) el.say.dataset.tone = tone;
  else delete el.say.dataset.tone;
}

// The reason in plain words: never a raw "HTTP 409" or a piece of JSON.
function refusedWords(error) {
  let message =
    typeof error === "string" ? error : error && error.message ? String(error.message) : "";
  message = message.trim();
  const start = message.indexOf("{");
  if (start >= 0) {
    try {
      const parsed = JSON.parse(message.slice(start));
      const said = parsed && (parsed.error || parsed.message);
      message = typeof said === "string" ? said.trim() : "";
    } catch {
      message = "";
    }
  }
  if (/^HTTP \d+/i.test(message)) message = "";
  return message || DOCKER_WORDS.unread;
}

function node(tag, className, message) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (message) n.textContent = message;
  return n;
}

function paintRows() {
  el.rows.replaceChildren();
  for (const s of view.services) {
    const box = node("div", "dk-service");
    box.append(node("p", "label", `${s.key} - ${stateWord(s)}`));
    if (s.provides) box.append(node("p", "note", s.provides));
    if (s.ours && s.published) box.append(node("p", "note", `${s.published} - this PC only`));
    const buttons = rowButtons(s, { live: live(), busy });
    if (buttons) {
      const row = node("div", "row");
      for (const [run, label] of [["start", "Start"], ["stop", "Stop"]]) {
        const b = node("button", "btn ghost small", label);
        b.type = "button";
        b.id = `dk-${s.key}-${run}`;
        b.disabled = !buttons[run];
        b.addEventListener("click", () => act({ action: "set", service: s.key, run }));
        row.append(b);
      }
      box.append(row);
    }
    if (s.why) box.append(node("p", "note", s.why));
    el.rows.append(box);
  }
}

function paint() {
  if (!el.body || !view) return;
  const words = view.words;
  el.detail.textContent = words.detail || DOCKER_WORDS.detail;
  const listProblem = !view.available
    ? DOCKER_WORDS.unread
    : !view.docker
      ? view.why || DOCKER_WORDS.unread
      : "";
  el.line.textContent = listProblem;
  el.line.hidden = !listProblem;
  paintRows();
  el.auto.hidden = !view.auto;
  if (view.auto) {
    el.autoLabel.textContent = words.auto_title || "Start web search by itself";
    el.autoDetail.textContent = words.auto_detail || "";
    el.autoBox.checked = view.auto.on;
    el.autoBox.disabled = !autoEnabled(view.auto, { live: live(), busy });
    el.autoLine.textContent = view.auto.waiting
      ? words.auto_waiting || ""
      : view.auto.last || (view.auto.on ? words.auto_on : words.auto_off) || "";
  }
  el.waitingLink.textContent = live() ? DOCKER_WORDS.opensCard : DOCKER_WORDS.waitingLink;
  if (el.state) el.state.hidden = true;
}

async function load() {
  if (!el.body || !IS_TAURI) return;
  try {
    view = dockerView(await TAURI.core.invoke("docker_containers", { action: "read" }));
  } catch (error) {
    view = null;
    el.body.hidden = true;
    if (el.state) {
      el.state.hidden = false;
      el.state.textContent = refusedWords(error);
    }
    return;
  }
  el.body.hidden = false;
  paint();
  clearTimeout(poll);
  if (view.auto && view.auto.waiting) poll = setTimeout(load, 3000);
}

async function act(args) {
  if (busy) return;
  busy = true;
  say(DOCKER_WORDS.asking);
  paint();
  try {
    const out = await TAURI.core.invoke("docker_containers", args);
    say((out && typeof out.message === "string" && out.message) || "", "ok");
  } catch (error) {
    say(refusedWords(error), "warn");
  } finally {
    busy = false;
  }
  await load();
}

if (el.body) {
  el.autoBox.addEventListener("change", () =>
    act({ action: el.autoBox.checked ? "auto_on" : "auto_off" }),
  );
  const refresh = $("dk-refresh");
  if (refresh) refresh.addEventListener("click", () => load());
  onLink(() => paint());
  load();
}
