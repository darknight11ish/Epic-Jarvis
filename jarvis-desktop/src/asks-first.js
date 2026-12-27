/**
 * "What asks first" - the words and the reading of the PC's answer (the
 * owner's decisions of 2026-09-26, after the approvals audit; JARVIS-API.md
 * section 32; backend jarvis_asks_first.py). asks-first-settings.js draws it
 * in Settings; the phone says the same words (net/AsksFirst.kt), and both
 * are checked against tests/fixtures/asks-first-cases.json, made by the real
 * backend.
 *
 * What the owner can do here:
 *  - see every action Jarvis can take and whether it asks first, grouped,
 *    in the PC's own words;
 *  - "Ask me first" on the short safe list: ON makes it stricter, at once,
 *    never held on a stale link; OFF lets it go ahead without asking - on the
 *    PC only, one approval card that needs Windows Hello, held on a stale
 *    link. The PC refuses anything off the list, and so does Rust;
 *  - "Lights, plugs and fans without a card": ON is one approval card (held
 *    on a stale link), OFF is at once.
 *  - Lockdown (2026-09-28): one tap makes every way out of the PC ask first,
 *    or stop. ON is at once, never held (set_asks_first with the action
 *    "lockdown" and ask: true - it only makes Jarvis ask more); OFF is the
 *    PC only, ONE loosening card that needs Windows Hello, held on a stale
 *    link. The phone can turn it on, never off.
 *
 * @module asks-first
 */

/** The page, the PC's words (jarvis_asks_first.py). */
export const TITLE = "What asks first";
export const DETAIL =
  "Everything Atlas can do that might need your OK, and whether it asks you first. " +
  "The PC writes this list from its own settings - the AI model does not write it. " +
  "\"Ask me first\" makes one ask every time, at once, from either app. Letting one " +
  "go ahead without asking is only for the short list below, only on the PC, and " +
  "takes an approval card and Windows Hello.";
export const MISSING =
  "Your PC's Jarvis cannot show what asks first yet - run apply-patches.ps1 on the PC.";
export const SWITCH_LABEL = "Ask me first";
export const WAITING =
  "Waiting for your yes on the approval card, and Windows Hello, on your PC.";
export const PHONE_LOOSEN =
  "To let this go ahead without asking, use the PC: Settings, What asks first. " +
  "It takes an approval card and Windows Hello.";
export const LIGHTS_LABEL = "Lights, plugs and fans without a card";
export const LIGHTS_DETAIL =
  "When you name a light, plug or fan yourself - \"turn off the kitchen light\" - Jarvis " +
  "switches it without an approval card. Locks, doors, alarms, covers and garage doors " +
  "always ask, each with a card of its own, and so does everything after Atlas has " +
  "read outside text in the chat. Turning this on shows you an approval card first; " +
  "turning it off happens at once.";
export const LIGHTS_WAITING = "Waiting for your yes on the approval card, on your PC or phone.";

/** The desktop's own line when the PC did not see this request come from itself. */
export const NOT_HERE =
  "Atlas did not see this request come from the PC itself, so it will not let this go " +
  "ahead without asking from here.";
/** While another loosening card waits: one at a time. */
export const ONE_AT_A_TIME = "Answer the card that is waiting first.";
export const STALE = "Waiting for the link to catch up. Nothing can be sent until it does.";

/** The actions the apps may switch - jarvis_asks_first.SWITCHABLE. */
export const SWITCHABLE = Object.freeze([
  "calendar_read", "email_read", "notes_search", "home_read",
  "append_obsidian_daily", "append_logseq_journal", "create_joplin_note",
  // 2026-10-08: the five rows the audit found running without asking and
  // switchable nowhere. browse_model_catalog (leaves this PC) and
  // rollback_model (the undo for a switch must never wait) stay off the list.
  "read_files_readonly", "read_joplin_note", "read_logseq_page",
  "create_logseq_page", "power_manage",
  // 2026-11-10 23:00 PT, the owner's "make GitHub reads card-free": the one
  // action the four GitHub read tools share. Loosening it turns "Read your
  // GitHub" to don't-ask (ONE card + Windows Hello); tightening asks first
  // again at once. READS ONLY - nothing on GitHub changes.
  "github_inspect",
  // 2026-12-12, the owner's phone trust levels: opening an app they named or
  // pressing a media key, and reading the screen of an app they named; and
  // reading a window they named on the PC (ships asking).
  "phone_everyday", "phone_screen_read", "computer_read_named",
]);

/**
 * "Reading a website you named" (2026-12-12, the owner's trust levels): its
 * own block with three choices, sent as {"action": BROWSER_ACTION, "mode"}.
 * "ask" is at once from anywhere; "app" and "file" are one always-checked
 * card, asked for from either app (2026-12-20) and shut while Lockdown is on.
 */
export const BROWSER_ACTION = "browser_read_named";
export const BROWSER_MODES = Object.freeze(["ask", "app", "file"]);
export const BROWSER_LOCKED = "Lockdown is on, so Atlas can only ask before reading a website. Turn Lockdown off first to choose one of the other two.";

/**
 * "Notes Atlas keeps about your apps" (2026-12-13): its own block with three
 * choices, sent as {"action": APP_NOTES_ACTION, "mode"}, and a Forget on each
 * saved note, sent as {"action": APP_NOTES_ACTION, "forget": id}. "offer" and
 * "off" are at once from anywhere; "auto" is one always-checked card, asked
 * for from either app (2026-12-20) and shut while Lockdown is on. Forget is at
 * once from anywhere.
 */
export const APP_NOTES_ACTION = "app_notes";
export const APP_NOTES_MODES = Object.freeze(["offer", "auto", "off"]);
export const APP_NOTES_LOCKED = "Lockdown is on, so Atlas cannot save app notes by itself. Turn Lockdown off first to choose that.";
export const APP_NOTES_NONE = "No app notes are saved yet.";
export const APP_NOTES_FORGET_ASK = (app) =>
  `Forget this note about ${app || "this app"}? This cannot be undone.`;

