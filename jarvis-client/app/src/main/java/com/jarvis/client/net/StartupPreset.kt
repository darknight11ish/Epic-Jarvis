package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/**
 * The start-up preset on the phone (2026-12-12, the phone-parity work).
 *
 * THE SETTING IS THE PC'S. `GET /api/work` carries `startup_preset:
 * {"preset": "<id>", "why": ""}` beside the focus presets - the preset the
 * owner marked to load by itself when Atlas starts - and
 * `POST /api/work/startup-preset` sets or clears it (`jarvis_presets.py`
 * `set_startup_preset`, JARVIS-API section 232). The desktop's Settings ->
 * Startup preset card has done this since 2026-11-22; the owner asked for the
 * phone to have every feature that makes sense there (2026-12-12), and this one
 * does: the phone already lists the same presets.
 *
 * WHAT THE PHONE CANNOT DO, and why it is safe. Setting a preset raises the
 * PC's ONE `change_own_config` card and nothing is saved until it is answered;
 * the phone never approves it. Clearing is a tightening and the PC does it at
 * once. The phone knows no preset id or name of its own - every name comes
 * from the PC's list - and it never offers the Cloud row (the PC refuses it).
 * The desktop's words are reused where they fit, so both apps say the same.
 */
object StartupPreset {
    const val PATH = "/api/work/startup-preset"

    const val TITLE = "Load at start-up"
    const val NO_PRESET = "No preset"
    const val NOW_NONE = "Now: $NO_PRESET - Atlas brings back the preset you used last."
    const val NOW_UNKNOWN =
        "Now: no preset is loaded, because this PC has no preset with the saved name."
    const val HOW =
        "Choosing one puts a card up on the PC for your answer. Choosing no preset needs no card."
    const val CLEAR = "Load no fixed preset"
    const val REFUSED = "That did not work."
    const val CHANGED = "Saved."
    const val ASKED =
        "The PC put one card up for your answer. Nothing changes until you answer it."
    const val CARD_REFUSED =
        "The card was not approved, so nothing changed. Atlas starts exactly as it did before."
    const val OLD_PC =
        "This PC's Atlas does not have the start-up preset setting yet. Update the backend, then try again."
    const val NOT_NOW = "Could not reach your PC just now. Nothing was changed."

    /** The PC's `startup_preset` block: the saved id (or "") and its reason. */
    data class Saved(val preset: String, val why: String)

    /** Reads the block; null when this PC sends none (an older backend). */
    fun parse(block: JsonObject?): Saved? {
        block ?: return null
        val preset = (block["preset"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
        val why = (block["why"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
        return Saved(preset, why)
    }

    /** The "Now:" line, with the preset's own name from the PC's list. */
    fun nowLine(saved: Saved, titleOf: (String) -> String?): String {
        if (saved.preset.isEmpty()) return NOW_NONE
        val title = titleOf(saved.preset) ?: return NOW_UNKNOWN
        return "Now: Atlas loads the $title preset when it starts."
    }

    /** The button for one preset. */
    fun useLabel(title: String): String = "Load $title at start-up"

    /** The body that sets [id], or clears the setting when [id] is null. */
    fun body(id: String?): JsonObject = buildJsonObject {
        if (id == null) put("clear", JsonPrimitive(true)) else put("preset", JsonPrimitive(id))
    }

    /**
     * The one sentence after a press, from the PC's own answer. The PC's own
     * `message` or `error` wins; otherwise the desktop's words for the case.
     */
    fun said(code: Int, body: JsonObject?): String {
        if (code == 0) return NOT_NOW
        if (code == 404 || code == 501) return OLD_PC
        val message = body?.get("message")?.let { runCatching { it.jsonPrimitive.contentOrNull }.getOrNull() }
            ?.trim().orEmpty()
        val error = body?.get("error")?.let { runCatching { it.jsonPrimitive.contentOrNull }.getOrNull() }
            ?.trim().orEmpty()
        val ok = body?.get("ok")?.let { runCatching { it.jsonPrimitive.contentOrNull }.getOrNull() } == "true"
        val card = body?.get("card")?.let { runCatching { it.jsonPrimitive.contentOrNull }.getOrNull() } == "true"
        if (code in 200..299 && ok) return message.ifEmpty { CHANGED }
        if (code in 200..299 && card) return message.ifEmpty { CARD_REFUSED }
        if (error.isNotEmpty()) return "Not changed: $error."
        return message.ifEmpty { REFUSED }
    }
}
