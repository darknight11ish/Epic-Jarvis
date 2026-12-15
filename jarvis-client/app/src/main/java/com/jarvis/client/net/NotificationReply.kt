package com.jarvis.client.net

/**
 * Reply to Atlas from a notification (2026-12-12): the "Reply" box on a
 * finished job's notice ([com.jarvis.client.service.ScheduleNotifier.postJobDone]).
 * What the owner types there goes to Atlas as a new chat message, the same as
 * typing it in the app.
 *
 * THE RULES, all here so a plain JVM test can hold them (`NotificationReplyTest`):
 * - It is offered only when the notice itself is not hidden - no App lock, no
 *   "Hide memory lists and chat history", and a secure screen lock - and the
 *   button needs the phone unlocked before it runs (Android's
 *   `setAuthenticationRequired`). A reply that still arrives while the phone
 *   or the app is locked is refused with [LOCKED], and nothing is sent.
 * - It is a chat message, never an answer to a card: nothing here approves,
 *   denies or starts anything. Atlas reads it like any typed message, so
 *   anything it leads to still asks on its own approval card.
 * - The notice's title goes along as its own message, tagged "shared"
 *   ([context]), so Atlas knows what the reply is about while auto-learning
 *   never treats the app's words as the owner's. The notice never carried the
 *   job's result, and neither does this.
 * - The owner's words are tagged "typed" - or "pasted" when more than
 *   [Provenance.PASTE_CHARS] arrive at once, because a notification's box
 *   cannot tell a paste from typing, and the careful direction only costs a
 *   fact Atlas does not learn ([provenance]).
 * - Atlas's answer is NOT put on the notification: answers stay in the app,
 *   like every other notice this app posts. The notice changes to say what
 *   happened ([SENT], [OFFLINE], [FAILED], [LOCKED]).
 */
object NotificationReply {
    /** The key Android files the typed words under. */
    const val RESULT_KEY = "com.jarvis.client.reply.TEXT"

    /** The button's label, and the hint inside the box. */
    const val LABEL = "Reply"
    const val HINT = "Message Atlas"

    /** The longest reply sent; the rest is cut, the same cap as a queued follow-up. */
    const val MAX_CHARS = FollowUpQueue.MAX_CHARS

    const val SENT = "Sent to Atlas. Its answer is in the app."
    const val QUEUED = "Atlas is still answering something else. Your reply waits its turn in the app."
    const val OFFLINE = "Atlas on your PC can't be reached right now, so your reply was not sent."
    const val FAILED = "Your reply reached Atlas, but no answer came back. Open the app to see why."
    const val LOCKED = "Unlock your phone and Atlas first. Your reply was not sent."
    const val EMPTY = "Nothing was typed, so nothing was sent."

    /** The owner's words, trimmed and capped; null when there is nothing to send. */
    fun clean(raw: CharSequence?): String? {
        val words = raw?.toString()?.trim().orEmpty()
        if (words.isEmpty()) return null
        return if (words.length > MAX_CHARS) words.take(MAX_CHARS).trimEnd() else words
    }

    /** "typed", or "pasted" when the reply is long enough that it may have been pasted. */
    fun provenance(words: String): String =
        if (words.length > Provenance.PASTE_CHARS) Provenance.PASTED else Provenance.TYPED

    /**
     * What the reply is about, sent before it as its own "shared" message:
     * the notice's title only. Null when there is no title, and then the
     * reply goes alone.
     */
    fun context(title: String?): String? {
        val t = title?.trim().orEmpty()
        if (t.isEmpty()) return null
        return "(The owner is replying to this Atlas notification: \"${t.take(120)}\")"
    }

    /** Whether the Reply box may be shown on a notice right now. */
    fun offered(notificationsHidden: Boolean): Boolean = !notificationsHidden

    /** Whether a reply that arrived may be sent now; false keeps it on the phone, unsent. */
    fun sendable(phoneLocked: Boolean, appLocked: Boolean, notificationsHidden: Boolean): Boolean =
        !phoneLocked && !appLocked && !notificationsHidden
}
