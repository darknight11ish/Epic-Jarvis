package com.jarvis.client.data

import android.content.Context
import androidx.core.content.edit
import com.jarvis.client.net.JarvisJson
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * The chat helpers' switches on this phone (2026-12-12, the owner's
 * "everything throughout atlas adjustable in settings and through the chat or
 * atlas live").
 *
 * Each helper is drawn by the app, so its switch lives here, in this phone's
 * own settings: no route, no approval card, nothing sent anywhere. Settings ->
 * "Chat helpers" draws one switch per [UiPrefTable.ROWS] entry, and a sentence
 * like "turn off the plan preview" comes back from the PC as `ui_pref` in the
 * answer's X-Jarvis-Route ([UiPrefTable.fromRoute]), which this phone applies.
 *
 * The keys and words are `backend/jarvis_ui_prefs.py`'s `PREFS`; the desktop's
 * copy is `src/ui-prefs.js`. `backend/test_ui_prefs.py` fails when a key is
 * missing from any of them.
 */
object UiPrefTable {
    data class Row(val key: String, val title: String, val detail: String, val default: Boolean)

    const val ANSWER_BUTTONS = "answer_buttons"
    const val PLAN_PREVIEW = "plan_preview"
    const val REFERENCE_CHIPS = "reference_chips"

    val ROWS: List<Row> = listOf(
        Row(
            ANSWER_BUTTONS, "Buttons inside answers",
            "When an answer asks you to pick, shows the choices as buttons under it.", true,
        ),
        Row(
            PLAN_PREVIEW, "Plan preview",
            "When you ask for several things in one message, shows the steps first so you can change, reorder or remove them before Atlas starts.",
            true,
        ),
        Row(
            REFERENCE_CHIPS, "Reference chips",
            "Shows the files, names and reminders from the last few messages as small buttons above the message box. A tap adds one to what you're typing.",
            true,
        ),
    )

    /**
     * Switches only the PC's Atlas window draws (`DESKTOP_ONLY` in
     * jarvis_ui_prefs.py). Calm mode shrinks the desktop to its face when idle;
     * the phone has its own lock screen, so it gets no row here and a route
     * naming it is ignored ([fromRoute] answers null).
     */
    val DESKTOP_ONLY: Set<String> = setOf("calm_mode")

    fun row(key: String): Row? = ROWS.firstOrNull { it.key == key }

    /** Every switch at its default. */
    fun defaults(): Map<String, Boolean> = ROWS.associate { it.key to it.default }

    /** `key to on` from an answer's X-Jarvis-Route, or null for anything else. */
    fun fromRoute(header: String?): Pair<String, Boolean>? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val pref = root["ui_pref"] as? JsonObject ?: return null
        val key = (pref["key"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        val on = (pref["on"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull ?: return null
        return if (row(key) != null) key to on else null
    }

    /** What the phone says once a sentence changed a switch. */
    fun notice(key: String, on: Boolean): String {
        val title = row(key)?.title ?: return ""
        return "$title is ${if (on) "on" else "off"} on this phone."
    }
}

/**
 * The store: one boolean per switch in SharedPreferences, and a [StateFlow]
 * Home and Settings both watch, so a change in one shows in the other at once.
 * A file that cannot be read leaves every switch at its default.
 */
object UiPrefs {
    private const val FILE = "jarvis_ui_prefs"
    private val _state = MutableStateFlow(UiPrefTable.defaults())
    val state: StateFlow<Map<String, Boolean>> = _state.asStateFlow()
    @Volatile private var loaded = false

    fun load(context: Context) {
        if (loaded) return
        loaded = true
        val prefs = runCatching {
            context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)
        }.getOrNull() ?: return
        _state.value = UiPrefTable.ROWS.associate { row ->
            row.key to runCatching { prefs.getBoolean(row.key, row.default) }.getOrDefault(row.default)
        }
    }

    fun set(context: Context, key: String, on: Boolean) {
        if (UiPrefTable.row(key) == null) return
        _state.value = _state.value + (key to on)
        runCatching {
            context.applicationContext.getSharedPreferences(FILE, Context.MODE_PRIVATE)
                .edit { putBoolean(key, on) }
        }
    }

    fun isOn(key: String): Boolean = _state.value[key] ?: UiPrefTable.row(key)?.default ?: false
}