/**
 * Every tool an app may switch ON - `jarvis_asks_first.TOOLS_SWITCHABLE`,
 * 75 at 2026-11-14 (74 at 2026-11-11, 67 at 2026-11-10; 60 at 2026-11-05: 48 at 2026-11-04, plus
 * the six on-demand GitHub tools that landed with the GitHub tools branch, the
 * four pack-manager tools, hands-free's send_text_message and the
 * approval-policy tool's own row; wave 13's carded github_create_repo made it
 * 61, 62 added project_read's own row, the read half of "Jarvis takes over dev
 * work", wave 16's three GitHub tools of 2026-11-10 - the read-only PR cockpit,
 * the carded merge and the carded fix-and-push - made it 65, wave 16E's two
 * local review gates made it 67, and the parity pass added the full
 * pull-request read plus six more carded writes). A DIFFERENT thing from
 * SWITCHABLE
 * (above): that is whether an offered tool asks first; this is whether it is
 * offered at all ([tools].enabled).
 *
 * Until 2026-11-04 this was "the Tier A + Tier B tools only" (the 2026-10-31
 * tiered ruling). The owner reversed the ON half: "few restrictions on its
 * tools beyond the core values of jarvis that have already been established,
 * particularly reverse engineer anything among other things". Every tool the
 * AI model can be offered is here now. The four that are NOT are the ones
 * whose own switch decides them (the data and maths sandbox, the product
 * check, and the two web-search conversation tools, which ride with Web
 * search) - a switch whose state the turn ignored would be a lie. The PC lists
 * them under `tools.not_switchable`.
 */
export const TOOLS_SWITCHABLE = Object.freeze([
  // Tier A (13)
  "calendar_read", "notes_search", "append_obsidian_daily", "create_joplin_note",
  "append_logseq_journal", "set_timer", "set_reminder", "todo_add", "todo_done",
  "coming_up", "cancel_scheduled", "snooze_scheduled", "edit_scheduled", "protect_from_jarvis", "github_search", "send_file_to_phone",
  // Changing the Atlas calendar from chat (2026-12-26); one card per event
  "calendar_write",
  // The Obsidian vault's three composites (2026-11-30, PR-N1)
  "vault_read", "vault_write", "vault_delete",
  // Quiz me (2026-12-02)
  "quiz_me",
  // Tier B (8)
  "email_check", "send_email", "draft_email", "tidy_inbox", "home_read",
  "home_control", "my_spending", "retirement_whatif",
  // Tier C, the raw and powerful ones (8; run_data_script has its own switch).
  // android_app is the Android builder's entry point (DEF-068, 2026-11-14): a
  // Gradle build runs another program, so it is Tier C and off by default.
  "shell_exec", "control_computer", "control_phone", "browser_control",
  "read_web_page", "read_web_pages", "web_archive", "connect_account", "rea_investigate", "android_app", "send_message",
  // The everyday helpers that used to be "not this slice" (9)
  "calculator", "memory_search", "file_read", "web_search", "my_files",
  "propose_plan", "change_setting", "feature_guide",
  // A picture card in the answer (2026-12-26): it draws and changes nothing.
  "show_visual",
  // Reading one file of code inside a folder you listed (2026-11-09): the read
  // half of "Jarvis takes over dev work", decided under file_read's own action
  "project_read",
  // The two local, cardless pre-push gates (2026-11-10, wave 16E): the review
  // packet and the repository record check. The switch is the only way in -
  // neither is in the shipped enabled list - and once on, neither raises a card
  // of its own: they only read a checkout on this PC and write nothing.
  "review_changes", "check_records",
  // Jarvis's own tools, which had no switch row at all before 2026-11-04 (25:
  // the original 12, plus the four pack-manager tools, hands-free's
  // send_text_message, the seventeen on-demand GitHub tools and the approval row)
  "goals_list", "goal_add", "goal_progress", "goal_done",
  "conversation_find", "conversation_open", "phone_apps", "plugin_list",
  "plugin_switch", "pack_list", "pack_inspect", "pack_install", "pack_remove",
  "send_text_message", "refresh_abilities", "self_portrait", "setup_quiz",
  // Your own GitHub, on demand (2026-11-03; a switch row since 2026-11-05),
  // including the carded repository create added 2026-11-09 and the three
  // tools of 2026-11-10: the read-only PR cockpit, the carded merge and the
  // carded fix-and-push
  "github_list", "github_read_file", "github_ci_status",
  "github_comment", "github_open_issue", "github_rerun_workflow",
  "github_create_repo", "github_pr_scan", "github_merge_pr",
  "github_fix_and_push",
  // Wave 16 parity (2026-11-10): the full pull-request read and the six more
  // carded writes of the 22:30/23:00 rulings, each with its own switch row.
  "github_pr_detail", "github_open_pr", "github_workflow",
  "github_issue_labels", "github_edit_pr", "github_pr_review",
  "github_issue_state",
  "approval_policy",
  // 2026-11-20: the plan store's own tools (PM2). The seed/import and the
  // work-item actions are switchable like any other tool; the list must
  // equal jarvis_asks_first.TOOLS_SWITCHABLE (83), which
  // backend/test_settings_switches.py enforces.
  "project_create", "project_seed_plan", "project_decompose_plan",
  "work_item_add", "work_item_update_status", "work_item_link_dependency",
  "project_checkpoint_reflect", "project_export_obsidian_hub",
]);
export const TOOLS_LABEL = "Let the AI use this";
export const TOOLS_DETAIL =
  "Which abilities the AI can use at all. This is separate from asking first, " +
  "above. Turning one on needs an approval card (Windows Hello, or your phone's " +
  "fingerprint). Turning it off is instant. \"Offer GitHub tools to the AI model\" turns " +
  "all twenty of them on or off together.";
