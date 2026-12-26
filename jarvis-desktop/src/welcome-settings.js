/**
 * Settings -> "Welcome setup" (JARVIS-API section 269; the owner's five picks
 * of 2026-12-26). The DOM half; the calls are `welcome-bridge.js`.
 *
 * The flow, in the owner's order: ask to scan, scan, then the questions after
 * the scan (uses, speed or quality, keeping the model loaded, what to download,
 * how much to test), the plan, saving the presets as jobs, downloads and tests
 * (each on the PC's own approval card), the check against what others
 * measured (a web search only after its card), the diagnosis and the fixes.
 *
 * Every question is drawn with every option's own words from the PC, because
 * the owner asked to see each question and its options explained. Text is set
 * with textContent only; nothing from the PC is parsed as HTML.
 *
 * @module welcome-settings
 */
import { confirmed, readWelcome, send, words } from "./welcome-bridge.js";

const $ = (id) => document.getElementById(id);

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "text") node.textContent = value;
    else if (key === "className") node.className = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) if (child) node.appendChild(child);
  return node;
}

function button(label, onClick, { ghost = false } = {}) {
  const b = el("button", { className: ghost ? "btn ghost small" : "btn small", type: "button", text: label });
  b.addEventListener("click", () => run(b, onClick));
  return b;
}

let busy = false;
/** The last diagnosis, kept so a re-read of the card does not wipe it. */
let lastFindings = null;

async function run(btn, fn) {
  if (busy) return;
  busy = true;
  if (btn) btn.disabled = true;
  try {
    const out = await fn();
    say(out && (out.words || out.error || out.question) || "");
  } catch (error) {
    say(words(error) || "That did not go through. Nothing else was changed.");
  } finally {
    busy = false;
    if (btn) btn.disabled = false;
    await refresh();
  }
}

function say(text) {
  const status = $("wlc-status");
  if (status) status.textContent = text || "";
}

function scanCard(view) {
  const q = (view.questions || [])[0];
  if (!q) return null;
  const box = el("div", { className: "wlc-step" });
  box.appendChild(el("h3", { text: q.title }));
  box.appendChild(el("p", { className: "note", text: q.help }));
  for (const opt of q.options) {
    box.appendChild(el("p", { className: "note", text: `${opt.label}: ${opt.detail}` }));
  }
  box.appendChild(el("div", { className: "row" }, [
    button(q.options[0].label, () => send("scan", { allow: true })),
    button(q.options[1].label, () => send("dismiss"), { ghost: true }),
  ]));
  return box;
}

function planCard(view) {
  const box = el("div", { className: "wlc-step" });
  box.appendChild(el("h3", { text: "What Atlas would set up" }));
  const list = el("ul");
  for (const job of (view.plan && view.plan.jobs) || []) {
    list.appendChild(el("li", { text: `${job.title}: ${job.words}` }));
  }
  box.appendChild(list);
  const dl = view.plan && view.plan.downloads;
  if (dl && dl.words) box.appendChild(el("p", { className: "note", text: dl.words }));
  box.appendChild(el("div", { className: "row" }, [
    button("Save these presets", () => confirmed("accept", {})),
    button("Change my answers", () => send("restart"), { ghost: true }),
  ]));
  return box;
}

function jobsCard(view) {
  const box = el("div", { className: "wlc-step" });
  box.appendChild(el("h3", { text: "Your presets as jobs" }));
  for (const job of view.jobs || []) {
    const dl = (view.downloads || {})[job.model];
    const test = (view.tests || {})[job.model];
    const line = el("div", { className: "row wlc-job" }, [
      el("span", { text: `${job.title}: ${job.label || job.model}` +
        (dl ? ` - download: ${dl.status}` : "") + (test ? ` - test: ${test.status}` : "") }),
      button("Use", () => send("apply_job", { job: job.job }), { ghost: true }),
    ]);
    box.appendChild(line);
  }
  box.appendChild(el("p", { className: "note", text:
    "Each download and each test asks you on its own approval card on this PC first." }));
  box.appendChild(el("div", { className: "row" }, [
    button("Download now", () => confirmed("download", {})),
    button("Test the models", () => confirmed("test", {})),
    button("Check the results", () => send("check")),
    button("Start again", () => send("restart"), { ghost: true }),
  ]));
  const check = view.check;
  if (check) {
    for (const note of check.notes || []) box.appendChild(el("p", { className: "note", text: note }));
    if (check.question) {
      box.appendChild(el("p", { className: "sc-line", text: check.question }));
      for (const l of check.lookups || []) {
        box.appendChild(el("p", { className: "note", text: `Words to search: ${l.words}` }));
      }
      box.appendChild(button("Search the web", () => confirmed("lookup", {})));
    }
    for (const f of check.lookups_found || []) {
      box.appendChild(el("p", { className: "note", text: f.said }));
    }
    if ((check.lookups_found || []).some((f) => f.verdict === "big_low" || f.verdict === "big_high")) {
      box.appendChild(button("Look into why", async () => {
        const out = await send("diagnose");
        lastFindings = out;
        return { words: out.words };
      }));
    }
  }
  box.appendChild(el("div", { id: "wlc-findings" }));
  return box;
}

function drawFindings(out) {
  const host = $("wlc-findings");
  if (!host) return;
  host.textContent = "";
  for (const f of (out && out.findings) || []) {
    host.appendChild(el("p", { className: "sc-line", text: f.words }));
    for (const fix of f.fixes || []) {
      if (fix.kind === "atlas") {
        host.appendChild(el("div", { className: "row" }, [
          el("span", { className: "note", text: fix.words }),
          fix.id === "retest"
            ? button("Test again", () => confirmed("test", {}), { ghost: true })
            : button("Make this change", () => confirmed("fix", { job: fix.job, fix: fix.id }), { ghost: true }),
        ]));
      } else {
        host.appendChild(el("p", { className: "note", text: fix.words }));
        if (fix.command) host.appendChild(el("pre", { className: "wlc-command", text: fix.command }));
      }
    }
  }
}

