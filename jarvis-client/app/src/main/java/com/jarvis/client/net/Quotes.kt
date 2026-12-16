package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/**
 * Quote notifications (2026-12-12, backend `jarvis_quotes.py`; docs/JARVIS-API.md
 * "Quote notifications"). The owner: "I also like insightful quotes and would like
 * atlas to randomly choose one and present it in a notification on my phone. I have
 * a huge list", then "Id like to choose the quote frequency".
 *
 * The PC keeps his list, chooses the quote (a shuffled bag: nothing repeats until the
 * whole list has been sent once) and decides when. This phone only:
 *  - shows a `quotes` event as one notification with Another and Favorite on it;
 *  - draws Settings, Quotes: the switch, how often, adding a list, the favourites.
 *
 * There is NO default frequency. Turning quotes on before a plan is chosen is refused
 * by the PC (`needs_plan`), so the plate opens the "how often?" choice at that moment.
 *
 * Pure - no Android - so [com.jarvis.client.QuotesTest] can hold the words and the
 * shapes.
 */
object Quotes {
    const val PATH = "/api/quotes"
    const val IMPORT_PATH = "/api/quotes/import"
    const val PLAN_PATH = "/api/quotes/plan"
    const val NEXT_PATH = "/api/quotes/next"
    const val FAVORITE_PATH = "/api/quotes/favorite"
    const val FAVORITES_PATH = "/api/quotes/favorites"
    const val CLEAR_PATH = "/api/quotes/clear"

    /** The event the PC sends when a quote goes out. */
    const val EVENT = "quotes"

    const val TITLE = "Quotes"
    const val SWITCH = "Send me quotes"
    const val DETAIL =
        "A quote from your own list, sent to this phone as a notification at the times you " +
            "choose. Nothing repeats until every quote on your list has been sent once. " +
            "While your list is empty, Atlas uses its built-in list of public-domain quotes."
    const val MISSING = "Your PC's Atlas does not have quote notifications yet - update the backend on the PC."
    const val ASK_HOW_OFTEN = "How often would you like a quote?"
    const val LOCK_SCREEN = "Atlas: a quote is ready."
    const val NOTIFICATION_TITLE = "A quote for you"
    const val ANOTHER = "Another"
    const val FAVORITE = "Favorite"
    const val FAVORITED = "Saved to favorites"
    const val ADD_HINT = "One quote on each line, like: The best way out is always through. - Robert Frost"
    const val CLEAR_ASK = "Remove every quote on your list? This cannot be undone."

    val DAY_LETTERS = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    /** The three ways to choose how often, in the PC's own ids. */
    data class Mode(val id: String, val label: String, val detail: String)

    val MODES = listOf(
        Mode("random", "A few times a day", "At random times inside a window you set."),
        Mode("times", "At set times", "The same times each chosen day."),
        Mode("week", "A few times a week", "At random times, on random chosen days."),
    )

    /** One plan, as the PC stores it. */
    data class Plan(
        val mode: String,
        val days: List<Int> = (0..6).toList(),
        val times: List<String> = emptyList(),
        val count: Int = 0,
        val start: String = "09:00",
        val end: String = "21:00",
    )

    /** `GET /api/quotes`, read. */
    data class View(
        val enabled: Boolean,
        val plan: Plan?,
        val planWords: String,
        val needsPlan: Boolean,
        val mine: Int,
        val usingOwn: Boolean,
        val builtIn: Int,
        val favorites: Int,
        val today: List<String>,
        val quietHours: String?,
        val last: String?,
        val lastFavorite: Boolean,
        val fileUnreadable: Boolean,
        val perDay: Int,
        val perWeek: Int,
    )

    /** One `quotes` event: the words to show and the quote's id for the two buttons. */
    data class Sent(val id: String, val text: String, val favorite: Boolean)

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true

    private fun JsonObject.int(key: String): Int? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.intOrNull

    private val ID = Regex("[cm][0-9]{1,9}")

    /** Whether [id] is a quote id the PC hands out (`m12` his own, `c7` built-in). */
    fun validId(id: String?): Boolean = id != null && ID.matches(id)

