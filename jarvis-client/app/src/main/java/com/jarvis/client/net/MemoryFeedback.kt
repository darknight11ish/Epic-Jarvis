package com.jarvis.client.net

import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * "Use memory only when it helps" - the owner's choice of 2026-12-06 and
 * docs/JARVIS-API.md (`POST /api/memory/feedback`). Three small taps on a
 * fact shown under an answer:
 *
 * - **Wrong** - it is not true; the PC retires it (history kept).
 * - **Not relevant here** - true, but not for a question like this one; the
 *   PC keeps a few word stems of the question, never the question.
 * - **Don't bring this up** - used only when a question says a word of it.
 *
 * Each only makes Atlas say less, so there is no approval card; one fact per
 * request, held on a stale link ([com.jarvis.client.JarvisRuntime.memoryFeedback]).
 * The desktop says the same words (jarvis-desktop/src/memory-used.js).
 *
 * The PC's answers, as `jarvis_memory.handle_feedback` sends them:
 * 200 `{"ok": true, "id", "kind", "changed"}`; 409 `{"reason": "not_current",
 * "error"}`; 404 `{"reason": "no_such_fact"}` (a 404 WITHOUT that reason, or a
 * 501, is a PC that cannot take these taps at all); 503 memory not running;
 * 400 a bad request.
 *
 * Pure Kotlin, no Android types, so `MemoryFeedbackTest` runs on a plain JVM.
 */
object MemoryFeedback {
    const val PATH = "/api/memory/feedback"

    const val WRONG = "wrong"
    const val NOT_RELEVANT = "not_relevant"
    const val QUIET = "quiet"

    /** Put back the fact a correction replaced at once (2026-12-22). */
    const val UNDO_CORRECTION = "undo_correction"

    /** Moves one item between Facts and Preferences. */
    const val PREFERENCE = "preference"
    const val PREFERENCE_DONE = "Moved."
    const val UNDO_LABEL = "Undo"
    const val UNDO_DONE = "Undone. Atlas is back to the old fact."

    /** The fact a new one corrected without a card: its words, and whether Undo still works. */
    data class Replaced(val text: String, val undo: Boolean)

    /** `replaced` as the PC sends it, or null. */
    fun replaced(el: JsonElement?): Replaced? {
        val o = el as? JsonObject ?: return null
        val words = o.text("text") ?: return null
        return Replaced(words, undo = o.flag("undo") == true)
    }

    /** The desktop's line (memory-used.js `replacedLine`), word for word. */
    fun replacedLine(was: Replaced): String = "Updated. Was: ${was.text}"

    const val WRONG_LABEL = "Wrong"
    const val NOT_RELEVANT_LABEL = "Not relevant here"
    const val QUIET_LABEL = "Don't bring this up"

    /** Asked before Wrong, in the words Forget's confirm uses. */
    const val WRONG_CONFIRM =
        "Mark this as wrong? Atlas will stop using it. The history is kept, so you can still see it was there."
    const val WRONG_YES = "Yes, it is wrong"
    const val WRONG_NO = "Keep it"

    const val WRONG_DONE = "Marked as wrong. Atlas will not use it."
    const val NOT_RELEVANT_DONE = "Got it. Atlas will not use this for questions like that one."
    const val QUIET_DONE = "Got it. Atlas will use this only when you ask about it."

    const val NO_QUESTION = "Not changed. Atlas does not have the question this answer was for."
    const val TOO_OLD =
        "Not changed. Your PC's Atlas cannot take these taps yet - use Settings, Updates, Install/Update everything on the PC."
    const val ALREADY_GONE = "Atlas had no such fact any more."
    const val NOT_RUNNING = "Not changed. Atlas's memory is not running on your PC right now."

    /** The kinds this app sends; anything else is never sent. */
    fun isKind(kind: String): Boolean = kind == WRONG || kind == NOT_RELEVANT ||
        kind == QUIET || kind == UNDO_CORRECTION

    /**
     * The body of one tap: one id, one kind, and only what that kind takes.
     * Null for a kind this app does not send, or a "not relevant" with no
     * question to go with it.
     */
    fun body(id: Long, kind: String, question: String?, on: Boolean = true): String? {
        val obj = when (kind) {
            WRONG -> buildJsonObject { put("id", id); put("kind", WRONG) }
            NOT_RELEVANT -> {
                val q = question?.trim().orEmpty().take(2000)
                if (q.isEmpty()) return null
                buildJsonObject { put("id", id); put("kind", NOT_RELEVANT); put("question", q) }
            }
            QUIET -> buildJsonObject { put("id", id); put("kind", QUIET); put("on", on) }
            UNDO_CORRECTION -> buildJsonObject { put("id", id); put("kind", UNDO_CORRECTION) }
            PREFERENCE -> buildJsonObject { put("id", id); put("kind", PREFERENCE); put("on", on) }
            else -> return null
        }
        return obj.toString()
    }

    /** The sentence for a tap that went through. */
    fun doneLine(kind: String): String = when (kind) {
        WRONG -> WRONG_DONE
        PREFERENCE -> PREFERENCE_DONE
        NOT_RELEVANT -> NOT_RELEVANT_DONE
        UNDO_CORRECTION -> UNDO_DONE
        else -> QUIET_DONE
    }

    /**
     * Whether the tap changed what Atlas will do (so the list is read again),
     * and the sentence to show. A refusal is the PC's own sentence. A fact
     * that is already gone counts as done.
     */
    fun said(reply: MemoryShared.Reply, kind: String): Pair<Boolean, String> {
        val b = reply.body
        val error = b?.text("error")?.let { DesktopWrite.asSentence(it) }
        val refusal = b?.text("error")?.replaceFirstChar { it.uppercase() }
        return when {
            reply.code in 200..299 -> if (b?.flag("ok") == false) {
                false to ("Not changed. " + (error ?: "Your PC said no, without a reason."))
            } else {
                true to doneLine(kind)
            }
            reply.code == 404 && b?.text("reason") == "no_such_fact" -> true to ALREADY_GONE
            reply.code == 404 || reply.code == 501 -> false to TOO_OLD
            reply.code == 409 -> false to (refusal ?: "Not changed. Your PC said no, without a reason.")
            reply.code == 503 -> false to NOT_RUNNING
            reply.code == 400 -> false to ("Not changed. " + (error ?: "Your PC did not understand the request."))
            else -> false to ("Not changed. Your PC answered ${reply.code}." + (error?.let { " $it" } ?: ""))
        }
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.contentOrNull?.toBooleanStrictOrNull()
}
