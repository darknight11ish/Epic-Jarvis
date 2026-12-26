package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Update Atlas" on the phone - the phone half of the owner's ask of
 * 2026-11-18: *"I want the phone to be able to ask for that same update, with
 * the phone's own fingerprint."* The PC's two routes are documented in
 * docs/JARVIS-API.md section 226 (`backend/jarvis_update.py`).
 *
 * WHAT THE UPDATE IS. It updates **Atlas on the PC** (the backend, then the
 * desktop app). It never updates this phone's own app: Android asks for that
 * on the phone itself. Every sentence here keeps the two apart, because "Atlas
 * is up to date" must never mean "this phone is".
 *
 * THE CARD IS THE PC'S. [REQUEST_PATH] raises ONE `desktop_update` approval
 * card on the PC and answers 202 at once. Nothing is downloaded or changed
 * before the owner approves it - on the PC, or on this
 * phone with its own fingerprint or PIN (the ordinary approval cards on Home).
 * This screen cannot approve anything, send a command, a path or a version:
 * [requestBody] is a fixed empty object, because the route reads nothing.
 */
object PhoneUpdate {
    const val STATUS_PATH = "/api/update/status"
    const val REQUEST_PATH = "/api/update/request"
    const val SETTING_PATH = "/api/update/setting"

    /** The choice for a failed extra check, in the words both apps use. */
    const val CHOICE_TITLE = "If an extra check fails after an update"
    const val CHOICE_KEEP = "Keep the update and tell me"
    const val CHOICE_UNDO = "Undo the update"
    const val CHOICE_NOTE = "A failed safety check always undoes the update."
    const val STOP_TRIMMING = "Stop trimming old update copies"

    /** The two bodies this phone may send. Trimming can only be switched off here. */
    fun choiceBody(undo: Boolean): String =
        if (undo) """{"on_failed_check":"undo"}""" else """{"on_failed_check":"warn"}"""

    const val STOP_TRIMMING_BODY = """{"trim_backups":false}"""

    /** How often the screen reads the PC while an update is waiting or running. */
    const val POLL_MS = 3_000L

    /** The request's body. Fixed on purpose: the PC reads nothing from it. */
    const val REQUEST_BODY = "{}"

    const val SCOPE =
        "This updates Atlas on your PC (its backend, then the desktop app). It does not update " +
            "this phone's app - Android asks for that on the phone."

    /** Said when the PC cannot be read in the middle of an update. */
    const val GAP =
        "The PC is not answering for the moment - that happens while an update restarts it. " +
            "This screen keeps checking."

    /** The line for a failed read: the gap an update causes is not an error. */
    fun readFailed(last: View?, why: String): String =
        if (last?.busy == true) GAP else "Couldn't read the update state: $why"

    const val STALE =
        "Not connected to the desktop, so asking waits until the link is back. Nothing is changed."

    const val OLD_PC =
        "This PC's Atlas is too old to take an update request from the phone. Update it once on " +
            "the PC, then this screen works. Nothing was changed."

    const val CARD_WORDS =
        "Asking raises one approval card. Nothing is downloaded or changed until you approve it - " +
            "on your PC, or on this phone's Home screen with your fingerprint or PIN."

    /** The phases the PC reports while an update is in flight. */
    private val BUSY = setOf("starting", "closing", "patching", "installing", "restarting", "checking")