function settingsCard(view) {
  const box = el("div", { className: "wlc-step" });
  box.appendChild(el("h3", { text: "Change these later" }));
  const st = view.settings || {};
  const pick = (id, label, options) => {
    const sel = el("select", { id: `wlc-set-${id}`, "aria-label": label });
    for (const [value, text] of options) {
      const o = el("option", { value, text });
      if (st[id] === value) o.selected = true;
      sel.appendChild(o);
    }
    box.appendChild(el("label", { className: "wlc-option" }, [el("span", { text: `${label}: ` }), sel]));
    return sel;
  };
  const dl = pick("download", "What to download", [["everyday_only", "The everyday model only"],
    ["everything", "Everything I chose"], ["disk_limit", "Up to a disk limit"]]);
  const testing = pick("testing", "How much to test", [["quick", "A quick check"],
    ["everything", "Everything"], ["speed_only", "Speed only"]]);
  const lookup = pick("lookup", "Look up expected results", [["ask", "Ask me first"], ["never", "Never"]]);
  const loaded = pick("keep_loaded", "Between questions", [["keep", "Keep the model loaded"],
    ["unload_idle", "Unload it after a while unused"],
    ["unload_for_games", "Unload it only when a game needs the card"]]);
  box.appendChild(button("Save these", () => send("settings", {
    download: dl.value, testing: testing.value, lookup: lookup.value, keep_loaded: loaded.value,
  })));
  return box;
}

async function refresh() {
  const host = $("wlc-body");
  const reading = $("wlc-reading");
  if (!host) return;
  const view = await readWelcome();
  if (reading) reading.hidden = true;
  host.textContent = "";
  if (view.available === false) {
    host.appendChild(el("p", { className: "note", text: view.why }));
    return;
  }
  if (view.step === "offer" && !(view.jobs || []).length) {
    const card = scanCard(view);
    if (card) host.appendChild(card);
  } else if (view.step === "ask") {
    const box = el("div", { className: "wlc-step" });
    if (view.scan && view.scan.words) box.appendChild(el("p", { className: "sc-line", text: view.scan.words }));
    for (const card of (view.scan && view.scan.cards) || []) {
      if (card.usable && card.untested_words) box.appendChild(el("p", { className: "note", text: card.untested_words }));
      if (!card.usable && card.why_not) box.appendChild(el("p", { className: "note", text: `${card.name}: ${card.why_not}.` }));
    }
    drawQuestions(box, view);
    host.appendChild(box);
  } else if (view.step === "review" && view.plan) {
    host.appendChild(planCard(view));
  }
  if ((view.jobs || []).length) {
    host.appendChild(jobsCard(view));
    drawFindings(lastFindings);
  }
  host.appendChild(settingsCard(view));
}

/** Draws each question's field set and the "See the plan" button. */
function drawQuestions(box, view) {
  const readers = {};
  for (const q of view.questions || []) {
    readers[q.id] = questionInto(box, q, (view.answers || {})[q.id]);
  }
  box.appendChild(button("See the plan", () => {
    const answers = {};
    for (const [id, read] of Object.entries(readers)) answers[id] = read();
    const limit = $("wlc-limit");
    if (limit && limit.value) answers.limit_gb = Number(limit.value);
    return send("answers", answers);
  }));
}

/** One question with every option's own words, drawn into `parent`. Returns
 *  a reader for the owner's choice. */
export function questionInto(parent, q, current) {
  const fs = el("fieldset", { className: "wlc-question" });
  parent.appendChild(fs);
  fs.appendChild(el("legend", { text: q.title }));
  if (q.help) fs.appendChild(el("p", { className: "note", text: q.help }));
  const name = `wlc-${q.id}`;
  const chosen = Array.isArray(current) ? current : current ? [current] : [];
  (q.options || []).forEach((opt, i) => {
    const input = el("input", { type: q.multi ? "checkbox" : "radio", name, value: opt.id });
    if (chosen.includes(opt.id) || (!chosen.length && !q.multi && i === 0)
        || (!chosen.length && q.multi && opt.id === "everyday")) {
      input.checked = true;
    }
    fs.appendChild(el("label", { className: "wlc-option" }, [input,
      el("span", { className: "wlc-label", text: ` ${opt.label}` })]));
    if (opt.detail) fs.appendChild(el("p", { className: "note wlc-detail", text: opt.detail }));
  });
  if (q.multi) {
    const all = el("button", { className: "btn ghost small", type: "button", text: "All of the above" });
    all.addEventListener("click", () => {
      fs.querySelectorAll(`input[name="${name}"]`).forEach((i) => { i.checked = true; });
    });
    fs.appendChild(all);
  }
  if (q.id === "download") {
    const limit = el("input", { type: "number", min: "1", step: "1", id: "wlc-limit", placeholder: "GB" });
    fs.appendChild(el("label", { className: "wlc-option" }, [
      el("span", { text: "Disk limit in GB (only for \"Up to a disk limit\"): " }), limit]));
  }
  return () => {
    const picked = [...fs.querySelectorAll(`input[name="${name}"]:checked`)].map((i) => i.value);
    return q.multi ? picked : picked[0];
  };
}

if (typeof document !== "undefined" && document.getElementById("welcome-setup")) {
  refresh();
}
