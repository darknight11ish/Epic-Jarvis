package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Modes (2026-12-27, backend `jarvis_modes.py`; docs/JARVIS-API.md "Modes").
 *
 * One mode for the PC and this phone: the PC keeps it, and a `modes` event on
 * the stream tells each app to read it again. This file only reads the PC's
 * answer and builds the bodies `POST /api/modes` takes.
 *
 * A mode never makes Atlas ask less or do more, so no card of its own; one that
 * loads a model raises the model switch's card. Pure - no Android - so
 * [com.jarvis.client.ModesTest] can hold the words.
 */
object Modes {
    const val PATH = "/api/modes"
    const val EVENT = "modes"

    const val TITLE = "Modes"
    const val UNDER =
        "A mode changes how Atlas talks and looks, and can hold tools back. It never lets " +
            "Atlas do more. The same mode is on for your PC and this phone."
    const val MISSING = "Your PC's Atlas does not have modes here yet - update the backend on the PC."
    const val NONE_ON = "No mode is on: your own settings."
    const val REMOVE_ASK = "Remove this mode? You can bring it back for 30 days."

    /** The editor's single-choice rows: the PC's key and what the row is called. */
    val CHOICE_ROWS: List<Pair<String, String>> = listOf(
        "brevity" to "Answer length",
        "style" to "Long answers",
        "words" to "Words",
        "formality" to "Tone",
        "humor" to "Humour",
        "layout" to "Desktop screen",
        "face" to "Face (both apps)",
        "preset" to "Model (asks first)",
        "security" to "Security (only goes up)",
    )

    data class Choice(val id: String, val name: String)

    data class Mode(
        val name: String,
        val title: String,
        val about: String,
        val builtin: Boolean,
        val changed: Boolean,
        val hidden: Boolean,
        val colour: String,
        val lines: List<String>,
        /** One choice per key, as the PC's id; `tools_off` is kept apart. */
        val values: Map<String, String>,
        val toolsOff: List<String>,
    ) {
        /** The one line under the name. */
        val summary: String get() = if (lines.isEmpty()) about else lines.joinToString(" · ")
    }

    /** [at]: when it was turned on, so turning the same mode on again counts as new. */
    data class Active(
        val name: String,
        val title: String,
        val colour: String,
        val layout: String,
        val at: String = "",
    )

    data class Rule(val mode: String, val words: String)

    data class View(
        val modes: List<Mode>,
        val active: Active?,
        val removed: List<Choice>,
        val rules: List<Rule>,
        val choices: Map<String, List<Choice>>,
    ) {
        val shown: List<Mode> get() = modes.filter { !it.hidden }
        val gone: List<Choice> get() = modes.filter { it.hidden }.map { Choice(it.name, it.title) } + removed
    }

    /** [handled]: the activation already acted on. [setByMode]: Simple Home is on because of it. */
    data class HomeMemory(val handled: String = "", val setByMode: Boolean = false)

    /** [set]: Simple Home to set, or null to leave it alone. */
    data class HomeStep(val set: Boolean?, val memory: HomeMemory)

    /**
     * A mode with the Simple desktop screen means Simple Home on this phone while
     * it is on. It acts ONCE per activation: after that the owner's own choice
     * stands, however often the screen is rebuilt (2026-12-30). Only Simple Home
     * a mode turned on is turned off again, and a change by hand clears
     * [HomeMemory.setByMode] (`AppearanceStore.setLook`).
     */
    fun homeStep(activation: String, layout: String, simpleNow: Boolean, memory: HomeMemory): HomeStep = when {
        layout != "simple" ->
            HomeStep(if (memory.setByMode && simpleNow) false else null, HomeMemory())
        memory.handled == activation -> HomeStep(null, memory)
        simpleNow -> HomeStep(null, memory.copy(handled = activation))
        else -> HomeStep(true, HomeMemory(activation, setByMode = true))
    }

    /** What Home's mode chip says. */
    fun chipWords(view: View): String = view.active?.let { "Mode: ${it.title}" } ?: "Modes"

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true

