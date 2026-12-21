package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Warm up while I type" (2026-12-21; backend `jarvis_warm_ahead.py`,
 * GET/POST `/api/warm-ahead`, POST `/api/warm-ahead/typing`). The desktop's
 * Settings -> How Jarvis talks -> Warm up while I type, and the same rule for
 * when to send (`src/warm-ahead.js`): once per pause.
 *
 * When typing starts, the PC is told the chat SO FAR - never what is in the
 * box - so its model is awake and has read it when the question arrives. The
 * PC does nothing unless the switch is on; it is off by default.
 *
 * Pure Kotlin, no Android types, so it runs on a plain JVM (WarmAheadTest).
 */
object WarmAhead {
    const val PATH = "/api/warm-ahead"
    const val TYPING_PATH = "/api/warm-ahead/typing"
    const val TITLE = "Warm up while I type"
    const val DETAIL =
        "When you start typing, Atlas reads the chat so far into the model on your " +
            "PC, so the graphics card is already awake when you send. Nothing you are " +
            "typing is sent until you press send. The card works a little more often, " +
            "so it uses a bit more power."
    const val MISSING =
        "Your PC's Atlas has no warm-up setting yet - run apply-patches.ps1 on the PC."

    /** A pause this long (no typing) arms the next warm-up. */
    const val PAUSE_MS = 20_000L

    /** When to warm: once per pause, never for an empty box. */
    class Trigger {
        private var armed = true
        private var lastTyped = -PAUSE_MS * 2

        private var lastTurns = 0

        /**
         * The box changed; true when a warm-up is due now. [turns] is how many
         * answers the chat holds: a new one arms the next warm-up.
         */
        @Synchronized
        fun typed(text: String, now: Long, turns: Int = 0): Boolean {
            if (now - lastTyped > PAUSE_MS || turns != lastTurns) armed = true
            lastTurns = turns
            lastTyped = now
            if (!armed || text.isBlank()) return false
            armed = false
            return true
        }
    }

    /** The switch as the PC says it. */
    data class View(val on: Boolean, val detail: String)

    /** `GET /api/warm-ahead`, read - or null when it is not one. */
    fun parse(body: JsonObject): View? {
        val on = (body["on"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull ?: return null
        val detail = (body["detail"] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
        return View(on, detail ?: DETAIL)
    }

    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** What to say after a change: the PC's own sentence, or plain words. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> (result.value["said"] as? JsonPrimitive)?.contentOrNull ?: "Done."
        is ApiResult.Failed ->
            if (missing(result.error)) MISSING else PlainErrors.forApiError(result.error).text
    }
}
