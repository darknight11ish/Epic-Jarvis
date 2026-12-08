package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * The "About you" card - the owner's choice of 2026-12-06 ("Finish the
 * About-you card") and docs/JARVIS-API.md (`GET` / `POST /api/about`).
 *
 * A short card of plain lines about the owner that Atlas reads before every
 * LOCAL chat. Lines are drafted by fixed rules from facts the owner already
 * approved, and only the owner's yes puts a draft on the card. Lines sit
 * under sections; "Health" stays on the PC by rule. Once a week Atlas asks
 * "still right?" about the few lines confirmed longest ago - one tap each.
 *
 * One action per request, no approval card (the owner's own tap on a card
 * they can see), held on a stale link
 * ([com.jarvis.client.JarvisRuntime.aboutAct]). The desktop says the same
 * words (jarvis-desktop/src/about-card.js).
 *
 * The PC's answers, as `jarvis_about_card.handle_get` / `handle_post` send
 * them: GET 200 the view (an `about` list, `lines`, `sections`, `draft`,
 * `change`, `check`); POST 200 `{"ok": true, "action", "view"}`, 409 `{"ok":
 * false}` (the change did not apply), 400 a bad request, 503 no memory, and a
 * 404 / 501 from a PC that has no card yet.
 *
 * Pure Kotlin, no Android types, so `AboutCardTest` runs on a plain JVM.
 */
object AboutCard {
    const val PATH = "/api/about"

    /** The card's title and its one line - both apps, word for word. */
    const val TITLE = "About you"
    const val UNDER =
        "A short card Atlas reads before every chat. Nothing changes on it without your yes. " +
            "Lines under Health never leave your PC."

    const val ON_NOTE = "The card is on. Atlas reads it before every chat."
    const val OFF_NOTE = "The card is off. Atlas does not read it. Your lines are kept."
    const val TURN_ON = "Turn on"
    const val TURN_OFF = "Turn off"

    const val MAKE_DRAFT = "Draft it from what I have told Atlas"
    const val DRAFT_TITLE = "Atlas drafted a change"
    const val DRAFT_ADD = "Add: "
    const val DRAFT_REMOVE = "Take off: "
    const val USE_IT = "Use it"
    const val NOT_NOW = "Not now"

    const val EMPTY =
        "Nothing on the card yet. Turn it on, then draft it from what you have told Atlas, " +
            "or write a line yourself."

    const val WHY = "Why?"
    const val WHY_HIDE = "Hide"
    const val REMOVE = "Remove"
    const val LOCAL_ONLY = "Stays on your PC"
    const val CONFIRMED_ON = "last confirmed "
    const val NEVER_CONFIRMED = "not confirmed yet"

    const val ADD_PLACEHOLDER = "Write a line about you"
    const val SECTION_PLACEHOLDER = "Section (optional, e.g. Career)"
    const val ADD_LINE = "Add line"

    const val CHECK_TITLE = "Still right?"
    const val CHECK_DETAIL = "A quick look, once a week. One tap for each line."
    const val STILL_RIGHT = "Yes"
    const val NOT_ANY_MORE = "Not any more"
    const val CHECK_LATER = "Ask me tomorrow"
    const val CHECK_DONE_NOTE = "Thanks. Atlas will ask again next week."

    /** Said after a change went through. The desktop says the same. */
    const val SAID_ON = "The card is on."
    const val SAID_OFF = "The card is off. Your lines are kept."
    const val SAID_DRAFT_MADE = "A draft is ready for you to look at."
    const val SAID_DRAFT_NONE = "Nothing new to add."
    const val SAID_APPROVED = "The card is updated."
    const val SAID_REJECTED = "Draft thrown away. The card is as it was."
    const val SAID_ADDED = "Line added."
    const val SAID_REMOVED = "Line removed."
    const val SAID_RIGHT = "Thanks."
    const val SAID_GONE = "Removed. Atlas will not use that any more."
    const val SAID_LATER = "Atlas will ask again tomorrow."

    /** A PC without the card: a 404 or a 501 on the read. */
    const val MISSING =
        "Your PC's Atlas does not have the About-you card yet - use Settings, Updates, " +
            "Install/Update everything on the PC."

    /** A change the PC could not take at all (no route). */
    const val TOO_OLD = "Not changed. $MISSING"
    const val NOT_RUNNING = "Not changed. Atlas's memory is not running on your PC right now."

    /** At most this many lines in one weekly check. */
    const val CHECK_MAX = 5

    /** The actions this app sends. Anything else is never sent. */
    const val SWITCH = "switch"
    const val PROPOSE = "propose"
    const val APPROVE = "approve"
    const val REJECT = "reject"
    const val ADD = "add"
    const val REMOVE_LINE = "remove"
    const val CHECK_ANSWER = "check_answer"
    const val CHECK_LATER_ACTION = "check_later"
    const val CHECK_DONE = "check_done"

    private val ACTIONS = setOf(
        SWITCH, PROPOSE, APPROVE, REJECT, ADD, REMOVE_LINE, CHECK_ANSWER, CHECK_LATER_ACTION, CHECK_DONE,
    )

    data class Line(
        val text: String,
        val by: String,
        val section: String,
        val why: String,
        val confirmed: Double,
        val localOnly: Boolean,
    )

    data class Change(val added: List<String>, val removed: List<String>)

    data class CheckItem(val text: String, val section: String)

    data class View(
        val enabled: Boolean,
        val lines: List<Line>,
        val sections: List<String>,
        val draft: Change?,
        val checkDue: Boolean,
        val checkItems: List<CheckItem>,
    ) {
        /** The lines under one section, in the card's own order. */
        fun under(section: String): List<Line> = lines.filter { it.section == section }
    }