    fun planOf(obj: JsonObject?): Plan? {
        obj ?: return null
        val mode = obj.text("mode") ?: return null
        if (MODES.none { it.id == mode }) return null
        val days = (obj["days"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.intOrNull }
            ?.filter { it in 0..6 } ?: (0..6).toList()
        val times = (obj["times"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()
        return Plan(mode, days, times, obj.int("count") ?: 0, obj.text("start") ?: "09:00", obj.text("end") ?: "21:00")
    }

    fun read(answer: JsonObject?): View? {
        answer ?: return null
        if (answer["enabled"] == null) return null
        val limits = answer["limits"] as? JsonObject
        val last = answer["last"] as? JsonObject
        val quiet = answer["quiet_hours"] as? JsonObject
        return View(
            enabled = answer.flag("enabled"),
            plan = planOf(answer["plan"] as? JsonObject),
            planWords = answer.text("plan_words") ?: "not chosen yet",
            needsPlan = answer.flag("needs_plan"),
            mine = answer.int("mine") ?: 0,
            usingOwn = answer.text("using") == "mine",
            builtIn = answer.int("built_in") ?: 0,
            favorites = answer.int("favorites") ?: 0,
            today = (answer["today"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList(),
            quietHours = quiet?.let { q -> q.text("start")?.let { s -> q.text("end")?.let { e -> "$s to $e" } } },
            last = last?.text("line"),
            lastFavorite = last?.flag("favorite") == true,
            fileUnreadable = answer.flag("file_unreadable"),
            perDay = limits?.int("per_day") ?: 12,
            perWeek = limits?.int("per_week") ?: 50,
        )
    }

    /** A `quotes` event that sends a quote, or null for anything else. */
    fun sentFrom(data: JsonElement?): Sent? {
        val obj = data as? JsonObject ?: return null
        if (obj.text("state") != "sent") return null
        val id = obj.text("id")?.takeIf { validId(it) } ?: return null
        val text = obj.text("text") ?: return null
        return Sent(id, text, obj.flag("favorite"))
    }

    /** The notification's (title, body): only [LOCK_SCREEN] while the phone hides private things. */
    fun notification(sent: Sent, locked: Boolean): Pair<String, String> =
        NOTIFICATION_TITLE to (if (locked) LOCK_SCREEN else sent.text)

    fun planBody(plan: Plan?, enabled: Boolean?): String = buildJsonObject {
        if (plan != null) {
            put("plan", buildJsonObject {
                put("mode", plan.mode)
                putJsonArray("days") { plan.days.sorted().forEach { add(JsonPrimitive(it)) } }
                if (plan.mode == "times") {
                    putJsonArray("times") { plan.times.forEach { add(JsonPrimitive(it)) } }
                } else {
                    put("count", plan.count)
                    put("start", plan.start)
                    put("end", plan.end)
                }
            })
        }
        if (enabled != null) put("enabled", enabled)
    }.toString()

    fun importBody(text: String, replace: Boolean = false): String = buildJsonObject {
        put("text", text)
        if (replace) put("replace", true)
    }.toString()

    fun favoriteBody(id: String?): String = buildJsonObject { if (id != null) put("id", id) }.toString()

    const val CLEAR_BODY = """{"confirm":true}"""
    const val NEXT_BODY = "{}"

    /** "08:00" or "8:30" as a time the PC accepts, or null. */
    fun cleanTime(raw: String): String? {
        val m = Regex("""\s*([01]?\d|2[0-3]):([0-5]\d)\s*""").matchEntire(raw) ?: return null
        return "%02d:%s".format(m.groupValues[1].toInt(), m.groupValues[2])
    }

    /** The PC's sentence from a write's answer, or [fallback]. */
    fun said(answer: JsonObject?, fallback: String): String =
        answer?.text("said") ?: answer?.text("text") ?: answer?.text("error") ?: fallback

    /** Whether a refusal is "choose how often first". */
    fun needsPlan(answer: JsonObject?): Boolean = answer?.flag("needs_plan") == true

    fun favoritesOf(answer: JsonObject?): List<Pair<String, String>> =
        (answer?.get("favorites") as? JsonArray)?.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.text("id")?.takeIf { validId(it) } ?: return@mapNotNull null
            id to (o.text("line") ?: return@mapNotNull null)
        } ?: emptyList()
}
