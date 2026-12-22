package com.jarvis.client.voice

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * A bare "stop" also ends the work Atlas is doing (2026-12-15), not only its
 * speech: the same thing the PC does for a "stop" its own microphone hears
 * (`jarvis_speech._stop_work`, docs/JARVIS-API.md "A spoken stop also ends
 * running work").
 *
 * The phone spots "stop" itself and sends no clip, so it asks the PC with
 * `POST /api/stop_all` and the body [BODY]: the running task stops, the
 * answer being written uses no more tools, and the headless browser closes.
 * Never focus, Live or screen watching - a bare "stop" is too short to check
 * the owner's voice, and the TV can say it. "Hey Atlas, stop" is still the
 * way to stop everything.
 *
 * Kept apart from the service so what it decides can be unit tested.
 */
object SpokenStop {
    /** The route's body. Any other body is the full Stop everything. */
    const val BODY = """{"scope":"work","spoken":true}"""

    /**
     * The phases where the phone listens for "stop" only, before the reply
     * is spoken: the clip is with the PC, or the answer is being written.
     * While SPEAKING the barge-in listener hears it instead.
     */
    fun listensFor(phase: VoiceSession.Phase): Boolean =
        phase == VoiceSession.Phase.VERIFYING || phase == VoiceSession.Phase.THINKING

    /**
     * What to show after the PC answered: its own sentence, but only when it
     * stopped something. "Nothing was running" after a "stop" that only
     * silenced the speech is not worth a notice. Null for no notice.
     */
    fun notice(reply: JsonObject?): String? {
        if (reply == null) return null
        val stopped = reply["stopped"] as? JsonArray
        if (stopped.isNullOrEmpty()) return null
        return (reply["message"] as? JsonPrimitive)
            ?.takeIf { it.isString }?.content?.trim()?.takeIf { it.isNotEmpty() }
    }
}