export const TOOLS_PC_ONLY =
  "Offering a tool to the AI model can only be turned on from the PC (Settings, What asks " +
  "first). It takes one approval card - approve it on the PC with Windows Hello, or on " +
  "your phone with its own fingerprint or PIN.";
/**
 * The MASTER GitHub group switch (2026-11-10, the owner's ruling): ONE switch
 * that offers/removes the twenty tools together - the eighteen GitHub tools
 * and both local review gates. It is a SEPARATE object
 * in the PC's `tools.github_group`, NOT an item in `tools.items`, so the
 * per-tool list (and every app's count of it) does not change for it. Its id
 * is sent through the same `set_tool_enabled` command and POST body as a tool:
 * ON is one card plus Windows Hello on the PC, OFF is instant from either app.
 */
export const GITHUB_TOOLS_GROUP = "github_tools_group";
/** The row's fallback title if an older PC sends the object without one. */
export const GITHUB_TOOLS_GROUP_TITLE = "Offer GitHub tools to the AI model";
/**
 * FULL GITHUB MODE (2026-11-25, the owner's ask for "a full github mode ... full
 * parity with less restrictions and less cards"). ONE PC setting, drawn as its
 * own row beside the master group switch above. It is a SEPARATE object in the
 * PC's `tools.github_mode`, NOT an item in `tools.items`, and it rides the SAME
 * `set_tool_enabled` command and `POST /api/asks_first/tools` body as a tool,
 * with this id: ON is one card plus Windows Hello on the PC, OFF is one click
 * from either app. A PC that sends no `github_mode` object is an OLDER PC: the
 * page draws no row and invents no default.
 */
export const GITHUB_MODE = "github_mode";
/** The row's title, and the fallback words for a PC that sends neither. */
export const GITHUB_MODE_TITLE = "GitHub mode";
export const GITHUB_MODE_EFFECT =
  "Offers all twenty GitHub tools, and lets a GitHub question go to the cloud " +
  "without asking again. Asked in chat, turning it on also makes the fix loop ask " +
  "once for that chat, not once per file. Merge, push, open PR, comment, re-run, " +
  "create a repo, labels, edit and review each keep their own card.";
export const GITHUB_MODE_WHERE =
  "Settings, What asks first, on this PC - turning it on needs Windows Hello. Either " +
  "app can turn it off.";
/**
 * D4, the owner, 2026-11-04: every tool that is ON is listed, including one the
 * settings file switched on that this page has no switch row for. Since the
 * same day's ON decision the ONLY rows that land here are names this PC does
 * not know (a drop-in program's own tool) and, when the file happens to name
 * them, the four whose own switch decides them. Those rows are OFF switches
 * only - turning one back on is a hand edit of [tools].enabled, and the PC's
 * own "why" under the row says so.
 */
export const TOOLS_ELSEWHERE_LABEL = "Also on in your settings file";
export const TOOLS_ELSEWHERE_OFF =
  "Off now. This page has no switch to turn it back on: add it back to [tools].enabled in " +
  "jarvis-framework.toml on this PC by hand, then restart Jarvis.";
/** The four tools that have no switch of their own (`tools.not_switchable`). */
export const TOOLS_NOT_SWITCHABLE_LABEL = "Not a switch on this page";

/** Lockdown (2026-09-28): the PC's words (jarvis_asks_first.py LOCKDOWN_*). */
export const LOCKDOWN_ACTION = "lockdown";
export const LOCKDOWN_LABEL = "Lockdown";
export const LOCKDOWN_DETAIL =
  "One tap stops anything leaving your PC without asking: web, email, calendar, " +
  "smart home, news, cloud AI, chatbots, online weather and the rest. Turning it off needs an approval " +
  "card and Windows Hello on the PC.";
export const LOCKDOWN_ON_SAYS =
  "Lockdown is on: everything that would leave this PC asks you first, and anything that " +
  "runs by itself (\"tell me when\", news, the briefing's calendar and email, chatbot " +
  "conversations, the online weather) has stopped.";
export const LOCKDOWN_OFF_SAYS = "Lockdown is off: everything asks first as your settings say.";
export const LOCKDOWN_ON_LABEL = "Turn on Lockdown";
export const LOCKDOWN_OFF_LABEL = "Turn off Lockdown";
export const LOCKDOWN_PC_ONLY =
  "Lockdown can only be turned off on the PC (Settings, What asks first), with an approval " +
  "card and Windows Hello.";
export const LOCKDOWN_WAITING =
  "Waiting for your yes on the approval card, and Windows Hello, on your PC.";
/** The Jarvis bar's strip while Lockdown is on (index.html #lockdown-strip). */
export const LOCKDOWN_BAR_LABEL = "Lockdown is on";
export const LOCKDOWN_BAR_LINE =
  "Everything that would leave this PC asks you first, and anything that runs by itself has " +
  "stopped. To turn it off: Settings, What asks first.";
export const LOCKDOWN_ROW_NOTE =
  "Lockdown is on, so this asks you first - or stops, if it runs by itself.";

const text = (v) => (typeof v === "string" ? v : "");

function readSwitch(s) {
  if (!s || typeof s !== "object" || typeof s.asks !== "boolean") return null;
  return { asks: s.asks, canLoosen: s.can_loosen === true };
}

function readRow(r) {
  return {
    id: text(r.id),
    action: text(r.action),
    title: text(r.title),
    says: text(r.says),
    note: text(r.note),
    fixed: r.fixed === true,
    lights: r.lights === true,
    lockdown: r.lockdown === true,
    switch: SWITCHABLE.includes(text(r.action)) ? readSwitch(r.switch) : null,
  };
}

