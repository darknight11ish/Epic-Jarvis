package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * "Kept quiet" and "Your words" (2026-12-13; docs/JARVIS-API.md section 19),
 * the desktop's words (auto-learn.js QUIET_*, saidLine).
 *
 * "Don't bring this up" under an answer ([MemoryFeedback.QUIET]) used to be
 * one way: its own note says "You can switch it back in About you", and
 * there was nowhere to do that. Now About you lists every quiet fact
 * ([PATH]), each with [UNQUIET_LABEL] - the same feedback call with
 * `on: false` ([MemoryFeedback.body]). "Saved automatically" marks a quiet
 * fact and shows the owner's own words when the PC kept them.
 */
object KeptQuiet {
    /** Every current quiet fact. An older PC ignores `quiet=1` and sends the
     *  ordinary list, without `quiet_list` - [facts] then answers null. */
    const val PATH = "${AutoLearn.LIST_PATH}?quiet=1"

    const val SAID_LABEL = "Your words"
    const val MARK = "Kept quiet"
    const val MARK_NOTE =
        "You asked Atlas not to bring this up. It uses it only when your question mentions it."
    const val UNQUIET_LABEL = "Bring it up again"
    const val UNQUIET_DONE = "Done. Atlas can bring this up again when it helps."
    const val TITLE = "Kept quiet"
    const val NOTE =
        "Facts you asked Atlas not to bring up. It uses them only when your question mentions them."
    const val EMPTY = "Nothing is kept quiet."
    const val MISSING = "Your PC's Atlas cannot list these yet."

    /** `Your words: "..."`, or null when the PC kept no words or they are
     *  the fact itself, word for word. */
    fun saidLine(fact: AutoLearn.Fact): String? {
        val said = fact.said?.trim().orEmpty()
        if (said.isEmpty() || said == fact.text.trim()) return null
        return "$SAID_LABEL: “$said”"
    }

    /**
     * `GET /api/memory/auto?quiet=1`: the quiet facts, or null when this is
     * not the quiet list (an older PC). Each one is marked [AutoLearn.Fact.quiet].
     */
    fun facts(body: JsonObject): List<AutoLearn.Fact>? {
        val isList = (body["quiet_list"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true
        if (!isList) return null
        return AutoLearn.page(body, asked = Int.MAX_VALUE).facts.map { it.copy(quiet = true) }
    }
}
