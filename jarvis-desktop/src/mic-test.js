/**
 * Settings -> Voice -> "Test my microphone" (2026-12-30). The app measures
 * loudness only (mic_test.rs) and gives a verdict by name; the words are here.
 * The phone has the same test and the same words (voice/MicTest.kt), held
 * equal by tests/mic-test.mjs.
 *
 * @module mic-test
 */

export const TITLE = "Test my microphone";
export const DETAIL =
  "Takes about 20 seconds: stay quiet first, then talk normally. It compares how loud your " +
  "voice is with how loud the room is. Nothing is kept or sent.";

export const STEPS = Object.freeze({
  opening: "Opening the microphone…",
  quiet: "Stay quiet, so Atlas can hear the room.",
  talk: "Now talk normally, from where you usually are.",
});

export const VERDICTS = Object.freeze({
  tooQuiet:
    "Too quiet: Atlas would not hear you. Move closer, speak up, or turn down whatever is " +
    "making noise. Then test again.",
  onlyJust: "Only just: move closer or quieten the room.",
  good: "Good: your voice stands out from the room.",
  // This one is the PC's own: Windows blocks a microphone in another place.
  silent:
    "The microphone gave no sound at all. Check its mute switch. Then check Windows Settings, " +
    "Privacy & security, Microphone: desktop apps must be allowed to use it.",
});

export function secondsLine(seconds) {
  return seconds === 1 ? "1 second left" : `${seconds} seconds left`;
}

/** The sentence for a test that ended without a verdict. */
export function problemLine(problem) {
  const why = String(problem || "").trim().replace(/\.$/, "");
  return `The microphone could not be tested${why ? `: ${why}` : ""}.`;
}

/** What to show for one answer from the app: a line, a countdown, a level. */
export function view(now) {
  const step = STEPS[now?.phase];
  if (step) {
    return {
      running: true,
      line: step,
      count: now.phase === "opening" ? "" : secondsLine(now.secondsLeft),
      level: Number(now.level) || 0,
    };
  }
  const line = now?.phase === "done" ? VERDICTS[now.verdict] || problemLine(now.problem) : "";
  return { running: false, line, count: "", level: 0 };
}

export function mount(root, invoke) {
  const el = (tag, cls, text = "") => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.textContent = text;
    return node;
  };
  const button = el("button", "btn", TITLE);
  button.type = "button";
  // The step is read out once; the countdown beside it is not, every second.
  const line = el("p", "sc-line");
  line.setAttribute("role", "status");
  const count = el("p", "note");
  const meter = el("div", "progress-track");
  const fill = el("div", "progress-fill");
  meter.setAttribute("aria-hidden", "true");
  meter.append(fill);
  const row = el("div", "row");
  row.append(button);
  root.append(el("h3", "subhead", TITLE), el("p", "note", DETAIL), row, line, count, meter);

  let poll = null;

  function show(v) {
    if (line.textContent !== v.line) line.textContent = v.line;
    count.textContent = v.count;
    count.hidden = !v.count;
    meter.hidden = !v.running;
    fill.style.width = `${Math.round(v.level * 100)}%`;
    button.textContent = v.running ? "Stop the test" : v.line ? "Test again" : TITLE;
  }

  function stop(v) {
    clearInterval(poll);
    poll = null;
    show(v);
  }

  async function tick() {
    try {
      const v = view(await invoke("mic_test_now"));
      if (!poll) return; // stopped while this was being asked
      if (v.running) show(v);
      else stop(v);
    } catch (error) {
      if (poll) stop({ running: false, line: problemLine(error?.message || error), count: "", level: 0 });
    }
  }

  button.addEventListener("click", async () => {
    if (poll) {
      stop(view(null));
      invoke("cancel_mic_test").catch(() => {});
      return;
    }
    button.disabled = true;
    try {
      await invoke("start_mic_test");
      show(view({ phase: "opening" }));
      poll = setInterval(tick, 200);
    } catch (error) {
      // The app's own sentence: who has the microphone now.
      stop({ running: false, line: String(error?.message || error), count: "", level: 0 });
    }
    button.disabled = false;
  });
  window.addEventListener("pagehide", () => {
    if (poll) invoke("cancel_mic_test").catch(() => {});
  });
  show(view(null));
}

const root = typeof document === "undefined" ? null : document.getElementById("mic-test");
const invoke = globalThis.__TAURI__?.core?.invoke;
if (root && invoke) mount(root, invoke);
