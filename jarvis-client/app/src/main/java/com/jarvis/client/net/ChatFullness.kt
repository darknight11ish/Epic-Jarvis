package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * "How full is this chat" (2026-12-13; backend jarvis_chat_fullness.py,
 * `GET/POST /api/chat-fullness`; the desktop's chat-fullness.js).
 *
 * The PC re-reads only the owner's own number of earlier questions ("Earlier
 * questions Atlas re-reads", 30 unless changed; the PC's GET answer carries it
 * as `max_exchanges`), and Home re-sends at most [ChatHistory.MAX_CHARS]
 * characters; past either, the oldest pairs go without a word, so a long chat
 * quietly forgets how it began. "Full" is counted against the owner's number,
 * never [ChatHistory.MAX_EXCHANGES] (the owner's pick of 2026-12-20). This turns the phone's
 * OWN history into one short line under the chat - only once it is half full -
 * and, once it is nearly full, "Start fresh with a summary".
 *
 * The words are the PC's own, byte for byte (backend/test_chat_fullness.py
 * holds this file, chat-fullness.js and the PC to each other). The switch,
 * "Show how full the chat is", is the PC's: ON unless it says exactly false,
 * so an older PC still shows the line, which is counted on this phone alone.
 * A change is at once with no card, and held on a stale link like every
 * change sent to the PC (rule 4).
 */
object ChatFullness {
    const val PATH = "/api/chat-fullness"

    const val SHOW_AT = 50

    /** The PC's default for "Earlier questions Atlas re-reads", until it says the owner's number. */
    const val DEFAULT_EXCHANGES = 30
    const val NEAR_AT = 80

    const val SWITCH = "Show how full the chat is"
    const val DETAIL =
        "A short line under the chat once it is half full. Atlas re-reads only as many earlier " +
            "questions as Earlier questions Atlas re-reads says, so near the end it offers to start " +
            "fresh and carry a summary."
    const val LINE = "This chat is about {pct}% full."
    const val LINE_NEAR = "This chat is about {pct}% full. Soon Atlas starts forgetting how it began."
    const val BUTTON = "Start fresh with a summary"
    const val SUMMARY_ASK =
        "Sum up our chat so far in a few short lines, so I can carry it into a new chat. " +
            "Only what we said, nothing new."
    const val SEED_QUESTION = "What did we talk about in the last chat?"
    const val CARRIED = "New chat started. Atlas carried a short summary of the last one."

    /** Byte for byte the desktop's MISSING (chat-fullness-settings.js). */
    const val MISSING =
        "Your PC's Atlas cannot show how full a chat is yet - run apply-patches.ps1 on the PC."

    /**
     * No provenance tag: the PC records anything it does not know as
     * "unknown", which counts as NOT the owner's own words. The summary ask is
     * the app's words, and the seeded summary is the model's.
     */
    const val NO_TAG = ""

    /** What to draw: [line] null while under half full or switched off. */
    data class View(val line: String?, val button: Boolean, val pct: Int)

    /** The owner's number of earlier questions from the PC's answer, 1 to the app's ceiling. */
    fun limit(obj: JsonObject?): Int {
        val p = obj?.get("max_exchanges") as? JsonPrimitive
        val n = if (p == null || p.isString) null else p.content.toIntOrNull()
        return if (n == null || n < 1) DEFAULT_EXCHANGES else minOf(n, ChatHistory.MAX_EXCHANGES)
    }

    /** How full, 0-100: whichever limit is nearer, rounded. [limit]: the owner's number. */
    fun percent(exchanges: Int, chars: Int, limit: Int = DEFAULT_EXCHANGES): Int {
        val n = exchanges.coerceAtLeast(0).toDouble()
        val c = chars.coerceAtLeast(0).toDouble()
        val lim = limit.coerceIn(1, ChatHistory.MAX_EXCHANGES).toDouble()
        val raw = maxOf(n / lim, c / ChatHistory.MAX_CHARS)
        return kotlin.math.floor(raw * 100 + 0.5).toInt().coerceIn(0, 100)
    }

    fun view(window: List<ChatHistory.Exchange>, on: Boolean = true, limit: Int = DEFAULT_EXCHANGES): View {
        if (!on) return View(null, false, 0)
        val pct = percent(window.size, ChatHistory.chars(window), limit)
        if (pct < SHOW_AT) return View(null, false, pct)
        val near = pct >= NEAR_AT
        return View((if (near) LINE_NEAR else LINE).replace("{pct}", pct.toString()), near, pct)
    }

    /** The new chat's history after a summary came back: one pair, no tag. */
    fun seeded(summary: String?): List<ChatHistory.Exchange> {
        val text = summary?.trim().orEmpty()
        return if (text.isEmpty()) emptyList() else listOf(ChatHistory.Exchange(SEED_QUESTION, text, NO_TAG))
    }

    /** The PC's switch: ON unless it says exactly false. */
    fun switchOn(obj: JsonObject?): Boolean {
        val e = (obj?.get("enabled") as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
        return e != false
    }

    /** A PC whose Atlas has no such route yet. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** The switch: `{"enabled": true|false}`. */
    fun enabledBody(on: Boolean): String =
        JsonObject(mapOf("enabled" to JsonPrimitive(on))).toString()

    /** What to tell the owner after the switch was pressed. */
    fun said(fallback: String, outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Waiting -> outcome.said ?: "Your PC is waiting for a yes on its card."
        is DesktopWrite.Outcome.Refused -> "Not changed. ${outcome.why}"
        is DesktopWrite.Outcome.Done -> outcome.said ?: fallback
    }
}
