package com.jarvis.client.voice

import com.jarvis.client.net.Heard

/**
 * The one line the phone shows when the PC drops a "Hey Atlas" it heard.
 *
 * WHY (field test, 2026-12-13): when the PC ignored a wake, the phone gave no
 * reason at all - the owner could not tell "it did not hear me" from "it did
 * not think it was me" from "it is broken". This says which, in plain words,
 * on the phone's screen only. Nothing is spoken, so a television or someone
 * else's voice still gets no answer out loud, as before.
 *
 * Pure Kotlin, so `WakeIgnoredTest` holds it on a plain JVM.
 */
object WakeIgnored {
    const val NO_PHRASE =
        "Your phone heard \"Hey Atlas\", but your PC didn't hear it in the recording, so nothing was done. Try again a little closer to the phone."
    const val NOT_YOU =
        "Your PC heard \"Hey Atlas\", but the voice didn't match yours, so nothing was done."
    const val TOO_SHORT =
        "That was too short for your PC to check it was you. Try \"Hey Atlas\" and your whole question together."

    /** The line to show for an ignored "Hey Atlas" clip, or null when nothing should be shown. */
    fun notice(h: Heard): String? = when {
        // Not ignored in the sense the owner cares about: the stop word, the
        // same words answered on the PC's own microphone, or the PC unable
        // to take wake clips at all (that has its own message).
        h.stop || h.otherDevice || !h.available -> null
        h.tooShort -> TOO_SHORT
        // The owner check ran (it leaves a score) and said no.
        !h.owner && h.score > 0f -> NOT_YOU
        !h.wakeHeard -> NO_PHRASE
        else -> null
    }
}
