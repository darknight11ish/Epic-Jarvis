package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Lock private files (2026-12-11, DEF-055) - the phone's half of the Settings
 * line the desktop draws (`jarvis-desktop/src/lock-settings.js`). One route,
 * `GET`/`POST /api/lock` (`backend/jarvis_lock_card.py`).
 *
 * The phone holds none of these files: it only READS which of the PC's six
 * private files are locked, and ASKS the PC to lock or unlock one. A tap raises
 * ONE approval card on the PC and changes nothing unless a person says yes; even
 * then the PC makes the change the next time Atlas starts. So this never says
 * "locked" because of a tap - every sentence is the PC's own, from the answer.
 */
object LockSettings {
    const val PATH = "/api/lock"

    /** One file as the PC lists it. */
    data class File(
        val id: String,
        val title: String,
        val locked: Boolean,
        /** "plain", "locked" or "missing" (no such file yet). */
        val state: String,
        /** The PC's own sentence: waiting for a yes, will change at next start, or the state. */
        val said: String,
        val canLock: Boolean,
        val canUnlock: Boolean,
    ) {
        /** What the one button does for this file. */
        val change: String get() = if (locked) "unlock" else "lock"
        val canAct: Boolean get() = if (locked) canUnlock else canLock
        val buttonLabel: String get() = if (locked) "Unlock…" else "Lock…"
        val stateLabel: String
            get() = when {
                locked -> "Locked"
                state == "missing" -> "Not created yet"
                else -> "Not locked"
            }
    }

    /**
     * The whole answer: the files, whether the PC has the lock library at all, and the
     * PC's own [notes] (a backup first, Windows drive encryption; none from an older PC).
     */
    data class View(val files: List<File>, val libraryMissing: Boolean, val notes: List<String> = emptyList())

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.booleanOrNull == true

    /** The files, or null when the answer holds no `files` list (never drawn as "nothing is locked"). */
    fun read(answer: JsonObject?): View? {
        val list = (answer?.get("files") as? JsonArray) ?: return null
        val files = list.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id") ?: return@mapNotNull null
            File(
                id = id,
                title = o.text("title") ?: id,
                locked = o.flag("locked"),
                state = o.text("state") ?: "plain",
                said = o.text("said").orEmpty(),
                canLock = o.flag("can_lock"),
                canUnlock = o.flag("can_unlock"),
            )
        }
        val library = (answer["library"] as? JsonPrimitive)?.booleanOrNull
        val notes = (answer["notes"] as? JsonArray).orEmpty().mapNotNull { el ->
            (el as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
        }
        return View(files, libraryMissing = library == false, notes = notes)
    }

    /** The one body a request sends: `{"file": ..., "change": "lock"|"unlock"}`. Nothing else. */
    fun body(file: String, change: String): String = buildJsonObject {
        put("file", file)
        put("change", change)
    }.toString()

    const val LIBRARY_MISSING =
        "The lock library is not installed on this PC yet, so nothing can be locked."

    const val ASK_NOTE =
        "A button here only asks. Nothing is locked unless you say yes on the card, and the PC makes the change the next time Atlas starts."

    /** What to say after asking the PC to lock or unlock [title]. */
    fun said(title: String, o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done -> o.said ?: "Nothing changed for $title."
        is DesktopWrite.Outcome.Waiting ->
            "Waiting for your approval for $title. ${Approvals.WHERE} Nothing changes unless you say yes."
        is DesktopWrite.Outcome.Refused -> "Nothing changed. ${o.why}"
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas cannot lock files from here (no /api/lock there)."
        else -> null
    }
}
