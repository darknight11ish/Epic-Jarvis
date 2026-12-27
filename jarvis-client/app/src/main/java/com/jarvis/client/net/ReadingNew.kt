package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Reading new things" (2026-12-26; backend jarvis_reading_log.py,
 * `GET/POST /api/reading`; docs/READING-ONLY-NEW-DESIGN.md): what Atlas reads
 * in the background on the PC, when, and what happens then.
 *
 * The settings, their choices and the sources are the PC's own, so a source the
 * PC adds later appears here without a phone change. One change at a time, with
 * no card: nothing here lets Atlas read more than each source's own switch
 * allows. Still held on a stale link like every change sent to the PC (rule 4).
 */
object ReadingNew {
    const val PATH = "/api/reading"
    const val NOTES_PATH = "/api/chat-notes"
    const val MAIL_NOTES_PATH = "/api/email-notes"
    /** The sources whose notes are listed under them. */
    const val CHATS = "chats"
    const val EMAIL = "email"

    /** Where a source's notes are read and changed, or null when it has none. */
    fun notesPath(source: String): String? = when (source) {
        CHATS -> NOTES_PATH
        EMAIL -> MAIL_NOTES_PATH
        else -> null
    }

    /** What a PC that sends no hint of its own leaves out: a folder. */
    const val FOLDER_HINT = "A folder to leave out, like Holidays/Private"
    const val HEADING = "Reading new things"

    /** The section's note, one constant so ui/SettingsSearch.kt can hold it. */
    const val NOTE =
        "Atlas keeps one list of what it has already read on your PC, so it only reads " +
            "things that are new or changed. Choose when it looks and how you hear about it. " +
            "You can also say \"set reading new things to only when I ask\" in chat or Atlas Live."

    /** Byte for byte the desktop's MISSING (reading-new-settings.js). */
    const val MISSING =
        "Your PC's Atlas cannot show reading new things yet - run apply-patches.ps1 on the PC."

    data class Choice(val id: String, val label: String, val help: String)

    data class Setting(val key: String, val label: String, val value: String, val choices: List<Choice>)

    data class Source(
        val id: String,
        val label: String,
        val things: String,
        val on: Boolean,
        val paused: Boolean,
        val read: Int,
        val couldNotRead: Int,
        val older: Int,
        /** Seconds since 1970, or 0 for never. */
        val lastRead: Double,
        val leaveOut: List<String>,
        /** Switched on and off from this card (chat topic notes, email notes). */
        val switchable: Boolean = false,
        /** What the leave-out box asks for; "" hides the box. */
        val leaveHint: String = FOLDER_HINT,
    )

    data class NoteLine(
        val id: String,
        val text: String,
        val newer: String,
        val held: Boolean,
        val yours: Boolean,
    )

    data class Topic(val topic: String, val lines: List<NoteLine>)

    data class Notes(val hidden: Boolean, val waiting: Boolean, val topics: List<Topic>)

