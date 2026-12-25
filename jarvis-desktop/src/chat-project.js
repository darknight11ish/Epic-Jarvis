/**
 * "Chat about this project" on the desktop (2026-12-11), the same choice the
 * phone already has (jarvis-client's `ChatProject.kt`; the PC's half is
 * `POST /api/chat` with a `project` field, docs/JARVIS-API.md section 88.7).
 *
 * A scoped chat gives the PC's answer that project's own instructions, pinned
 * notes, work list, goals and numbers, and only that project's remembered
 * facts. A chat with no project is exactly the chat it always was, so the
 * field is sent ONLY while a project is chosen, never as an empty value.
 *
 * The safety rules are the phone's, word for word:
 * - The choice belongs to one chat and lives in memory only. Choosing or
 *   leaving a project starts a new conversation, so nothing said under one
 *   project is carried into another.
 * - Never beside Incognito: a private chat uses nothing from memory.
 * - "Answered inside the project" is said ONLY when the PC's own route header
 *   names the same project. It never claims a scope the PC did not confirm.
 *
 * This module owns the words and the state machine. main.js owns the
 * conversation and the transport (it reads `.id` into the request).
 */

export const PROJECT_BUTTON = "Chat about this project";
export const PROJECT_LEAVE = "Leave the project chat";
export const PROJECT_INCOGNITO =
  "An Incognito chat uses nothing from memory, so it cannot be about a project. " +
  "End Incognito first.";
export const PROJECT_UNAVAILABLE =
  "Atlas could not read your projects, so the project chat waits until the link is back.";
export const PROJECT_NONE = "You have no projects yet. Make one in Brain, under Projects.";
export const PROJECT_ENDED = "Left the project. The next chat is an ordinary one.";
export const PROJECT_MARKER_LINE =
  "Atlas uses this project's notes and numbers here. \"New conversation\" leaves it.";

export const projectStarted = (name) =>
  `New chat inside the project "${name}". Atlas will use that project's notes, work list ` +
  `and numbers, and only that project's remembered facts. "New conversation" ends it.`;
export const projectMarker = (name) => `Project chat: ${name}`;
export const projectAnswered = (name) => `Answered inside the project "${name}".`;

const ID = /^[0-9a-f]{32}$/;

/** The projects a `GET /api/projects` answer lists: `{id, name}` only, ids checked. */
export function parseProjects(answer) {
  const list = answer && Array.isArray(answer.projects) ? answer.projects : [];
  const out = [];
  for (const p of list) {
    if (!p || typeof p !== "object") continue;
    const id = typeof p.id === "string" ? p.id.trim() : "";
    const name = typeof p.name === "string" ? p.name.trim() : "";
    if (ID.test(id) && name) out.push({ id, name });
  }
  return out;
}

/** The project the PC says it scoped an answer to (`route.project`), or null. */
export function routeProject(route) {
  const p = route && typeof route === "object" ? route.project : null;
  if (!p || typeof p !== "object") return null;
  const id = typeof p.id === "string" ? p.id.trim() : "";
  if (!id) return null;
  return { id, name: typeof p.name === "string" ? p.name.trim() : "" };
}

/**
 * The sentence under an answer: only when a project was sent AND the PC's
 * route names that same project. Otherwise nothing, never a guess.
 */
export function answeredNote(sent, route) {
  if (!sent) return "";
  const got = routeProject(route);
  if (!got || got.id !== sent.id) return "";
  return projectAnswered(got.name || sent.name);
}

const errorText = (e) => String((e && e.message) || e || "It did not work.");

/**
 * The chip, its list and its marker strip.
 *
 * `load()` resolves the `GET /api/projects` answer; `restart()` starts a new
 * conversation; `incognito()` says whether Incognito is on; `busy()` whether
 * an answer is in flight.
 */
