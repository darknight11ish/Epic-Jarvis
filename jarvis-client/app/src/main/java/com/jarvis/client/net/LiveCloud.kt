package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull

/**
 * Atlas Live's cloud and speak-up options (2026-12-19; backend
 * `jarvis_live_cloud.py`, GET/POST `/api/live/cloud`).
 *
 * The owner's picks: every Live choice is a setting, and all four free cloud
 * routes are options. Six groups, each in the PC's own words: where Live
 * thinks, who hears and answers, how a cloud question is approved, and when
 * Atlas may speak up on its own. Everything is private to start.
 *
 * Toward more cloud the PC raises its ONE approval card and writes nothing
 * before the yes, so a change can wait as long as the owner takes to answer;
 * toward less is instant. A chat sentence changes the same values. The PC's own
 * sentence (`wired_words`) under the groups says what is not connected yet.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM (LiveCloudTest).
 */
object LiveCloud {
    const val PATH = "/api/live/cloud"
    const val TITLE = "Atlas Live and the cloud"
    const val DETAIL =
        "Where Live thinks, who hears and answers, how a cloud question is approved, " +
            "and when Atlas may speak up on its own. Memory and passwords never leave " +
            "your PC. An email or a file's text can leave only if you choose it below, " +
            "and then only after a card that shows you the text, every time."
    const val MISSING =
        "Your PC's Atlas has no Live cloud settings yet - run apply-patches.ps1 on the PC."

    /** The settings whose later choices send more off the PC: a change toward
     *  them waits on a fresh link and the PC's card. */
    val LOOSENS = setOf("brain", "voice", "approval", "speak_up", "tools", "results", "slow")

    data class Choice(val id: String, val words: String)

    data class Group(val id: String, val label: String, val choice: String, val choices: List<Choice>)

    data class View(val groups: List<Group>, val notWired: String?)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.takeIf { it.isNotBlank() }

    /** `GET /api/live/cloud`, read - or null when it is not one. */
    fun parse(body: JsonObject): View? {
        if ((body["available"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == false) {
            return null
        }
        val rows = body["settings"] as? JsonArray ?: return null
        val groups = mutableListOf<Group>()
        for (el in rows) {
            val o = el as? JsonObject ?: return null
            val id = o.text("id") ?: return null
            val choice = o.text("choice") ?: return null
            val list = o["choices"] as? JsonArray ?: return null
            val choices = list.mapNotNull { c ->
                val co = c as? JsonObject ?: return@mapNotNull null
                val cid = co.text("id") ?: return@mapNotNull null
                Choice(cid, co.text("words") ?: cid)
            }
            if (choices.isEmpty() || choices.none { it.id == choice }) return null
            groups += Group(id, o.text("label") ?: id, choice, choices)
        }
        if (groups.isEmpty()) return null
        val wired = (body["wired"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
        return View(groups, if (wired == false) body.text("wired_words") else null)
    }

    /** Whether choosing [choice] in [group] is a step toward more cloud: a later
     *  choice than the one in force. Such a change waits for a fresh link. */
    fun loosens(group: Group, choice: String): Boolean {
        val now = group.choices.indexOfFirst { it.id == group.choice }
        val want = group.choices.indexOfFirst { it.id == choice }
        return group.id in LOOSENS && want > now
    }

    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** The ONE change: the setting and the choice, nothing else. */
    fun body(setting: String, choice: String): String = buildJsonObject {
        put("setting", JsonPrimitive(setting))
        put("choice", JsonPrimitive(choice))
    }.toString()

    /** The PC's own sentence (`said`), its refusal, or the failure in plain words. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> result.value.text("said")
            ?: result.value.text("error")
            ?: "Done."
        is ApiResult.Failed ->
            if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }
}
