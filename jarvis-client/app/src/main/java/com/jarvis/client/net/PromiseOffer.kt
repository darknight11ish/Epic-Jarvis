package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Reminder offers for a promise made in chat (2026-12-13; the PC's
 * `jarvis_promise.py`, `POST /api/promise`; docs/JARVIS-API.md
 * "Reminder offers for a promise in chat").
 *
 * "I'll send Sam the file Friday": after the owner sends a TYPED line, the
 * phone asks the PC whether it holds a promise. The PC reads that one line
 * with plain code and proposes one reminder. Nothing is set up until the
 * owner taps [YES], and then it is ONE ordinary reminder through
 * `POST /api/schedule/add` (held on a stale link, like "Photo to reminder").
 * [NO] keeps every promise offer quiet for 1, 7, then 30 days.
 *
 * Never asked for: a spoken line, a pasted or shared one, a picture's
 * caption, or a temporary or Incognito chat. An offer never turns into an
 * error: an unreachable or older PC simply offers nothing.
 *
 * The words are the desktop's (`jarvis-desktop/src/promise-offer.js`);
 * `tests/promise-offer.mjs` checks both.
 */
object PromiseOffer {
    const val PATH = "/api/promise"

    const val YES = "Remind me"
    const val NO = "Not now"
    const val SWITCH = "Offer a reminder when I promise something in chat"
    const val SWITCH_HINT =
        "When you type something like \"I'll send Sam the file Friday\", Atlas asks whether you " +
            "want a reminder. Nothing is set up until you tap Remind me."
    const val MISSING =
        "Your PC's Atlas cannot offer reminders for promises yet - update Atlas on the PC."

    /** The longest line sent: the PC reads no more than this either. */
    const val MAX_TEXT = 400

    data class Offer(val title: String, val date: String, val time: String, val question: String)

    /** Whether offers are on, and until when they are quiet after a "Not now". */
    data class Status(val on: Boolean, val quietWords: String, val why: String)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    /** `{"text"}`, or null for a line with nothing in it. */
    fun askBody(text: String): String? {
        val t = text.trim().take(MAX_TEXT)
        if (t.isEmpty()) return null
        return buildJsonObject { put("text", t) }.toString()
    }

    fun answerBody(yes: Boolean): String = buildJsonObject { put("answer", if (yes) "yes" else "no") }.toString()

    fun switchBody(on: Boolean): String = buildJsonObject { put("on", on) }.toString()

    /** The PC's offer, or null for anything that is not a whole one. */
    fun parseOffer(body: JsonObject?): Offer? {
        val o = body?.get("offer") as? JsonObject ?: return null
        val title = o.text("title")?.takeIf { it.isNotEmpty() } ?: return null
        val date = o.text("date")?.takeIf { it.isNotEmpty() } ?: return null
        val time = o.text("time")?.takeIf { it.isNotEmpty() } ?: return null
        val question = o.text("question")?.takeIf { it.isNotEmpty() } ?: return null
        return Offer(title, date, time, question)
    }

    fun parseStatus(body: JsonObject?): Status? {
        val b = body ?: return null
        val on = (b["on"] as? JsonPrimitive)?.booleanOrNull ?: return null
        val quiet = if (b["quiet_until"] is JsonPrimitive && b.text("quiet_words") != null) b.text("quiet_words")!! else ""
        return Status(on, quiet, b.text("why") ?: "")
    }

    /** The switch's line: the desktop's `switchLine`, word for word. */
    fun switchLine(s: Status): String = when {
        s.why.isNotEmpty() -> s.why
        !s.on -> "Off."
        s.quietWords.isNotEmpty() -> "On, quiet until ${s.quietWords} after a \"Not now\"."
        else -> "On."
    }

    /** The sentence the PC said, or "" ("said", else "message"). */
    fun said(body: JsonObject?): String = body?.text("said")?.takeIf { it.isNotEmpty() }
        ?: body?.text("message") ?: ""
}
