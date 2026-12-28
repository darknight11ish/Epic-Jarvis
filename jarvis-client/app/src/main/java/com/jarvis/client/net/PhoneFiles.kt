package com.jarvis.client.net

/**
 * "Send a file to my PC", typed on the phone (the owner, 2026-12-28).
 *
 * The PC cannot look through this phone, so the phone answers this sentence
 * itself, like hands-free: nothing is sent to the PC or a model. It searches
 * only the one phone folder the owner gave it, by file NAME, and the chosen
 * file goes through the ordinary upload, with its card on the PC.
 *
 * Pure on purpose, so it is unit-tested without a device.
 */
object PhoneFiles {

    /** `query` is empty when no file was named. */
    data class Ask(val query: String)

    private const val PC = "(?:my |the )?(?:pc|computer|desktop|laptop)"
    private val PLAIN = Regex(
        "^(?:please |can you |could you )?send (?:me )?(?:a|the) file(?: from (?:my |this )?phone)? to $PC$",
    )
    private val NAMED = Regex(
        "^(?:please |can you |could you )?send (?:my |the )?(.+?)( from (?:my |this )?phone)? to $PC$",
    )
    private val NOT_A_FILE = setOf(
        "this", "that", "it", "a message", "a note", "a text", "an email", "a link",
    )
    private val PICTURE = Regex(".*\\b(pictures?|photos?|screenshots?|images?)$")

    fun command(text: String): Ask? {
        val said = text.trim().lowercase().trimEnd('.', '!', '?', ' ').replace(Regex("\\s+"), " ")
        if (PLAIN.matches(said)) return Ask("")
        val m = NAMED.matchEntire(said) ?: return null
        var q = m.groupValues[1].trim()
        val fromPhone = m.groupValues[2].isNotEmpty()
        val saidFile = q.startsWith("file ") || q.endsWith(" file")
        q = q.removePrefix("file ").removeSuffix(" file").trim()
        if (q.isEmpty() || q in NOT_A_FILE) return null
        // "send this photo to my pc" is the picture's own door.
        if (q.startsWith("this ") || q.startsWith("that ") || PICTURE.matches(q)) return null
        // With neither "file", "from my phone" nor a file ending, it is a
        // sentence for Atlas ("send the meeting notes to my pc").
        if (!fromPhone && !saidFile && !Regex("\\.\\w{1,10}$").containsMatchIn(q)) return null
        return Ask(q)
    }

    /** Every word of `query` is in the name (or the folders above it). */
    fun matches(path: String, query: String): Boolean {
        val low = path.lowercase()
        val words = query.lowercase().split(' ').filter { it.isNotBlank() }
        return words.isNotEmpty() && words.all { it in low }
    }
}
