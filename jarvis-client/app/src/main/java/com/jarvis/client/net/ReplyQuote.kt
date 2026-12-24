package com.jarvis.client.net

/**
 * "Reply to one part": the parts an answer can be split into, and the quote
 * that goes into the box. The quote is Atlas's words, so the box counts as
 * pasted (never learned from as the owner's own words).
 */
object ReplyQuote {
    const val BUTTON = "Reply to part"
    const val PICK = "Which part?"

    /** The answer's paragraphs; a list or block with no blank line stays one. */
    fun parts(answer: String): List<String> =
        answer.split(Regex("\\n\\s*\\n")).map { it.trim() }.filter { it.isNotEmpty() }

    /** The box's new words: the quote, a blank line, then what was already typed. */
    fun draft(part: String, typed: String): String =
        part.trim().lines().joinToString("\n") { "> $it" } + "\n\n" + typed
}
