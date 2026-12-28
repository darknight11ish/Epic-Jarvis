package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import java.text.DateFormat
import java.util.Date

/**
 * "Search my stuff" inside Find anything (2026-12-27; backend
 * jarvis_unified_search.py, `POST /api/find`). The PC searches the owner's own
 * chats, facts, notes and files; the answer is shown and nothing else. It never
 * goes into the chat or to a model. The words match the desktop's
 * (find-my-stuff.js).
 */
object UnifiedSearch {
    const val PATH = "/api/find"
    const val SETTINGS_PATH = "/api/find/settings"

    const val BUTTON = "Search my stuff"
    const val DEEPER_OFF = "Deeper: off"
    const val DEEPER_ON = "Deeper: on"
    const val SEARCHING = "Searching your PC…"
    const val NONE = "Nothing matched."
    const val EVERYTHING = "Everything"
    const val MISSING = "Your PC's Atlas cannot search like this yet - run apply-patches.ps1 on the PC."
    const val SWITCH_TITLE = "Find old chats by meaning"
    const val SWITCH_DETAIL =
        "Atlas keeps locked fingerprints of your chats on your PC for it; switching this off deletes them."

    /** The date filter: label and how many days back (0: any time). */
    val SINCE = listOf("Any time" to 0, "Past week" to 7, "Past month" to 31, "Past year" to 366)

    data class Hit(
        val type: String,
        val label: String,
        val title: String,
        val detail: String,
        val whenS: Long,
        val why: String,
        val matched: String,
        val openKind: String,
    )

    data class Answer(val results: List<Hit>, val kinds: List<Pair<String, String>>, val note: String)

    /** The one body a search sends. `since` is in seconds; 0 sends none. */
    fun body(query: String, deep: Boolean, since: Long, hideLists: Boolean): String {
        val out = linkedMapOf(
            "q" to JsonPrimitive(query.trim().take(100)),
            "depth" to JsonPrimitive(if (deep) "deep" else "quick"),
            "hide_memory_lists" to JsonPrimitive(hideLists),
        )
        if (since > 0) out["since"] = JsonPrimitive(since)
        return JsonObject(out).toString()
    }

    fun settingBody(on: Boolean): String =
        JsonObject(mapOf("chats_by_meaning" to JsonPrimitive(on))).toString()

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()

    fun chatsByMeaning(obj: JsonObject): Boolean? =
        (obj["chats_by_meaning"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    fun parse(obj: JsonObject): Answer {
        if ((obj["ok"] as? JsonPrimitive)?.booleanOrNull == false) {
            return Answer(emptyList(), emptyList(), obj.text("why").ifEmpty { "That could not be searched." })
        }
        val hits = (obj["results"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val title = o.text("title")
            val type = o.text("type")
            if (title.isEmpty() || type.isEmpty()) return@mapNotNull null
            val open = o["open"] as? JsonObject
            Hit(
                type = type,
                label = o.text("label").ifEmpty { type },
                title = title,
                detail = o.text("snippet").ifEmpty { open?.text("path").orEmpty() },
                whenS = (o["when"] as? JsonPrimitive)?.doubleOrNull?.toLong() ?: 0L,
                why = o.text("why"),
                matched = (o["matched"] as? JsonArray).orEmpty()
                    .mapNotNull { (it as? JsonPrimitive)?.contentOrNull }.joinToString(" "),
                openKind = open?.text("kind").orEmpty(),
            )
        }
        val seen = hits.map { it.type }.toSet()
        val rows = (obj["types"] as? JsonArray).orEmpty().mapNotNull { it as? JsonObject }
        val kinds = rows.filter { it.text("id") in seen }.map { it.text("id") to it.text("label") }

        val note = mutableListOf<String>()
        if (hits.isEmpty()) note += NONE
        val meaning = obj["meaning"] as? JsonObject
        if (meaning != null && (meaning["on"] as? JsonPrimitive)?.booleanOrNull == true) {
            val ready = (meaning["ready"] as? JsonPrimitive)?.longOrNull ?: 0L
            val total = (meaning["total"] as? JsonPrimitive)?.longOrNull ?: 0L
            if (total > ready) note += "Older chats are still being read for meaning ($ready of $total)."
        }
        for (row in rows) {
            val whyNot = row.text("why_not")
            if (whyNot.isNotEmpty() && !whyNot.contains("deeper search", ignoreCase = true)) {
                note += "${row.text("label")}: $whyNot"
            }
        }
        return Answer(hits, kinds, note.joinToString(" "))
    }

    fun whyLine(hit: Hit): String {
        val words = if (hit.matched.isEmpty()) "matched your words" else "matched “${hit.matched}”"
        return when (hit.why) {
            "meaning" -> "close in meaning"
            "both" -> "$words and close in meaning"
            "name" -> "matched the file name"
            else -> words
        }
    }

    fun metaLine(hit: Hit): String = listOfNotNull(
        hit.label,
        hit.whenS.takeIf { it > 0 }?.let { DateFormat.getDateInstance(DateFormat.MEDIUM).format(Date(it * 1000)) },
        whyLine(hit),
    ).joinToString(" · ")
}
