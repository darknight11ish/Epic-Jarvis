package com.jarvis.client.net

/**
 * The floating "Atlas needs you" card (2026-12-19, the owner, of the floating
 * "Claude needs you" card in Claude Duet: "I like this mini screen preview
 * that's interactive ... Can you integrate it into atlas for android and the
 * desktop app?").
 *
 * WHAT IT IS. An optional small card, OFF by default (Settings, Appearance,
 * "Floating needs-you card", or "turn on the floating card" by chat), that
 * floats in the bottom corner of every screen but Home while approval cards
 * wait. It previews one card at a time - its title, its short summary and the
 * PC's own longer words, which scroll inside the card - with arrows (or a
 * swipe) to step through the others, a count of how many wait, a close X, and
 * Answer, which opens that card on Home. A chip at the bottom names where the
 * card came from. With the setting on it takes the place of the "Open the
 * card" line, so a waiting card is never announced twice.
 *
 * IT DECIDES NOTHING. Answer only OPENS the card ([com.jarvis.client.ui.approval.CardBannerTap]'s
 * one action), exactly like the line it replaces; Approve and Deny stay on the
 * opened card. There is no Approve here on purpose.
 *
 * WHAT IT SHOWS. Only the words the PC builds from the action's name and its
 * own tables ([Notice.title], [Notice.summary], [Notice.body]) - never
 * `detail`, `prompt` or `raised.quote`, which can carry text somebody else
 * wrote. The source chip is [Raised.source], which is "named, never quoted".
 *
 * Pure, no Android: `NeedsYouCardTest`. The desktop's twin is
 * jarvis-desktop/src/needs-you-card.js, with the same words.
 */
object NeedsYouCard {
    const val KICKER = "Atlas needs you"
    const val ANSWER = "Answer"
    const val CLOSE = "Close"
    const val PREVIOUS = "Previous card"
    const val NEXT = "Next card"
    const val NO_WORDS = "Open it to read the whole card."
    const val FROM_PC = "From your PC"

    /** One card as the floating card previews it. */
    data class Item(val id: String, val title: String, val summary: String, val body: String, val source: String)

    /** The cards to preview, newest first: the one most likely just raised leads. */
    fun items(pending: List<PendingItem>): List<Item> = pending.asReversed().map { p ->
        val notice = p.notice
        val title = notice?.title?.trim().orEmpty().ifEmpty { p.title.trim() }
            .ifEmpty { CardWords.fallbackTitle(p.action) }
        val summary = notice?.summary?.trim().orEmpty()
        val body = notice?.body?.trim().orEmpty().takeIf { it != summary && it != title }.orEmpty()
        val source = p.raised?.source?.trim().orEmpty()
        Item(
            id = p.id,
            title = title,
            summary = summary,
            body = if (summary.isEmpty() && body.isEmpty()) NO_WORDS else body,
            source = if (source.isEmpty()) FROM_PC else "From $source",
        )
    }

    /**
     * Whether the card shows: the setting is on, the screen is not Home (Home
     * shows the cards themselves), something waits, and not every waiting
     * card was closed. A card that arrives after a close brings it back.
     */
    fun shown(enabled: Boolean, onHome: Boolean, items: List<Item>, closed: Set<String>): Boolean =
        enabled && !onHome && items.any { it.id !in closed }

    /** The cards still to show after a close. */
    fun open(items: List<Item>, closed: Set<String>): List<Item> = items.filter { it.id !in closed }

    /** "1 of 3". Empty for a single card. */
    fun position(index: Int, count: Int): String = if (count > 1) "${index + 1} of $count" else ""

    /** One step left or right, wrapping round, as the arrows and a swipe move. */
    fun step(index: Int, count: Int, by: Int): Int = if (count <= 0) 0 else Math.floorMod(index + by, count)

    /** The badge: the count, shown from two cards up, "9+" past nine. */
    fun badge(count: Int): String = when {
        count < 2 -> ""
        count > 9 -> "9+"
        else -> count.toString()
    }
}
