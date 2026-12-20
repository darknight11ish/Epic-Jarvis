package com.jarvis.client.data

import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime

/**
 * The phone notification digest (2026-12-13, the owner's "build everything
 * other than voice"): one plain line that says how many notifications came in
 * over the last day, and from which apps.
 *
 * WHAT IT READS. Only [CapturedNotifications] - the notifications this phone
 * already kept, already redacted, from the apps the owner added, and only while
 * the PC's "read phone notifications" switch is on. It adds no new capture and
 * keeps nothing of its own.
 *
 * WHAT IT SAYS. App names and counts, never a notification's words. That keeps
 * the owner rule ("shown or summarised only when the owner asks; nothing leaves
 * the owner's own devices") true even for the daily note, which shows on the
 * lock screen as a count only. The owner reads the words themselves, or presses
 * "Attach recent notifications" to have Atlas summarise them, as before.
 *
 * Pure Kotlin, no Android types: `NotificationDigestTest` runs it on a plain JVM.
 */
object NotificationDigest {

    /** The digest covers the last day. */
    const val WINDOW_MS = 24L * 60L * 60L * 1000L

    /** At most this many apps are named; the rest are counted. */
    const val NAMED_APPS = 4

    /** One app's share of the last day. */
    data class AppCount(val label: String, val count: Int, val newestAtMs: Long)

    /** Most first, then the most recent, then by name, so the order never jumps. */
    fun group(items: List<CapturedNotification>, nowMs: Long): List<AppCount> =
        items.asSequence()
            .filter { nowMs - it.postedAtMs in 0..WINDOW_MS }
            .groupBy { it.packageName }
            .map { (_, rows) ->
                AppCount(
                    label = rows.first().appLabel.ifBlank { rows.first().packageName },
                    count = rows.size,
                    newestAtMs = rows.maxOf { it.postedAtMs },
                )
            }
            .sortedWith(
                compareByDescending<AppCount> { it.count }
                    .thenByDescending { it.newestAtMs }
                    .thenBy { it.label.lowercase() },
            )

    /** "14 notifications from 4 apps", or the one-app and one-notification forms. */
    fun headline(groups: List<AppCount>): String {
        val total = groups.sumOf { it.count }
        val kinds = if (total == 1) "1 notification" else "$total notifications"
        val apps = if (groups.size == 1) "1 app" else "${groups.size} apps"
        return "$kinds from $apps"
    }

    /** "Gmail 6, Slack 5, Calendar 2 and 2 more apps". */
    fun appList(groups: List<AppCount>): String {
        val named = groups.take(NAMED_APPS).map { "${it.label} ${it.count}" }
        val rest = groups.size - named.size
        val parts = if (rest > 0) named + (if (rest == 1) "1 more app" else "$rest more apps") else named
        return when (parts.size) {
            0 -> ""
            1 -> parts[0]
            else -> parts.dropLast(1).joinToString(", ") + " and " + parts.last()
        }
    }

    /**
     * The chat answer. [readingOn] is the PC's switch as this phone last heard
     * it: off means nothing is kept, so the line says how to turn it on rather
     * than reporting "nothing new".
     */
    fun chatLine(readingOn: Boolean, groups: List<AppCount>): String = when {
        !readingOn -> OFF_LINE
        groups.isEmpty() -> NOTHING_LINE
        else -> "In the last day: ${headline(groups)}. ${appList(groups)}. " +
            "Open the notifications to read them, or tap Attach recent notifications " +
            "and ask me to sum them up."
    }

    const val OFF_LINE =
        "I can't make a notification digest yet, because reading phone notifications is off. " +
            "You can turn it on in Settings, under Phone notifications, and pick the apps I may read."

    const val NOTHING_LINE =
        "Nothing came in over the last day from the apps you let me read."

    /** The daily note's title and body: counts and app names only. */
    fun noteTitle(groups: List<AppCount>): String = "Notification digest: ${headline(groups)}"

    fun noteBody(groups: List<AppCount>): String = "In the last day: ${appList(groups)}."

    /** When the daily note goes out. */
    enum class Time(val wire: String, val hour: Int, val label: String) {
        MORNING("morning", 8, "Morning, 8 AM"),
        EVENING("evening", 18, "Evening, 6 PM");

        companion object {
            fun fromWire(wire: String?): Time = entries.firstOrNull { it.wire == wire } ?: EVENING
        }
    }

