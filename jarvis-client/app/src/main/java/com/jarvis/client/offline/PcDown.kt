package com.jarvis.client.offline

import com.jarvis.client.LinkState
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

/**
 * The strong "PC disconnected" warning (the owner's request, 2027-01-02): a
 * banner and a soft edge that stay until the PC is back, and a card with the
 * choices that opens each time the link drops. Only for a phone paired with a
 * PC. It changes nothing about what is allowed: acting is still blocked by the
 * stale gate (rule 4).
 */
object PcDown {
    /** A drop shorter than this says nothing, so a short blip never nags. */
    const val WAIT_MS = 10_000L

    /**
     * Whether the link counts as down. Before the warning is up, only a link
     * that is not connected does. Once it is up, it stays until the link is
     * connected AND trusted again, so it does not blink while reconnecting.
     */
    fun isDown(shown: Boolean, link: LinkState, stale: Boolean): Boolean =
        link != LinkState.CONNECTED || (shown && stale)

    data class Now(
        /** When this drop began (wall clock), for "Since 16:04". */
        val since: Long = 0L,
        /** The banner and edge are up. */
        val shown: Boolean = false,
        /** The choices card is open. */
        val card: Boolean = false,
    )

    private val state = MutableStateFlow(Now())
    val now = state.asStateFlow()

    fun began(at: Long) = state.update { if (it.since == 0L) it.copy(since = at) else it }
    fun announce() = state.update { it.copy(shown = true, card = true) }
    fun back() { state.value = Now() }
    fun openCard() = state.update { if (it.shown) it.copy(card = true) else it }
    fun closeCard() = state.update { it.copy(card = false) }
}

/** Every sentence the warning shows. */
object PcDownWords {
    const val TITLE = "PC disconnected"
    const val TAP = "Tap to see your choices"
    fun since(time: String): String = "Since $time. $TAP"

    const val CARD_TITLE = "Atlas can't reach your PC"
    const val NO_REACH = "Can't reach your PC"
    const val WHY = "It may be off or asleep, or Tailscale or Meshnet may be off. Checks has the details."

    /**
     * One steady sentence while the PC cannot be reached. The stream's reason
     * changes from attempt to attempt ("can't find it by its name", "isn't
     * answering", "Offline"), which reads as several different problems. A PC
     * that answered and said no keeps its own words ([plain]).
     */
    fun steady(detail: String?, plain: String): String =
        if (answered(detail)) plain else NO_REACH

    /** What the card says under its title. */
    fun why(detail: String?, plain: String): String = if (answered(detail)) plain else WHY

    private fun answered(detail: String?): Boolean =
        detail == "Token refused" || detail == "This server has no event stream" ||
            detail?.startsWith("Server said ") == true
    const val KEEP_TITLE = "Keep my messages"
    const val KEEP_ON = "On. A typed message is kept on this phone for your PC. Incognito chats are not kept."
    const val KEEP_OFF = "Off. Turn it on to keep typed messages for your PC."
    const val KEEP_BUTTON = "Keep my messages"
    const val PHONE_TITLE = "Answer on this phone"
    const val PHONE_ON = "On. Type as usual for simple questions. No memory or files."
    const val PHONE_OFF = "Not set up. A small model on this phone can answer simple questions."
    const val PHONE_BUTTON = "Set it up"
    const val RETRY = "Try again"
    const val WAITS = "Waits for your PC: approvals, memory and files."
    const val CLOSE = "Close"

    const val SETTING_TITLE = "PC disconnected warning"
    const val SETTING_DETAIL = "Shows when this phone has not reached your PC for 10 seconds."
    const val EDGE_LABEL = "Coloured edge around the screen"
    const val BUZZ_LABEL = "Buzz when it drops"
}
