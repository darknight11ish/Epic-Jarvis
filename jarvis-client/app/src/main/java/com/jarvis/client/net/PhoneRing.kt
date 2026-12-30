package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import kotlin.math.abs

/**
 * Timers, alarms and reminders that ring on this phone even when the PC is off
 * (the owner's yes of 2026-12-24; docs/JARVIS-API.md section 21.16).
 *
 * The PC is still where every job lives and is changed. The phone keeps a COPY
 * of the next times each one goes off and sets Android's own alarm for each
 * ([com.jarvis.client.service.PhoneAlarms]). This file is the rules, with no
 * Android in it, so `PhoneRingTest` runs them on a plain JVM.
 *
 * NO DOUBLE RINGING. A time is told apart by (job id, the PC's own number for
 * that time). Whoever tells the owner first - this phone's alarm, or the PC's
 * event - writes it down ([Shown]); the other one then stays silent.
 */
object PhoneRing {
    /** The kinds the phone rings itself. Never to-dos, briefings or "tell me when". */
    val KINDS = setOf("timer", "alarm", "reminder")

    /** The switch on the Reminders screen. This phone only. */
    const val SWITCH = "Ring on this phone even when my PC is off"
    const val SWITCH_HINT =
        "Keeps a copy of your next timers, alarms and reminders here and rings them itself. " +
            "It only knows what was on your PC when they last connected. After a restart, and " +
            "before you unlock, it says what kind of thing is due, not the words. If you also " +
            "used \"Also on my phone\", both ring."

    /** Android allows an app 500 alarms; only the soonest are set. */
    const val MAX_ARMED = 100

    /** The owner's rule of 2026-09-26: later than this is a quiet "missed" note. */
    const val LATE_MS = 10L * 60L * 1000L

    /** A phone and PC clock this close are treated as agreeing. */
    private const val SKEW_IGNORE_MS = 5_000L

    /** Two numbers for one time. Repeats of these kinds are never closer. */
    private const val SAME_S = 30.0

    /** How long a told time is remembered (PC seconds). */
    private const val KEEP_S = 8 * 86400.0

    /**
     * One time to ring: [due] is the PC's number (epoch seconds), [atMs] the
     * same moment on this phone's clock. [here]: snoozed on this phone while
     * the PC was out of reach, so the PC knows nothing about it.
     */
    data class Entry(
        val jobId: String,
        val kind: String,
        val due: Double,
        val atMs: Long,
        val here: Boolean = false,
    )

    /** One time the owner has already been told about. */
    data class Shown(val jobId: String, val due: Double)

    /**
     * What a ring says. Kept apart from [Entry] because these are the owner's
     * own words: they stay in storage that only opens after the phone's first
     * unlock, while the times do not.
     */
    data class Words(
        val kind: String,
        val text: String,
        val question: String = "",
        val lockScreen: String = "",
        val repeats: Boolean = false,
    )

    /** What the PC's own "it went off" should do on this phone. */
    enum class PcNotice { POST, UPDATE, SKIP }

    /** Milliseconds to add to the PC's time to get this phone's time. */
    fun offsetMs(pcNow: Double?, phoneNowMs: Long): Long {
        if (pcNow == null || pcNow <= 0.0) return 0L
        val off = phoneNowMs - (pcNow * 1000).toLong()
        return if (abs(off) <= SKEW_IGNORE_MS) 0L else off
    }

    private fun rung(job: Schedule.Job): Boolean =
        job.kind in KINDS && job.state == "active" && job.due != null

    /**
     * Every time the phone should be set for, from one `GET /api/schedule`.
     * [kept] is what was set before: a snooze made on this phone survives for
     * as long as the PC still lists its job.
     */
    fun plan(
        view: Schedule.View,
        phoneNowMs: Long,
        kept: List<Entry>,
        /** (job, due) this phone's Clock app already rings (offline/PhoneSync.kt): not set again. */
        elsewhere: List<Pair<String, Double>> = emptyList(),
    ): List<Entry> {
        val off = offsetMs(view.now, phoneNowMs)
        val out = ArrayList<Entry>()
        for (job in view.jobs) {
            if (!rung(job)) continue
            for (due in listOfNotNull(job.due) + job.later) {
                val at = (due * 1000).toLong() + off
                if (at > phoneNowMs && !rungElsewhere(elsewhere, job.id, due)) {
                    out.add(Entry(job.id, job.kind, due, at))
                }
            }
        }
        val known = Schedule.knownIds(view)
        out.addAll(kept.filter { it.here && it.atMs > phoneNowMs && it.jobId in known })
        return out.sortedBy { it.atMs }
    }

    /** Whether the Clock app already rings [jobId] at [due] (a time moved on the PC rings again). */
    fun rungElsewhere(elsewhere: List<Pair<String, Double>>, jobId: String, due: Double?): Boolean =
        due != null && elsewhere.any {
            it.first == jobId &&
                if (it.second < 0) sameClockTime(-it.second, due) else abs(it.second - due) < 1.0
        }

    /** A repeat this phone rings itself; one moved to another time on the PC rings again. */
    private fun sameClockTime(a: Double, b: Double): Boolean {
        fun clock(s: Double) = java.time.Instant.ofEpochSecond(s.toLong())
            .atZone(java.time.ZoneId.systemDefault()).toLocalTime().withSecond(0)
        return clock(a) == clock(b)
    }

