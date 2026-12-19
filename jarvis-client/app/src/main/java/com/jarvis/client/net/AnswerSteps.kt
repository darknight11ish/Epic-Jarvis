package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * Steps under answers (2026-12-19, one of the Claude Duet ideas the owner
 * chose): a short checklist of the tools Atlas used for this phone's answer -
 * "✓ Used web_search", "✗ shell not allowed" - folded from the same `step`
 * events Mind shows ([Steps]). Off by default; shown only when a tool was
 * used, so a plain answer stays plain.
 *
 * A step carries no turn id (`_step_event`: phase, tool, ok, round), so the
 * runtime keeps the steps that arrive while THIS phone's answer is
 * streaming. A desktop question asked at the same moment could mix in; the
 * Appearance caption says so.
 *
 * The desktop's `answer-steps.js` folds and words them the same way, row for
 * row - a change to one should be carried to the other (AnswerStepsTest).
 */
object AnswerSteps {

    /** At most this many rows; the rest are counted in one last row. */
    const val MOST = 8

    const val TITLE = "Steps under answers"
    const val CAPTION =
        "Shows a short checklist of the tools Atlas used under an answer, by name only, " +
            "when it used any. If your PC asks Atlas something at the same moment, its " +
            "steps can show here too."
    const val HEADING = "What Atlas did"

    enum class State { NOW, DONE, FAILED, REFUSED }

    data class Row(val tool: String, val state: State)

    private fun field(o: JsonObject, key: String): String? =
        (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun toolName(o: JsonObject): String {
        val tool = field(o, "tool")?.takeIf { it.isNotEmpty() } ?: "a tool"
        return if (tool == "unknown") "a tool Atlas does not have" else tool
    }

    /** [rows] with one `step` event folded in. Model rounds and the answer add no row. */
    fun add(rows: List<Row>, data: JsonElement?): List<Row> {
        val o = data as? JsonObject ?: return rows
        val tool = toolName(o)
        return when (field(o, "phase")) {
            "tool_started" -> rows + Row(tool, State.NOW)
            "tool_finished" -> {
                val state =
                    if ((o["ok"] as? JsonPrimitive)?.booleanOrNull == false) State.FAILED else State.DONE
                val i = rows.indexOfLast { it.tool == tool && it.state == State.NOW }
                if (i < 0) rows + Row(tool, state)
                else rows.toMutableList().also { it[i] = Row(tool, state) }
            }
            "tool_refused" -> rows + Row(tool, State.REFUSED)
            else -> rows
        }
    }

    /** The answer ended: anything still running is shown as done. */
    fun finish(rows: List<Row>): List<Row> =
        rows.map { if (it.state == State.NOW) it.copy(state = State.DONE) else it }

    /** One row in words, the desktop's `stepLine`. */
    fun line(row: Row): String = when (row.state) {
        State.NOW -> "✱ Using ${row.tool}"
        State.DONE -> "✓ Used ${row.tool}"
        State.FAILED -> "✗ ${row.tool} failed"
        State.REFUSED -> "✗ ${row.tool} not allowed"
    }

    /** The rows to show, capped at [MOST] with a count of the rest. */
    fun lines(rows: List<Row>): List<String> =
        if (rows.size <= MOST) rows.map(::line)
        else rows.take(MOST - 1).map(::line) + "and ${rows.size - (MOST - 1)} more"
}
