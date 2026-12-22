package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

/**
 * "Coaching" (backend/jarvis_coaching.py, GET/POST /api/coaching; the desktop's
 * Settings -> Coaching, src/coaching-settings.js).
 *
 * The push dial - Off, Gentle (what Atlas always did) or Firm - says how hard
 * Atlas nudges the owner about their own habits and goals, and one pause quiets
 * every coaching nudge for a number of days or until it is turned off. Alarms,
 * timers and reminders are never affected. The PC owns the words and the value;
 * this phone draws what the PC sends and posts ONE change per tap. No approval
 * card either way (same as the desktop and the chat sentences).
 *
 * Pure Kotlin (no Android), so CoachingTest runs it against the PC's own answer
 * shape. An older PC answers 404, read as [MISSING].
 */
object Coaching {
    const val PATH = "/api/coaching"

    const val TITLE = "Coaching"
    const val DETAIL =
        "How hard Atlas nudges you about your habits and goals. Alarms, timers and " +
            "reminders are never affected."
    const val PAUSE_TITLE = "Pause all coaching"
    const val UNREAD = "Could not read this setting."
    const val ASKING = "Saving…"
    const val DONE = "Saved."
    const val MISSING =
        "This PC's Atlas does not have the coaching setting yet. Update it from the desktop " +
            "app's Settings, then restart Atlas."

    /** The dial positions this phone can send. Anything else is not drawn. */
    val PUSHES: List<String> = listOf("off", "gentle", "firm")

    /** The pause lengths offered as buttons, in days; null is "until I turn it back on". */
    val PAUSE_DAYS: List<Int?> = listOf(1, 7, null)

    data class Choice(val id: String, val label: String, val why: String)

    data class View(
        val available: Boolean,
        val push: String,
        val choices: List<Choice>,
        val paused: Boolean,
        /** The last quiet day (YYYY-MM-DD), or null for "until turned back on". */
        val pausedUntil: String?,
        val status: String?,
        val maxPauseDays: Int,
    )

    private val UNAVAILABLE = View(false, "", emptyList(), false, null, null, 90)

    private fun JsonObject?.text(key: String): String? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()?.takeIf { it.isNotEmpty() }

    /**
     * `GET /api/coaching`. [View.available] is false for anything not in the
     * PC's shape (`ok` true, a `push` that is one of [PUSHES], a `choices` list
     * and a `paused` flag): never a guess. A choice the PC sends that is not one
     * of [PUSHES] is skipped, so a newer PC cannot draw a control this phone
     * cannot send.
     */
    fun view(answer: JsonObject?): View {
        if (answer == null) return UNAVAILABLE
        val ok = (answer["ok"] as? JsonPrimitive)?.booleanOrNull == true
        val push = answer.text("push")
        val list = answer["choices"] as? JsonArray
        val paused = (answer["paused"] as? JsonPrimitive)?.booleanOrNull
        if (!ok || push == null || push !in PUSHES || list == null || paused == null) return UNAVAILABLE
        val choices = list.mapNotNull { c ->
            val o = c as? JsonObject ?: return@mapNotNull null
            val id = o.text("id") ?: return@mapNotNull null
            if (id !in PUSHES) return@mapNotNull null
            val label = o.text("label") ?: return@mapNotNull null
            Choice(id, label, o.text("why").orEmpty())
        }
        if (choices.isEmpty()) return UNAVAILABLE
        val until = answer.text("paused_until")
        val max = (answer["max_pause_days"] as? JsonPrimitive)?.intOrNull ?: 90
        return View(true, push, choices, paused, until, answer.text("status"), max)
    }

    /** The body for one dial tap, or null for a position the PC did not offer. */
    fun pushBody(view: View, push: String): String? {
        if (view.choices.none { it.id == push }) return null
        return "{\"push\":\"$push\"}"
    }

    /**
     * The body for a pause: `days` 1..[View.maxPauseDays], or null for "until
     * turned back on". Null for a length the PC would refuse.
     */
    fun pauseBody(view: View, days: Int?): String? {
        if (days == null) return "{\"pause\":true}"
        if (days < 1 || days > view.maxPauseDays) return null
        return "{\"pause\":true,\"days\":$days}"
    }

    /** The body that ends a pause. */
    const val RESUME_BODY = "{\"pause\":false}"

    /** The words on a pause button. */
    fun pauseLabel(days: Int?): String = when (days) {
        null -> "Until I turn it back on"
        1 -> "Today"
        7 -> "A week"
        else -> "$days days"
    }
}
