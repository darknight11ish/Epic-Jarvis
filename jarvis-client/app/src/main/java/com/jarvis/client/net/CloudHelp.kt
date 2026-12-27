package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Cloud help" (the owner's decision of 2026-12-27): the one main choice - Off,
 * Ask every time, Ask once per chat - with its three rows and where code goes.
 * The same setting as the PC's and the chat sentences'
 * (`backend/jarvis_cloud_kinds.py`, `GET`/`POST /api/cloud/kinds`).
 *
 * Every word about a choice comes from the PC's `help` block. A change posts one
 * field; more cloud raises the PC's ONE approval card, less is at once, and the
 * screen redraws from the PC's answer, never from the tap.
 */
object CloudHelp {
    const val PATH = "/api/cloud/kinds"
    const val TITLE = "Cloud help"
    const val ADVANCED = "Advanced"
    const val CODE_GOES_TO = "Code goes to"
    const val ADVANCED_HOW =
        "Turning one up asks you with one approval card; turning it down is at once."
    const val ASKING = "Reading Cloud help from your PC…"
    const val UPDATE =
        "This PC's Atlas does not have Cloud help yet. Update the backend, then open this again."
    const val ASKED =
        "Asked your PC. If that means more cloud, nothing changes until you answer its approval card."
    const val NOTHING_CHANGED = "Nothing was changed."
    const val LOCKDOWN = "Lockdown is on, so nothing is sent."

    /** The main choice's id on the wire (`kind` in the POST). */
    const val MAIN = "cloud_help"

    data class Choice(val id: String, val words: String, val detail: String = "")

    data class CloudRow(val id: String, val label: String, val level: String, val choices: List<Choice>)

    data class Help(
        /** "" when the PC named no offered choice: nothing reads as picked. */
        val mode: String,
        val modes: List<Choice>,
        val rows: List<CloudRow>,
        val codeRoute: String,
        val routes: List<Choice>,
        val why: String,
        /** Said while older cloud settings have just moved here. */
        val moved: String,
        val money: String,
        val lockdown: Boolean,
    )

    sealed interface Read {
        data object NotAsked : Read
        data class Loaded(val help: Help) : Read
        data class Failed(val words: String) : Read
    }

    /** The `help` block of a `/api/cloud/kinds` answer, or null. */
    fun parse(root: JsonObject?): Help? {
        val help = root?.get("help") as? JsonObject ?: return null
        val modes = choices(help["modes"])
        if (modes.isEmpty()) return null
        val rows = (help["rows"] as? JsonArray).orEmpty().mapNotNull { el ->
            val row = el as? JsonObject ?: return@mapNotNull null
            val id = row.text("id") ?: return@mapNotNull null
            CloudRow(id, row.text("label") ?: id, row.text("level").orEmpty(), choices(row["choices"]))
        }
        val mode = help.text("mode").orEmpty()
        return Help(
            mode = if (modes.any { it.id == mode }) mode else "",
            modes = modes,
            rows = rows,
            codeRoute = help.text("code_route").orEmpty(),
            routes = choices(help["routes"]),
            why = help.text("why").orEmpty(),
            moved = help.text("moved").orEmpty(),
            money = help.text("money").orEmpty(),
            lockdown = (help["lockdown"] as? JsonPrimitive)?.booleanOrNull == true,
        )
    }

    fun readOf(result: ApiResult<JsonObject>): Read = when (result) {
        is ApiResult.Ok -> parse(result.value)?.let { Read.Loaded(it) } ?: Read.Failed(UPDATE)
        is ApiResult.Failed -> when (val error = result.error) {
            ApiError.NotFound, ApiError.NotAvailable -> Read.Failed(UPDATE)
            else -> Read.Failed("Could not read Cloud help. " + PlainErrors.forApiError(error).text)
        }
    }

    /** The body of ONE change: the kind, and only the field being changed. */
    fun body(kind: String, level: String? = null, route: String? = null): String =
        JsonObject(
            buildMap {
                put("kind", JsonPrimitive(kind))
                level?.let { put("level", JsonPrimitive(it)) }
                route?.let { put("route", JsonPrimitive(it)) }
            },
        ).toString()

    /**
     * Turning cloud help down is safe while the link is catching up; anything
     * else waits (rule 4). "off" and "never" are the two that can only send less.
     */
    fun onlyLess(level: String?, route: String?): Boolean =
        route == null && (level == "off" || level == "never")

    /** The sentence for a POST's answer; [code] 0 means the PC was not reached. */
    fun said(code: Int, body: JsonObject?): String {
        if (code == 0) return "Your PC could not be reached, so nothing was changed."
        if (code == 404) return UPDATE
        val words = body?.text("message") ?: body?.text("error")
        return words ?: NOTHING_CHANGED
    }

    private fun choices(el: JsonElement?): List<Choice> =
        (el as? JsonArray).orEmpty().mapNotNull { item ->
            val o = item as? JsonObject ?: return@mapNotNull null
            val id = o.text("id") ?: return@mapNotNull null
            Choice(id, o.text("words") ?: id, o.text("detail").orEmpty())
        }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.ifEmpty { null }
}
