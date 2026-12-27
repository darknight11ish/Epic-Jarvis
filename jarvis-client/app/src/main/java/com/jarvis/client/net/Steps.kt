package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/**
 * What Atlas is doing while it answers - the `step` event
 * (`backend/jarvis_agent.py`, `_step_event`), shown on Mind the way the
 * desktop's Brain → Live shows it (`jarvis-desktop/src/brain.js`, `stepText`).
 *
 * The event is an allowlist: `{"phase", "tool"?, "ok"?, "round"?}`, with a
 * tool NAME from the backend's own table (or "unknown") - never a tool's
 * arguments or result, never the model's text or reasoning. So these lines
 * can only ever say which tool, never what it saw. Sent only while tools are
 * switched on (`[tools] enabled`).
 */
object Steps {

    /** Whether a status line says it is waiting (a card, or the model waking
     *  up) rather than working, so it gets the hourglass. */
    fun isWaiting(words: String): Boolean = words.startsWith("Waiting") || words.startsWith("Waking")

    /** Lines kept. The desktop keeps 300 in a window that can stay open all day. */
    const val KEEP = 100

    /** One line: when it arrived on this phone, and what it said. */
    data class Line(val time: String, val text: String)

    /** The desktop's `stepText`, word for word. */
    fun text(data: JsonElement?): String {
        val o = data as? JsonObject ?: JsonObject(emptyMap())
        val named = (o["tool"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
            ?.takeIf { it.isNotEmpty() }
        val tool = named ?: "a tool"
        val shown = if (tool == "unknown") "a tool Jarvis does not have" else tool
        val phase = (o["phase"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        return when (phase) {
            "model" -> {
                val round = (o["round"] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull
                if (round != null && round > 1) "asking the model again (round $round)" else "asking the model"
            }
            "tool_started" -> "using $shown"
            "tool_finished" ->
                if ((o["ok"] as? JsonPrimitive)?.booleanOrNull == false) "$shown failed" else "$shown done"
            "tool_refused" ->
                if (tool == "unknown") "the model asked for a tool Jarvis does not have" else "$shown not allowed"
            "answer" -> "writing the answer"
            else -> "working"
        }
    }

    /** The desktop's `HEADLINES`: a tool's name in everyday words. */
    val HEADLINES: Map<String, String> = mapOf(
        "calculator" to "Doing the sums",
        "show_visual" to "Drawing a card",
        "memory_search" to "Looking through memory",
        "file_read" to "Reading a file",
        "shell_exec" to "Running a command",
        "control_computer" to "Working on your PC",
        "control_phone" to "Working on your phone",
        "phone_apps" to "Checking your phone's apps",
        "browser_control" to "Using the browser",
        "github_search" to "Looking on GitHub",
        "github_list" to "Looking on GitHub",
        "github_read_file" to "Looking on GitHub",
        "github_ci_status" to "Looking on GitHub",
        "github_pr_scan" to "Looking on GitHub",
        "github_pr_detail" to "Looking on GitHub",
        "github_pr_read" to "Looking on GitHub",
        "github_comment" to "Working on GitHub",
        "github_open_issue" to "Working on GitHub",
        "github_rerun_workflow" to "Working on GitHub",
        "github_create_repo" to "Working on GitHub",
        "github_merge_pr" to "Working on GitHub",
        "github_fix_and_push" to "Working on GitHub",
        "github_open_pr" to "Working on GitHub",
        "github_workflow" to "Working on GitHub",
        "github_issue_labels" to "Working on GitHub",
        "github_edit_pr" to "Working on GitHub",
        "github_pr_review" to "Working on GitHub",
        "github_issue_state" to "Working on GitHub",
        "github_issue_edit" to "Working on GitHub",
        "review_changes" to "Reviewing the changes",
        "check_records" to "Checking the records",
        "web_search" to "Searching the web",
        "read_web_page" to "Reading a web page",
        "read_web_pages" to "Reading a web page",
        "read_web" to "Reading a web page",
        "web_archive" to "Looking in the web archive",
        "calendar_read" to "Checking your calendar",
        "email_check" to "Checking your email",
        "send_email" to "Sending an email",
        "draft_email" to "Writing an email draft",
        "tidy_inbox" to "Tidying your inbox",
        "notes_search" to "Searching your notes",
        "my_files" to "Looking through your files",
        "project_read" to "Reading the project",
        "my_spending" to "Looking at your spending",
        "home_read" to "Checking your home",
        "home_control" to "Controlling your home",
        "append_logseq_journal" to "Writing in your notes",
        "append_obsidian_daily" to "Writing in your notes",
        "create_joplin_note" to "Writing in your notes",
        "notes_app_add" to "Writing in your notes",
        "vault_read" to "Looking in your vault",
        "vault_write" to "Changing your vault",
        "vault_delete" to "Changing your vault",
        "quiz_me" to "Writing a quiz",
        "propose_plan" to "Making a plan",
        "set_timer" to "Setting a timer",
        "set_reminder" to "Setting a reminder",
        "todo_add" to "Updating your to-do list",
        "todo_done" to "Updating your to-do list",
        "coming_up" to "Checking what's coming up",
        "cancel_scheduled" to "Changing a reminder",
        "snooze_scheduled" to "Changing a reminder",
        "edit_scheduled" to "Changing a reminder",
        "goals_list" to "Looking at your goals",
        "goal_add" to "Updating your goals",
        "goal_progress" to "Updating your goals",
        "goal_done" to "Updating your goals",
        "goal_change" to "Updating your goals",
        "project_create" to "Working on your project",
        "project_seed_plan" to "Working on your project",
        "project_decompose_plan" to "Working on your project",
        "work_item_add" to "Working on your project",
        "work_item_update_status" to "Working on your project",
        "work_item_link_dependency" to "Working on your project",
        "project_checkpoint_reflect" to "Working on your project",
        "project_export_obsidian_hub" to "Working on your project",
        "project_plan" to "Working on your project",
        "work_items" to "Working on your project",
        "atlas_abilities" to "Checking what Atlas can do",
    )

    const val HEADLINE_THINKING = "Thinking"
    const val HEADLINE_ANSWERING = "Writing the answer"
    const val HEADLINE_OTHER = "Using a tool"

    /** The line beside the moving dots - the desktop's `headline`. */
    fun headline(data: JsonElement?): String {
        val o = data as? JsonObject ?: return HEADLINE_THINKING
        return when ((o["phase"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull) {
            "answer" -> HEADLINE_ANSWERING
            "tool_started" -> {
                val tool = (o["tool"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
                HEADLINES[tool] ?: HEADLINE_OTHER
            }
            else -> HEADLINE_THINKING
        }
    }

    private val CLOCK = DateTimeFormatter.ofPattern("HH:mm:ss")

    /** "14:03:09" - the desktop's time column, in this phone's time zone. */
    fun clock(epochMs: Long, zone: ZoneId = ZoneId.systemDefault()): String =
        CLOCK.format(Instant.ofEpochMilli(epochMs).atZone(zone))

    /** [lines] with [line] added last, keeping the newest [keep]. */
    fun append(lines: List<Line>, line: Line, keep: Int = KEEP): List<Line> =
        (lines + line).takeLast(keep)

    /** Said under the lines - the desktop's own note, for a phone. */
    const val NOTE =
        "What Atlas is doing, newest last: asking the model, each tool it uses and whether it " +
            "worked, then writing the answer. Tools show here only when they are switched on " +
            "([tools] enabled in the config on your PC). The model's own step-by-step thinking " +
            "is not shown: it can quote your email or files, and it would reach this phone."
}
