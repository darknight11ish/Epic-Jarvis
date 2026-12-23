package com.jarvis.client.ui.screens

/**
 * Home's one status line (the owner's choice of 2026-12-22): the warnings that
 * used to stack up show one at a time, the rest behind a tap.
 *
 * Only these six. Approval cards, "Stop everything", the watching signs, the
 * Live and web-job signs are never folded in here: they stay where they were.
 */
object HomeStatus {
    enum class Kind { NOTICE, LOCKDOWN, TRUSTED, APPROVALS_OFF, KEEP_ALIVE, UPDATE }

    /**
     * What there is to say, most important first. The notice leads because it
     * is the newest thing: often the answer to a tap the owner just made.
     * [chatOnly] drops the two lines that are about the app, not the chat.
     */
    fun order(
        notice: Boolean,
        lockdown: Boolean,
        approvalsOff: Boolean,
        keepAlive: Boolean,
        update: Boolean,
        chatOnly: Boolean,
        trusted: Boolean = false,
    ): List<Kind> = listOfNotNull(
        Kind.NOTICE.takeIf { notice },
        Kind.LOCKDOWN.takeIf { lockdown },
        Kind.TRUSTED.takeIf { trusted },
        Kind.APPROVALS_OFF.takeIf { approvalsOff },
        Kind.KEEP_ALIVE.takeIf { keepAlive && !chatOnly },
        Kind.UPDATE.takeIf { update && !chatOnly },
    )

    /** The button under the first line: "2 more", or "Show less". */
    fun more(count: Int, open: Boolean): String = if (open) "Show less" else "${count - 1} more"
}
