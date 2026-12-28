/**
 * make.js - the "Make your own" page (the owner's ask, 2026-12-27).
 *
 * Say an idea, see how to build it or what is in the way. The words and the
 * matching are make-your-own.json and make-match.js; no model is asked and
 * nothing is built here. The one command, `make_in_chat`, only puts a sentence
 * in the chat box for the owner to read and send.
 */
import { drawPlan, plan } from "./make-match.js";

/** The theme values the settings window and every other window write. */
const THEMES = ["deep-space", "paper", "high-contrast"];

try {
  const saved = localStorage.getItem("jarvis.theme");
  if (THEMES.includes(saved)) document.documentElement.setAttribute("data-theme", saved);
} catch {
  /* private mode, cleared site data - the default theme is correct */
}

const $ = (id) => document.getElementById(id);
const status = $("make-status");
let box = "";

function show(data) {
  const idea = $("make-idea").value;
  status.textContent = "";
  if (!idea.trim()) {
    $("make-result").hidden = true;
    $("make-idea").focus();
    return;
  }
  const result = plan(data, idea);
  drawPlan($("make-plan"), data, result);
  box = result.box;
  $("make-send-row").hidden = !box;
  $("make-box").textContent = box ? `“${box}”` : "";
  $("make-result").hidden = false;
}

async function send() {
  const invoke = globalThis.__TAURI__?.core?.invoke;
  if (!invoke || !box) return;
  try {
    await invoke("make_in_chat", { text: box });
    status.textContent = "";
  } catch (error) {
    status.textContent = String(error);
  }
}

async function start() {
  const data = await (await fetch("make-your-own.json")).json();
  $("make-title").textContent = data.title;
  $("make-line").textContent = data.line;
  $("make-intro").textContent = data.intro;
  $("make-honest").textContent = data.honest;
  $("make-ask").textContent = data.ask;
  $("make-show").textContent = data.show;
  $("make-examples-title").textContent = data.examples_title;
  $("make-send").textContent = data.send;
  $("make-send-note").textContent = data.send_note;
  $("make-idea").maxLength = data.max_idea;
  const examples = $("make-examples");
  for (const example of data.examples) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn ghost make-example";
    button.textContent = example;
    button.addEventListener("click", () => {
      $("make-idea").value = example;
      show(data);
    });
    examples.appendChild(button);
  }
  $("make-show").addEventListener("click", () => show(data));
  $("make-idea").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      show(data);
    }
  });
  $("make-send").addEventListener("click", send);
}

start().catch((error) => {
  status.textContent = `This page could not be read: ${error}`;
});