    /**
     * How long from [nowMs] until the next [time] in [zone]. Always more than
     * zero, so a note is never posted the moment the switch is turned on.
     */
    fun delayUntil(time: Time, nowMs: Long, zone: ZoneId): Long {
        val now = ZonedDateTime.ofInstant(Instant.ofEpochMilli(nowMs), zone)
        var next = now.withHour(time.hour).withMinute(0).withSecond(0).withNano(0)
        if (!next.isAfter(now)) next = next.plusDays(1)
        return next.toInstant().toEpochMilli() - nowMs
    }

    /** The state, in words, for "is the daily digest on?". */
    fun dailyLine(on: Boolean, time: Time): String = if (on) {
        "Yes - the daily notification digest is on. It arrives in the ${time.wire} " +
            "(${time.label.substringAfter(", ")}) with counts and app names only. " +
            "Say \"turn off the daily digest\" to stop it."
    } else {
        "No - the daily notification digest is off. Say \"turn on the daily digest\" to get one " +
            "note a day with counts and app names only."
    }

    fun saidOn(time: Time): String =
        "The daily notification digest is on. One quiet note will come each ${time.wire} at " +
            "${time.label.substringAfter(", ")}, with counts and app names only, and only when " +
            "something came in."

    const val SAID_OFF = "The daily notification digest is off. No more digest notes."

    fun saidTime(time: Time, on: Boolean): String =
        "The daily digest will come in the ${time.wire}, at ${time.label.substringAfter(", ")}." +
            if (on) "" else " It is still off: say \"turn on the daily digest\" to start it."
}

/**
 * The sentences the PHONE answers about the digest, typed in chat. Whole
 * sentences only, like [com.jarvis.client.localai.LocalAiCommand], so an
 * ordinary question is never swallowed. Pure Kotlin.
 */
object NotificationDigestCommand {

    enum class Ask { SHOW, DAILY_ON, DAILY_OFF, DAILY_STATE, MORNING, EVENING }

    private val DIGEST_NAMES = listOf(
        "the daily digest",
        "the daily notification digest",
        "my daily digest",
        "the notification digest",
        "my notification digest",
        "daily digest",
    )

    private val PHRASES: Map<String, Ask> = buildMap {
        for (s in listOf(
            "notification digest",
            "my notification digest",
            "show my notification digest",
            "show me my notification digest",
            "show the notification digest",
            "give me my notification digest",
            "what notifications did i get",
            "what notifications did i miss",
            "which notifications did i miss",
            "what came in on my phone",
            "what did i miss on my phone",
            "any new notifications",
            "how many notifications did i get",
        )) put(s, Ask.SHOW)
        for (name in DIGEST_NAMES) {
            put("turn on $name", Ask.DAILY_ON)
            put("switch on $name", Ask.DAILY_ON)
            put("enable $name", Ask.DAILY_ON)
            put("turn $name on", Ask.DAILY_ON)
            put("turn off $name", Ask.DAILY_OFF)
            put("switch off $name", Ask.DAILY_OFF)
            put("disable $name", Ask.DAILY_OFF)
            put("stop $name", Ask.DAILY_OFF)
            put("turn $name off", Ask.DAILY_OFF)
            put("is $name on", Ask.DAILY_STATE)
            put("is $name off", Ask.DAILY_STATE)
            put("send $name in the morning", Ask.MORNING)
            put("send $name in the evening", Ask.EVENING)
            put("move $name to the morning", Ask.MORNING)
            put("move $name to the evening", Ask.EVENING)
            put("$name in the morning", Ask.MORNING)
            put("$name in the evening", Ask.EVENING)
        }
    }

    private val WAKE = Regex("""^(hey\s+(atlas|jarvis)|atlas|jarvis)\s*[,:;-]?\s*""")
    private val POLITE = Regex("""^(please|can you|could you|would you)\s+""")
    private val WHITESPACE = Regex("""\s+""")

    private fun normalise(text: String?): String = text.orEmpty()
        .trim()
        .lowercase()
        .replace('’', '\'')
        .replace(WHITESPACE, " ")
        .trimEnd { it in "?!." }
        .trim()

    /** What the sentence asks for, or null when it is an ordinary question. */
    fun command(text: String?): Ask? {
        var said = normalise(text)
        if (said.isEmpty()) return null
        PHRASES[said]?.let { return it }
        said = said.replaceFirst(WAKE, "").trim()
        PHRASES[said]?.let { return it }
        said = said.replaceFirst(POLITE, "").trimEnd { it in "?!. " }
        if (said.endsWith(" please")) said = said.removeSuffix(" please").trim()
        return PHRASES[said]
    }
}
