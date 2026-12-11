package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * "Loading the General preset": the line above Home's chat box while the PC
 * loads a focus preset's model - the slow part of a first answer after a
 * preset change.
 *
 * Read from `GET /api/task`'s `now` list (backend
 * `jarvis_task_control.now_items`), the same list the desktop's floating box
 * and command bar read. Only the one item with `kind` "preset" is used, and
 * every word in it is the PC's: its title (`Loading the "General" preset`, or
 * `Waiting for your approval card ("General" preset)`), the seconds so far,
 * and - only when the PC has an estimate from last time - the seconds left.
 * The desktop's command bar builds the same sentence the same way
 * (`preset-loading.js`), so the two apps say one thing.
 *
 * The line clears when the PC stops listing the preset: ready, or failed (a
 * failed press is still said by the Focus presets plate's own sentence). It
 * reads only, approves nothing, and carries no chat, note or file text.
 *
 * Kept apart from the screen so the parsing and the sentence are tested on the
 * JVM (PresetLoadingTest.kt).
 */
object PresetLoading {

    const val PATH = "/api/task"

    /** How often the PC is asked, while the link is up. One small read. */
    const val POLL_MS = 4_000L

    const val TITLE_FALLBACK = "Loading a preset"

    data class Item(
        val title: String,
        val seconds: Double?,
        val secondsLeft: Double?,
        val estimated: Boolean,
    )

    /** The preset item in a `GET /api/task` answer, or null when none is loading. */
    fun parse(obj: JsonObject): Item? {
        val now = obj["now"] as? JsonArray ?: return null
        for (el in now) {
            val row = el as? JsonObject ?: continue
            if (row.str("kind") != "preset") continue
            return Item(
                title = row.str("title")?.trim().orEmpty().ifEmpty { TITLE_FALLBACK },
                seconds = row.num("seconds"),
                secondsLeft = row.num("seconds_left"),
                estimated = (row["estimated"] as? JsonPrimitive)?.booleanOrNull == true,
            )
        }
        return null
    }

    /** "23 s", "1 min 5 s" - the same spans the desktop prints. */
    fun span(seconds: Double): String {
        val s = Math.round(maxOf(0.0, seconds)).toInt()
        return if (s < 60) "$s s" else "${s / 60} min ${s % 60} s"
    }

    /** The one sentence, word for word what the desktop bar says. */
    fun line(item: Item): String {
        val parts = mutableListOf(item.title)
        item.seconds?.let { parts += "${span(it)} so far" }
        item.secondsLeft?.takeIf { it >= 1.0 }?.let {
            parts += "about ${span(it)} left" + if (item.estimated) " (estimate)" else ""
        }
        return parts.joinToString(" · ")
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
}
