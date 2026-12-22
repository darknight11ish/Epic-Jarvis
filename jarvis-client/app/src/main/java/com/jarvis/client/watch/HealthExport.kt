// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Locale
import kotlin.math.roundToLong

/** One kind of reading Atlas saves. [summed] kinds add up over time (steps); the rest are spot readings. */
enum class Kind(val key: String, val label: String, val summed: Boolean) {
    HEART_RATE("heart_rate", "Heart rate", false),
    RESTING_HEART_RATE("resting_heart_rate", "Resting heart rate", false),
    STEPS("steps", "Steps", true),
    DISTANCE("distance", "Walking and running distance", true),
    ACTIVE_CALORIES("active_calories", "Active energy", true),
    FLOORS("floors", "Flights climbed", true),
    SPO2("spo2", "Blood oxygen", false),
    RESPIRATORY_RATE("respiratory_rate", "Breathing rate", false),
    SLEEP("sleep", "Sleep", false),
}

/**
 * One reading, with its own time. [value] is bpm, a count, metres, kcal, floors,
 * percent, breaths a minute, or (sleep) minutes asleep. [source] is what the
 * exporting app says recorded it, or blank.
 */
data class Reading(
    val kind: Kind,
    val start: Instant,
    val end: Instant,
    val offset: ZoneOffset,
    val value: Double,
    val source: String,
)

/** What one upload held: the readings to save, and why anything was left out. */
data class ExportRead(val readings: List<Reading>, val skipped: Map<String, Int>)

/**
 * Reads the JSON that the iPhone app "Health Auto Export" posts
 * (`{"data":{"metrics":[{"name":..,"units":..,"data":[..]}]}}`), keeping every
 * reading's own time - [WebhookPayloadParser] drops the times, so it cannot be
 * used here: without them a resend would be saved twice and every reading would
 * be stamped with the moment it arrived.
 *
 * Nothing is guessed: a reading with no time, an unknown unit or an impossible
 * value is left out and counted.
 */
object HealthExport {

    const val MAX_READINGS = 50_000

    const val SKIP_HRV = "heart rate variability (Apple measures it a different way)"
    const val SKIP_OTHER = "kinds Atlas does not save"
    const val SKIP_BAD = "unreadable or impossible values"
    const val SKIP_SLEEP_DETAIL = "unsummarised sleep (turn on Summarize Data in the iPhone app)"
    const val SKIP_TOO_MANY = "too many in one upload"

    private val DATE_FORMATS = listOf(
        DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss Z", Locale.US),
        DateTimeFormatter.ofPattern("yyyy-MM-dd hh:mm:ss a Z", Locale.US),
        DateTimeFormatter.ISO_OFFSET_DATE_TIME,
    )

    fun time(raw: String): OffsetDateTime? {
        // iPhones may put a narrow no-break space before AM/PM.
        val text = raw.replace('\u202F', ' ').replace('\u00A0', ' ').trim()
        for (format in DATE_FORMATS) {
            val parsed = runCatching { OffsetDateTime.parse(text, format) }.getOrNull()
            if (parsed != null) return parsed
        }
        return null
    }

    /** Null when the body is not a Health Auto Export upload at all. */
    fun read(json: String, now: Instant): ExportRead? {
        val root = runCatching { JSONObject(json) }.getOrNull() ?: return null
        val metrics = root.optJSONObject("data")?.optJSONArray("metrics") ?: return null
        val skipped = linkedMapOf<String, Int>()
        fun skip(why: String, n: Int = 1) {
            skipped[why] = (skipped[why] ?: 0) + n
        }
        val spot = linkedMapOf<Pair<Kind, Long>, Reading>()
        val sums = linkedMapOf<Pair<Kind, Long>, MutableMap<String, Reading>>()
        // A few minutes of clock difference between the two phones is allowed.
        val latestAllowed = now.plusSeconds(300)
        var seen = 0

        for (i in 0 until metrics.length()) {
            val metric = metrics.optJSONObject(i) ?: continue
            val name = metric.optString("name").trim().lowercase(Locale.US)
            val units = metric.optString("units").trim().lowercase(Locale.US)
            val samples: JSONArray = metric.optJSONArray("data") ?: continue
            val kind = kindOf(name)
            if (kind == null) {
                if (samples.length() > 0) {
                    skip(if (name == "heart_rate_variability") SKIP_HRV else SKIP_OTHER, samples.length())
                }
                continue
            }
            for (j in 0 until samples.length()) {
                if (seen >= MAX_READINGS) {
                    skip(SKIP_TOO_MANY, samples.length() - j)
                    break
                }
                seen++
                val sample = samples.optJSONObject(j)
                if (sample == null) {
                    skip(SKIP_BAD)
                    continue
                }
                if (kind == Kind.SLEEP && !sample.has("sleepStart") && !sample.has("inBedStart")) {
                    skip(SKIP_SLEEP_DETAIL)
                    continue
                }
                val reading = if (kind == Kind.SLEEP) sleep(sample, units) else one(kind, sample, units, now)
                if (reading == null || reading.start.isAfter(latestAllowed)) {
                    skip(SKIP_BAD)
                    continue
                }
                // Nothing to record is not an error: a quiet minute has no steps.
                if (kind.summed && reading.value == 0.0) continue
                val key = kind to reading.start.epochSecond
                if (kind.summed) {
                    val bySource = sums.getOrPut(key) { linkedMapOf() }
                    val had = bySource[reading.source]
                    bySource[reading.source] =
                        if (had == null) reading else reading.copy(value = had.value + reading.value)
                } else {
                    spot[key] = reading
                }
            }
        }
        // Two devices counting the same minute (watch and iPhone) are not added
        // together: the larger one is kept, so nothing is counted twice.
        val merged = sums.values.map { bySource -> bySource.values.maxBy { it.value } }
        val (good, bad) = (spot.values + merged).partition { valid(it) }
        if (bad.isNotEmpty()) skip(SKIP_BAD, bad.size)
        return ExportRead(good, skipped)
    }

