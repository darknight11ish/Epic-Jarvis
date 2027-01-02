package com.jarvis.client.net

import com.jarvis.client.voice.LiveTiming
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * "How Atlas is doing" (2026-12-31; backend jarvis_speed.stats; the desktop's
 * voice-stats.js). The PC keeps the timing numbers and works out the totals;
 * this turns its answer into lines to draw. The phone keeps no copy.
 */
object VoiceStats {
    const val PATH = "/api/voice-stats"
    const val DELETE_PATH = "/api/voice-stats/delete"
    const val PHONE_PATH = "/api/voice-stats/phone"

    const val RECORDING_PATH = "/api/voice-stats/recording"

    const val BUTTON = "How Atlas is doing"
    const val TURN_ON = "Turn on usage history"
    const val TURN_OFF = "Turn off usage history"
    const val ON = "Usage history is on."
    const val OFF = "Usage history is off. Nothing is recorded."
    const val WAITING = "Waiting for your approval. Nothing is recorded until you approve the card."
    const val NOTICE_TITLE = "Usage history is off"
    const val WAKE_COUNT_ASK =
        "Keep counts of how often this phone hears the wake phrase, how long it listens and the battery it uses? " +
            "Numbers only, never audio or words. They stay on this phone, and you can reset them or stop at any time."

    /**
     * The whole first notice. Its own short words: the PC's longer explanation
     * with a second paragraph after it was too long and said "off" twice.
     */
    const val NOTICE_TEXT =
        "If you turn it on, your PC keeps numbers only, such as how long answers take. " +
            "Never your words or audio. Change it any time on the Brain screen, under \"$BUTTON\"."

    /** The PC's opt-in switch and its own words for what is kept. */
    data class Recording(val on: Boolean, val waiting: Boolean, val explain: String)

    /** Null from a PC that has no opt-in switch. */
    fun recording(body: JsonObject): Recording? {
        val r = body["recording"] as? JsonObject ?: return null
        val on = (r["on"] as? JsonPrimitive)?.booleanOrNull ?: return null
        return Recording(
            on = on,
            waiting = (r["waiting"] as? JsonPrimitive)?.booleanOrNull == true,
            explain = r.text("explain").orEmpty(),
        )
    }

    fun recordingBody(enabled: Boolean): String = buildJsonObject { put("enabled", enabled) }.toString()
    const val PC_OFF = "Your PC can't be reached, so there are no figures to show. The phone keeps none."

    /** Byte for byte the desktop's MISSING (voice-stats.js). */
    const val MISSING = "Your PC's Atlas cannot show this yet - run apply-patches.ps1 on the PC."

    /** Byte for byte the desktop's DELETE_ASK. */
    const val DELETE_ASK =
        "Delete the whole timing history on your PC? It also empties the speed lines " +
            "and token counts Atlas works out from it. This cannot be undone."

    /** One figure: this week, then the week before. */
    data class Figure(val label: String, val now: String, val before: String)

    /** One card of plain lines under a title. */
    data class Card(val title: String, val lines: List<String>)

    data class View(
        val sentence: String,
        val figures: List<Figure>,
        val cards: List<Card>,
        val footer: List<String>,
        val recording: Recording? = null,
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content

    private fun JsonObject.int(key: String): Int = (this[key] as? JsonPrimitive)?.intOrNull ?: 0

    private fun JsonObject.ms(key: String): Double? = (this[key] as? JsonPrimitive)?.doubleOrNull

    private fun JsonObject.obj(key: String): JsonObject = this[key] as? JsonObject ?: JsonObject(emptyMap())

    private fun JsonObject.list(key: String): List<JsonObject> =
        (this[key] as? JsonArray)?.filterIsInstance<JsonObject>() ?: emptyList()

    fun seconds(ms: Double?): String =
        if (ms == null) "–" else "%.1f s".format(java.util.Locale.ROOT, ms / 1000.0)

    /** Null when the PC's answer is not the page (an old PC says `available: false`). */
    fun parse(body: JsonObject): View? {
        if ((body["available"] as? JsonPrimitive)?.booleanOrNull != true) return null
        val now = body.obj("this")
        val was = body.obj("before")
        fun count(label: String, key: String) = Figure(label, now.int(key).toString(), was.int(key).toString())
        fun time(label: String, a: String, b: String = a) =
            Figure(label, seconds(now.ms(a) ?: now.ms(b)), seconds(was.ms(a) ?: was.ms(b)))
        val figures = listOf(
            count("Questions answered", "answers"),
            count("Asked by voice", "spoken"),
            count("Typed", "typed"),
            count("In Atlas Live", "live"),
            time("Wait for the first sound", "total_first_sound_ms", "first_sound_ms"),
            time("Wait for the first word (no tools)", "first_word_ms"),
            time("Whole answer (no tools)", "answer_ms"),
            count("Speech that became no question", "missed"),
        )

        fun steps(rows: List<JsonObject>) = rows.map {
            "${it.text("label")}: ${seconds(it.ms("median_ms"))} (middle of ${it.int("turns")})"
        }
        val days = body.list("by_day").map {
            val today = (it["today"] as? JsonPrimitive)?.booleanOrNull == true
            "${if (today) "Today so far" else it.text("date")}: ${it.int("answers")}"
        }
        val phone = body.obj("phone")
        val phoneLines = if (phone.int("turns") == 0) emptyList() else listOf(
            "From you finishing to the first sound: ${seconds(phone.ms("first_sound_ms"))} " +
                "(middle of ${phone.int("turns")})",
        ) + steps(phone.list("stages"))
        val cards = listOf(
            Card("Answers a day", days),
            Card("Where a spoken question's time goes, on your PC", steps(body.list("stages"))),
            Card("As the phone saw it, in Atlas Live", phoneLines),
            Card(
                "Speech that became no question, last 7 days",
                body.list("missed").map { "${it.text("label")}: ${it.int("count")}" },
            ),
        ).filter { it.lines.isNotEmpty() }
        return View(
            sentence = body.text("sentence").orEmpty(),
            figures = figures,
            cards = cards,
            footer = listOfNotNull(
                body.text("records_start")?.let { "Records start on $it." } ?: "Nothing is recorded yet.",
                body.text("note"),
            ),
            recording = recording(body),
        )
    }

    /** What the phone sends after a Live answer starts playing: milliseconds only. */
    fun phoneBody(t: LiveTiming): String = buildJsonObject {
        t.waitedMs?.let { put("waited_ms", it) }
        t.hearingMs?.let { put("hearing_ms", it) }
        t.thinkingMs?.let { put("thinking_ms", it) }
        t.speakingMs?.let { put("speaking_ms", it) }
        t.totalMs?.let { put("total_ms", it) }
    }.toString()
}
