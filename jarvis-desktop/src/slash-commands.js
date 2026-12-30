/*
 * Typing "/" in the ask box lists shortcuts (the owner, 2026-12-30). Picking
 * one puts the start of an ordinary sentence in the box; nothing is sent until
 * he presses Enter, so it goes through the same checks as typed words. "Find
 * anything" is first, so "/" then Enter still opens the finder.
 *
 * The phone's copy of this list is ui/parts/SlashCommands.kt;
 * backend/test_slash_shortcuts.py keeps the two the same.
 */
export const SLASH_COMMANDS = [
  { command: "/find", label: "Find anything", text: "" },
  { command: "/remind", label: "Set a reminder", text: "remind me to " },
  { command: "/timer", label: "Start a timer", text: "set a timer for " },
  { command: "/alarm", label: "Set an alarm", text: "set an alarm for " },
  { command: "/note", label: "Write a note", text: "make a note: " },
  { command: "/reminders", label: "Show my reminders", text: "what reminders do I have" },
  { command: "/shopping", label: "Show my shopping list", text: "what's on my shopping list" },
  { command: "/focus", label: "Start a focus session", text: "start a focus session for 25 minutes" },
  { command: "/briefing", label: "Give me my briefing", text: "briefing" },
  { command: "/weather", label: "Check the weather", text: "what's the weather" },
  { command: "/help", label: "What Atlas can do", text: "what can you do" },
];

/** The shortcuts to show for what is in the box, or [] for no list at all. */
export function slashMatches(value) {
  const typed = String(value || "").toLowerCase();
  if (!/^\/[a-z]*$/.test(typed)) return [];
  return SLASH_COMMANDS.filter((c) => c.command.startsWith(typed));
}

/**
 * The list under the ask box. `deps`: prompt, list (an empty element),
 * openFinder(), resize(), filled() and canOpen().
 */
export function mountSlashMenu({ prompt, list, openFinder, resize, filled, canOpen }) {
  if (!prompt || !list) return null;
  let shown = [];
  let current = 0;

  function hide() {
    if (list.hidden) return;
    shown = [];
    list.hidden = true;
    list.replaceChildren();
    prompt.removeAttribute("aria-activedescendant");
    resize();
  }

  function mark() {
    [...list.children].forEach((row, i) => {
      row.setAttribute("aria-selected", String(i === current));
    });
    const row = list.children[current];
    if (!row) return;
    prompt.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({ block: "nearest" });
  }

  function paint() {
    shown = canOpen() ? slashMatches(prompt.value) : [];
    if (!shown.length) return hide();
    current = 0;
    list.replaceChildren(...shown.map((item, i) => {
      const row = document.createElement("li");
      row.id = `slash-${item.command.slice(1)}`;
      row.className = "slash-row";
      row.setAttribute("role", "option");
      const name = document.createElement("span");
      name.className = "slash-name";
      name.textContent = item.command;
      const what = document.createElement("span");
      what.textContent = item.label;
      row.append(name, what);
      // mousedown, so the box never loses focus on the way.
      row.addEventListener("mousedown", (event) => {
        event.preventDefault();
        current = i;
        pick();
      });
      return row;
    }));
    list.hidden = false;
    mark();
    resize();
  }

  function pick() {
    const item = shown[current];
    if (!item) return;
    prompt.value = item.text;
    hide();
    filled();
    if (!item.text) return openFinder();
    prompt.focus();
    prompt.setSelectionRange(item.text.length, item.text.length);
  }

  prompt.addEventListener("input", paint);
  prompt.addEventListener("blur", hide);
  // Capture phase on the document, so Enter does not send "/rem" and Escape
  // closes the list before it can hide the bar.
  document.addEventListener("keydown", (event) => {
    if (list.hidden || event.target !== prompt) return;
    if (!slashMatches(prompt.value).length) return hide();
    const take = () => {
      event.preventDefault();
      event.stopImmediatePropagation();
    };
    if (event.key === "Escape") {
      take();
      hide();
    } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      take();
      current = (current + (event.key === "ArrowDown" ? 1 : shown.length - 1)) % shown.length;
      mark();
    } else if ((event.key === "Enter" && !event.shiftKey) || event.key === "Tab") {
      if (event.shiftKey) return;
      take();
      pick();
    }
  }, true);

  return { hide, isOpen: () => !list.hidden };
}