    private fun kindOf(name: String): Kind? = when (name) {
        "heart_rate" -> Kind.HEART_RATE
        "resting_heart_rate" -> Kind.RESTING_HEART_RATE
        "step_count" -> Kind.STEPS
        "walking_running_distance" -> Kind.DISTANCE
        "active_energy" -> Kind.ACTIVE_CALORIES
        "flights_climbed" -> Kind.FLOORS
        "blood_oxygen_saturation" -> Kind.SPO2
        "respiratory_rate" -> Kind.RESPIRATORY_RATE
        "sleep_analysis" -> Kind.SLEEP
        else -> null
    }

    private fun number(json: JSONObject, vararg keys: String): Double? {
        for (key in keys) {
            val v = json.optDouble(key, Double.NaN)
            if (v.isFinite()) return v
        }
        return null
    }

    private fun one(kind: Kind, sample: JSONObject, units: String, now: Instant): Reading? {
        val at = time(sample.optString("date")) ?: return null
        // Health Auto Export sends heart rate as Min/Avg/Max for each time slot.
        val raw = number(sample, "qty", "Avg") ?: return null
        val value = when (kind) {
            Kind.DISTANCE -> when (units) {
                "km" -> raw * 1000.0
                "m" -> raw
                "mi" -> raw * 1609.344
                else -> return null
            }
            Kind.ACTIVE_CALORIES -> when (units) {
                "kcal" -> raw
                "kj" -> raw / 4.184
                else -> return null
            }
            Kind.SPO2 -> if (raw in 0.5..1.0) raw * 100.0 else raw
            Kind.STEPS -> raw.roundToLong().toDouble()
            else -> raw
        }
        // The upload gives one time per slot; a minute is the slot the setup
        // steps ask for. Heart rate records need an end after the start.
        val seconds = if (kind.summed) 60L else 1L
        val start = at.toInstant()
        // The minute still under way must not end in the future: Health Connect
        // would refuse the whole batch.
        val end = minOf(start.plusSeconds(seconds), maxOf(now, start.plusSeconds(1)))
        return Reading(kind, start, end, at.offset, value,
            sample.optString("source").trim())
    }

    /** One summarised night: sleepStart/sleepEnd and the hours asleep. */
    private fun sleep(sample: JSONObject, units: String): Reading? {
        val from = time(sample.optString("sleepStart").ifBlank { sample.optString("inBedStart") })
            ?: return null
        val to = time(sample.optString("sleepEnd").ifBlank { sample.optString("inBedEnd") })
            ?: return null
        if (!to.isAfter(from)) return null
        val asleep = number(sample, "totalSleep", "asleep", "qty") ?: return null
        val minutes = when (units) {
            "hr", "hours", "h" -> asleep * 60.0
            "min", "minutes" -> asleep
            else -> return null
        }
        return Reading(Kind.SLEEP, from.toInstant(), to.toInstant(), from.offset, minutes,
            sample.optString("source").trim())
    }

    private fun valid(r: Reading): Boolean = when (r.kind) {
        Kind.HEART_RATE -> HealthMetricRanges.isValidHeartRate(r.value.roundToLong().toInt())
        Kind.RESTING_HEART_RATE -> HealthMetricRanges.isValidRestingHeartRate(r.value.roundToLong().toInt())
        Kind.STEPS -> HealthMetricRanges.isValidStepDelta(r.value.toLong())
        Kind.DISTANCE -> HealthMetricRanges.isValidDistance(r.value)
        Kind.ACTIVE_CALORIES -> HealthMetricRanges.isValidActiveCalories(r.value)
        Kind.FLOORS -> HealthMetricRanges.isValidFloors(r.value)
        Kind.SPO2 -> HealthMetricRanges.isValidSpo2(r.value)
        Kind.RESPIRATORY_RATE -> HealthMetricRanges.isValidRespiratoryRate(r.value)
        Kind.SLEEP -> HealthMetricRanges.isValidSleepMinutes(r.value.roundToLong()) &&
            r.end.epochSecond - r.start.epochSecond <= HealthMetricRanges.MAX_SLEEP_MINUTES * 60
    }
}

/** Which device a reading says it came from. */
enum class Recorder { WATCH, PHONE, UNKNOWN }

/**
 * Only what the upload itself says. A source naming both the watch and the
 * iPhone, or neither, is "unknown" - Atlas never claims the watch measured
 * something it may not have.
 */
fun recorderOf(source: String): Recorder {
    val s = source.lowercase()
    val watch = "watch" in s
    val phone = "iphone" in s
    return when {
        watch && !phone -> Recorder.WATCH
        phone && !watch -> Recorder.PHONE
        else -> Recorder.UNKNOWN
    }
}

/** The same reading always gets the same id, so a resend replaces instead of adding. */
fun recordId(reading: Reading): String = "atlas-watch:${reading.kind.key}:${reading.start.epochSecond}"
