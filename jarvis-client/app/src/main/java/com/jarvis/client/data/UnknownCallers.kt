package com.jarvis.client.data

import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** One call from a number that is not in the owner's contacts, kept on this phone. */
@Serializable
data class ScreenedCall(
    val number: String,
    val atMs: Long,
    val silenced: Boolean,
    // Android said the caller's number failed its check, so it may be faked.
    val maybeFaked: Boolean = false,
)

/**
 * Help with unknown callers (2026-12-12, the owner's second "add everything"
 * list: "help with phone calls - screen unknown callers, write up missed
 * calls"). Phone only, off by default.
 *
 * What it does, and the limits that make it safe:
 *  - Android hands Atlas ONLY calls from numbers that are not in the owner's
 *    contacts, and only once the owner has said yes on Android's own screen.
 *    Contacts ring as usual. Android also hands over calls FROM contacts once
 *    Atlas may read contacts (hands-free and reading texts ask for that), so
 *    the screener then looks up that one number and lets a contact ring.
 *  - "Just list them" lets the call ring and writes it down. "Silence them"
 *    also stops the ringing. The call still reaches voicemail and still shows
 *    in the phone's own call list. Atlas never answers, rejects, records or
 *    transcribes a call, so Washington's all-party consent rule is not touched.
 *  - The list (at most [MAX] calls) stays on this phone: nothing is sent to the
 *    PC or anywhere else. A number belongs to someone else, so the list can be
 *    cleared in one tap.
 * The words and the rules live here so they can be tested without Android.
 */
object UnknownCallers {
    enum class Mode { OFF, LIST, SILENCE }

    const val MAX = 50

    const val HEADING = "Unknown callers"
    const val INTRO =
        "Atlas can keep a list of calls from numbers that are not in your contacts, and can " +
            "silence them for you. Calls from your contacts ring as usual. A silenced call " +
            "still goes to your voicemail and still shows in your phone's call list. Atlas " +
            "never answers, rejects or records a call, and the list stays on this phone."
    const val OFF = "Off"
    const val LIST = "Just list them"
    const val SILENCE = "Silence them"
    const val NEEDS_ROLE =
        "Android asks you once to let Atlas check calls from unknown numbers. Tap Allow on " +
            "its screen. Until then, nothing is listed or silenced."
    const val ASK_ROLE = "Let Atlas check unknown calls"
    const val NO_ROLE_ON_PHONE = "This phone does not let an app check incoming calls."
    const val ROLE_REFUSED = "Android did not allow it, so this stays off."
    const val LET_GO =
        "To take this away from Atlas completely, use Android's Settings, Apps, Default apps, " +
            "Caller ID and spam app."
    const val EMPTY = "No calls from unknown numbers yet."
    const val CLEAR = "Clear the list"
    const val CLEARED = "The list is cleared."
    const val NOTICE_LOCKED = "Atlas silenced a call"
    const val FAKED_NOTE = " (the number may be faked)"

    fun label(m: Mode): String = when (m) {
        Mode.OFF -> OFF
        Mode.LIST -> LIST
        Mode.SILENCE -> SILENCE
    }

    fun parseMode(raw: String?): Mode = Mode.entries.firstOrNull { it.name == raw } ?: Mode.OFF

    /**
     * Does this call get written down, and is it silenced? Only incoming calls
     * count, and a call from a contact ([known]) is never either.
     */
    fun decide(mode: Mode, incoming: Boolean, known: Boolean = false): Pair<Boolean, Boolean> = when {
        !incoming || known || mode == Mode.OFF -> false to false
        mode == Mode.LIST -> true to false
        else -> true to true
    }

    /** Keep only digits and a leading +, so stray text never lands in the list. */
    fun cleanNumber(raw: String?): String {
        val s = raw?.trim().orEmpty()
        val plus = s.startsWith("+")
        val digits = s.filter { it.isDigit() }.take(20)
        return if (digits.isEmpty()) "" else (if (plus) "+" else "") + digits
    }

    fun shown(number: String): String = number.ifEmpty { "A hidden number" }

    /** Newest first, at most [MAX]. */
    fun add(list: List<ScreenedCall>, call: ScreenedCall): List<ScreenedCall> =
        (listOf(call) + list).take(MAX)

    private val json = Json { ignoreUnknownKeys = true }
    private val serializer = ListSerializer(ScreenedCall.serializer())

    fun encode(list: List<ScreenedCall>): String = json.encodeToString(serializer, list)

    fun decode(raw: String?): List<ScreenedCall> =
        if (raw.isNullOrBlank()) emptyList()
        else runCatching { json.decodeFromString(serializer, raw) }.getOrDefault(emptyList()).take(MAX)

    private fun time(ms: Long, locale: Locale): String =
        SimpleDateFormat("EEE h:mm a", locale).format(Date(ms))

    /** One plain line for a call, for the list and the notice. */
    fun line(c: ScreenedCall, locale: Locale = Locale.getDefault()): String =
        shown(c.number) + ", " + time(c.atMs, locale) +
            (if (c.silenced) ", silenced" else ", rang") +
            (if (c.maybeFaked) FAKED_NOTE else "")

    fun noticeTitle(c: ScreenedCall): String =
        "Silenced a call from " + shown(c.number) + (if (c.maybeFaked) FAKED_NOTE else "")

    /** The write-up: how many calls came in since [sinceMs], in one sentence. */
    fun writeUp(list: List<ScreenedCall>, sinceMs: Long): String {
        val recent = list.filter { it.atMs >= sinceMs }
        if (recent.isEmpty()) return "No calls from unknown numbers today."
        val silenced = recent.count { it.silenced }
        val calls = if (recent.size == 1) "1 call" else "${recent.size} calls"
        return "$calls from unknown numbers today" +
            (if (silenced > 0) ", $silenced silenced." else ".")
    }
}
