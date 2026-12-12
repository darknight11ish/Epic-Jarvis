package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * The workout coach on Brain (2026-12-12; docs/JARVIS-API.md section 242; the
 * PC's `jarvis_workout.py`). Step 1 of the seven the owner asked for: the style
 * profile - the owner's own description of how they train, plus the settings
 * the coach's code reads. Chat answers the same sentences with no model ("my
 * workout style is ...", "rest 90 seconds between sets"), so a change made here
 * and one made in chat land on the SAME row. The desktop draws the same card
 * (jarvis-desktop/src/workout.js, brain/workout.rs).
 *
 * What this will never do, on purpose:
 *  * offer a built-in plan. The owner's own words are the plan, and nothing
 *    reads them to change a number;
 *  * push harder. A setting can only slow the coach down, and Off stops
 *    next-session ideas completely;
 *  * raise an approval card. Writing down your own training style is personal
 *    logging, like ticking a to-do, and the store is never learned from.
 *
 * Routes: `GET/POST /api/workout/profile`.
 */
object Workout {
    const val PROFILE_PATH = "/api/workout/profile"

    const val TITLE = "Workout coach"
    const val UNDER =
        "Your own way of training, in your words. Atlas keeps it on your PC, never learns from it, " +
            "and the coach's suggestions follow it. There is no built-in plan: whatever you do is the plan."
    const val MISSING =
        "Your PC's Atlas does not have the workout coach yet - update the backend on the PC."
    const val WORDS_HINT = "How you train, in your own words"
    const val AVOID_HINT = "Anything to stay away from (optional)"
    const val SAFETY =
        "Atlas is not a doctor or a trainer. If something hurts, stop, and check with a doctor or physio."
    const val CHAT_TIP =
        "You can also say \"my workout style is ...\" or \"rest 90 seconds between sets\" in chat."
    const val HIDDEN = "Words hidden. Tap Show and confirm it is you."

    /** The PC's own limits and starting values, until its answer says otherwise. */
    const val MAX_WORDS = 1500
    const val MAX_AVOID = 300
    const val REST_MIN = 15
    const val REST_MAX = 600
    const val DEFAULT_REST = 90
    val UNITS = listOf("lb", "kg")
    val PROGRESS = listOf("weight", "reps", "feel", "off")
    const val DEFAULT_UNITS = "lb"
    const val DEFAULT_PROGRESS = "feel"

    /** The rest choices the screen offers, inside the PC's limits. */
    val REST_CHOICES = listOf(30, 45, 60, 90, 120, 150, 180, 240, 300)

    /** How each way of moving forward reads on a button. */
    val PROGRESS_LABELS = mapOf("weight" to "Add weight", "reps" to "Add reps", "feel" to "By feel", "off" to "Off")

    /** What each way means - the PC's own words win when it sends them. */
    val PROGRESS_WORDS = mapOf(
        "weight" to "Add a little weight when the last session went well.",
        "reps" to "Add a rep when the last session went well.",
        "feel" to "Keep it the same unless you say it felt easy.",
        "off" to "No next-session ideas.",
    )

    data class Profile(
        val words: String,
        val units: String,
        /** 0 to 7, or null when not set. */
        val daysPerWeek: Int?,
        val restSeconds: Int,
        val progress: String,
        val avoid: String,
        /** False while nothing is saved yet: the values are the starting ones. */
        val set: Boolean,
    )

    data class Limits(
        val words: Int,
        val avoid: Int,
        val restMin: Int,
        val restMax: Int,
        val units: List<String>,
        val progress: List<String>,
    )

    data class View(val profile: Profile, val limits: Limits, val choices: Map<String, String>)

    val BLANK = Profile("", DEFAULT_UNITS, null, DEFAULT_REST, DEFAULT_PROGRESS, "", false)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.whole(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
            ?.takeIf { it == Math.floor(it) && !it.isInfinite() }?.toInt()

    private fun JsonObject.flag(key: String): Boolean? = (this[key] as? JsonPrimitive)?.booleanOrNull

    private fun JsonObject.strings(key: String): List<String>? =
        (this[key] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull }
            ?.takeIf { it.isNotEmpty() }

    /** A read that failed because this PC has no coach: a 404 or a 501. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || (error is ApiError.Server && error.code == 501)

    /** `GET /api/workout/profile`, read - or null when it is not the profile (no `profile` object). */
    fun parse(body: JsonObject): View? {
        val p = body["profile"] as? JsonObject ?: return null
        val l = body["limits"] as? JsonObject
        val limits = Limits(
            words = l?.whole("words") ?: MAX_WORDS,
            avoid = l?.whole("avoid") ?: MAX_AVOID,
            restMin = l?.whole("rest_min") ?: REST_MIN,
            restMax = l?.whole("rest_max") ?: REST_MAX,
            units = l?.strings("units") ?: UNITS,
            progress = l?.strings("progress") ?: PROGRESS,
        )
        val choices = PROGRESS_WORDS.toMutableMap()
        (body["choices"] as? JsonObject)?.forEach { (k, v) ->
            (v as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotEmpty() }?.let { choices[k] = it }
        }
        val days = if (p["days_per_week"] == null || p["days_per_week"] is JsonNull) null
        else p.whole("days_per_week")?.takeIf { it in 0..7 }
        val profile = Profile(
            words = p.text("words").orEmpty(),
            units = p.text("units")?.takeIf { it in limits.units } ?: DEFAULT_UNITS,
            daysPerWeek = days,
            restSeconds = p.whole("rest_seconds") ?: DEFAULT_REST,
            progress = p.text("progress")?.takeIf { it in limits.progress } ?: DEFAULT_PROGRESS,
            avoid = p.text("avoid").orEmpty(),
            set = p.flag("set") == true,
        )
        return View(profile, limits, choices)
    }

    /** Words are the owner's own, so while the private lists are hidden they come back blank. */
    fun hide(v: View): View = v.copy(profile = v.profile.copy(words = "", avoid = ""))

    /** 90 -> "1 minute 30 seconds", the PC's own wording. */
    fun restWords(seconds: Int): String {
        val s = seconds.coerceAtLeast(0)
        val m = s / 60
        val r = s % 60
        val parts = mutableListOf<String>()
        if (m > 0) parts += "$m minute" + if (m == 1) "" else "s"
        if (r > 0) parts += "$r second" + if (r == 1) "" else "s"
        return if (parts.isEmpty()) "0 seconds" else parts.joinToString(" ")
    }

    /** One line under the title: whether a style is saved yet. */
    fun summary(p: Profile): String {
        if (!p.set) return "No style saved yet. Describe how you train below, then tap Save."
        val days = p.daysPerWeek?.let { "$it days a week, " }.orEmpty()
        val how = (PROGRESS_LABELS[p.progress] ?: p.progress).lowercase()
        return "Saved: $days${restWords(p.restSeconds)} rest, weights in ${p.units}, moving forward $how."
    }

    private fun tidy(s: String): String = s.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")

    /**
     * The body that saves only what changed between [now] and [edit], checked
     * against [limits]. Left: the JSON to send (null when nothing changed).
     * Right: a sentence to show when a value is out of range. While [hidden],
     * the word fields are never sent, so a blanked field cannot wipe the real
     * one.
     */
    fun changedBody(now: Profile, edit: Profile, limits: Limits, hidden: Boolean): Pair<String?, String?> {
        val words = tidy(edit.words)
        val avoid = tidy(edit.avoid)
        if (!hidden && words.length > limits.words) return null to "Your style is longer than ${limits.words} characters."
        if (!hidden && avoid.length > limits.avoid) return null to "The things to avoid are longer than ${limits.avoid} characters."
        if (edit.units !in limits.units) return null to "Units are lb or kg."
        if (edit.daysPerWeek != null && edit.daysPerWeek !in 0..7) return null to "Days a week is a whole number from 0 to 7."
        if (edit.restSeconds !in limits.restMin..limits.restMax) {
            return null to "Rest is a whole number of seconds from ${limits.restMin} to ${limits.restMax}."
        }
        if (edit.progress !in limits.progress) return null to "Pick how to move forward."
        var any = false
        val body = buildJsonObject {
            if (!hidden && words != now.words) { put("words", words); any = true }
            if (!hidden && avoid != now.avoid) { put("avoid", avoid); any = true }
            if (edit.units != now.units) { put("units", edit.units); any = true }
            if (edit.daysPerWeek != now.daysPerWeek) {
                if (edit.daysPerWeek == null) put("days_per_week", JsonNull) else put("days_per_week", edit.daysPerWeek)
                any = true
            }
            if (edit.restSeconds != now.restSeconds) { put("rest_seconds", edit.restSeconds); any = true }
            if (edit.progress != now.progress) { put("progress", edit.progress); any = true }
        }
        return (if (any) body.toString() else null) to null
    }

    const val CLEAR_BODY = """{"clear":true}"""
    const val TOO_OLD = "Not changed. Your PC's Atlas does not have the workout coach yet."
    const val NOT_AVAILABLE = "Not changed. That part of your PC is not available right now."

    /**
     * A write's answer in a sentence: whether it worked and what to show. The
     * PC's own refusal sentence is passed on as sent, never reworded.
     */
    fun said(reply: Goals.Reply, ok: String): Pair<Boolean, String> {
        if (reply.code in 200..299 && reply.body?.flag("ok") != false) return true to ok
        val error = reply.body?.text("error")
        return false to when {
            reply.code == 400 -> error ?: "Not changed. Your PC said no, without a reason."
            reply.code == 404 || reply.code == 501 -> TOO_OLD
            reply.code == 503 -> NOT_AVAILABLE
            else -> "Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: "")
        }
    }
}
