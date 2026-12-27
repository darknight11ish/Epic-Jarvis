package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Tool history" (the owner's question of 2026-12-27): which tools are on or
 * off, how often each was used, and the latest on/off changes. The desktop
 * draws the same under Activity (`brain.js` `renderToolHistory`).
 *
 * `GET /api/tools/history` (`jarvis_brain_reads.py`). Names, counts and times
 * only. Read-only: switching a tool stays where it was.
 */
object ToolHistory {
    const val PATH = "/api/tools/history"
    const val TITLE = "Tool history"
    const val READING = "Reading…"
    const val NOT_HERE = "Tool history: not on this backend."
    const val NONE = "No tool history yet."
    const val LOGGING_OFF = "Logging is off on this PC, so new use is not recorded."
    const val SHOW = "Show every tool"
    const val HIDE = "Hide the list"

    /** How many on/off changes are drawn. */
    const val CHANGES_SHOWN = 5

    data class Tool(
        val label: String,
        val on: Boolean,
        val used: Int,
        val failed: Int,
        val lastUsedSeconds: Double,
    )

    data class Change(val label: String, val on: Boolean, val atSeconds: Double)

    data class View(
        /** Non-null when the PC kept the history back, with its reason. */
        val withheld: String?,
        val days: Int,
        val logging: Boolean,
        val tools: List<Tool>,
        val changes: List<Change>,
        val note: String,
    ) {
        /** The tools worth a row of their own: on, or used. */
        val shown: List<Tool> get() = tools.filter { it.on || it.used > 0 }

        /** Off and never used: named on one line. */
        val rest: List<Tool> get() = tools.filter { !it.on && it.used == 0 }

        /** "2 on, 1 off. 1 used in the last 90 days." */
        val summary: String
            get() {
                val on = tools.count { it.on }
                val used = tools.count { it.used > 0 }
                return "$on on, ${tools.size - on} off. $used used in the last $days days."
            }
    }

    fun parse(body: JsonObject): View {
        val withheld = if (body.flag("withheld") == true) body.text("why") ?: "Hidden." else null
        val tools = (body["tools"] as? JsonArray).orEmpty().mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            Tool(
                label = o.text("label") ?: o.text("tool") ?: return@mapNotNull null,
                on = o.flag("on") == true,
                used = o.number("used")?.intOrNull ?: 0,
                failed = o.number("failed")?.intOrNull ?: 0,
                lastUsedSeconds = o.number("last_used")?.doubleOrNull ?: 0.0,
            )
        }
        val changes = (body["changes"] as? JsonArray).orEmpty().mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            Change(
                label = o.text("label") ?: return@mapNotNull null,
                on = o.flag("on") == true,
                atSeconds = o.number("at")?.doubleOrNull ?: 0.0,
            )
        }
        return View(
            withheld = withheld,
            days = body.number("days")?.intOrNull ?: 90,
            logging = body.flag("logging") != false,
            tools = tools,
            changes = changes.take(CHANGES_SHOWN),
            note = body.text("note").orEmpty(),
        )
    }

    /** "Used 3 times, last 2 d ago. 1 failed" - [ago] is the app's own age words. */
    fun line(tool: Tool, ago: String): String {
        val used = when (tool.used) {
            0 -> "Not used"
            1 -> "Used once, last $ago"
            else -> "Used ${tool.used} times, last $ago"
        }
        return if (tool.failed > 0) "$used · ${tool.failed} failed" else used
    }

    private fun JsonObject.number(key: String): JsonPrimitive? = this[key] as? JsonPrimitive

    private fun JsonObject.flag(key: String): Boolean? = (this[key] as? JsonPrimitive)?.booleanOrNull

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }
}
