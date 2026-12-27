package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "What's new in Atlas" on the phone (2026-12-12): the same list the desktop's
 * Tutorials tab shows, read from `GET /api/recent-changes` (docs/JARVIS-API.md
 * section 206; backend/jarvis_brain_reads.py `_recent_changes_answer`).
 *
 * NOTHING IS INVENTED. Every bullet is the project's own record, in the PC's
 * own order (newest first); the version is the VERSION beside that record,
 * read by the PC; a record with no bullets is shown as the PC's own sentence
 * (`empty_words`). An older PC that has no such route says so in words - it is
 * never shown as "no changes".
 *
 * READ ONLY, NO CARD, and not held on a stale link: it acts on nothing. The
 * desktop's pane also has a door to Settings -> Updates; the phone has none,
 * because the phone does not update the PC's Atlas.
 *
 * Kept apart from the screen so it is tested on the JVM.
 */
object WhatsNew {

    const val PATH = "/api/recent-changes"

    const val HEADING = "What's new in Atlas"
    const val VERSION_LEAD = "This PC runs Atlas"
    const val EMPTY =
        "The newest changes are not written down beside the program on your PC, " +
            "so there is nothing to list here."
    const val UNAVAILABLE = "Your PC's Atlas does not have the changes list yet. Updating the PC adds it."
    const val NOT_NOW = "Couldn't read what's new from your PC just now."

    /** Never more than the PC sends (`MAX_RECENT_BULLETS`). */
    const val MAX_BULLETS = 20
    const val MAX_BULLET_CHARS = 400

    /** One answer, already turned into what the screen prints. */
    data class Shown(
        val versionLine: String,
        val bullets: List<String>,
        val words: String,
        /** The dated log. Empty from an older PC, which sends only bullets. */
        val days: List<Day> = emptyList(),
    )

    /**
     * One change. [yours] is something the owner added: a skill or a plug-in.
     * [fix] is true when the PC's record calls it a bug fix.
     */
    data class Entry(val title: String, val detail: String, val yours: Boolean, val fix: Boolean = false)

    data class Day(val date: String, val entries: List<Entry>)

    enum class Filter(val label: String) {
        ALL("All"), ATLAS("Atlas updates"), YOURS("Added by you")
    }

    const val YOURS_TAG = "Added by you"
    const val NO_DATE = "No date on record"
    const val ASK = "Ask Atlas about this"
    const val NONE_OF_KIND = "Nothing of that kind is logged yet."

    /** The days that still have something under [filter], in the PC's order. */
    fun filtered(days: List<Day>, filter: Filter): List<Day> = days.mapNotNull { day ->
        val kept = day.entries.filter { filter == Filter.ALL || it.yours == (filter == Filter.YOURS) }
        if (kept.isEmpty()) null else day.copy(entries = kept)
    }

    /**
     * The question "Ask Atlas about this" puts in the message box. The same
     * sentence the PC app builds (`brain_ask_about_update`) and
     * `jarvis_atlas_facts.py` recognises.
     */
    fun question(title: String, date: String): String =
        "Tell me about the change log entry \"$title\" (${date.ifEmpty { "no date" }})."

    private fun days(element: Any?): List<Day> = (element as? JsonArray).orEmpty().mapNotNull { row ->
        val day = row as? JsonObject ?: return@mapNotNull null
        val entries = (day["items"] as? JsonArray).orEmpty().mapNotNull { item ->
            val o = item as? JsonObject
            val title = text(o?.get("title"))
            if (o == null || title.isEmpty()) {
                null
            } else {
                Entry(
                    title,
                    text(o["detail"]),
                    text(o["kind"]) == "yours",
                    (o["fix"] as? JsonPrimitive)?.booleanOrNull == true,
                )
            }
        }
        if (entries.isEmpty()) null else Day(text(day["date"]), entries)
    }

    /* ── The pop-up after an update (2026-12-27) ─────────────────────────── */

    const val POPUP_FEATURES = "New features"
    const val POPUP_FIXES = "Bug fixes"
    const val SHOW_MORE = "Show more"
    const val SHOW_LESS = "Show less"
    const val GOT_IT = "Got it"
    const val POPUP_NOTE = "The full list is in Brain, under Tutorials."

    /** The first pop-up, with nothing remembered yet, shows only the newest few. */
    const val FIRST_TIME = 5

    /** Lines per list before "And N more". */
    const val PER_LIST = 8

    /**
     * What the pop-up should show: Atlas's own changes this phone has not shown
     * before, in the PC's order. [seen] is null the first time. The desktop's
     * `whats-new-popup.js` follows the same rules.
     */
    fun unseen(days: List<Day>, seen: Set<String>?): List<Entry> {
        val all = days.flatMap { it.entries }.filter { !it.yours }
        return if (seen == null) all.take(FIRST_TIME) else all.filter { it.title !in seen }
    }

    /** Features first, fixes below; a list with nothing in it has no heading. */
    fun lists(fresh: List<Entry>): List<Pair<String, List<Entry>>> =
        listOf(
            POPUP_FEATURES to fresh.filter { !it.fix },
            POPUP_FIXES to fresh.filter { it.fix },
        ).filter { it.second.isNotEmpty() }

    /** What to remember once shown: everything on record now, and what was. */
    fun remember(days: List<Day>, seen: Set<String>?): Set<String> =
        days.flatMap { it.entries }.filter { !it.yours }.map { it.title }.toSet() + seen.orEmpty()

    /**
     * The PC's answer, as the screen shows it. `available: false` or a missing
     * `bullets` list is the PC saying it cannot answer, and its own `why` is
     * preferred over this file's sentence.
     */
    fun parse(obj: JsonObject): Shown {
        val available = (obj["available"] as? JsonPrimitive)?.booleanOrNull
        val list = obj["bullets"] as? JsonArray
        if (available == false || list == null) {
            val why = text(obj["why"])
            return Shown("", emptyList(), why.ifEmpty { UNAVAILABLE })
        }
        val version = text(obj["version"]).take(80)
        val bullets = list.mapNotNull { item ->
            (item as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }?.take(MAX_BULLET_CHARS)
        }.take(MAX_BULLETS)
        val empty = text(obj["empty_words"])
        return Shown(
            versionLine = if (version.isEmpty()) "" else "$VERSION_LEAD $version.",
            bullets = bullets,
            words = if (bullets.isEmpty()) empty.ifEmpty { EMPTY } else "",
            days = days(obj["days"]),
        )
    }

    /**
     * A failed read: an older PC (no route, 404; or the record not installed,
     * 501) is not the same as a dropped link.
     */
    fun failed(error: ApiError): Shown {
        val older = error is ApiError.NotFound || (error is ApiError.Server && error.code == 501)
        return Shown("", emptyList(), if (older) UNAVAILABLE else NOT_NOW)
    }

    private fun text(element: Any?): String =
        ((element as? JsonPrimitive)?.contentOrNull ?: "").trim()
}
