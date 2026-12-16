package com.jarvis.client.ui

/**
 * How the phone's Live screen is laid out while a Live session runs
 * (2026-12-14, the owner's answer "2A": full-screen Live on the phone, as a
 * setting, with the old layout kept as the other choice).
 *
 * - [FULL]: the face fills the screen with no box around it, on a dark
 *   background that darkens towards the edges; a soft glow along the bottom
 *   edge follows whoever is talking (one colour for the owner, one for
 *   Atlas); the captions sit on a see-through panel; and the buttons are a
 *   few round ones, with a "More" button for the rest.
 * - [CLASSIC]: the screen as it was before - the face in its rounded box, the
 *   panels stacked underneath.
 *
 * Only the layout changes. Every button, sign, caption and note is the same
 * one either way, built from the same values; nothing here starts, ends or
 * approves anything. Before Live starts (the Start button and its
 * explanation) the screen is always the classic one.
 *
 * Pure Kotlin, so it is unit tested without a phone (LiveLookTest).
 */
enum class LiveLook(val key: String, val label: String, val line: String) {
    FULL(
        "full",
        "Full screen",
        "The face fills the screen, a glow at the bottom shows who is talking, and the " +
            "buttons are a few round ones with More for the rest.",
    ),
    CLASSIC(
        "classic",
        "Classic",
        "The face in its box with the panels stacked underneath, as Live looked before.",
    ),
    ;

    companion object {
        /** The owner picked full screen ("2A"), so it is what a phone starts with. */
        val DEFAULT = FULL

        /** A missing or unknown value (a newer app's, a damaged file) is the default. */
        fun parse(raw: String?): LiveLook = entries.firstOrNull { it.key == raw } ?: DEFAULT
    }
}

/**
 * The full-screen layout's rules, kept out of the Compose code so they can be
 * tested.
 */
object LiveFullScreen {

    /** The settings section's heading for [LiveLook]. */
    const val TITLE = "How Live looks"
    const val MORE = "More"
    const val LESS = "Less"
    /** The quick way back from inside Live, in the "More" panel. */
    const val USE_CLASSIC = "Use the classic layout"

    /** Who the bottom-edge glow is showing. */
    enum class Talker { NOBODY, OWNER, ATLAS }

    /**
     * Below this a level is room noise, and the glow stays dark. The
     * microphone level and the speaker level are both 0..1.
     */
    const val QUIET = 0.04f

    /**
     * Atlas speaking wins over the microphone: while Atlas talks, the
     * microphone also hears Atlas's own voice through the speaker, and the
     * glow must not claim the owner is talking.
     */
    fun talker(mic: Float, speech: Float?): Talker = when {
        speech != null && speech > QUIET -> Talker.ATLAS
        mic > QUIET -> Talker.OWNER
        else -> Talker.NOBODY
    }

    /**
     * How strong the glow is, 0..[MAX_GLOW]: a little light the moment
     * someone talks, more the louder they are. Never fully opaque, so the
     * captions above it stay readable.
     */
    fun glow(mic: Float, speech: Float?): Float {
        val level = when (talker(mic, speech)) {
            Talker.ATLAS -> speech ?: 0f
            Talker.OWNER -> mic
            Talker.NOBODY -> return 0f
        }
        return (0.25f + level.coerceIn(0f, 1f) * 0.6f).coerceAtMost(MAX_GLOW)
    }

    const val MAX_GLOW = 0.7f
}
