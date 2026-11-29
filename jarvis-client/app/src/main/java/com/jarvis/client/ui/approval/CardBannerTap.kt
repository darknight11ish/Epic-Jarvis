package com.jarvis.client.ui.approval

/**
 * What a tap on the waiting-card banner may mean - and there is exactly one
 * answer: open that card. It is a sealed type with ONE case on purpose.
 *
 * WHY THIS TYPE EXISTS (DEF-113, measured on the owner's phone 2026-11-28).
 * The banner that says "Open the card →" is an OVERLAY: `MainActivity` draws
 * it on top of every screen but Home, and until this change its only tap
 * target was the little `Quiet` link at its bottom. The rest of the drawn band
 * - the "Needs your OK" kicker, the card's title, the "and N more waiting"
 * line - was inert, so a tap on it fell through to whatever the overlay was
 * covering (the screen underneath). That is the mechanism by which a tap that
 * looks like "open the card" can reach a control the tap never named, and it
 * is the whole reason the banner now claims its ENTIRE drawn band and the
 * action it can produce is this type rather than a callback.
 *
 * The rule the owner ruled on the same day: a banner/footer saying "Open the
 * card" MUST only open the card detail view; approving a `tier=ask` card must
 * take an explicit Approve inside the opened card (non-negotiable #4, the
 * never-auto-approve rule). A sealed type with no approve or deny case makes
 * that a compile-time fact: `CardWaitingLine`'s `when` over this type has ONE
 * branch and no `else`, so adding a decision to the banner would not compile
 * until somebody wrote the branch that does it - and that writer would have to
 * come here, to the comment that says not to.
 *
 * This file is arithmetic-free and Android-free, so the JVM suite
 * (`CardBannerTapTest`) holds the invariant without a device.
 */
sealed interface CardBannerAction {

    /** The card the banner names. The only field a banner tap can carry. */
    val cardId: String

    /** Open the card detail view for [cardId]. The banner's only outcome. */
    data class OpenCard(override val cardId: String) : CardBannerAction
}

object CardBannerTap {

    /**
     * The action for a tap anywhere on the banner: opening the card it names.
     *
     * There is deliberately no parameter and no branch that could make this a
     * decision. A caller that needs Approve or Deny is not a banner.
     */
    fun action(cardId: String): CardBannerAction =
        CardBannerAction.OpenCard(cardId)
}
