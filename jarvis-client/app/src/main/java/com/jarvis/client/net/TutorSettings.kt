package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * "Teaching" (backend/jarvis_tutor_prefs.py, GET/POST /api/tutor-settings; the
 * desktop's Settings -> How Jarvis talks -> Teaching, src/tutor-settings.js).
 *
 * Four choices for "teach me", quizzes and study notes: how big each piece is,
 * how many hints before the answer, how deep it goes, and (2026-12-11) how much
 * to cover - Quick, Normal or Deep. The PC owns the words and the value; this
 * phone draws what the PC sends and posts ONE key per tap, so changing one
 * choice never rewrites another. No approval card: it only paces a lesson and
 * never changes how strictly an answer is marked (same as the desktop).
 *
 * Pure Kotlin (no Android), so TutorSettingsTest runs it against the PC's own
 * answer shape. An older PC answers 404 or 503, read as [MISSING].
 */
object TutorSettings {
    const val PATH = "/api/tutor-settings"

    const val TITLE = "Teaching"
    const val DETAIL =
        "How Atlas teaches when you say \"teach me\": how big each piece is, how many hints " +
            "you get before it tells you the answer, how deep it goes, and how much it covers."
    const val UNREAD = "Could not read this setting."
    const val ASKING = "Saving…"
    const val DONE = "Saved. Your next lesson will use these."
    const val MISSING =
        "This PC's Jarvis does not have the teaching choices yet. Update it from the desktop " +
            "app's Settings, then restart Jarvis."

    /** The four keys, in the PC's order. Anything else is not drawn. */
    val KEYS: List<String> = listOf("chunk", "hints", "depth", "length")

    data class Choice(val id: String, val label: String)

    data class Setting(
        val key: String,
        val title: String,
        val value: String,
        val choices: List<Choice>,
    )

    data class View(val available: Boolean, val settings: List<Setting>)

    private fun JsonObject?.text(key: String): String? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()?.takeIf { it.isNotEmpty() }

    /**
     * `GET /api/tutor-settings`. [View.available] is false for anything not in
     * the PC's shape (`ok` true and a `settings` list): never a guess. A setting
     * the PC sends that is not one of [KEYS], or has no choices, is skipped, so
     * a newer PC cannot draw a control this phone cannot send.
     */
    fun view(answer: JsonObject?): View {
        val ok = (answer?.get("ok") as? JsonPrimitive)?.booleanOrNull == true
        val list = answer?.get("settings") as? JsonArray
        if (!ok || list == null) return View(false, emptyList())
        val out = mutableListOf<Setting>()
        for (el in list) {
            val s = el as? JsonObject ?: continue
            val key = s.text("key") ?: continue
            if (key !in KEYS) continue
            val title = s.text("title") ?: continue
            val value = s.text("value") ?: continue
            val choices = (s["choices"] as? JsonArray).orEmpty().mapNotNull { c ->
                val o = c as? JsonObject ?: return@mapNotNull null
                val id = o.text("id") ?: return@mapNotNull null
                val label = o.text("label") ?: return@mapNotNull null
                Choice(id, label)
            }
            if (choices.isEmpty()) continue
            out += Setting(key, title, value, choices)
        }
        return View(out.isNotEmpty(), out)
    }

    /** The one-key body for a tap, or null when the key or value is not one the PC offered. */
    fun body(view: View, key: String, value: String): String? {
        val setting = view.settings.firstOrNull { it.key == key } ?: return null
        if (setting.choices.none { it.id == value }) return null
        val safe = value.replace("\\", "").replace("\"", "")
        return "{\"$key\":\"$safe\"}"
    }
}
