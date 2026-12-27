package com.jarvis.client.net

/**
 * "Search the play store for bird songs": opens Google Play's own search on
 * this phone (the app finder, 2026-12-26 - Google Play has no search other
 * programs may use). Only opens the search page; nothing is installed or
 * bought, and only the owner's own typed or spoken words reach it.
 *
 * Pure, so `PlayStoreSearchTest` holds it on the JVM.
 */
object PlayStoreSearch {

    private val SEARCH = Regex(
        "(?:(?:hey |ok |okay )?atlas[, ]+)?(?:please |can you |could you )?" +
            "(?:(?:search|look) (?:on |in )?(?:the |google )?play(?: store)? for (.+)" +
            "|open (?:the )?(?:google )?play(?: store)? and search for (.+)" +
            "|(?:find|look for) (.+?) (?:on|in) (?:the |google )?play store)",
        RegexOption.IGNORE_CASE,
    )

    /** The words to search Google Play for, or null for any other sentence. */
    fun parse(text: String?): String? {
        val said = text.orEmpty().trim().replace(Regex("\\s+"), " ").trimEnd('.', '!', '?', ' ')
        val m = SEARCH.matchEntire(said) ?: return null
        return m.groupValues.drop(1).firstOrNull { it.isNotBlank() }?.trim()?.take(200)
    }

    fun marketUri(words: String): String = "market://search?c=apps&q=" + encode(words)

    fun webUri(words: String): String = "https://play.google.com/store/search?c=apps&q=" + encode(words)

    private fun encode(words: String): String =
        java.net.URLEncoder.encode(words, "UTF-8").replace("+", "%20")

    fun opening(words: String): String = "Opening Google Play's search for \"$words\"."

    const val FAILED = "I couldn't open Google Play on this phone."
}
