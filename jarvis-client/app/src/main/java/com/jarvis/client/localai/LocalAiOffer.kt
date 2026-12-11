package com.jarvis.client.localai

/**
 * The button offered under "Your PC isn't answering" (the owner's choice of
 * 2026-12-08 on how the offline fallback should work): a way into the Local AI
 * screen, and nothing more.
 *
 * Since 2026-12-09 the typed chat also answers on this phone by itself in that
 * situation ([PhoneFallback], the owner's choice of "Answer on the phone
 * automatically"); this button is still the way into the full Local AI screen.
 * It appears only when the PC cannot be reached and the owner has already
 * turned Local AI on; it never turns the switch on. The Local AI chat stays the
 * separate chat it is (no link to the PC, no memory, files or tools).
 */
object LocalAiOffer {
    const val BUTTON = "Use the model on this phone instead"

    const val LINE =
        "A separate chat that runs on this phone only. It cannot see your memory, files or " +
            "tools, and it is not Atlas on your PC."

    /**
     * The failure kinds ([com.jarvis.client.net.PlainErrors.KINDS]) where the
     * PC cannot be reached at all. Anything else (a wrong token, an old PC, a
     * model problem) is not an offline PC and offers nothing.
     */
    private val PC_UNREACHABLE = setOf(
        "pc_unreachable",
        "jarvis_not_running",
        "name_not_found",
        "device_offline",
        "connection_dropped",
    )

    /** Whether to show the button: an unreachable PC AND Local AI already switched on. */
    fun shows(kind: String?, localAiOn: Boolean): Boolean =
        localAiOn && kind != null && kind in PC_UNREACHABLE
}
