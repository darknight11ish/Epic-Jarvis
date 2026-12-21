package com.jarvis.client.voice

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Live errands on this phone (2026-12-19; backend/jarvis_live_errands.py): a
 * job asked for in Atlas Live ("in the background, research ...") keeps
 * running on the PC after the owner stops talking, with a clear status.
 *
 * The errand is the PC's. What this phone decides for itself is small, and the
 * desktop (jarvis-desktop/src/live-errands.js) decides it the same way - both
 * are held to `src/test/resources/contract/live-errand-cases.json`, which
 * tools/gen_live_errand_cases.py writes from the backend (LiveErrandsTest):
 *
 *  - [work]: the status line - "Listening", "Listening - working on 1 errand",
 *    "Waiting for you: an errand needs your tap on its card", "Your errand is
 *    done - the answer is in the chat", and once Live has ended "Atlas is
 *    still working on 1 errand from Live" - with whether "Stop errand"
 *    belongs beside it. Shown only where Live's own sign says nothing else.
 *  - [LiveRules.reply] answers [LiveRules.Action.ERRAND] for a reply the PC
 *    marked `live_errand`: the phone starts it and keeps listening.
 *  - the bodies for POST /api/voice/live, and the fixed words.
 *
 * Nothing heard is ever put in a fixed line. Pure Kotlin: no Android.
 */
object LiveErrands {
    /** What Atlas SAYS (jarvis_live_errands.SAY). */
    val SAY: Map<String, String> = linkedMapOf(
        "started" to "On it. I'll keep working on that while we talk, and tell you when it's done.",
        "busy" to "I'm already working on two errands. Ask again when one of them is done.",
        "not_live" to "Errands start from Atlas Live. Start Live and ask again.",
        "empty" to "Tell me what the errand is, too.",
        "done" to "Your errand is done. The answer is in the chat.",
        "failed" to "Sorry, your errand didn't finish. Try asking again.",
        "stopped" to "Okay, I stopped that errand.",
        "gone" to "That errand isn't here any more.",
    )

    /** What the phone SHOWS as the status line (jarvis_live_errands.SEEN). */
    val SEEN: Map<String, String> = linkedMapOf(
        "listening" to "Listening",
        "working_one" to "Listening - working on 1 errand",
        "working_many" to "Listening - working on {n} errands",
        "waiting" to "Waiting for you: an errand needs your tap on its card",
        "waiting_card" to "Waiting for you: tap the card",
        "ready" to "Your errand is done - the answer is in the chat",
        "after_one" to "Atlas is still working on 1 errand from Live",
        "after_many" to "Atlas is still working on {n} errands from Live",
        "after_waiting" to "An errand from Live is waiting for your tap on its card",
    )

    /** A finished errand's notification (jarvis_live_errands.NOTICE). Never the answer. */
    val NOTICE: Map<String, String> = linkedMapOf(
        "title" to "Atlas",
        "done" to "Your errand from Live is done. The answer is in your chat.",
        "failed" to "Your errand from Live didn't finish.",
        "locked_done" to "An errand finished.",
        "locked_failed" to "An errand stopped.",
    )

    /** The button beside a working errand. */
    const val STOP = "Stop errand"

    /** The PC's event when one starts or ends: `{id, state, device}`, no words. */
    const val EVENT = "live_errand"

    /** The states an errand ends in. */
    val ENDED: List<String> = listOf("done", "failed", "stopped")

    /** How the phone heads a finished errand in its chat (the question follows). */
    const val HEAD = "Errand: "

    data class Work(val state: String = "", val words: String = "", val stop: Boolean = false)

    private fun count(errands: JsonObject?, key: String): Int {
        val p = errands?.get(key) as? JsonPrimitive ?: return 0
        if (p.isString || p.booleanOrNull != null) return 0
        val n = p.intOrNull ?: return 0
        return if (n > 0) n else 0
    }

    /** The status line on [me] ("phone" or "desktop"); see the object's notes. */
    fun work(
        status: JsonObject?,
        me: String = LiveRules.ME,
        thinking: Boolean = false,
        cardShown: Boolean = false,
    ): Work {
        val errands = status?.get("errands") as? JsonObject
        val working = count(errands, "working")
        val waiting = count(errands, "waiting")
        val ready = count(errands, "ready")
        val on = (status?.get("on") as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true
        val device = (status?.get("device") as? JsonPrimitive)?.takeIf { it.isString }?.content
        if (!(on && device == me)) {
            if (waiting > 0) return Work("waiting", SEEN.getValue("after_waiting"), true)
            if (working > 0) {
                val words = SEEN.getValue(if (working == 1) "after_one" else "after_many")
                    .replace("{n}", working.toString())
                return Work("working", words, true)
            }
            return Work()
        }
        if (waiting > 0) return Work("waiting", SEEN.getValue("waiting"), true)
        if (cardShown) return Work("waiting", SEEN.getValue("waiting_card"), false)
        if (thinking) return Work("working", "", false)
        if (working > 0) {
            val words = SEEN.getValue(if (working == 1) "working_one" else "working_many")
                .replace("{n}", working.toString())
            return Work("working", words, true)
        }
        if (ready > 0) return Work("ready", SEEN.getValue("ready"), false)
        return Work("listening", SEEN.getValue("listening"), false)
    }

    private val ID = Regex("[0-9a-f]{1,32}")
    private val CID = Regex("[A-Za-z0-9_-]{8,64}")

    /** The most of the owner's words one errand carries (the PC's own cap). */
    const val TEXT_MAX = 2000

    /** Start one: the owner's own words (the job the PC found), and this chat. */
    fun startBody(text: String, conversationId: String? = null): String? {
        val words = text.trim().take(TEXT_MAX)
        if (words.isEmpty()) return null
        val cid = conversationId?.takeIf { CID.matches(it) }?.let { ",\"conversation_id\":\"$it\"" }.orEmpty()
        return "{\"do\":\"errand\",\"device\":\"${LiveRules.ME}\",\"text\":${JsonPrimitive(words)}$cid}"
    }

    /** `errand_answer` / `errand_heard` for one id, or null for an id that is not one. */
    fun idBody(action: String, id: String?): String? {
        if (action != "errand_answer" && action != "errand_heard") return null
        val eid = id?.takeIf { ID.matches(it) } ?: return null
        return "{\"do\":\"$action\",\"id\":\"$eid\"}"
    }

    /** Stop one errand, or (no id) every working one. */
    fun stopBody(id: String? = null): String =
        id?.takeIf { ID.matches(it) }?.let { "{\"do\":\"errand_stop\",\"id\":\"$it\"}" }
            ?: "{\"do\":\"errand_stop\"}"

    /** The finished, unshown errands asked on [me]: fetched after a missed event. */
    fun toFetch(status: JsonObject?, me: String = LiveRules.ME): List<String> {
        val items = (status?.get("errands") as? JsonObject)?.get("items") as? JsonArray ?: return emptyList()
        return items.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            fun s(k: String) = (o[k] as? JsonPrimitive)?.takeIf { it.isString }?.content
            val heard = (o["heard"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true
            val id = s("id")
            if (s("device") == me && s("state") == "done" && !heard && id != null && ID.matches(id)) id else null
        }
    }
}
