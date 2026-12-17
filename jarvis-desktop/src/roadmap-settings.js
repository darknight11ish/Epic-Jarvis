/**
 * Settings -> "Roadmap" (2026-12-16; jarvis_roadmap.py, GET /api/roadmap).
 *
 * The owner's ask: ideas and work in progress inside Atlas, by status, with
 * pictures shown and links to tap. Read-only: changes are made by chat, each
 * behind one approval card. Every word about an idea is the PC's own text and
 * is put on the page as text, never as markup.
 *
 * TWO Rust commands (src-tauri/src/roadmap_view.rs): get_roadmap and
 * get_roadmap_file {slug, name}. Pictures and documents are fetched only when
 * an idea is opened.
 *
 * @module roadmap-settings
 */

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const PICTURE_MIMES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/** Only an http or https address becomes a link. */
export function webLink(url) {
  return /^https?:\/\/[^\s]+$/i.test(String(url || "")) ? String(url) : "";
}

/** The ideas under each status, in the PC's own status order, empty ones left out. */
export function groups(view) {
  const ideas = Array.isArray(view && view.ideas) ? view.ideas : [];
  return (Array.isArray(view && view.statuses) ? view.statuses : [])
    .map((s) => ({ label: s.label, ideas: ideas.filter((i) => i.status === s.id) }))
    .filter((g) => g.ideas.length > 0);
}

/** A picture's `src`, or "" when the answer is not one of the four picture kinds. */
export function pictureSrc(file) {
  if (!file || !PICTURE_MIMES.includes(file.mime) || !/^[A-Za-z0-9+/=]+$/.test(file.data || "")) {
    return "";
  }
  return `data:${file.mime};base64,${file.data}`;
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function para(into, label, text) {
  if (!text) return;
  into.append(node("p", "sc-line", `${label}: ${text}`));
}

async function showFile(slug, name, into) {
  into.textContent = "Loading…";
  try {
    const file = await TAURI.core.invoke("get_roadmap_file", { slug, name });
    into.textContent = "";
    const src = pictureSrc(file);
    if (src) {
      const img = node("img", "");
      img.src = src;
      img.alt = name;
      img.style.maxWidth = "100%";
      into.append(img);
    } else if (typeof file.text === "string") {
      const pre = node("pre", "note", file.text);
      pre.style.whiteSpace = "pre-wrap";
      into.append(pre);
    } else {
      into.append(node("p", "note", `${name} is in the repository; open it there.`));
    }
  } catch (error) {
    into.textContent = String(error);
  }
}

function ideaBlock(idea) {
  const box = node("details", "");
  const waiting = idea.pending ? " (waiting to be merged)" : "";
  box.append(node("summary", "", `${idea.title}${waiting}`));
  para(box, "Asked", idea.asked);
  para(box, "Where it stands", idea.stands);
  for (const d of idea.decisions || []) para(box, "To decide", d);
  for (const link of idea.links || []) {
    const url = webLink(link.url);
    if (!url) continue;
    const a = node("a", "", link.label);
    a.href = url;
    a.dataset.external = "1";
    const line = node("p", "sc-line");
    line.append(a);
    box.append(line);
  }
  const files = node("div", "");
  box.append(files);
  let loaded = false;
  box.addEventListener("toggle", () => {
    if (!box.open || loaded) return;
    loaded = true;
    for (const att of idea.attachments || []) {
      const holder = node("div", "");
      if (att.kind === "picture") {
        files.append(holder);
        showFile(idea.slug, att.name, holder);
      } else {
        const open = node("button", "btn small", `Open ${att.name}`);
        open.type = "button";
        open.addEventListener("click", () => showFile(idea.slug, att.name, holder));
        files.append(open, holder);
      }
    }
  });
  return box;
}

export function paint(view) {
  const rows = $("rm-rows");
  const status = $("rm-status");
  rows.textContent = "";
  status.textContent = view && view.ok === false ? view.error || "The roadmap could not be read." : "";
  for (const group of groups(view)) {
    rows.append(node("h4", "subhead", `${group.label} (${group.ideas.length})`));
    for (const idea of group.ideas) rows.append(ideaBlock(idea));
  }
}

async function load() {
  try {
    paint(await TAURI.core.invoke("get_roadmap"));
  } catch (error) {
    $("rm-status").textContent = String(error);
  }
}

if (IS_TAURI && typeof document !== "undefined" && $("roadmap")) {
  $("rm-refresh").addEventListener("click", load);
  load();
}