    /** The words for every job [plan] can set a time for, snoozes included. */
    fun words(view: Schedule.View, kept: Map<String, Words>, entries: List<Entry>): Map<String, Words> {
        val fresh = view.jobs.filter(::rung).associate { job ->
            job.id to Words(
                kind = job.kind,
                text = if (job.hidden) "" else job.text,
                question = if (job.hidden) "" else job.ask?.question.orEmpty(),
                lockScreen = job.lockScreen,
                repeats = job.repeats,
            )
        }
        return entries.mapNotNull { e -> (fresh[e.jobId] ?: kept[e.jobId])?.let { e.jobId to it } }.toMap()
    }

    /**
     * Has the owner already been told about this time? [firedDue] is the PC's
     * number for the time that went off; an older PC sends only [firedAt], the
     * moment it noticed.
     */
    fun told(shown: List<Shown>, jobId: String, firedDue: Double?, firedAt: Double?): Boolean =
        shown.any {
            it.jobId == jobId && when {
                firedDue != null -> abs(it.due - firedDue) <= SAME_S
                firedAt != null -> it.due >= firedAt - LATE_MS / 1000 && it.due <= firedAt + 120.0
                else -> false
            }
        }

    /**
     * The PC says a job went off. Not told yet: post it. Told already and the
     * notice is still up: bring it up to date without a second sound (the PC's
     * copy has the question's buttons). Told and gone (the owner stopped it),
     * heard late, or ringing: leave the phone as it is.
     */
    fun pcNotice(told: Boolean, stillShowing: Boolean, late: Boolean, rings: Boolean): PcNotice = when {
        !told -> PcNotice.POST
        stillShowing && !late && !rings -> PcNotice.UPDATE
        else -> PcNotice.SKIP
    }

    fun remember(shown: List<Shown>, jobId: String, due: Double): List<Shown> =
        (shown.filter { it.due > due - KEEP_S } + Shown(jobId, due)).takeLast(300)

    /** The notice's words. [private]: App lock or hidden lists, so the kind only. */
    fun body(words: Words?, kind: String, private: Boolean): String {
        val fallback = words?.lockScreen?.takeIf { it.isNotEmpty() } ?: Schedule.lockScreen(kind)
        if (words == null || private) return fallback
        if (words.question.isNotEmpty()) return words.question
        val text = words.text.trim()
        return when {
            text.isEmpty() -> fallback
            kind == "timer" -> "The $text timer is done."
            else -> text
        }
    }

    // ------------------------------------------------------------- storage ----

    private val JSON = Json { ignoreUnknownKeys = true }

    private fun JsonObject.str(k: String) = this[k]?.jsonPrimitive?.contentOrNull
    private fun JsonObject.num(k: String) = this[k]?.jsonPrimitive?.doubleOrNull

    fun encodeEntries(list: List<Entry>): String = buildJsonArray {
        for (e in list) add(buildJsonObject {
            put("id", e.jobId); put("kind", e.kind); put("due", e.due); put("at", e.atMs); put("here", e.here)
        })
    }.toString()

    fun decodeEntries(text: String?): List<Entry> = runCatching {
        JSON.parseToJsonElement(text!!).jsonArray.mapNotNull { el ->
            val o = el.jsonObject
            Entry(
                jobId = o.str("id") ?: return@mapNotNull null,
                kind = o.str("kind") ?: return@mapNotNull null,
                due = o.num("due") ?: return@mapNotNull null,
                atMs = o["at"]?.jsonPrimitive?.longOrNull ?: return@mapNotNull null,
                here = o["here"]?.jsonPrimitive?.booleanOrNull ?: false,
            )
        }
    }.getOrDefault(emptyList())

    fun encodeShown(list: List<Shown>): String = buildJsonArray {
        for (s in list) add(buildJsonObject { put("id", s.jobId); put("due", s.due) })
    }.toString()

    fun decodeShown(text: String?): List<Shown> = runCatching {
        JSON.parseToJsonElement(text!!).jsonArray.mapNotNull { el ->
            val o = el.jsonObject
            Shown(o.str("id") ?: return@mapNotNull null, o.num("due") ?: return@mapNotNull null)
        }
    }.getOrDefault(emptyList())

    fun encodeWords(map: Map<String, Words>): String = buildJsonObject {
        for ((id, w) in map) put(id, buildJsonObject {
            put("kind", w.kind); put("text", w.text); put("question", w.question)
            put("lock", w.lockScreen); put("repeats", w.repeats)
        })
    }.toString()

    fun decodeWords(text: String?): Map<String, Words> = runCatching {
        JSON.parseToJsonElement(text!!).jsonObject.mapValues { (_, el) ->
            val o = el.jsonObject
            Words(
                kind = o.str("kind").orEmpty(),
                text = o.str("text").orEmpty(),
                question = o.str("question").orEmpty(),
                lockScreen = o.str("lock").orEmpty(),
                repeats = o["repeats"]?.jsonPrimitive?.booleanOrNull ?: false,
            )
        }
    }.getOrDefault(emptyMap())
}
