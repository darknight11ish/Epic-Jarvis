package com.jarvis.client.assistant

/**
 * When the assistant gesture opens the small panel ([AssistPanelActivity])
 * instead of the whole app. Pure, so `AssistPanelRulesTest` runs it on a
 * plain JVM.
 */
object AssistPanelRules {

    /**
     * The panel, or the app as before. The app is used whenever anything has
     * to happen first: pairing, App lock, or unlocking the phone. The panel
     * never shows over the lock screen.
     */
    fun usePanel(on: Boolean, paired: Boolean, appWouldLock: Boolean, phoneLocked: Boolean): Boolean =
        on && paired && !appWouldLock && !phoneLocked

    /**
     * Start listening as the panel opens. Never when another app asked for the
     * assistant: only the owner's own gesture may open the microphone.
     */
    fun listenAtOnce(on: Boolean, askedByApp: Boolean): Boolean = on && !askedByApp
}
