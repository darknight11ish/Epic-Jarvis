package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * "Save this question as a test" - the owner's choice of 2026-12-08 and
 * docs/JARVIS-API.md (`POST /api/feedback/test-draft`). After the owner marks
 * an answer wrong, they may tap once to keep the QUESTION as a draft test case
 * on their PC. Only that tap sends anything. The PC keeps the draft in its own
 * feedback file, never in memory; nothing leaves the PC, and no model reaches
 * the route, so there is no approval card. The desktop has the same item in its
 * answer menu (hud_bootstrap.js, "Save question as a test").
 *
 * The PC's answers, as `jarvis_feedback.handle_test_draft` sends them: 200
 * `{"ok": true, "turn_id", "saved": true}`; 409 the answer is not marked wrong;
 * 404 no such answer (a PC with no such route also answers 404/501); 400 a bad
 * request. The reply never repeats the words.
 *
 * Pure Kotlin, no Android types, so `TestDraftTest` runs on a plain JVM.
 */
object TestDraft {
    const val PATH = "/api/feedback/test-draft"

    /** The most characters the PC keeps of any one field (its own limit). */
    const val MAX_TEXT = 2000

    const val SAVE_LABEL = "Save question as a test"
    const val SAVE_HINT =
        "Keeps this question on your PC as a draft test, so Atlas can be checked on it later."
    const val DONE = "Saved as a draft test on your PC."
    const val NO_QUESTION = "Not saved. Atlas does not have the question this answer was for."
    const val TOO_OLD =
        "Not saved. Your PC's Atlas cannot take tests yet - use Settings, Updates, Install/Update everything on the PC."

    /**
     * The body of one request: the answer's id and its question, plus the
     * answer's words. Null when the id is not a real answer id, there is no
     * question, or a field is too long (refused, never cut).
     */
    fun body(turnId: String, question: String?, answer: String?): String? {
        if (!Feedback.isTurnId(turnId)) return null
        val q = question?.trim().orEmpty()
        if (q.isEmpty() || q.length > MAX_TEXT) return null
        val a = answer?.trim().orEmpty()
        if (a.length > MAX_TEXT) return null
        return buildJsonObject {
            put("turn_id", turnId)
            put("question", q)
            if (a.isNotEmpty()) put("answer", a)
        }.toString()
    }

    /** Whether it was saved, and the sentence to show. A refusal is the PC's own words. */
    fun said(reply: MemoryShared.Reply): Pair<Boolean, String> {
        val b = reply.body
        val error = b?.text("error")?.replaceFirstChar { it.uppercase() }
        return when {
            reply.code in 200..299 -> if (b?.flag("ok") == false) {
                false to "Not saved. ${error ?: "Your PC said no, without a reason."}"
            } else {
                true to DONE
            }
            reply.code == 404 || reply.code == 501 || reply.code == 503 -> false to TOO_OLD
            reply.code == 409 || reply.code == 400 ->
                false to "Not saved. ${error ?: "Your PC said no, without a reason."}"
            else -> false to "Not saved. Your PC answered ${reply.code}."
        }
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.contentOrNull?.toBooleanStrictOrNull()
}
