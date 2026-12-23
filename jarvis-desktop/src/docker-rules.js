/**
 * The pure half of Settings -> Docker (docker.js; backend/jarvis_docker.py;
 * docs/DOCKER-INTEGRATION-DESIGN.md). Reads the PC's answer and decides which
 * buttons are offered. The words are the PC's own `WORDS` table; the ones here
 * are only for a PC too old to send them.
 */

export const DOCKER_WORDS = {
  title: "Docker",
  detail:
    "Jarvis can start and stop the containers it uses on this PC. They answer on this PC only, never the home network and never the internet.",
  unread: "Could not read this from your PC.",
  asking: "Asking your PC…",
  waitingLink: "Waiting for the connection to your PC.",
  opensCard: "Starting a service asks for your approval on the PC.",
  running: "Running",
  stopped: "Stopped",
  notHere: "Not on this PC yet",
  notOurs: "Not one of Jarvis's",
};

const text = (v) => (typeof v === "string" ? v.trim() : "");

/**
 * The PC's answer as the card draws it. `available` is false for anything that
 * is not the PC's shape: never an empty, healthy-looking list.
 */
export function dockerView(raw) {
  const words = {};
  const sent = raw && typeof raw.words === "object" && raw.words ? raw.words : {};
  for (const [key, value] of Object.entries(sent)) {
    if (text(value)) words[key] = text(value);
  }
  const auto = raw && typeof raw.auto_start === "object" && raw.auto_start;
  const out = {
    available: Boolean(raw) && typeof raw.docker === "boolean",
    docker: Boolean(raw && raw.docker === true),
    words,
    why: text(raw && raw.why),
    auto: auto
      ? {
          on: auto.on === true,
          waiting: auto.waiting === true,
          last: text(auto.last && auto.last.message),
        }
      : null,
    services: [],
  };
  for (const s of Array.isArray(raw && raw.services) ? raw.services : []) {
    const key = text(s && s.service);
    if (!key) continue;
    out.services.push({
      key,
      provides: text(s.provides),
      published: text(s.published),
      why: text(s.why),
      ours: s.ours === true,
      present: s.present === true,
      running: s.running === true,
      canStart: s.can_start === true,
      canStop: s.can_stop === true,
    });
  }
  return out;
}

export function stateWord(s) {
  if (!s.present) return DOCKER_WORDS.notHere;
  if (!s.ours) return DOCKER_WORDS.notOurs;
  return s.running ? DOCKER_WORDS.running : DOCKER_WORDS.stopped;
}

/**
 * Which buttons a row gets. A container that is not Jarvis's own gets none.
 * Start and Stop both wait for a live link (rule 4, the design note's section
 * 3.5: no exception because it is only a container).
 */
export function rowButtons(s, { live, busy }) {
  if (!s.present || !s.ours) return null;
  return {
    start: live && !busy && s.canStart && !s.running,
    stop: live && !busy && s.canStop && s.running,
  };
}

/** Turning it OFF is never held; turning it ON raises a card and is. */
export function autoEnabled(auto, { live, busy }) {
  if (!auto || busy) return false;
  if (auto.on) return true;
  return live && !auto.waiting;
}
