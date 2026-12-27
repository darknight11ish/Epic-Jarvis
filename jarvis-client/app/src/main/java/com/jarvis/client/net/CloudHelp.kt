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
    const val CHECK_PATH = "/api/cloud/check"
    const val NEVER_PATH = "/api/cloud/never-send"

    const val NEVER_TITLE = "Never send to the cloud"
    const val NEVER_HOW =
        "Names and words your PC never sends, even if you tap Send. Names and contact details " +
            "are asked about anyway. Atlas Live's cloud voice hears your voice itself, so it cannot be filtered."
    const val NEVER_BROKEN = "The list cannot be read, so nothing is sent to the cloud until it can."
    const val NEVER_UNAVAILABLE = "Your never-send list could not be read from your PC."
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
        /** null from an older PC. */
        val offers: Offers? = null,
        /** Which tool groups may be asked about (empty from an older PC). */
        val groups: List<Group> = emptyList(),
        /** The PC's cloud log, newest first; no words are in it. */
        val log: List<String> = emptyList(),
    )

    data class Group(val id: String, val label: String, val on: Boolean, val warning: String)

    fun groupsOf(el: JsonElement?): List<Group> =
        ((el as? JsonObject)?.get("groups") as? JsonArray).orEmpty().mapNotNull { item ->
            val g = item as? JsonObject ?: return@mapNotNull null
            val id = g.text("id") ?: return@mapNotNull null
            Group(id, g.text("label") ?: id, (g["on"] as? JsonPrimitive)?.booleanOrNull == true,
                g.text("warning").orEmpty())
        }

    const val LOG_TITLE = "Cloud log"
    const val LOG_HOW = "Each send or stop: time, company, why and cost. Never your words."
    const val LOG_EMPTY = "Nothing yet."
    const val LOG_PHONE = "On this phone"

    const val GROUPS_TITLE = "What tools found"
    const val GROUPS_HOW =
        "Say \"ask the cloud about that\". Each send shows the exact words on its own " +
            "approval card. Screenshots, pictures, memory and passwords never go."
    fun privateWords(warning: String): String = "Private: $warning."

    /** How often cloud help is offered, what changed and what it can't do. */
    data class Offers(
        val aDay: Int,
        val choices: List<Int>,
        /** (kind, words) for each kind that stopped being offered. */
        val paused: List<Pair<String, String>>,
        val limits: List<String>,
        val news: List<String>,
        val month: String,
    )

    fun offersOf(el: JsonElement?): Offers? {
        val o = el as? JsonObject ?: return null
        val aDay = (o["a_day"] as? JsonPrimitive)?.takeIf { !it.isString }?.contentOrNull?.toIntOrNull()
            ?: return null
        fun lines(key: String) = (o[key] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.takeIf { s -> s.isNotBlank() } }
        val choices = (o["choices"] as? JsonArray).orEmpty()
            .mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.toIntOrNull() }
        return Offers(
            aDay = aDay,
            choices = (choices + aDay).filter { it >= 0 }.distinct().sorted(),
            paused = (o["paused"] as? JsonArray).orEmpty().mapNotNull { item ->
                val p = item as? JsonObject ?: return@mapNotNull null
                val kind = p.text("kind") ?: return@mapNotNull null
                kind to (p.text("words") ?: kind)
            },
            limits = lines("limits"),
            news = lines("news"),
            month = o.text("month").orEmpty(),
        )
    }

    const val NEWS_TITLE = "New in cloud help"
    const val GOT_IT = "Got it"
    const val OFFER_TITLE = "Offer cloud help"
    const val OFFER_AGAIN = "Offer again"
    const val LIMITS_TITLE = "What cloud help can't do"

    /** The words for one "how often" choice, the same as the desktop's. */
    fun aDayWords(n: Int): String = if (n == 0) "Never" else "Up to $n a day"

    fun pausedWords(words: String): String = "Stopped offering for $words: you passed it over."

    /** What `POST /api/cloud/check` says about a send card's words. */
    data class Checked(
        val says: String,
        val redacted: String,
        val canSend: Boolean,
        val why: String,
        val askedLeaveOut: Boolean,
        val hasPrivate: Boolean,
    ) {
        /** The line under the words; "" when there is nothing to say. */
        fun line(): String = listOf(
            says,
            if (askedLeaveOut) "You asked to leave something out." else "",
            if (!canSend) why else "",
        ).filter { it.isNotEmpty() }.joinToString(" ")

        /** Whether "Take them out" would change anything. */
        fun canTakeOut(words: String): Boolean =
            redacted.isNotEmpty() && redacted != words && (hasPrivate || askedLeaveOut)
    }

    fun checkedOf(payload: JsonObject?): Checked? {
        if (payload == null || (payload["ok"] as? JsonPrimitive)?.booleanOrNull != true) return null
        fun text(k: String) = (payload[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
        fun flag(k: String, fallback: Boolean) = (payload[k] as? JsonPrimitive)?.booleanOrNull ?: fallback
        return Checked(
            says = text("says"),
            redacted = text("redacted"),
            canSend = flag("can_send", true),
            why = text("why"),
            askedLeaveOut = flag("asked_leave_out", false),
            hasPrivate = (payload["found"] as? JsonArray)?.isNotEmpty() == true,
        )
    }

    data class Never(val words: List<String>, val readable: Boolean)

    fun neverOf(payload: JsonObject?): Never? {
        val words = (payload?.get("words") as? JsonArray) ?: return null
        return Never(
            words.mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
            (payload["readable"] as? JsonPrimitive)?.booleanOrNull != false,
        )
    }

    fun checkBody(words: String): String =
        JsonObject(mapOf("text" to JsonPrimitive(words))).toString()

    /** Exactly one of [add] or [remove]. */
    fun neverBody(add: String? = null, remove: String? = null): String = JsonObject(
        if (add != null) mapOf("add" to JsonArray(listOf(JsonPrimitive(add))))
        else mapOf("remove" to JsonPrimitive(remove.orEmpty())),
    ).toString()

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
            offers = offersOf(help["offers"]),
            groups = groupsOf(help["extra"]),
            log = ((help["log"] as? JsonObject)?.get("lines") as? JsonArray).orEmpty()
                .mapNotNull { (it as? JsonPrimitive)?.contentOrNull?.takeIf { s -> s.isNotBlank() } },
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