function readLights(l) {
  if (!l || typeof l !== "object" || typeof l.on !== "boolean") return null;
  const last = l.last && typeof l.last === "object" ? l.last : null;
  return {
    on: l.on,
    waiting: l.waiting === true,
    last: last ? text(last.message) : "",
    lastOutcome: last ? text(last.outcome) : "",
    why: text(l.why),
  };
}

function readToolItem(i) {
  const last = i.last && typeof i.last === "object" ? i.last : null;
  return {
    id: text(i.id),
    title: text(i.title),
    group: text(i.group),
    on: i.on === true,
    waiting: i.waiting === true,
    last: last ? text(last.message) : "",
    lastOutcome: last ? text(last.outcome) : "",
    // Only the "also on" rows carry these (D4, 2026-11-04): the PC says
    // switchable: false and gives its own plain reason under the row.
    switchable: i.switchable === true,
    why: text(i.why),
  };
}

/** `view.lockdown` - Lockdown's state; null from a PC without it. */
function readLockdown(k) {
  if (!k || typeof k !== "object" || typeof k.on !== "boolean") return null;
  const last = k.last && typeof k.last === "object" ? k.last : null;
  return {
    on: k.on,
    waiting: k.waiting === true,
    last: last ? text(last.message) : "",
    lastOutcome: last ? text(last.outcome) : "",
    why: text(k.why),
    says: text(k.says) || (k.on ? LOCKDOWN_ON_SAYS : LOCKDOWN_OFF_SAYS),
    canTurnOff: k.can_turn_off === true,
  };
}

/** `view.tools` - the "Let the AI use this" switches, desktop only. */
function readTools(t) {
  if (!t || typeof t !== "object" || !Array.isArray(t.items)) {
    return { canEnable: false, items: [], groups: [], vault: null, extra: [],
      notSwitchable: null, githubMode: null };
  }
  const items = t.items.filter((i) => i && typeof i === "object").map(readToolItem);
  // D4, 2026-11-04: every tool that is ON, including ones with no switch row
  // above. A PC older than this sends no `extra`, so the page simply has none.
  const extra = Array.isArray(t.extra)
    ? t.extra.filter((i) => i && typeof i === "object").map(readToolItem)
    : [];
  const groups = Array.isArray(t.groups)
    ? t.groups.filter((g) => g && typeof g === "object")
      .map((g) => ({ title: text(g.title), ids: Array.isArray(g.ids) ? g.ids.map(text) : [] }))
    : [];
  const v = t.vault && typeof t.vault === "object" ? t.vault : null;
  const vault = v ? {
    id: text(v.id) || "vault_organizer",
    kind: text(v.kind) || "switch",
    title: text(v.title),
    group: text(v.group),
    what: text(v.what),
    on: v.on === true,
    waiting: v.waiting === true,
    canEnable: v.can_enable === true,
    last: v.last && typeof v.last === "object" ? text(v.last.message) : "",
    lastOutcome: v.last && typeof v.last === "object" ? text(v.last.outcome) : "",
  } : null;
  // 2026-11-04: the tools with no switch of their own (their own switch decides
  // them). The PC's own `why` explains; `ids` are the three names.
  const n = t.not_switchable && typeof t.not_switchable === "object" ? t.not_switchable : null;
  const labels = n && n.labels && typeof n.labels === "object" ? n.labels : {};
  const notSwitchable = n ? {
    ids: Array.isArray(n.ids) ? n.ids.map(text) : [],
    labels: Object.fromEntries(Object.entries(labels).map(([k, v]) => [k, text(v)])),
    why: text(n.why),
  } : null;
  // Q7 (2026-11-06): the tools this build offers that the owner's own
  // [tools].enabled does not name, with the pill's own words. A PC older than
  // this sends no `new_off`, so the page simply has none. Read-only: the pill
  // is a signpost, and turning one on is still its own card.
  const no = t.new_off && typeof t.new_off === "object" ? t.new_off : null;
  const newOff = no ? {
    label: text(no.label) || "New — currently off",
    why: text(no.why),
    items: Array.isArray(no.items)
      ? no.items.filter((i) => i && typeof i === "object")
        .map((i) => ({ id: text(i.id), title: text(i.title) }))
      : [],
  } : null;
  // The master GitHub group switch (2026-11-10): a separate object beside
  // `vault`, never an item - an older PC sends none and the page simply has
  // no group row.
  const gg = t.github_group && typeof t.github_group === "object" ? t.github_group : null;
  const ggLast = gg && gg.last && typeof gg.last === "object" ? gg.last : null;
  const githubGroup = gg ? {
    id: text(gg.id) || GITHUB_TOOLS_GROUP,
    title: text(gg.title) || GITHUB_TOOLS_GROUP_TITLE,
    group: text(gg.group),
    what: text(gg.what),
    tools: Array.isArray(gg.tools) ? gg.tools.map(text) : [],
    on: gg.on === true,
    // A partial list (some of the ten on) must never draw as ON. The PC owns
    // the two flags; the JS only draws them.
    partial: gg.partial === true,
    onCount: Number.isFinite(gg.on_count) ? gg.on_count : 0,
    total: Number.isFinite(gg.total) ? gg.total : 10,
    waiting: gg.waiting === true,
    canEnable: gg.can_enable === true,
    last: ggLast ? text(ggLast.message) : "",
    lastOutcome: ggLast ? text(ggLast.outcome) : "",
  } : null;
  // FULL GITHUB MODE (2026-11-25): a separate object beside `vault` and
  // `github_group`, never an item. Its five keys are the whole contract - `on`,
  // `can_enable`, `effect`, `where` (and the object's own name) - and a PC
  // older than it sends none, which draws no row at all. The words are the
  // PC's own; the fallbacks are the contract's, for a half-updated PC.
  const gm = t.github_mode && typeof t.github_mode === "object" ? t.github_mode : null;
  const githubMode = gm ? {
    on: gm.on === true,
    canEnable: gm.can_enable === true,
    effect: text(gm.effect) || GITHUB_MODE_EFFECT,
    where: text(gm.where) || GITHUB_MODE_WHERE,
  } : null;
  return { canEnable: t.can_enable === true, items, groups, vault, extra, notSwitchable,
    newOff, githubGroup, githubMode };
}

