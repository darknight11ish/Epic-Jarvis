package com.jarvis.client.net

/**
 * A document or recording handed to Atlas by another app's Share menu
 * (2026-12-24). Nothing new crosses to the PC: the file is held under the chat
 * box by the same [AttachFile] path the "Attach a file" row uses, with the same
 * kinds and the same size cap, and it is sent only when the owner taps Send.
 *
 * The rules that are the share's own are here, pure, so a JVM test holds them.
 */
object SharedFile {

    /**
     * May this app open the address another app shared? Any app can send a
     * share, and name any address in it. Only a `content:` address served by
     * SOMEONE ELSE is opened: a `file:` address, or one of this app's own
     * providers, could point at Atlas's own private files and put one of them
     * under the chat box as if the owner had shared it.
     */
    fun mayOpen(scheme: String?, authority: String?, ownPackage: String): Boolean {
        if (scheme != "content") return false
        // "10@com.example.provider" is the same provider, with a user number.
        val host = authority?.substringAfterLast('@').orEmpty()
        if (host.isEmpty()) return false
        return host != ownPackage && !host.startsWith("$ownPackage.")
    }

    /** The address was not one [mayOpen] allows. */
    const val NOT_OPENED =
        "Atlas could not open what that app shared. Nothing was attached and nothing was sent."

    /** A file shared to "Talk about this in Live", which takes words only. */
    const val LIVE_TAKES_WORDS =
        "Live takes shared words, not files. Share the file to Atlas instead. Nothing was sent."

    /** A refusal from [AttachFile], for a share: it also says nothing left the phone. */
    fun refused(why: String): String = "$why Nothing was sent."
}
