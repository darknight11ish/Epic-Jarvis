/**
 * One step of a turn (`step` events, jarvis_agent.py `_step_event`), in
 * plain words - "using web_search", "writing the answer", rather than only
 * "Working…".
 *
 * Written once so the Jarvis bar and Brain's Live tab say the same thing
 * about the same step (item 10, UI-AUDIT-2026-09-26.md: the desktop used to
 * turn a step into speech, via `main.js`'s own `checkForSpeakableSentence`,
 * but never into an on-screen word - Brain already had this function under
 * its own roof and the bar had none). The phone's `Steps.kt` ports this
 * function "word for word" (its own comment), so a wording change here
 * should be carried there too.
 *
 * No page, no Tauri: node can import it, same as card-words.js.
 *
 * @module step-words
 */

/**
 * `data`: every field is from the backend's own vocabulary - a tool NAME
 * from its table, never an argument, a result or the model's text - so this
 * can only ever say which tool, not what it saw.
 */
export function stepText(data) {
  const tool = typeof data.tool === "string" && data.tool ? data.tool : "a tool";
  const shown = tool === "unknown" ? "a tool Jarvis does not have" : tool;
  switch (data.phase) {
    case "model":
      return Number.isInteger(data.round) && data.round > 1
        ? `asking the model again (round ${data.round})`
        : "asking the model";
    case "tool_started":
      return `using ${shown}`;
    case "tool_finished":
      return data.ok === false ? `${shown} failed` : `${shown} done`;
    case "tool_refused":
      return tool === "unknown"
        ? "the model asked for a tool Jarvis does not have"
        : `${shown} not allowed`;
    case "answer":
      return "writing the answer";
    default:
      return "working";
  }
}

/**
 * The one-line "what Atlas is doing" beside the moving dots (the owner,
 * 2026-12-25). Made from the step's phase and tool NAME only, so it costs the
 * model nothing and can never show what a tool saw. The phone's
 * `Steps.headline` holds the same words (tests/headline-words.mjs).
 */
export const HEADLINES = Object.freeze({
  calculator: "Doing the sums",
  show_visual: "Drawing a card",
  memory_search: "Looking through memory",
  file_read: "Reading a file",
  shell_exec: "Running a command",
  control_computer: "Working on your PC",
  control_phone: "Working on your phone",
  phone_apps: "Checking your phone's apps",
  browser_control: "Using the browser",
  github_search: "Looking on GitHub",
  github_list: "Looking on GitHub",
  github_read_file: "Looking on GitHub",
  github_ci_status: "Looking on GitHub",
  github_pr_scan: "Looking on GitHub",
  github_pr_detail: "Looking on GitHub",
  github_pr_read: "Looking on GitHub",
  github_comment: "Working on GitHub",
  github_open_issue: "Working on GitHub",
  github_rerun_workflow: "Working on GitHub",
  github_create_repo: "Working on GitHub",
  github_merge_pr: "Working on GitHub",
  github_fix_and_push: "Working on GitHub",
  github_open_pr: "Working on GitHub",
  github_workflow: "Working on GitHub",
  github_issue_labels: "Working on GitHub",
  github_edit_pr: "Working on GitHub",
  github_pr_review: "Working on GitHub",
  github_issue_state: "Working on GitHub",
  github_issue_edit: "Working on GitHub",
  review_changes: "Reviewing the changes",
  check_records: "Checking the records",
  web_search: "Searching the web",
  read_web_page: "Reading a web page",
  read_web_pages: "Reading a web page",
  read_web: "Reading a web page",
  web_archive: "Looking in the web archive",
  calendar_read: "Checking your calendar",
  email_check: "Checking your email",
  send_email: "Sending an email",
  draft_email: "Writing an email draft",
  tidy_inbox: "Tidying your inbox",
  notes_search: "Searching your notes",
  my_files: "Looking through your files",
  project_read: "Reading the project",
  my_spending: "Looking at your spending",
  home_read: "Checking your home",
  home_control: "Controlling your home",
  append_logseq_journal: "Writing in your notes",
  append_obsidian_daily: "Writing in your notes",
  create_joplin_note: "Writing in your notes",
  notes_app_add: "Writing in your notes",
  vault_read: "Looking in your vault",
  vault_write: "Changing your vault",
  vault_delete: "Changing your vault",
  quiz_me: "Writing a quiz",
  propose_plan: "Making a plan",
  set_timer: "Setting a timer",
  set_reminder: "Setting a reminder",
  todo_add: "Updating your to-do list",
  todo_done: "Updating your to-do list",
  coming_up: "Checking what's coming up",
  cancel_scheduled: "Changing a reminder",
  snooze_scheduled: "Changing a reminder",
  edit_scheduled: "Changing a reminder",
  goals_list: "Looking at your goals",
  goal_add: "Updating your goals",
  goal_progress: "Updating your goals",
  goal_done: "Updating your goals",
  goal_change: "Updating your goals",
  project_create: "Working on your project",
  project_seed_plan: "Working on your project",
  project_decompose_plan: "Working on your project",
  work_item_add: "Working on your project",
  work_item_update_status: "Working on your project",
  work_item_link_dependency: "Working on your project",
  project_checkpoint_reflect: "Working on your project",
  project_export_obsidian_hub: "Working on your project",
  project_plan: "Working on your project",
  work_items: "Working on your project",
  atlas_abilities: "Checking what Atlas can do",
});

export const HEADLINE_THINKING = "Thinking";
export const HEADLINE_ANSWERING = "Writing the answer";
export const HEADLINE_OTHER = "Using a tool";

export function headline(data) {
  if (data && data.phase === "answer") return HEADLINE_ANSWERING;
  if (!data || data.phase !== "tool_started") return HEADLINE_THINKING;
  const tool = typeof data.tool === "string" ? data.tool : "";
  return Object.prototype.hasOwnProperty.call(HEADLINES, tool) ? HEADLINES[tool] : HEADLINE_OTHER;
}
