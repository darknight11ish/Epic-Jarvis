package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/**
 * Trackers on Brain (2026-12-15; docs/JARVIS-API.md "Trackers"; the PC's
 * `jarvis_trackers.py`). Chat already keeps them with no model ("log 40
 * dollars of gas", "log 7 hours of sleep", "how much did I spend on gas this
 * month"); this is the same store with buttons on it, so an entry made here and
 * one made in chat are the same row. The desktop draws the same card (Brain ->
 * Work -> Trackers, brain/life_log.rs).
 *
 * What this will never do, on purpose:
 *  * judge a number. The month line is a plain sum the PC worked out, never a
 *    score, a goal or a comment;
 *  * raise an approval card. An entry is personal logging, like a to-do tick;
 *  * delete a tracker without asking first - the screen asks "are you sure",
 *    because a deleted tracker's entries cannot be brought back.
 *
 * Route: `GET/POST /api/trackers`. A POST carries ONE change, named by `do`:
 * create, log, remove (one entry by id), rename or delete.
 */
object Trackers {
    const val PATH = "/api/trackers"

    const val TITLE = "Trackers"
    const val UNDER =
        "Numbers you want to keep a record of, like gas money or hours of sleep, with a note on " +
            "any entry if you want. You can also just say \"log 40 dollars of gas\" in chat."
    const val EMPTY = "No trackers yet. Start one below, like gas or sleep."
    const val NAME_HINT = "A name, like gas or sleep"
    const val UNIT_HINT = "Unit (optional), like dollars or hours"
    const val AMOUNT_HINT = "Number"
    const val NOTE_HINT = "Note (optional)"
    const val MISSING =
        "Your PC's Atlas does not have trackers on its own screen yet - update the backend on the " +
            "PC. Saying \"log 40 dollars of gas\" in chat may still work."
    const val HIDDEN = "Notes hidden. Tap Show and confirm it is you."

    /** The PC's own limits, until its answer says otherwise. */
    const val MAX_TRACKERS = 30
    const val MAX_NAME = 30
    const val MAX_NOTE = 300

    /** [said] is the PC's own wording of the amount ("$40", "7 hours"), when it sends one. */
    data class Entry(
        val id: Long,
        val value: Double,
        val unit: String,
        val day: String,
        val note: String,
        val said: String = "",
    )

    data class Tracker(
        val key: String,
        val title: String,
        val unit: String,
        val entries: Int,
        val recent: List<Entry>,
        val monthCount: Int,
        val monthSaid: String,
    )

    data class View(val trackers: List<Tracker>, val maxName: Int, val maxNote: Int)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Double? = (this[key] as? JsonPrimitive)?.doubleOrNull

    private val DAY = Regex("""\d{4}-\d{2}-\d{2}""")

    /** `GET /api/trackers`, read - or null when it is not the list (no `trackers` array). */
    fun parse(body: JsonObject): View? {
        val raw = body["trackers"] as? JsonArray ?: return null
        val trackers = raw.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val key = o.text("key")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            val recent = (o["recent"] as? JsonArray).orEmpty().mapNotNull { r ->
                val e = r as? JsonObject ?: return@mapNotNull null
                val id = (e["id"] as? JsonPrimitive)?.longOrNull ?: return@mapNotNull null
                val value = e.num("value") ?: return@mapNotNull null
                val day = e.text("day")?.takeIf { DAY.matches(it) } ?: return@mapNotNull null
                Entry(id, value, e.text("unit").orEmpty(), day, e.text("note").orEmpty(), e.text("said").orEmpty())
            }
            Tracker(
                key = key,
                title = o.text("title")?.takeIf { it.isNotBlank() } ?: key,
                unit = o.text("unit").orEmpty(),
                entries = o.num("entries")?.toInt() ?: recent.size,
                recent = recent,
                monthCount = o.num("month_count")?.toInt() ?: 0,
                monthSaid = o.text("month_said").orEmpty(),
            )
        }
        val limits = body["limits"] as? JsonObject
        return View(
            trackers = trackers,
            maxName = limits?.num("name")?.toInt() ?: MAX_NAME,
            maxNote = limits?.num("note")?.toInt() ?: MAX_NOTE,
        )
    }

    /** "This month: 50.50 dollars over 2 entries." - a plain sum, never a verdict. */
    fun monthLine(t: Tracker): String = when (t.monthCount) {
        0 -> "Nothing logged this month."
        1 -> "This month: ${t.monthSaid} over 1 entry."
        else -> "This month: ${t.monthSaid} over ${t.monthCount} entries."
    }

    /** 40.0 reads "40", 50.5 reads "50.5". */
    fun number(v: Double): String =
        if (v == Math.floor(v) && !v.isInfinite() && kotlin.math.abs(v) < 1e15) v.toLong().toString()
        else v.toString()

    /** One entry as a line: "2026-12-14: $40 - filled up at Costco". */
    fun entryLine(e: Entry): String {
        val amount = when {
            e.said.isNotEmpty() -> e.said
            e.unit.isNotEmpty() -> "${number(e.value)} ${e.unit}"
            else -> number(e.value)
        }
        return if (e.note.isNotEmpty()) "${e.day}: $amount - ${e.note}" else "${e.day}: $amount"
    }

    /** The number box's text, or null when it is not a number. */
    fun amount(raw: String): Double? =
        raw.trim().removePrefix("$").replace(",", "").toDoubleOrNull()?.takeIf { !it.isNaN() && !it.isInfinite() }

    /** A tracker's notes are the owner's own words, so while the private lists are hidden they come back blank. */
    fun hide(v: View): View =
        v.copy(trackers = v.trackers.map { t -> t.copy(recent = t.recent.map { it.copy(note = "") }) })

    fun createBody(name: String, unit: String): String = buildJsonObject {
        put("do", "create")
        put("name", name.trim())
        if (unit.isNotBlank()) put("unit", unit.trim())
    }.toString()

    fun logBody(name: String, value: Double, note: String): String = buildJsonObject {
        put("do", "log")
        put("name", name)
        put("value", value)
        if (note.isNotBlank()) put("note", note.trim())
    }.toString()

    fun removeBody(id: Long): String = buildJsonObject {
        put("do", "remove")
        put("id", id)
    }.toString()

    fun renameBody(name: String, to: String): String = buildJsonObject {
        put("do", "rename")
        put("name", name)
        put("to", to.trim())
    }.toString()

    fun deleteBody(name: String): String = buildJsonObject {
        put("do", "delete")
        put("name", name)
    }.toString()

    /** The question asked before a tracker is deleted. */
    fun deleteQuestion(t: Tracker): String =
        "Delete your ${t.title} tracker and its ${t.entries} entr${if (t.entries == 1) "y" else "ies"}? " +
            "This cannot be undone."

    /**
     * A write's answer in a sentence. The PC's own sentence (`said`, or its
     * refusal in `error`) is passed on as sent, never reworded.
     */
    fun said(reply: Goals.Reply): Pair<Boolean, String> {
        val body = reply.body
        if (reply.code in 200..299 && (body?.get("ok") as? JsonPrimitive)?.contentOrNull != "false") {
            return true to (body?.text("said") ?: "Done.")
        }
        val error = body?.text("error")
        return false to when {
            reply.code == 404 && error != null && error != "not found" -> error
            reply.code == 404 || reply.code == 501 -> LifeLog.TOO_OLD
            reply.code == 503 -> LifeLog.NOT_AVAILABLE
            reply.code == 400 || reply.code == 409 -> error ?: "Not changed. Your PC said no, without a reason."
            else -> "Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: "")
        }
    }
}