    data class View(
        val installed: String?,
        val published: String?,
        /** `true` newer exists, `false` up to date, `null` the PC could not compare. */
        val newer: Boolean?,
        val phase: String,
        val what: String,
        val running: Boolean,
        val waiting: Boolean,
        val expiresIn: Int?,
        val canRequest: Boolean,
        val whyNot: String,
        val whyNotDetail: String,
        val ending: String,
        val reason: String,
        val last: String?,
        /** "warn" or "undo"; null from a PC too old to say. */
        val onFailedCheck: String? = null,
        val trimming: Boolean = false,
        /** What failed last time in plain words, and a report to copy. */
        val problem: String? = null,
        val report: String? = null,
        /** The PC's sentence when its two halves differ, else null. */
        val outOfStep: String? = null,
    ) {
        /** An update is being applied right now (not merely asked for). */
        val busy: Boolean get() = running || phase in BUSY
        val failed: Boolean get() = phase == "failed"
        val done: Boolean get() = phase == "done"
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.booleanOrNull

    /** Reads `GET /api/update/status`. Missing keys read as "unknown", never as "fine". */
    fun view(answer: JsonObject): View {
        val last = (answer["last"] as? JsonObject)?.str("outcome")
        val problem = answer["problem"] as? JsonObject
        return View(
            installed = answer.str("installed"),
            published = answer.str("published"),
            newer = answer.flag("newer"),
            phase = answer.str("phase") ?: "idle",
            what = answer.str("what").orEmpty(),
            running = answer.flag("running") == true,
            waiting = answer.flag("waiting_for_approval") == true,
            expiresIn = (answer["expires_in"] as? JsonPrimitive)?.intOrNull,
            // A PC that did not say is treated as "no": a button must never be live on a guess.
            canRequest = answer.flag("can_request") == true,
            whyNot = answer.str("why_not").orEmpty(),
            whyNotDetail = answer.str("why_not_detail").orEmpty(),
            ending = answer.str("ending").orEmpty(),
            reason = answer.str("reason").orEmpty(),
            last = last,
            onFailedCheck = answer.str("on_failed_check"),
            trimming = answer.flag("trim_backups") == true,
            problem = problem?.str("plain"),
            report = problem?.str("report"),
            outOfStep = answer.str("out_of_step"),
        )
    }

    /**
     * The one headline line. It says what is TRUE of the PC and never anything
     * about this phone. An unreadable comparison is said out loud and is never
     * "up to date".
     */
    fun headline(v: View): String = when {
        v.waiting -> "An update card is waiting for your yes."
        v.busy -> v.what.ifEmpty { "Updating Atlas on your PC." }
        v.failed -> "The last update did not finish."
        v.done && v.newer != true -> "Atlas on your PC was just updated."
        v.newer == true -> "A newer Atlas is available for your PC."
        v.newer == false -> "Atlas on your PC is up to date."
        else -> "I can't tell whether Atlas on your PC is up to date."
    }

    /** "Installed 0.2.682, newest 0.2.690" - only the numbers the PC really gave. */
    fun versions(v: View): String? {
        val parts = buildList {
            v.installed?.let { add("Installed on the PC: $it") }
            v.published?.let { add("Newest published: $it") }
        }
        return parts.takeIf { it.isNotEmpty() }?.joinToString(" · ")
    }

    /**
     * The PC's words on how the last run ended: why it failed, or, on a
     * finished one, what it could not prove. Null when there is nothing to say.
     */
    fun endingWords(v: View): String? = when {
        v.failed -> v.reason.ifEmpty { v.ending }.takeIf { it.isNotEmpty() }
        v.done -> v.reason.takeIf { it.isNotEmpty() }
        else -> null
    }

    /** The sentence under the button when it is greyed out; the PC's own words. */
    fun greyedWhy(v: View): String? {
        if (v.canRequest || v.waiting || v.busy) return null
        val text = listOf(v.whyNot, v.whyNotDetail).filter { it.isNotEmpty() }.joinToString(" ")
        return text.takeIf { it.isNotEmpty() }
    }

    fun lastOutcomeWords(v: View): String? = when (v.last) {
        "denied" -> "The last update card was denied. Nothing changed."
        "timed_out" -> "The last update card ran out of time. Nothing changed."
        "refused" -> "The last update request was refused. Nothing changed."
        "failed" -> "The last update request failed."
        else -> null
    }

    /** What the owner reads after tapping Ask. */
    data class Said(val text: String, val waiting: Boolean)

    fun describe(answer: JsonObject): Said {
        val message = answer.str("message")
        val error = answer.str("error")
        return when {
            answer.flag("pending") == true -> Said(
                message ?: ("One card is waiting for your yes. ${Approvals.WHERE} " +
                    "Nothing is downloaded or changed until then."),
                waiting = true,
            )
            // Every refusal carries its own sentence; nothing was started.
            // "Already running" also says how far that update is.
            error != null -> Said(
                listOfNotNull(error.replaceFirstChar { it.uppercase() }, answer.str("what"))
                    .joinToString(". "),
                waiting = false,
            )
            else -> Said(
                "The PC answered, but did not say whether it raised a card. Nothing was " +
                    "started that I can see.",
                waiting = false,
            )
        }
    }

    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound -> OLD_PC
        else -> null
    }
}
