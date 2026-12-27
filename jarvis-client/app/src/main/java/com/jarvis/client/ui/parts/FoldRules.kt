package com.jarvis.client.ui.parts

/**
 * Which explanations fold to three lines ([FoldText], 2026-12-27). The PC's
 * `long-text.js` follows the same rule.
 */
object FoldRules {
    /** A phone line holds about 40 letters, so this is five lines or more. */
    const val LIMIT = 200

    /** Words about losing something or paying for it are always shown whole. */
    private val KEEP = Regex(
        "cannot be undone|can't be undone|permanent|\\bdelet|\\berase|costs? money|" +
            "charge[ds]?\\b|\\bwarning",
        RegexOption.IGNORE_CASE,
    )

    fun shouldFold(text: String): Boolean = text.length > LIMIT && !KEEP.containsMatchIn(text)
}