    /** The topic notes, read. A line needs an id and words; an empty topic is left out. */
    fun parseNotes(obj: JsonObject): Notes {
        val topics = (obj["topics"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val lines = (o["lines"] as? JsonArray).orEmpty().mapNotNull { l ->
                val lo = l as? JsonObject ?: return@mapNotNull null
                val id = lo.text("id")
                val words = lo.text("text")
                if (id.isEmpty() || words.isEmpty()) {
                    null
                } else {
                    NoteLine(id, words, lo.text("newer"), lo.flag("held") == true, lo.flag("yours") == true)
                }
            }
            if (lines.isEmpty()) null else Topic(o.text("topic").ifEmpty { "Other" }, lines)
        }
        return Notes(obj.flag("hidden") == true, obj.flag("waiting") == true, topics)
    }

    data class View(val settings: List<Setting>, val sources: List<Source>)

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim().orEmpty()

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    private fun JsonObject.count(key: String): Int =
        ((this[key] as? JsonPrimitive)?.intOrNull ?: 0).coerceAtLeast(0)

    /** The PC's own sentence when its reading log cannot be opened, else null. */
    fun problem(obj: JsonObject): String? =
        if (obj.flag("ok") == false) obj.text("error").ifEmpty { null } else null

    /**
     * The PC's answer, read. Null when it carries no setting this screen can
     * draw. Half a row is dropped, never drawn.
     */
    fun parse(obj: JsonObject): View? {
        val settings = (obj["settings"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val key = o.text("key")
            val choices = (o["choices"] as? JsonArray).orEmpty().mapNotNull { c ->
                val co = c as? JsonObject ?: return@mapNotNull null
                val id = co.text("id")
                if (id.isEmpty()) null else Choice(id, co.text("label").ifEmpty { id }, co.text("help"))
            }
            if (key.isEmpty() || choices.isEmpty()) return@mapNotNull null
            Setting(key, o.text("label").ifEmpty { key }, o.text("value"), choices)
        }
        val sources = (obj["sources"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id")
            val on = o.flag("on")
            if (id.isEmpty() || on == null) return@mapNotNull null
            Source(
                id = id,
                label = o.text("label").ifEmpty { id },
                things = o.text("things").ifEmpty { "items" },
                on = on,
                paused = o.flag("paused") == true,
                read = o.count("read"),
                couldNotRead = o.count("could_not_read"),
                older = o.count("older"),
                lastRead = (o["last_read"] as? JsonPrimitive)?.doubleOrNull ?: 0.0,
                switchable = o.flag("switch") == true,
                leaveHint = (o["leave_hint"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()
                    ?: FOLDER_HINT,
                leaveOut = (o["leave_out"] as? JsonArray).orEmpty().mapNotNull { f ->
                    (f as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.ifEmpty { null }
                },
            )
        }
        return if (settings.isEmpty()) null else View(settings, sources)
    }

    /** The line under a source: what has been read, in plain words. */
    fun sourceLine(src: Source, whenRead: (Double) -> String): String {
        if (!src.on) return "${src.label} is off, so Atlas reads nothing from it."
        val parts = mutableListOf(if (src.read > 0) "${src.read} ${src.things} read" else "Nothing read yet")
        if (src.couldNotRead > 0) parts += "${src.couldNotRead} could not be read"
        if (src.older > 0) parts += "${src.older} read with an older reader"
        if (src.lastRead > 0) parts += "last read ${whenRead(src.lastRead)}"
        return parts.joinToString(", ") + "."
    }

    /** A PC whose Atlas has no such route yet. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    private fun body(vararg pairs: Pair<String, JsonPrimitive>): String = JsonObject(mapOf(*pairs)).toString()

    /** One setting: `{"setting": key, "value": value}`. */
    fun settingBody(key: String, value: String): String =
        body("setting" to JsonPrimitive(key), "value" to JsonPrimitive(value))

    /** Switch a source on or off (chat or email notes: ON raises a card on the PC). */
    fun onBody(source: String, on: Boolean): String =
        body("source" to JsonPrimitive(source), "on" to JsonPrimitive(on))

    /** ONE change to one note: `edit` (with [text]), `remove`, `keep` or `use_newer`. */
    fun noteBody(line: String, action: String, text: String? = null): String =
        if (text == null) {
            body("line" to JsonPrimitive(line), "do" to JsonPrimitive(action))
        } else {
            body("line" to JsonPrimitive(line), "do" to JsonPrimitive(action), "text" to JsonPrimitive(text))
        }

    /** Pause or resume one source. */
    fun pauseBody(source: String, paused: Boolean): String =
        body("source" to JsonPrimitive(source), "paused" to JsonPrimitive(paused))

    /** Leave one folder out, or take it back. */
    fun leaveOutBody(source: String, folder: String, add: Boolean): String =
        body("source" to JsonPrimitive(source), "leave_out" to JsonPrimitive(folder), "add" to JsonPrimitive(add))

    /** `read`, `redo` or `forget` for one source. */
    fun actionBody(source: String, action: String): String =
        body("source" to JsonPrimitive(source), "action" to JsonPrimitive(action))

    /** What to tell the owner after a change. */
    fun said(outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Waiting -> outcome.said ?: "Your PC is waiting for a yes on its card."
        is DesktopWrite.Outcome.Refused -> "Not changed. ${outcome.why}"
        is DesktopWrite.Outcome.Done -> outcome.said ?: "Saved."
    }
}