    private fun JsonElement?.objects(): List<JsonObject> =
        (this as? JsonArray)?.mapNotNull { it as? JsonObject } ?: emptyList()

    private fun JsonElement?.strings(): List<String> =
        (this as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()

    private fun choiceOf(obj: JsonObject): Choice? {
        val id = obj.text("id") ?: obj.text("name") ?: return null
        return Choice(id, obj.text("title") ?: obj.text("name") ?: id)
    }

    private fun modeOf(obj: JsonObject): Mode? {
        val name = obj.text("name") ?: return null
        val values = obj["values"] as? JsonObject ?: JsonObject(emptyMap())
        return Mode(
            name = name,
            title = obj.text("title") ?: name,
            about = obj.text("about") ?: "",
            builtin = obj.flag("builtin"),
            changed = obj.flag("changed"),
            hidden = obj.flag("hidden"),
            colour = obj.text("colour") ?: "grey",
            lines = obj["lines"].strings(),
            values = values.entries.mapNotNull { (k, v) ->
                (v as? JsonPrimitive)?.contentOrNull?.let { k to it }
            }.toMap(),
            toolsOff = values["tools_off"].strings(),
        )
    }

    /** `GET /api/modes` (or a change's answer), read; null when it is not this shape. */
    fun read(answer: JsonObject?): View? {
        answer ?: return null
        val rows = answer["modes"] as? JsonArray ?: return null
        val on = answer["active"] as? JsonObject
        val choices = (answer["choices"] as? JsonObject)?.entries?.associate { (key, list) ->
            key to list.objects().mapNotNull { choiceOf(it) }
        } ?: emptyMap()
        return View(
            modes = rows.objects().mapNotNull { modeOf(it) },
            active = on?.text("name")?.let {
                Active(it, on.text("title") ?: it, on.text("colour") ?: "grey", on.text("layout") ?: "",
                    on.text("at") ?: "")
            },
            removed = answer["removed"].objects().mapNotNull { choiceOf(it) },
            rules = answer["rules"].objects().mapNotNull { r ->
                Rule(r.text("mode") ?: return@mapNotNull null, r.text("words") ?: return@mapNotNull null)
            },
            choices = choices,
        )
    }

    fun startBody(name: String): String = actionBody("start", name)

    fun offBody(): String = buildJsonObject { put("action", "off") }.toString()

    /** `hide`, `show`, `remove`, `reset` or `unrule` for one mode. */
    fun actionBody(action: String, name: String): String =
        buildJsonObject {
            put("action", action)
            put("name", name)
        }.toString()

    /** The values the editor holds; an empty choice is "leave as is". */
    fun valuesOf(picked: Map<String, String>, colour: String, toolsOff: List<String>): JsonObject =
        buildJsonObject {
            for ((key, _) in CHOICE_ROWS) {
                val v = picked[key]?.takeIf { it.isNotEmpty() } ?: continue
                if (key == "humor") put(key, v.toIntOrNull() ?: continue) else put(key, v)
            }
            if (colour.isNotEmpty()) put("colour", colour)
            if (toolsOff.isNotEmpty()) put("tools_off", buildJsonArray { toolsOff.forEach { add(JsonPrimitive(it)) } })
        }

    /**
     * Save: [editing] is the mode's name, or null for a new one. A built-in keeps
     * its name; [typedName] renames one of the owner's own.
     */
    fun saveBody(editing: Mode?, typedName: String, values: JsonObject): String? {
        val typed = typedName.trim().lowercase()
        if (editing == null && typed.isEmpty()) return null
        return buildJsonObject {
            put("action", "save")
            put("name", editing?.name ?: typed)
            if (editing != null && !editing.builtin && typed.isNotEmpty() && typed != editing.name) {
                put("new_name", typed)
            }
            put("values", values)
        }.toString()
    }

    /** The PC's own sentence, else its error, else [fallback]. */
    fun said(body: JsonObject?, fallback: String): String =
        body?.text("said") ?: body?.text("error") ?: fallback
}