/**
 * `get_asks_first`'s answer, read. `available: false` with `why` from a PC
 * without it. A row whose switch names an action off the short list gets no
 * switch - the PC would refuse it anyway.
 */
export function readAsksFirst(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false || !Array.isArray(a.groups)) {
    return { available: false, why: text(a.why) || MISSING, groups: [] };
  }
  const groups = a.groups
    .filter((g) => g && typeof g === "object" && Array.isArray(g.rows))
    .map((g) => ({ title: text(g.title), rows: g.rows.filter((r) => r && typeof r === "object").map(readRow) }));
  const w = a.waiting && typeof a.waiting === "object" ? a.waiting : null;
  const last = a.last && typeof a.last === "object" ? a.last : null;
  return {
    available: true,
    why: "",
    title: text(a.title) || TITLE,
    detail: text(a.detail) || DETAIL,
    groups,
    canLoosen: a.can_loosen === true,
    waiting: w ? { action: text(w.action), title: text(w.title), said: text(w.said) || WAITING } : null,
    last: last ? { outcome: text(last.outcome), action: text(last.action), message: text(last.message) } : null,
    lights: readLights(a.lights),
    tools: readTools(a.tools),
    level: readLevel(a.level),
    lockdown: readLockdown(a.lockdown),
    offline: readOffline(a.offline),
    browser: readBrowser(a.browser),
    appNotes: readAppNotes(a.app_notes),
  };
}

/** The security level's action name (2026-12-26, jarvis_security_level.py). */
export const SECURITY_LEVELS = Object.freeze(["minimal", "moderate", "maximum"]);

/** `view.level`, read. null from a PC without security levels. */
export function readLevel(l) {
  if (!l || typeof l !== "object" || !SECURITY_LEVELS.includes(l.level)
      || !Array.isArray(l.choices)) return null;
  const choices = l.choices
    .filter((c) => c && typeof c === "object" && SECURITY_LEVELS.includes(c.id))
    .map((c) => ({ id: c.id, label: text(c.label), says: text(c.says), lower: c.lower === true }));
  const w = l.waiting && typeof l.waiting === "object" ? l.waiting : null;
  const last = l.last && typeof l.last === "object" ? l.last : null;
  return {
    level: l.level,
    title: text(l.title),
    detail: text(l.detail),
    flexible: text(l.flexible),
    why: text(l.why),
    choices,
    waiting: w ? { level: text(w.level), said: text(w.said) } : null,
    last: last ? text(last.message) : "",
  };
}

/**
 * The security level's box: {show, lines, choices: [{..., checked,
 * disabled}]}. A higher level is never held (it only makes Atlas ask more);
 * a lower one needs one approval card, so it needs a live link and no card
 * already waiting.
 */
export function levelView(l, live) {
  if (!l) return { show: false, lines: [], choices: [] };
  const lines = [];
  if (l.why) lines.push(l.why);
  if (l.waiting) lines.push(l.waiting.said);
  else if (l.last) lines.push(l.last);
  if (!live && !l.waiting && l.choices.some((c) => c.lower)) lines.push(STALE);
  const choices = l.choices.map((c) => ({
    ...c,
    checked: c.id === l.level,
    disabled: c.lower ? (!live || Boolean(l.waiting)) : false,
  }));
  return { show: true, lines, choices };
}

/** `view.browser`, read. null from a PC older than 2026-12-12. */
export function readBrowser(b) {
  if (!b || typeof b !== "object" || !BROWSER_MODES.includes(b.mode)
      || !Array.isArray(b.choices)) return null;
  const choices = b.choices
    .filter((c) => c && typeof c === "object" && BROWSER_MODES.includes(c.id))
    .map((c) => ({ id: c.id, label: text(c.label), pros: text(c.pros), cons: text(c.cons) }));
  const w = b.waiting && typeof b.waiting === "object" ? b.waiting : null;
  const last = b.last && typeof b.last === "object" ? b.last : null;
  return {
    mode: b.mode,
    on: b.on === true,
    label: text(b.label),
    detail: text(b.detail),
    why: text(b.why),
    choices,
    fileSays: text(b.file_says),
    fileHelp: text(b.file_help),
    waiting: w ? { mode: text(w.mode), said: text(w.said) } : null,
    last: last ? text(last.message) : "",
    canLoosen: b.can_loosen === true,
  };
}

/** `view.appNotes`, read. null from a PC older than 2026-12-13. */
export function readAppNotes(n) {
  if (!n || typeof n !== "object" || !APP_NOTES_MODES.includes(n.mode)
      || !Array.isArray(n.choices)) return null;
  const choices = n.choices
    .filter((c) => c && typeof c === "object" && APP_NOTES_MODES.includes(c.id))
    .map((c) => ({ id: c.id, label: text(c.label), pros: text(c.pros), cons: text(c.cons) }));
  const notes = (Array.isArray(n.notes) ? n.notes : [])
    .filter((x) => x && typeof x === "object" && /^[A-Za-z0-9_-]{1,64}$/.test(String(x.id)))
    .map((x) => ({ id: String(x.id), app: text(x.app), text: text(x.text), how: text(x.how) }));
  const w = n.waiting && typeof n.waiting === "object" ? n.waiting : null;
  const last = n.last && typeof n.last === "object" ? n.last : null;
  return {
    mode: n.mode,
    label: text(n.label),
    detail: text(n.detail),
    why: text(n.why),
    choices,
    notes,
    waiting: w ? { mode: text(w.mode), said: text(w.said) } : null,
    last: last ? text(last.message) : "",
    canLoosen: n.can_loosen === true,
  };
}

