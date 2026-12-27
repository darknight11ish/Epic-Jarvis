package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

/**
 * "A cloud model could give this one a second look." — the offer gate
 * (`jarvis_router.choose()`, docs/JARVIS-API.md "`offer` in
 * `X-Jarvis-Route`", docs/ARCHITECTURE.md §11 "Cloud / API keys").
 *
 * The router never escalates a turn to the cloud on its own. When a
 * question is complex enough that a cloud lane could help, and nothing
 * privacy-sensitive kept it local, it still answers locally - but names
 * that lane in `offer` with `gate: "offer"`, so an app can ask the owner
 * "want a second opinion from the cloud?" for that ONE question. A turn
 * a privacy gate kept local outright carries no `offer` at all - `offer`
 * is `""` on every gate but this one - so reading `gate` first, not just
 * a non-blank `offer`, matters: nothing else on the header means "the
 * cloud could have answered but didn't".
 *
 * Read the same way as [Wellbeing.crisisFromHeader] and
 * [SecondCard.routeFromHeader] read the same `X-Jarvis-Route` header: a
 * small, single-purpose reader, not a shared parser.
 *
 * Saying yes for that one question is a new request field, `cloud_yes`
 * (`ChatHistory.requestBody`, [ChatSession.tryCloudForLast]) - the real
 * field name `backend/cloud-say-yes.patch` reads and threads into
 * `jarvis_router.choose()`'s own `owner_said_yes`, verified against the
 * owner's real `jarvis_hud.py` (2026-09-27; see that patch's own comment
 * for why it could not be checked the way every other patch in this
 * repository is). This file itself only reads the OTHER half of the
 * contract - the flag that says the offer exists in the first place -
 * and changes nothing about what is sent.
 */
object CloudOffer {

    /**
     * Exact wording (this project's rule: fixed UI strings match
     * word-for-word between the desktop and the phone app). No
     * exclamation marks, no film-quote phrases - the manner rules in
     * CLAUDE.md and docs/JARVIS-API.md.
     */
    const val LABEL = "A cloud model could give this one a second look."
    const val BUTTON = "Try the cloud model"
    const val MICRO = "Sends only this question - nothing else from this conversation."

    /**
     * Yes for this session (2026-12-19, the owner's pick: a card with once,
     * this session, or deny): the same words as the desktop's button. Shown
     * only when the route says `session_ok: true` for one of [SESSION_KINDS].
     */
    const val SESSION_BUTTON = "Send it, and yes for this session"
    const val SESSION_PATH = "/api/cloud/session-yes"
    val SESSION_KINDS = setOf("question", "second_try")

    /**
     * The kind a session yes would cover, only on a gate-"offer" route that
     * carries `session_ok: true` and a kind in [SESSION_KINDS]; null otherwise
     * (an older PC sends neither key, so this is null there).
     */
    fun sessionKindFromHeader(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        if (obj.str("gate") != "offer") return null
        if ((obj["session_ok"] as? JsonPrimitive)?.contentOrNull != "true") return null
        return obj.str("kind")?.takeIf { it in SESSION_KINDS }
    }

    /**
     * The cloud lane named in `offer`, only when `gate` is exactly
     * `"offer"` too - null on every other gate (including one that also
     * happens to carry a non-blank `offer` some future backend adds for
     * a different reason), on a blank `offer`, on a header that is not
     * this JSON, and on no header at all.
     */
    fun laneFromHeader(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        if (obj.str("gate") != "offer") return null
        return obj.str("offer")?.takeIf { it.isNotBlank() }?.take(80)
    }

    /**
     * True when the PC HELD an automatic cloud send only so the words can be
     * shown first (`show_words: true` on a gate-"offer" route, 2026-12-11): the
     * owner asked for the cloud, so the offer shows whatever the local answer
     * looked like. False on every other header, and on no header at all.
     */
    fun heldFromHeader(header: String?): Boolean {
        if (header.isNullOrBlank()) return false
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return false
        if (obj.str("gate") != "offer") return false
        return (obj["show_words"] as? JsonPrimitive)?.contentOrNull == "true"
    }

    /**
     * The QUIET offer (2026-12-12): an easy question the PC answered itself
     * (`gate: "complexity"`) names, in `offer_if_failed`, the lane the app may
     * offer IF the local answer then fails its own quick check
     * ([CloudCheck]). Null on every other gate and on a blank name. Its tap
     * sends the failed answer back as `local_answer` beside `cloud_yes`, so the
     * PC re-checks it before anything leaves; `cloud_yes` alone keeps an easy
     * question on the PC.
     */
    fun quietLaneFromHeader(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        if (obj.str("gate") != "complexity") return null
        return obj.str("offer_if_failed")?.takeIf { it.isNotBlank() }?.take(80)
    }

    /** What the card needs for ONE offered question: its exact words, whether
     *  the PC held it, what a session yes would cover, and whether it is the quiet offer (send the failed
     *  local answer back with the yes). */
    data class Card(
        val words: String,
        val held: Boolean,
        val sessionKind: String? = null,
        val quiet: Boolean = false,
        /** "wrong" or "code_twice" when the PC gives a reason (`offer_why`). */
        val why: String? = null,
        /** The kind of cloud help, told back to the PC when the offer shows. */
        val kind: String = "second_try",
    )

    /** `offer_why` on a gate-"offer" route: "wrong" or "code_twice", else null. */
    fun whyFromHeader(header: String?): String? =
        offerField(header, "offer_why")?.takeIf { it == "wrong" || it == "code_twice" }

    /** The offered kind; a quiet offer (or none named) is a second try. */
    fun kindFromHeader(header: String?): String = offerField(header, "kind") ?: "second_try"

    private fun offerField(header: String?, key: String): String? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        if (obj.str("gate") != "offer") return null
        return obj.str(key)?.takeIf { it.isNotBlank() }
    }

    /** One plain line saying why; the same words as the desktop. */
    fun label(why: String?, held: Boolean, failedWords: String?): String = when {
        why == "wrong" -> "You said that wasn't right. A cloud model could try your question."
        why == "code_twice" -> "This code has failed twice on this PC. A cloud model could try it."
        !held && !failedWords.isNullOrEmpty() -> "$failedWords A cloud model could try it."
        else -> LABEL
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
}
