package com.jarvis.client.net

/**
 * "Save to a file": one opened chat as Markdown, the same file the desktop's
 * History writes (hud-history.js `transcriptMarkdown`, `exportFileName`).
 * Incognito chats are never in History, so there is nothing of theirs to save.
 */
object ChatFile {
    const val BUTTON = "Save to a file"
    const val WARNING = "The file is not encrypted: anyone who can open your Downloads folder can read it."
    const val SAVE = "Save"
    const val CANCEL = "Cancel"
    const val SAVED = "Saved to Downloads/Jarvis as "
    const val FAILED = "That chat could not be saved."

    private fun who(role: String): String = when (val r = role.trim().lowercase()) {
        "user" -> "You"
        "assistant" -> "Atlas"
        "" -> "Turn"
        else -> r.replaceFirstChar { it.uppercase() }
    }

    fun markdown(chat: ChatLog.Transcript): String {
        val turns = chat.turns
        val count = when (turns.size) {
            0 -> "This chat has no messages."
            1 -> "1 message."
            else -> "${turns.size} messages."
        }
        val out = mutableListOf(
            "# " + chat.title.trim().ifEmpty { "Untitled chat" },
            "",
            "_Exported from Atlas History on this phone. ${count}_",
        )
        if (turns.isNotEmpty()) {
            out += listOf("", "---")
            turns.filter { it.text.isNotEmpty() }
                .forEach { out += listOf("", "**${who(it.role)}:**", "", it.text) }
        }
        return out.joinToString("\n") + "\n"
    }

    /** The chat's title made safe for a file name, then its short id. */
    fun fileName(title: String, id: String): String {
        var stem = title.replace(Regex("[<>:\"/\\\\|?*\\u0000-\\u001f]"), "-")
            .replace(Regex("\\s+"), " ").trimStart('.', ' ').trimEnd('.', ' ')
        if (stem.length > 80) stem = stem.take(80).trimEnd('.', ' ')
        if (stem.isEmpty()) stem = "Chat"
        val short = id.filter { it.isLetterOrDigit() && it.code < 128 }.takeLast(8)
        return stem + (if (short.isEmpty()) "" else " ($short)") + ".md"
    }
}