    /**
     * `GET /api/about`, read - or null when it is not the card (no `about`
     * array). A line without words is dropped, never guessed; the weekly
     * check never holds more than [CHECK_MAX] lines.
     */
    fun parse(body: JsonObject): View? {
        if (body["about"] !is JsonArray) return null
        val lines = (body["lines"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val text = o.text("text") ?: return@mapNotNull null
            Line(
                text = text,
                by = if (o.text("by") == "you") "you" else "fact",
                section = o.text("section") ?: "Everyday",
                why = o.text("why").orEmpty(),
                confirmed = o.number("confirmed")?.doubleOrNull?.takeIf { it.isFinite() } ?: 0.0,
                localOnly = o.flag("local_only") == true,
            )
        }
        val change = body["change"] as? JsonObject
        val draft = if (body["draft"] is JsonArray && change != null) {
            Change(change.strings("added"), change.strings("removed"))
                .takeIf { it.added.isNotEmpty() || it.removed.isNotEmpty() }
        } else {
            null
        }
        val check = body["check"] as? JsonObject
        val items = (check?.get("items") as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            CheckItem(o.text("text") ?: return@mapNotNull null, o.text("section") ?: "Everyday")
        }.take(CHECK_MAX)
        return View(
            enabled = body.flag("enabled") == true,
            lines = lines,
            sections = (body["sections"] as? JsonArray).orEmpty().mapNotNull {
                (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() }
            },
            draft = draft,
            checkDue = check?.flag("due") == true,
            checkItems = items,
        )
    }

    /** A read that failed because this PC has no such card: a 404 or a 501. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || (error is ApiError.Server && error.code == 501)

    /**
     * The body of one action: the action, and only what it takes. Null for
     * an action this app does not send, or one missing what it needs.
     */
    fun body(
        action: String,
        enabled: Boolean? = null,
        text: String? = null,
        section: String? = null,
        stillRight: Boolean? = null,
    ): String? {
        if (action !in ACTIONS) return null
        val words = text?.trim()?.takeIf { it.isNotEmpty() }
        val where = section?.trim()?.takeIf { it.isNotEmpty() }
        val obj = when (action) {
            SWITCH -> {
                val on = enabled ?: return null
                buildJsonObject { put("action", action); put("enabled", on) }
            }
            PROPOSE, APPROVE, REJECT, CHECK_LATER_ACTION, CHECK_DONE -> buildJsonObject { put("action", action) }
            ADD -> {
                val line = words ?: return null
                buildJsonObject {
                    put("action", action)
                    put("text", line)
                    if (where != null) put("section", where)
                }
            }
            REMOVE_LINE -> {
                val line = words ?: return null
                buildJsonObject { put("action", action); put("text", line) }
            }
            CHECK_ANSWER -> {
                val line = words ?: return null
                val right = stillRight ?: return null
                buildJsonObject { put("action", action); put("text", line); put("still_right", right) }
            }
            else -> return null
        }
        return obj.toString()
    }

    /** The sentence for an action that went through. */
    fun doneLine(action: String, madeDraft: Boolean = false, enabled: Boolean = false, right: Boolean = true): String =
        when (action) {
            SWITCH -> if (enabled) SAID_ON else SAID_OFF
            PROPOSE -> if (madeDraft) SAID_DRAFT_MADE else SAID_DRAFT_NONE
            APPROVE -> SAID_APPROVED
            REJECT -> SAID_REJECTED
            ADD -> SAID_ADDED
            REMOVE_LINE -> SAID_REMOVED
            CHECK_ANSWER -> if (right) SAID_RIGHT else SAID_GONE
            CHECK_LATER_ACTION -> SAID_LATER
            else -> CHECK_DONE_NOTE
        }

    /**
     * Whether the change went through (so the card is read again), and the
     * sentence to show. A refusal is the PC's own sentence.
     */
    fun said(reply: MemoryShared.Reply, done: String): Pair<Boolean, String> {
        val b = reply.body
        val error = b?.text("error")?.let { DesktopWrite.asSentence(it) }
        return when {
            reply.code in 200..299 -> if (b?.flag("ok") == false) {
                false to ("Not changed. " + (error ?: "Your PC said no, without a reason."))
            } else {
                true to done
            }
            reply.code == 404 || reply.code == 501 -> false to TOO_OLD
            reply.code == 409 -> false to "Not changed. That did not apply - read the card again and check it."
            reply.code == 503 -> false to NOT_RUNNING
            reply.code == 400 -> false to ("Not changed. " + (error ?: "Your PC did not understand the request."))
            else -> false to ("Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: ""))
        }
    }

    /** True when a propose reply made a draft (`changed`). */
    fun madeDraft(reply: MemoryShared.Reply): Boolean = reply.body?.flag("changed") == true

    /** "last confirmed 3 Dec 2026", or "not confirmed yet" for a line never dated. */
    fun confirmedWords(seconds: Double): String {
        if (seconds <= 0.0 || !seconds.isFinite()) return NEVER_CONFIRMED
        return CONFIRMED_ON + SimpleDateFormat("d MMM yyyy", Locale.UK).format(Date((seconds * 1000).toLong()))
    }

    private fun JsonObject.number(key: String): JsonPrimitive? =
        (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull && !it.isString }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull && !it.isString }?.booleanOrNull

    private fun JsonObject.strings(key: String): List<String> =
        (this[key] as? JsonArray).orEmpty().mapNotNull {
            (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull?.trim()?.takeIf { s -> s.isNotEmpty() }
        }
}
