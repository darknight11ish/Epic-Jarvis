package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * "Answer buttons" (backend/jarvis_answer_buttons.py, GET/POST /api/answer-buttons;
 * the desktop's Settings -> How Jarvis talks -> Answer buttons,
 * src/answer-buttons-settings.js).
 *
 * Twelve choices (the last four are the quiet chat tools, [ChatTools]) for the tap-to-answer buttons under an answer that asks you to
 * choose: on or off, how many options, how much each option says, whether Atlas
 * stars its own pick, how often it offers choices, the "Something else" button,
 * which questions get buttons, and the layout. The PC owns the words and the
 * value; this phone draws what the PC sends and posts ONE key per tap. No
 * approval card: a button only ever types an answer, it never approves.
 *
 * Pure Kotlin (no Android), so AnswerButtonsSettingsTest runs it against the
 * PC's own answer shape. An older PC answers 404 or 503, read as [MISSING].
 */
object AnswerButtonsSettings {
    const val PATH = "/api/answer-buttons"

    const val TITLE = "Answer buttons"
    const val DETAIL =
        "Buttons under an answer when Atlas asks you to choose, so you can tap instead of " +
            "typing. A tap only sends your answer, it never approves anything. You can also " +
            "tell Atlas, for example \"always give me 3 options\". The last four are the small " +
            "chat tools: try \"turn on the follow up buttons\"."
    const val UNREAD = "Could not read this setting."
    const val ASKING = "Saving…"
    const val DONE = "Saved. Atlas's next answer will use these."
    const val MISSING =
        "This PC's Jarvis does not have the answer button choices yet. Update it from the desktop " +
            "app's Settings, then restart Jarvis."

    /** The twelve keys, in the PC's order. Anything else is not drawn. */
    val KEYS: List<String> =
        listOf("show", "count", "detail", "pick", "often", "other", "kinds", "layout",
            "again", "follow", "reply", "side", "prices")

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
     * `GET /api/answer-buttons`. [View.available] is false for anything not in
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