/**
 * The app-notes block: {show, lines, choices: [{id, label, pros, cons,
 * checked, disabled}], notes, empty}. "offer" and "off" are never held;
 * "auto" needs Lockdown off, a live link, and no card already waiting.
 */
export function appNotesView(n, live) {
  if (!n) return { show: false, lines: [], choices: [], notes: [], empty: "" };
  const lines = [];
  if (n.why) lines.push(n.why.charAt(0).toUpperCase() + n.why.slice(1) + ".");
  if (n.waiting) lines.push(n.waiting.said);
  else if (n.last) lines.push(n.last);
  if (!n.canLoosen) lines.push(APP_NOTES_LOCKED);
  else if (!live && !n.waiting) lines.push(STALE);
  const choices = n.choices.map((c) => ({
    ...c,
    checked: c.id === n.mode,
    disabled: c.id === "auto" ? (!n.canLoosen || !live || Boolean(n.waiting)) : false,
  }));
  return { show: true, lines, choices, notes: n.notes,
    empty: n.notes.length ? "" : APP_NOTES_NONE };
}

/**
 * The browser block: {show, lines, choices: [{id, label, pros, cons, checked,
 * disabled}]}. "Always ask" is never held; the other two need Lockdown off, a
 * live link, and no card already waiting.
 */
export function browserView(b, live) {
  if (!b) return { show: false, lines: [], choices: [] };
  const lines = [];
  if (b.why) lines.push(b.why.charAt(0).toUpperCase() + b.why.slice(1) + ".");
  if (b.waiting) lines.push(b.waiting.said);
  else if (b.last) lines.push(b.last);
  if (b.mode === "file") {
    lines.push(b.on ? "Your settings file has the line, so it is on."
      : `It is off until you add the line yourself. ${b.fileHelp}`);
  }
  if (!b.canLoosen) lines.push(BROWSER_LOCKED);
  else if (!live && !b.waiting) lines.push(STALE);
  const choices = b.choices.map((c) => ({
    ...c,
    checked: c.id === b.mode,
    disabled: c.id === "ask" ? false : (!b.canLoosen || !live || Boolean(b.waiting)),
  }));
  return { show: true, lines, choices };
}

/**
 * Lockdown's box: {show, on, lines, button: {label, ask, disabled} | null}.
 * `ask` is what set_asks_first sends: true turns it on (never held - it only
 * makes Jarvis ask more), false asks for the ONE card that turns it off -
 * only when the PC says this app may, on a live link, and not while that
 * card already waits.
 */
export function lockdownView(k, live) {
  if (!k) return { show: false, on: false, lines: [], button: null };
  const lines = [k.says];
  if (k.why) lines.push(k.why.charAt(0).toUpperCase() + k.why.slice(1) + ".");
  if (k.waiting) lines.push(LOCKDOWN_WAITING);
  else if (k.last && k.lastOutcome !== "off") lines.push(k.last);
  if (!k.on) {
    return { show: true, on: false, lines, button: { label: LOCKDOWN_ON_LABEL, ask: true,
      disabled: false } };
  }
  if (!k.canTurnOff) {
    lines.push(LOCKDOWN_PC_ONLY);
    return { show: true, on: true, lines, button: null };
  }
  if (!live && !k.waiting) lines.push(STALE);
  return { show: true, on: true, lines, button: { label: LOCKDOWN_OFF_LABEL, ask: false,
    disabled: k.waiting || !live } };
}

/** Offline mode (2026-12-22, jarvis_offline.py): the route's action name. */
export const OFFLINE_ACTION = "offline";

/** `view.offline` - offline mode's state; null from a PC without it. */
export function readOffline(o) {
  if (!o || typeof o !== "object" || typeof o.on !== "boolean") return null;
  const t = (v) => (typeof v === "string" ? v : "");
  return { on: o.on, waiting: o.waiting === true, label: t(o.label) || "Offline mode",
    detail: t(o.detail), says: t(o.says), why: t(o.why), last: t(o.last) };
}

/**
 * Offline mode's box: {show, on, lines, button}. On is never held; off (it
 * raises a card) is held on a stale link and while that card waits.
 */
export function offlineView(o, live) {
  if (!o) return { show: false, on: false, lines: [], button: null };
  const lines = [o.says];
  if (o.why) lines.push(o.why);
  if (o.waiting) lines.push("Waiting for your yes on the approval card.");
  else if (o.last) lines.push(o.last);
  if (!o.on) {
    return { show: true, on: false, lines,
      button: { label: "Turn on offline mode", ask: true, disabled: false } };
  }
  if (!live && !o.waiting) lines.push(STALE);
  return { show: true, on: true, lines,
    button: { label: "Turn off offline mode", ask: false, disabled: o.waiting || !live } };
}

/** A row's first line: "Read your calendar - Does it without asking". */
export function rowLine(row) {
  return `${row.title} - ${row.says}`;
}

/**
 * One "Ask me first" switch: {checked, disabled, lines, loosens}. Checked
 * while it asks, and while a card to loosen it waits (nothing has changed
 * yet). Checking it (stricter) is never held. Unchecking it (looser) needs
 * the PC to say this app may loosen, a live link, and no other loosening
 * card waiting.
 */