export function createProjectChat({
  button, menu, strip, line, root, load, restart, busy, incognito, announce, onChange,
}) {
  const p = {
    pick: null,
    checking: false,
    get id() {
      return p.pick && !incognito() ? p.pick.id : null;
    },
    /** What the request sends: `{id, name}` while chosen, else null. */
    sent() {
      return p.id ? p.pick : null;
    },
    offQuietly() {
      if (!p.pick) return;
      p.pick = null;
      p.closeMenu();
      p.paint(true);
    },
    closeMenu() {
      menu.hidden = true;
      menu.replaceChildren();
      button.setAttribute("aria-expanded", "false");
    },
    leave() {
      p.pick = null;
      restart();
      announce(PROJECT_ENDED);
      p.paint(true);
    },
    choose(project) {
      p.closeMenu();
      p.pick = { id: project.id, name: project.name };
      restart();
      announce(projectStarted(project.name));
      p.paint(true);
    },
    say(text) {
      line.textContent = text;
      line.hidden = false;
      strip.hidden = false;
      strip.dataset.state = "refused";
      announce(text, "assertive");
      onChange();
    },
    async toggle() {
      if (p.checking || busy()) return;
      if (p.pick) {
        p.leave();
        return;
      }
      if (!menu.hidden) {
        p.closeMenu();
        onChange();
        return;
      }
      if (incognito()) {
        p.say(PROJECT_INCOGNITO);
        return;
      }
      p.checking = true;
      button.disabled = true;
      let projects = [];
      let why = "";
      try {
        const answer = await load();
        projects = parseProjects(answer);
        if (answer && answer.available === false) why = PROJECT_UNAVAILABLE;
      } catch (error) {
        why = errorText(error) || PROJECT_UNAVAILABLE;
      }
      p.checking = false;
      button.disabled = false;
      if (why) {
        p.say(why);
        return;
      }
      if (!projects.length) {
        p.say(PROJECT_NONE);
        return;
      }
      menu.replaceChildren();
      for (const project of projects) {
        const item = button.ownerDocument.createElement("button");
        item.type = "button";
        item.className = "project-menu-item";
        item.textContent = project.name;
        item.addEventListener("click", () => p.choose(project));
        menu.appendChild(item);
      }
      menu.hidden = false;
      button.setAttribute("aria-expanded", "true");
      onChange();
    },
    /** Under an answer: the PC's own route names the project, or nothing. */
    confirmed(route) {
      const note = answeredNote(p.sent(), route);
      if (!note) return;
      line.textContent = `${projectMarker(p.pick.name)}. ${note}`;
      line.hidden = false;
      strip.hidden = false;
      onChange();
    },
    paint(empty) {
      const on = Boolean(p.pick);
      button.setAttribute("aria-pressed", String(on));
      button.title = on ? PROJECT_LEAVE : PROJECT_BUTTON;
      root.dataset.project = String(on);
      if (on) {
        strip.dataset.state = "on";
        strip.hidden = false;
        line.textContent = empty
          ? `${projectMarker(p.pick.name)}. ${PROJECT_MARKER_LINE}`
          : projectMarker(p.pick.name);
        line.hidden = false;
      } else if (strip.dataset.state !== "refused" || empty) {
        strip.hidden = true;
        line.textContent = "";
      }
      onChange();
    },
  };
  return p;
}

/* ── Offering a project when the words name one (2026-12-11) ───────────────
 * An OFFER only: Atlas asks "chat inside this project?" and the owner taps.
 * Nothing switches by itself, and nothing is sent anywhere - the words are
 * compared on this device with the project names the PC already listed.
 * Whole words only, one project only; short or generic names never offer.
 * The rule and its cases are shared with the phone (ProjectOffer.kt):
 * jarvis-client/app/src/test/resources/contract/project-offer-cases.json.
 */
// BEGIN project-offer-matcher (the HUD page carries a byte-identical copy)
export const OFFER_MIN_LEN = 4;
export const OFFER_STOPLIST = [
  "chat", "chats", "general", "health", "home", "idea", "ideas", "life", "list", "main", "misc", "money",
  "new", "note", "notes", "other", "personal", "project", "projects", "school", "stuff", "test",
  "testing", "tests", "todo", "todos", "work",
];
export function matchProjectOffer(text, projects) {
  const norm = (s) => String(s || "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  const said = ` ${norm(text)} `;
  if (said.trim() === "" || !Array.isArray(projects)) return null;
  const hits = [];
  for (const p of projects) {
    if (!p || typeof p.name !== "string") continue;
    const n = norm(p.name);
    if (n.length < OFFER_MIN_LEN || OFFER_STOPLIST.includes(n)) continue;
    if (said.includes(` ${n} `)) hits.push(p);
  }
  return hits.length === 1 ? hits[0] : null;
}
// END project-offer-matcher

export const projectOfferLine = (name) =>
  `That sounds like your project "${name}". Chat inside it? This starts a new chat that uses only that project's notes and numbers.`;
export const PROJECT_OFFER_YES = "Chat inside it";
export const PROJECT_OFFER_NO = "Not now";

/**
 * The offer line under the bar. `load()` resolves the `GET /api/projects`
 * answer (cached for five minutes; a failed read means no offer, quietly);
 * `blocked()` is true while a project is chosen or Incognito is on; `accept`
 * is called with the project when the owner taps the yes button.
 */
export function createProjectOffer({ box, line, yes, no, load, blocked, accept, onChange, may = async () => true }) {
  const o = {
    pending: null,
    dismissed: new Set(),
    cache: null,
    at: 0,
    async consider(text, now = Date.now()) {
      if (blocked() || o.pending) return;
      try {
        if (!o.cache || now - o.at > 300000) {
          o.cache = parseProjects(await load());
          o.at = now;
        }
      } catch {
        return;
      }
      if (blocked()) return;
      const hit = matchProjectOffer(text, o.cache.filter((p) => !o.dismissed.has(p.id)));
      if (!hit) return;
      // One of the day's offers, like everything else Atlas brings up by itself
      // (jarvis_offers.py). Asked last, so a chat with no match counts nothing.
      if (!(await may()) || blocked()) return;
      o.pending = hit;
      line.textContent = projectOfferLine(hit.name);
      box.hidden = false;
      onChange();
    },
    hide() {
      o.pending = null;
      box.hidden = true;
      line.textContent = "";
      onChange();
    },
    /** A new conversation: forgets what was turned down. */
    reset() {
      o.dismissed.clear();
      if (o.pending) o.hide();
    },
  };
  yes.addEventListener("click", () => {
    const p = o.pending;
    o.hide();
    if (p) accept(p);
  });
  no.addEventListener("click", () => {
    if (o.pending) o.dismissed.add(o.pending.id);
    o.hide();
  });
  return o;
}
