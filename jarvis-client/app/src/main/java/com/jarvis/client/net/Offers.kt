package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/**
 * When Atlas speaks up by itself (2026-12-24; the PC's `jarvis_offers.py`,
 * `POST /api/offers`; docs/JARVIS-API.md, "When Atlas speaks up").
 *
 * A few seconds after an answer has finished, and only while the owner is not
 * typing and nothing is being said, the phone asks the PC once whether it has
 * one thing to bring up: a short question about a feature they have been using,
 * or a tool that fits what they just said. The PC decides everything - one a day
 * for all of it, never at a wrong moment - and nearly always answers with
 * nothing. The phone only draws the small card and, in Atlas Live, says it.
 *
 * A button only sends words, exactly as if they had typed them, so every
 * setting, card and refusal behind those words is the ordinary one.
 *
 * The words and the waits are the desktop's (`jarvis-desktop/src/offers.js`);
 * `tests/offers.mjs` checks both. Pure, no Android: `OffersTest`.
 */
object Offers {
    const val PATH = "/api/offers"

    /** How long after an answer the PC is asked, typed and in Live. */
    const val PAUSE_MS = 6000L
    const val LIVE_PAUSE_MS = 3000L

    /** Looked at again this often while Atlas is still talking, this many times. */
    const val AGAIN_MS = 2000L
    const val AGAIN_AT_MOST = 30

    const val SETTINGS_TITLE = "When Atlas speaks up"
    const val SETTINGS_NOTE =
        "Now and then, after an answer, Atlas may ask whether you like a new feature or point out " +
            "a tool that fits what you're doing. It waits for a quiet moment, and never does it in a private chat."
    const val SETTINGS_SWITCH = "Show these on this phone"
    const val SETTINGS_QUESTIONS = "Ask whether I like new features"
    const val SETTINGS_IDEAS = "Suggest a tool when it clearly fits"
    const val MISSING = "Your PC's Atlas can't do this yet. Update Atlas on the PC."

    data class Button(val label: String, val send: String)

    data class Offer(val text: String, val say: String, val buttons: List<Button>)

    const val SETTINGS_BUSY = "Notice when I say I'm busy or stressed, and offer to quieten down"
    const val SETTINGS_HINTS = "Hints"

    /** The PC's switches, how many a day and which hints. Null: an older PC does not say. */
    data class Status(
        val questions: Boolean,
        val ideas: Boolean,
        val perDay: Int?,
        val hints: String? = null,
        val noticeBusy: Boolean? = null,
    )

    /** Which hints: one of [Hints.MODES]. */
    fun hintsBody(mode: String): String = buildJsonObject { put("hints", mode) }.toString()

    /** "hints" in any answer from [PATH], or null. */
    fun parseHints(body: JsonObject?): String? =
        body?.text("hints")?.takeIf { mode -> Hints.MODES.any { it.first == mode } }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    /**
     * What the phone tells the PC at a pause: ids of looks, never a word of the
     * chat. [on]: showing here now. [off]: still off here from before they
     * started on. One the owner set themselves on this phone is in neither: they
     * have already answered.
     */
    fun pauseBody(
        conversation: String,
        live: Boolean,
        on: List<String>,
        off: List<String>,
        tipsOff: Boolean,
    ): String = buildJsonObject {
        put("pause", true)
        put("conversation_id", conversation)
        put("device", "phone")
        put("live", live)
        putJsonArray("on") { on.forEach { add(JsonPrimitive(it)) } }
        putJsonArray("off") { off.forEach { add(JsonPrimitive(it)) } }
        put("tips_off", tipsOff)
    }.toString()

    /** May the phone's own "chat about this in your project?" be shown? It counts as the day's one. */
    fun claimBody(): String = buildJsonObject { put("claim", "project_offer") }.toString()

    /** Only a clear "no" is no: a PC without the route keeps the old behaviour. */
    fun mayShow(body: JsonObject?): Boolean = (body?.get("may") as? JsonPrimitive)?.booleanOrNull ?: true

    fun switchBody(which: String, on: Boolean): String = buildJsonObject { put(which, on) }.toString()

    /** The PC's offer, or null for anything that is not a whole one. */
    fun parseOffer(body: JsonObject?): Offer? {
        val o = body?.get("offer") as? JsonObject ?: return null
        val text = o.text("text")?.take(400) ?: return null
        val buttons = (o["buttons"] as? JsonArray).orEmpty().mapNotNull { b ->
            val row = b as? JsonObject ?: return@mapNotNull null
            Button(
                row.text("label")?.take(80) ?: return@mapNotNull null,
                row.text("send")?.take(200) ?: return@mapNotNull null,
            )
        }.take(4)
        if (buttons.isEmpty()) return null
        return Offer(text, o.text("say")?.take(500) ?: text, buttons)
    }

    fun parseStatus(body: JsonObject?): Status? {
        val b = body ?: return null
        fun flag(key: String) = (b[key] as? JsonPrimitive)?.booleanOrNull
        return Status(
            flag("questions") ?: return null,
            flag("ideas") ?: return null,
            (b["per_day"] as? JsonPrimitive)?.intOrNull,
            parseHints(b),
            flag("notice_busy"),
        )
    }

    /** The desktop's `perDayLine`, word for word. */
    fun perDayLine(n: Int?): String = when (n) {
        null -> ""
        0 -> "Atlas suggests nothing on its own right now. Say \"more suggestions\" to start."
        1 -> "At most one thing a day, everything together. Say \"no suggestions\" to stop them."
        else -> "At most $n things a day, everything together. Say \"fewer suggestions\" for less."
    }

    /** Whether these show on this phone, from the saved record: the old "Gentle tips" one counts too. */
    fun shownHere(saved: String?): Boolean {
        val o = runCatching { Json.parseToJsonElement(saved ?: return true) as? JsonObject }.getOrNull() ?: return true
        return (o["enabled"] as? JsonPrimitive)?.booleanOrNull != false
    }

    fun hereJson(on: Boolean): String = buildJsonObject { put("enabled", on) }.toString()

    /** The three small extras (jarvis_offers.py `EXTRAS`) whose switch differs between two looks. */
    fun extrasChanged(glass: Pair<Boolean, Boolean>, tabDots: Pair<Boolean, Boolean>, jobCard: Pair<Boolean, Boolean>): Set<String> =
        buildSet {
            if (glass.first != glass.second) add("glass")
            if (tabDots.first != tabDots.second) add("tab_dots")
            if (jobCard.first != jobCard.second) add("job_card")
        }

    /** What to do at a pause: ask the PC, look again in a moment, or let the moment go. */
    enum class Step { ASK, AGAIN, GONE }

    fun step(
        sameChat: Boolean,
        typing: Boolean,
        busy: Boolean,
        seen: Boolean,
        talking: Boolean,
        tries: Int,
    ): Step = when {
        !sameChat || typing || busy || !seen -> Step.GONE
        talking -> if (tries < AGAIN_AT_MOST) Step.AGAIN else Step.GONE
        else -> Step.ASK
    }
}
