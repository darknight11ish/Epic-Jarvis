package com.jarvis.client.net

/**
 * How the app fits itself to the screen it is on. Pure numbers in dp, so the
 * rules can be tested without a phone.
 */
object ScreenFit {

    /** Below this window height (landscape, split screen) Home has no room for the face. */
    const val SHORT_DP = 480

    /** The widest a screen's content gets; a tablet or a turned phone centres it. */
    const val CONTENT_MAX_DP = 720

    /** Below this much room the face would be an unreadable smudge, so it is not drawn. */
    const val FACE_MIN_DP = 56

    fun isShort(heightDp: Int): Boolean = heightDp in 1 until SHORT_DP

    /**
     * Whether the "where are my old chats" and "pick up" lines are shown: not
     * while an approval card waits or on a short screen, where they would take
     * the room the card needs.
     */
    fun showStarterLines(waitingCards: Int, heightDp: Int): Boolean =
        waitingCards == 0 && !isShort(heightDp)
}
