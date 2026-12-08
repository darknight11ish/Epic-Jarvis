package com.jarvis.client.localai

/**
 * The button offered under "Your PC isn't answering" (the owner's choice of
 * 2026-12-08 on how the offline fallback should work): a way into the Local AI
 * screen, and nothing more.
 *
 * It is an OFFER, never a substitution. Nothing is answered on this phone by
 * itself, no question is carried across, and the Local AI chat stays the
 * separate chat it is (no link to the PC, no memory, files or tools, and it
 * says so on its own screen). It appears only when the PC cannot be reached
 * and the owner has already turned Local AI on; it never turns the switch on,
 * loads a model or starts the engine - the Load tap on that screen still does.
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
