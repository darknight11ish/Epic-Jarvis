package com.jarvis.client.ui.screens

/**
 * Simple Home (2026-12-26, the owner's pick "Tidy plus Simple Home"): a switch
 * that leaves Home with only Atlas's face, the chat and the typing box. Off by
 * default. It is changed in Appearance, from the More menu, or by asking Atlas
 * in chat or Live ("turn on simple home"; the `simple_home` app setting,
 * backend/jarvis_settings_registry.py).
 *
 * It hides only dressing, never safety, the same rule "Chat only" follows:
 * - Stays: the status line (whether Atlas is connected, rule 4), the Lockdown,
 *   trusted-mode and approvals-off lines, the watching signs, Live's on-air
 *   strip, every approval card, and the row of safety chips above the box
 *   (Stop and Approvals), because a safety control is never behind a menu.
 * - Goes: the tabs row (one tap on the status line still opens it), the update
 *   and keep-alive lines, the web job strip, the preset and task progress
 *   lines, and the Cards button above the box. The cards move into More.
 *
 * Pure, no Android: [SimpleHomeTest].
 */
internal object SimpleHome {
    const val TITLE = "Simple Home"
    const val CAPTION = "Shows only Atlas's face, the chat and the typing box. Approval cards, " +
        "Stop and the safety signs stay. Your Home cards move into More. You can also ask " +
        "Atlas to turn Simple Home on or off."

    /** The More menu row that turns it off again, shown only while it is on. */
    const val MORE_OFF = "Show the full Home screen"
    const val MORE_OFF_DETAIL = "Turns Simple Home off. Appearance has the same switch."

    /** The More menu row that opens the Home cards while the Cards button is hidden. */
    const val MORE_CARDS_DETAIL = "Your Home cards, which Simple Home keeps here."

    /**
     * Whether Home hides its dressing: "Chat only" for this visit, or Simple
     * Home for good. The face is the one thing Simple Home keeps that "Chat
     * only" drops, so the face's own test stays on [chatOnly] alone.
     */
    fun lean(chatOnly: Boolean, simpleHome: Boolean): Boolean = chatOnly || simpleHome

    /** The tabs row stays pinned open only on a full Home. */
    fun navPinned(navAlwaysShown: Boolean, shortScreen: Boolean, simpleHome: Boolean): Boolean =
        navAlwaysShown && !shortScreen && !simpleHome
}
