package com.jarvis.client.assistant

/**
 * When the small panel ([AssistPanelActivity]) may show. Whether the owner
 * chose it is voice/WaysIn.kt's. Pure, so `AssistPanelRulesTest` runs it on a
 * plain JVM.
 */
object AssistPanelRules {

    /**
     * The panel, or the app. The app is used whenever anything has to happen
     * first: pairing, App lock, or unlocking the phone. The panel never shows
     * over the lock screen.
     */
    fun usePanel(paired: Boolean, appWouldLock: Boolean, phoneLocked: Boolean): Boolean =
        paired && !appWouldLock && !phoneLocked
}
