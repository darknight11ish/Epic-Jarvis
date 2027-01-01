package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.JsonArray

/**
 * One text message to many people (the owner's "One list card", 2026-12-31;
 * backend `jarvis_text_many.py`).
 *
 * The PC passes the words and a number of days. THE CARD IS HERE: this phone
 * works out who the owner texted, shows every name and the exact words with a
 * tick beside each, and sends only after an approval with the fingerprint or
 * PIN. No name and no number goes to the PC - only counts.
 *
 * Everything here is pure, so `TextManyTest` holds every rule on the JVM.
 */
object TextMany {

    const val EVENT = "text_many_request"
    const val PREFIX = "tm-"

    /** Android asks the owner again past 30 texts in 30 minutes. */
    const val MAX_PEOPLE = 30
    const val MAX_TEXT = 320
    const val MAX_DAYS = 31

    /** A gap between sends, so Stop has time to be pressed. */
    const val PAUSE_MS = 1_500L

    const val RECEIPT_SHOWN = "text_many:shown"
    const val RECEIPT_REFUSED = "text_many:refused"
    const val RECEIPT_DONE = "text_many:done"

    const val TEXTS_OFF = "Reading texts is switched off on your phone, so Atlas cannot " +
        "see who you texted. Turn it on in Settings, under Reading texts. Nothing was sent."
    const val NEED_PERMISSIONS = "Atlas needs the texts, contacts and send-texts permissions " +
        "on your phone for this. Nothing was sent."
    const val NOBODY = "I found nobody you can be sent to in that time. Nothing was sent."
    const val DECLINED = "You chose not to send it. Nothing was sent."
    const val EXPIRED = "That list is no longer waiting, so nothing was sent."
    const val LINK_LOST = "The link to your PC dropped or went out of date, so the rest were not sent."
    const val STOPPED = "You pressed Stop."
    const val NO_LOCK = "Set up a screen lock on this phone first. Atlas will not send to many " +
        "people without your fingerprint or PIN."
    const val NOTICE_TITLE = "A list of people to text is ready"
    const val NOTICE_BODY = "Tap to check the names. Nothing is sent until you approve."

    const val WHY_SHORT = "short code"
    const val WHY_BUSINESS = "a business name, not a number"
    const val WHY_GROUP = "group conversation"
    const val WHY_NOT_NUMBER = "not a phone number"
    const val WHY_UNSAVED = "not in your contacts"
    const val WHY_SKIPPED = "on your skip list"
    const val WHY_AMBIGUOUS = "two different numbers have this name"
    const val WHY_OVER = "over the limit of $MAX_PEOPLE"

    data class Request(
        val id: String,
        val text: String,
        val days: Int,
        val skip: List<String>,
        /** Seconds since 1970, as the PC counts. */
        val expires: Double,
    )

    /** One text the owner sent: who to (as the SMS store has it) and when. */
    data class SentRow(val address: String, val atMs: Long)

    data class Person(val name: String, val number: String, val lastMs: Long)

    data class LeftOut(val label: String, val why: String)

    data class Found(val people: List<Person>, val leftOut: List<LeftOut>)

    fun parse(data: Any?): Request? {
        val obj = data as? JsonObject ?: return null
        val id = (obj["id"] as? JsonPrimitive)?.contentOrNull.orEmpty()
        val text = (obj["text"] as? JsonPrimitive)?.contentOrNull.orEmpty()
        val days = (obj["days"] as? JsonPrimitive)?.intOrNull ?: return null
        val expires = (obj["expires"] as? JsonPrimitive)?.doubleOrNull ?: return null
        if (!id.startsWith(PREFIX) || text.isBlank() || text.length > MAX_TEXT) return null
        if (days !in 1..MAX_DAYS) return null
        val skip = (obj["skip"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
        return Request(id, text, days, skip, expires)
    }

    fun expired(request: Request, nowSec: Double): Boolean = nowSec > request.expires

    /**
     * Who gets the text, and who is left out and why.
     *
     * [nameFor] gives the contact's name for a number, or null when it is not
     * saved. [sent] must be the texts the owner SENT in the window.
     */
    fun pick(
        sent: List<SentRow>,
        skip: List<String>,
        nameFor: (String) -> String?,
        skipped: (name: String, number: String, skip: List<String>) -> Boolean,
    ): Found {
        val left = LinkedHashMap<String, LeftOut>()
        fun leave(label: String, why: String) {
            left.getOrPut("$why|$label") { LeftOut(label, why) }
        }
        // Newest first, one entry per number, however it was written.
        val byNumber = LinkedHashMap<String, Person>()
        for (row in sent.sortedByDescending { it.atMs }) {
            val address = row.address.trim()
            if (address.isEmpty()) continue
            if (address.contains(';') || address.contains(',')) { leave(address, WHY_GROUP); continue }
            if (address.contains('@')) { leave(address, WHY_NOT_NUMBER); continue }
            if (address.any { it.isLetter() }) { leave(address, WHY_BUSINESS); continue }
            val number = SmsSend.dialable(address)
            val digits = number.count { it.isDigit() }
            if (digits < 7) { leave(address, WHY_SHORT); continue }
            val key = sameNumberKey(number)
            if (byNumber.containsKey(key)) continue
            val name = nameFor(address)?.trim().orEmpty()
            if (name.isEmpty()) { leave(address, WHY_UNSAVED); continue }
            if (skipped(name, number, skip)) { leave(name, WHY_SKIPPED); continue }
            byNumber[key] = Person(name, number, row.atMs)
        }
        val all = byNumber.values.toList()
        val doubled = all.groupBy { fold(it.name) }.filterValues { it.size > 1 }.keys
        all.filter { fold(it.name) in doubled }.forEach { leave(it.name, WHY_AMBIGUOUS) }
        val clear = all.filter { fold(it.name) !in doubled }
        clear.drop(MAX_PEOPLE).forEach { leave(it.name, WHY_OVER) }
        return Found(clear.take(MAX_PEOPLE), left.values.toList())
    }

    /** The last nine digits, so +44 7700... and 07700... are one phone. */
    private fun sameNumberKey(number: String): String {
        val d = number.filter { it.isDigit() }
        return if (d.length >= 9) d.takeLast(9) else d
    }

    private fun fold(s: String): String = s.trim().lowercase().replace(Regex("\\s+"), " ")

    /** The line under the button. */
    fun sendLabel(n: Int): String = if (n == 1) "Send to 1 person" else "Send to $n people"

    /** Counts only. Never a name, never a number. */
    fun replyBody(
        id: String,
        receipt: String,
        why: String = "",
        count: Int = 0,
        sent: Int = 0,
        failed: Int = 0,
        stopped: Int = 0,
    ): String = buildJsonObject {
        put("id", id)
        put("ok", receipt != RECEIPT_REFUSED && failed == 0)
        put("receipt", receipt)
        put("why", why)
        put("count", count)
        put("sent", sent)
        put("failed", failed)
        put("stopped", stopped)
    }.toString()
}
