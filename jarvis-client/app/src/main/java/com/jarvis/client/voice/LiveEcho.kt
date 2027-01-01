package com.jarvis.client.voice

/**
 * Keeping Atlas's own voice out of Atlas Live (field test 2026-12-31).
 *
 * WHAT WENT WRONG. "Okay, I'll wait." was played, the microphone heard it, and
 * it went to the PC as the owner's words - which answered it. The listener let
 * a sentence heard over Atlas through when "the reply was stopped", and that
 * flag belonged to the LAST answer: once the owner had talked over one answer,
 * every fixed line after it was sent back to the PC. (The PC's voice check is
 * no guard: one good check covers the whole session.)
 *
 * TWO RULES, pure, so `LiveEchoTest` holds them on the JVM:
 *  1. [audible] - is there a sound to keep out? A fixed line, "One moment.",
 *     or a reply that has made its first sound and is not silenced. NOT a
 *     reply whose first sound is still being made on the PC: nothing is
 *     playing, and treating it as "talking" dropped what the owner said.
 *  2. [maySend] - a stretch of listening that overlapped such a sound is sent
 *     only when the owner's own voice stopped the reply during it.
 */
object LiveEcho {
    fun audible(
        speakingPhase: Boolean,
        replySounded: Boolean,
        replySilenced: Boolean,
        lineSpeaking: Boolean,
        momentPlaying: Boolean,
    ): Boolean = lineSpeaking || momentPlaying || (speakingPhase && replySounded && !replySilenced)

    fun maySend(overSound: Boolean, ownerCut: Boolean): Boolean = !overSound || ownerCut
}