export function switchView(row, view, live) {
  const s = row && row.switch;
  if (!s) return null;
  const waitingHere = Boolean(view.waiting && view.waiting.action === row.action);
  const checked = s.asks || waitingHere;
  const lines = [];
  let disabled = false;
  if (waitingHere) {
    lines.push(view.waiting.said || WAITING);
    disabled = true;
  } else if (checked) {
    if (!s.canLoosen) {
      // Lockdown says why on the row itself (its note); otherwise, not the PC.
      if (!row.lockdown) lines.push(NOT_HERE);
      disabled = true;
    } else if (view.waiting) {
      lines.push(ONE_AT_A_TIME);
      disabled = true;
    } else if (!live) {
      lines.push(STALE);
      disabled = true;
    }
  }
  if (view.last && view.last.action === row.action && view.last.message
      && view.last.outcome !== "loosened" && !waitingHere) {
    lines.push(view.last.message);
  }
  return { checked, disabled, lines, loosens: checked };
}

/**
 * One "Let the AI use this" switch: {checked, disabled, lines}. Checked while
 * offered, and while a card to offer it waits. Unchecking it (OFF) is never
 * held. Checking it (ON) needs the PC to say this app may enable (so the
 * phone is read-only), a live link, and no other tool's card waiting.
 * 2026-11-04: EVERY tool the model can be offered is drawn with this switch.
 */
/**
 * SEVERAL TOOLS, ONE CARD (the owner, 2026-12-01: "one windows hello can
 * activate as many as I want"). The ticked OFF rows go to the PC in ONE
 * request; the PC raises ONE card naming every one of them, and one Windows
 * Hello turns exactly those on. Returns {ids, label, disabled, line}: `ids`
 * keeps only tools that are still off and still drawn, so a tick on a row that
 * has since turned on (or vanished) is never sent.
 */
export const PICK_MANY_HINT =
  "Tick the abilities you want, then turn them all on with ONE card and one Windows Hello.";
export const PICK_MANY_MAX = 60;
export function pickedToolsView(tools, picked, live) {
  const off = new Set((tools && tools.items ? tools.items : [])
    .filter((i) => !i.on && !i.waiting).map((i) => i.id));
  const ids = [...(picked || [])].filter((id) => off.has(id));
  const n = ids.length;
  const label = n === 1 ? "Turn on the 1 ticked ability (one card)"
    : `Turn on the ${n} ticked abilities (one card)`;
  let line = PICK_MANY_HINT;
  let disabled = n === 0;
  if (!tools || !tools.canEnable) {
    line = TOOLS_PC_ONLY;
    disabled = true;
  } else if (tools.items.some((i) => i.waiting)) {
    line = ONE_AT_A_TIME;
    disabled = true;
  } else if (!live) {
    line = STALE;
    disabled = true;
  } else if (n > PICK_MANY_MAX) {
    line = `At most ${PICK_MANY_MAX} on one card - untick a few.`;
    disabled = true;
  }
  return { ids, label, disabled, line };
}

export function toolSwitchView(item, tools, live) {
  if (!item) return null;
  const waitingHere = Boolean(item.waiting);
  const anyWaiting = tools.items.some((i) => i.waiting);
  const checked = item.on || waitingHere;
  const lines = [];
  let disabled = false;
  if (waitingHere) {
    lines.push(WAITING);
    disabled = true;
  } else if (!item.on) {
    // Turning it ON: needs the PC, a live link, and no other tool's card
    // waiting. Turning it OFF (item.on true) is always allowed, never held.
    if (!tools.canEnable) {
      lines.push(TOOLS_PC_ONLY);
      disabled = true;
    } else if (anyWaiting) {
      lines.push(ONE_AT_A_TIME);
      disabled = true;
    } else if (!live) {
      lines.push(STALE);
      disabled = true;
    }
  }
  if (item.last && item.lastOutcome !== "enabled" && !waitingHere) lines.push(item.last);
  return { checked, disabled, lines };
}

/**
 * The MASTER GitHub group switch's view (2026-11-10): {checked, disabled,
 * lines, partial}. `checked` is TRUE only when ALL ten are on (the PC's own
 * `on`); a partial list is drawn UNCHECKED with a line saying how many are on
 * - never a lying "on". Turning it ON needs the PC, a live link and no other
 * tool card waiting (it raises the same one card + Windows Hello); turning the
 * full set OFF is instant and never held.
 */
export function githubGroupSwitchView(g, tools, live) {
  if (!g) return null;
  const waitingHere = g.waiting === true;
  const anyWaiting = (tools.items || []).some((i) => i.waiting);
  const checked = g.on || waitingHere;
  const lines = [];
  let disabled = false;
  if (g.what) lines.push(g.what);
  if (waitingHere) {
    lines.push(WAITING);
    disabled = true;
  } else {
    if (g.partial) {
      const on = Math.max(0, Number(g.onCount) || 0);
      const total = Math.max(on, Number(g.total) || 10);
      lines.push(`${on} of the ${total} GitHub tools are on now - this row is not on ` +
        `until all ${total} are. Switching it on offers the other ${total - on}; to take ` +
        "one off, use its own switch below (off is instant).");
    }
    if (!g.on) {
      // Turning it ON: the PC, a live link, and no other tool's card waiting.
      if (!g.canEnable) {
        lines.push(TOOLS_PC_ONLY);
        disabled = true;
      } else if (anyWaiting) {
        lines.push(ONE_AT_A_TIME);
        disabled = true;
      } else if (!live) {
        lines.push(STALE);
        disabled = true;
      }
    }
  }
  if (g.last && g.lastOutcome !== "enabled" && !waitingHere) lines.push(g.last);
  return { checked, disabled, lines, partial: g.partial === true };
}

/**
 * The row to draw for the master GitHub group switch in its own group
 * ("Jarvis's own tools"), or null from a PC older than 2026-11-10. It is not
 * an item: this is the one place the page reads it from.
 */
export function githubGroupRow(tools) {
  return tools && tools.githubGroup ? tools.githubGroup : null;
}

