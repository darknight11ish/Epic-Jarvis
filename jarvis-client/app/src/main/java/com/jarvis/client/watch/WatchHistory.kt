// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

/** One line of the week view. [typicalDelaySec] is the middle delay, or null if nothing arrived. */
data class DayArrival(
    val date: LocalDate,
    val counts: Map<Kind, Int>,
    val typicalDelaySec: Long?,
    val longestDelaySec: Long?,
)

/** The latest values, for the screen's summary. */
data class Summary(
    val stepsToday: Long,
    val distanceTodayMeters: Double,
    val activeKcalToday: Double,
    val latest: Map<Kind, Pair<Instant, Double>>,
)

/**
 * What Atlas keeps to draw the Watch screen: for the last [KEEP_DAYS] days, each
 * reading's kind, time and value, and how long after the reading it arrived.
 * A resend adds nothing: the same kind and time is the same reading. Kept in this
 * app's private files only, and never sent anywhere.
 */
class WatchHistory private constructor(private val root: JSONObject) {

    var lastReceived: Instant?
        get() = root.optLong("lastReceived", 0L).takeIf { it > 0 }?.let(Instant::ofEpochSecond)
        private set(value) {
            root.put("lastReceived", value?.epochSecond ?: 0L)
        }

    var lastLine: String
        get() = root.optString("lastLine", "")
        private set(value) {
            root.put("lastLine", value)
        }

    private val days: JSONObject
        get() = root.optJSONObject("days") ?: JSONObject().also { root.put("days", it) }

    /** Adds one saved upload. [line] is the screen's plain sentence about it. */
    fun add(readings: List<Reading>, receivedAt: Instant, zone: ZoneId, line: String) {
        for (r in readings) {
            // Sleep belongs to the morning it ends on.
            val at = if (r.kind == Kind.SLEEP) r.end else r.start
            val date = at.atZone(zone).toLocalDate().toString()
            val day = days.optJSONObject(date) ?: JSONObject().also { days.put(date, it) }
            val kind = day.optJSONObject(r.kind.key) ?: JSONObject().also { day.put(r.kind.key, it) }
            val id = r.start.epochSecond.toString()
            if (!kind.has(id)) {
                val delays = day.optJSONArray(DELAYS) ?: JSONArray().also { day.put(DELAYS, it) }
                if (delays.length() < MAX_DELAYS) {
                    delays.put((receivedAt.epochSecond - r.end.epochSecond).coerceAtLeast(0L))
                }
            }
            kind.put(id, r.value)
        }
        lastReceived = receivedAt
        lastLine = line
        prune(receivedAt.atZone(zone).toLocalDate())
    }

    private fun prune(today: LocalDate) {
        val oldest = today.minusDays(KEEP_DAYS - 1L).toString()
        days.keys().asSequence().toList().filter { it < oldest }.forEach { days.remove(it) }
    }

    /** The last seven days, newest first, empty days included. */
    fun week(today: LocalDate): List<DayArrival> = (0L..6L).map { back ->
        val date = today.minusDays(back)
        val day = days.optJSONObject(date.toString())
        val counts = Kind.entries.mapNotNull { k ->
            val n = day?.optJSONObject(k.key)?.length() ?: 0
            if (n > 0) k to n else null
        }.toMap()
        val delays = day?.optJSONArray(DELAYS)
            ?.let { a -> (0 until a.length()).map { a.getLong(it) }.sorted() }
            .orEmpty()
        DayArrival(date, counts, delays.getOrNull(delays.size / 2), delays.lastOrNull())
    }

    fun summary(today: LocalDate): Summary {
        fun total(kind: Kind): Double {
            val values = days.optJSONObject(today.toString())?.optJSONObject(kind.key) ?: return 0.0
            return values.keys().asSequence().sumOf { values.getDouble(it) }
        }
        val latest = Kind.entries.filter { !it.summed }.mapNotNull { kind ->
            var best: Pair<Long, Double>? = null
            for (date in days.keys()) {
                val values = days.getJSONObject(date).optJSONObject(kind.key) ?: continue
                for (id in values.keys()) {
                    val at = id.toLong()
                    if (best == null || at > best.first) best = at to values.getDouble(id)
                }
            }
            best?.let { kind to (Instant.ofEpochSecond(it.first) to it.second) }
        }.toMap()
        return Summary(total(Kind.STEPS).toLong(), total(Kind.DISTANCE), total(Kind.ACTIVE_CALORIES), latest)
    }

    fun toJson(): String = root.toString()

    companion object {
        const val KEEP_DAYS = 14
        private const val MAX_DELAYS = 2_000
        private const val DELAYS = "delays"

        /** A missing or damaged file starts again empty. */
        fun from(json: String?): WatchHistory =
            WatchHistory(runCatching { JSONObject(json ?: "{}") }.getOrElse { JSONObject() })
    }
}
