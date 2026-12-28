package com.jarvis.client.service

import com.jarvis.client.net.PendingItem

/**
 * What one approval notification may offer, decided as data so the JVM tests
 * can hold every branch without a phone.
 *
 * THE RULE SINCE 2026-12-13 (the owner's choice): every Approve opens the
 * card first. A notification offers **Review in Atlas** and, where refusing
 * without reading is safe, **Deny** - and nothing that approves. The words a
 * notification can show are the PC's `notice`, built from the action's NAME
 * and never from what the card would actually change (which file, which
 * address, which search), so a yes given in the shade is a yes to something
 * the owner has not seen. Review opens Atlas on that card; the card's own
 * Approve, with its own fingerprint and signed-approval path, is the only
 * place an approval is given on this phone.
 *
 * What this replaced: on 2026-11-02 the owner had asked for an Approve button
 * on the notification, and with App lock off a small read-only card (web
 * search, email read, file read) could be approved by the tap alone while
 * every other card's Approve opened the app and ran the fingerprint at once.
 * Both routes are gone. With App lock on - the default - the notification
 * already offered Review and Deny only; that is now what it offers in every
 * state, so App lock no longer changes the buttons, only the words. The
 * desktop has refused a notification Approve all along.
 *
 * It also answers the lifecycle half: [cleared] names the approval ids whose
 * notification must go because `/api/pending` no longer carries the card.
 *
 * The notification text itself is NOT chosen here. [ApprovalNotifier.textFor]
 * decides it, from the desktop's `notice` and nothing composed on the phone;
 * this file only decides which buttons may sit under it.
 */
object ApprovalNotificationPolicy {

    /**
     * The lock screen's version of an approval notification. Redacted by
     * construction - no card title, no summary, no action name - and the one
     * sentence the owner asked to see there.
     */
    const val PUBLIC_WORDS = "Atlas: 1 approval waiting"

    /**
     * One button a notification may carry. There is deliberately no approve
     * value: a button that is not in this list cannot be drawn, so no future
     * branch in the notifier can put an approve back by accident.
     */
    enum class Action {
        /** Refusing without reading is safe, so this may run from the shade. */
        DENY,

        /** Opens Atlas on this card and decides nothing. */
        REVIEW,
    }

    data class Plan(val actions: List<Action>) {
        fun offers(action: Action): Boolean = action in actions
    }

    /**
     * The buttons for [item]: Review always, then Deny unless the desktop
     * said refusing without reading is not safe for this one.
     *
     * Nothing about App lock, the length of the words, the card's size or the
     * owner's check setting changes this any more - all of those used to
     * decide which Approve to draw, and there is no Approve to draw.
     */
    fun plan(item: PendingItem): Plan = Plan(
        buildList {
            add(Action.REVIEW)
            // `notice.deny_ok == false` is the desktop saying refusing without
            // reading is not safe for this one. Absent notice (an older PC)
            // keeps today's Deny.
            if (item.notice?.denyOk != false) add(Action.DENY)
        },
    )

    /**
     * The approval ids whose notifications must be cancelled because the
     * phone's live queue no longer carries them.
     *
     * `Assigned` is the notifier's own id map; an id that is gone from
     * [pending] has been answered on either app or has expired, and a
     * notification that outlives its card is a trap: its buttons point at a
     * decision nothing can deliver.
     */
    fun cleared(assigned: Collection<String>, pending: Collection<PendingItem>): Set<String> {
        val live = pending.mapTo(HashSet()) { it.id }
        return assigned.filterTo(LinkedHashSet()) { it !in live }
    }

    /**
     * Whether a card's notification has to be posted (again): it is new, or
     * what it says or how it arrives changed since [last] was posted.
     *
     * An unchanged card is left alone. `setOnlyAlertOnce` only stays quiet
     * while the notification is still in the drawer, so re-posting one the
     * owner had swiped away or opened brought it back with a second sound.
     */
    fun needsPost(last: String?, now: String): Boolean = last != now

    /** Everything about one card's notification that a re-post would change. */
    fun mark(title: String, body: String, loud: Boolean, deny: Boolean, locked: Boolean): String =
        listOf(title, body, loud, deny, locked).joinToString("\u0001")

    /**
     * Whether the app should buzz by itself for newly arrived cards.
     *
     * No, when one of them posts on the loud channel and that channel vibrates:
     * the notification already buzzes, and doing both was a double buzz.
     *
     * @param newInterrupts `shouldInterrupt` for each card that just arrived.
     */
    fun arrivalNeedsHaptic(newInterrupts: List<Boolean>, loudChannelVibrates: Boolean): Boolean =
        newInterrupts.isNotEmpty() && !(loudChannelVibrates && newInterrupts.any { it })
}