/**
 * FULL GITHUB MODE's switch (2026-11-25): {checked, disabled, lines}.
 * `checked` is the PC's own `on`. Turning it ON needs the PC to say this app
 * may (`can_enable` is false on the phone and in any older app), a live link
 * and no other tool card waiting - it raises ONE card plus Windows Hello on the
 * PC, and the PC refuses it (403) from anywhere else. Turning it OFF is one
 * click from either app and is never held. The words under the row are the
 * PC's own `effect` and `where`; an older PC sends no object at all and this
 * returns null, so nothing is drawn and no default is invented.
 */
export function githubModeSwitchView(m, tools, live) {
  if (!m) return null;
  const lines = [m.effect, m.where];
  let disabled = false;
  if (!m.on) {
    const anyWaiting = ((tools && tools.items) || []).some((i) => i.waiting);
    if (!m.canEnable) {
      disabled = true;
    } else if (anyWaiting) {
      lines.push(ONE_AT_A_TIME);
      disabled = true;
    } else if (!live) {
      lines.push(STALE);
      disabled = true;
    }
  }
  return { checked: m.on, disabled, lines };
}

/**
 * The row to draw for FULL GITHUB MODE, or null from a PC older than
 * 2026-11-25 (which sends no `github_mode` object). It is not an item: this is
 * the one place the page reads it from.
 */
export function githubModeRow(tools) {
  return tools && tools.githubMode ? tools.githubMode : null;
}

/**
 * One "Also on in your settings file" switch (D4, 2026-11-04): {checked,
 * disabled, lines}. These rows are ON in [tools].enabled but have no switch
 * row of their own, because this PC does not know the name (a drop-in
 * program's own tool) or because the tool's own switch decides it. This page
 * offers them OFF only. Checked while on; unchecked and disabled after this
 * page turned one off, because putting it back is a hand edit of the settings
 * file - the line under the row says so.
 */
export function extraToolView(item) {
  if (!item) return null;
  const lines = [];
  if (item.on) {
    if (item.why) lines.push(item.why);
    if (item.last && item.lastOutcome !== "enabled") lines.push(item.last);
    return { checked: true, disabled: false, lines };
  }
  // OFF (this page turned it off): the row stays and says OFF truthfully; it
  // cannot be switched back on from here.
  lines.push(item.last || item.why || TOOLS_ELSEWHERE_OFF);
  return { checked: false, disabled: true, lines };
}

/**
 * Every "Also on in your settings file" row, from the PC's `tools.extra`, in
 * the PC's own order and words. Empty from a PC older than D4.
 */
export function extraToolsView(tools) {
  if (!tools || !Array.isArray(tools.extra)) return [];
  return tools.extra.filter((i) => i && i.id);
}

/**
 * Every "Let the AI use this" row, in the PC's own groups and order (seven
 * groups since 2026-11-04: the four that were there, plus "Raw and powerful",
 * "Everyday helpers" and "Jarvis's own tools"). The item carries its group, so
 * an older PC that sends no `groups` still draws every row.
 */
export function toolGroupsView(tools) {
  if (!tools || !Array.isArray(tools.items)) return [];
  const byId = new Map(tools.items.map((i) => [i.id, i]));
  const out = [];
  for (const g of tools.groups || []) {
    const items = g.ids.map((id) => byId.get(id)).filter(Boolean);
    if (items.length) out.push({ title: g.title, items });
  }
  // Fall back to item.group when an older PC sends no groups: nothing is lost.
  if (!out.length) {
    const seen = new Map();
    for (const item of tools.items) {
      const title = item.group || "Tools";
      if (!seen.has(title)) seen.set(title, { title, items: [] });
      seen.get(title).items.push(item);
    }
    out.push(...seen.values());
  }
  return out;
}

/** The vault organizer's own switch: a separate row, not a [tools].enabled tool. */
export function vaultSwitchView(vault, live) {
  if (!vault) return null;
  const waitingHere = vault.waiting === true;
  const checked = vault.on || waitingHere;
  const lines = [vault.what];
  let disabled = false;
  if (waitingHere) {
    lines.push(WAITING);
    disabled = true;
  } else if (!vault.on) {
    if (!vault.canEnable) {
      lines.push(TOOLS_PC_ONLY);
      disabled = true;
    } else if (!live) {
      lines.push(STALE);
      disabled = true;
    }
  }
  if (vault.last && vault.lastOutcome !== "enabled" && !waitingHere) lines.push(vault.last);
  return { checked, disabled, lines };
}

/**
 * The plain note naming the tools that have no switch on this page, and why
 * (2026-11-04: the four whose own switch decides them - the data and maths
 * sandbox, the product check, and the two web-search conversation tools that
 * ride with Web search). Empty from a PC that sends no `not_switchable`.
 */
export function notSwitchableView(tools) {
  const n = tools && tools.notSwitchable;
  if (!n || !n.ids.length) return null;
  const name = (id) => n.labels[id] || id.replace(/_/g, " ");
  const parts = [TOOLS_NOT_SWITCHABLE_LABEL + ": " + n.ids.map(name).join(", ") + "."];
  if (n.why) parts.push(n.why);
  return parts.join(" ");
}

/**
 * The lights switch: checked while on or while an ON card waits; ON is held
 * on a stale link (rule 4), OFF never.
 */
export function lightsView(lights, live) {
  if (!lights) return { show: false, checked: false, canChange: false, lines: [] };
  const lines = [];
  if (lights.waiting) lines.push(LIGHTS_WAITING);
  else if (lights.last && lights.lastOutcome !== "enabled") lines.push(lights.last);
  if (lights.why) lines.push(lights.why.charAt(0).toUpperCase() + lights.why.slice(1) + ".");
  const checked = lights.on || lights.waiting;
  return { show: true, checked, canChange: checked || Boolean(live), lines };
}
