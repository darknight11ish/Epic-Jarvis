package com.jarvis.client.net

import java.security.MessageDigest

/**
 * The Reader's plain rules (docs/JARVIS-API.md 163.1 for the passage it sends): how a
 * text is cut into sentences, where the reading got to, and what a note or a question
 * carries. Pure: no Android, no network, so ReaderTextTest.kt can run it.
 */
object ReaderText {
    /** The longest text the Reader takes. Longer is said, never cut quietly. */
    const val MAX_CHARS = 200_000

    /** The longest piece asked of the voice at once. */
    const val PIECE_CHARS = 300

    /** How many places are remembered. */
    const val PLACES = 20

    /** Sentences either side of the current one that travel with a question. */
    const val AROUND = 3

    const val TOO_LONG = "That text is longer than 200,000 characters, the most the Reader can take. " +
        "Paste a part of it instead."
    const val EMPTY = "There is nothing here to read yet."
    const val MONEY_REFUSED =
        "That looks like a bank, payment or PIN page, so Atlas is not reading it aloud."

    /** The same guess as the PC's (`jarvis_screen._MONEY_PAGE`), for screen words only. */
    private val MONEY = Regex(
        "\\b(?:bank|banking|paypal|venmo|revolut|credit card|debit card|card number|cvv|cvc|sort code|" +
            "routing number|account number|account balance|available balance|iban|checkout|" +
            "payment method|passcode)\\b",
        RegexOption.IGNORE_CASE,
    )
    private val PIN = Regex("\\bPIN\\b")

    fun looksMoneyOrPin(words: String): Boolean = MONEY.containsMatchIn(words) || PIN.containsMatchIn(words)

    /** One piece: where it is in the text, and whether it starts a new paragraph. */
    data class Piece(val start: Int, val end: Int, val text: String, val newParagraph: Boolean)

    private val SHORT_FORM =
        Regex("\\b(?:Mr|Mrs|Ms|Dr|St|Jr|Sr|vs|Capt|Prof|Mt|Lt|Col|Gen|Sgt|Rev|Fr|Gov)\\.$")

    private val STOPS = charArrayOf('.', '!', '?', '\u2026')
    private val CLOSERS = charArrayOf('"', '\'', ')', ']', '\u201d', '\u2019')

    /** The text as sentences, in order. A stop only ends one when a space or the line's end follows. */
    fun split(text: String): List<Piece> {
        val out = ArrayList<Piece>()
        var lineStart = 0
        var newParagraph = false
        while (lineStart <= text.length) {
            val nl = text.indexOf('\n', lineStart).let { if (it < 0) text.length else it }
            val spans = sentences(text, lineStart, nl)
            if (spans.isEmpty()) {
                newParagraph = true
            } else {
                var first = true
                for ((a, b) in spans) {
                    for ((x, y) in cut(text, a, b)) {
                        out.add(Piece(x, y, text.substring(x, y), first && (newParagraph || out.isEmpty())))
                        first = false
                    }
                }
                newParagraph = false
            }
            lineStart = nl + 1
        }
        return out
    }

    private fun sentences(text: String, from: Int, to: Int): List<Pair<Int, Int>> {
        val out = ArrayList<Pair<Int, Int>>()
        var start = from
        var i = from
        fun add(a: Int, b: Int) {
            var x = a
            var y = b
            while (x < y && text[x].isWhitespace()) x++
            while (y > x && text[y - 1].isWhitespace()) y--
            if (y <= x) return
            val prev = out.lastOrNull()
            val joins = prev != null && y - prev.first <= PIECE_CHARS && (
                SHORT_FORM.containsMatchIn(text.substring(prev.first, prev.second)) ||
                    (text[prev.second - 1] == '.' && text[x].isLowerCase()) ||
                    text.substring(x, y).none { it.isLetterOrDigit() }
                )
            if (joins) out[out.size - 1] = prev!!.first to y else out.add(x to y)
        }
        while (i < to) {
            if (text[i] in STOPS) {
                var j = i + 1
                while (j < to && (text[j] in STOPS || text[j] in CLOSERS)) j++
                if (j >= to || text[j].isWhitespace()) {
                    add(start, j)
                    start = j
                }
                i = j
            } else {
                i++
            }
        }
        add(start, to)
        return out.filter { (a, b) -> text.substring(a, b).any { it.isLetterOrDigit() } }
    }

    private fun cut(text: String, a: Int, b: Int): List<Pair<Int, Int>> {
        val out = ArrayList<Pair<Int, Int>>()
        var x = a
        while (b - x > PIECE_CHARS) {
            val space = text.lastIndexOf(' ', x + PIECE_CHARS)
            val at = if (space > x + PIECE_CHARS / 2) space else x + PIECE_CHARS
            out.add(x to at)
            x = at
            while (x < b && text[x].isWhitespace()) x++
        }
        if (x < b) out.add(x to b)
        return out
    }

    /** The key a place is kept under: a hash, so the words themselves are never stored. */
    fun key(text: String): String = MessageDigest.getInstance("SHA-256")
        .digest(text.toByteArray(Charsets.UTF_8))
        .take(16).joinToString("") { "%02x".format(it) }

    /** "key:index" pairs, newest last, as one stored string. */
    fun places(stored: String?): LinkedHashMap<String, Int> {
        val out = LinkedHashMap<String, Int>()
        stored.orEmpty().split(',').forEach { pair ->
            val parts = pair.split(':')
            val index = parts.getOrNull(1)?.toIntOrNull()
            if (parts.size == 2 && parts[0].isNotEmpty() && index != null && index >= 0) out[parts[0]] = index
        }
        return out
    }

    /** [stored] with [key] at [index], keeping the newest [PLACES]. Index 0 forgets the place. */
    fun remember(stored: String?, key: String, index: Int): String {
        val map = places(stored)
        map.remove(key)
        if (index > 0) map[key] = index
        while (map.size > PLACES) map.remove(map.keys.first())
        return map.entries.joinToString(",") { "${it.key}:${it.value}" }
    }

    /** What a note files: the sentence in quotes, then the owner's own words if any. */
    fun noteText(sentence: String, words: String): String {
        val quoted = "\u201c" + sentence.trim() + "\u201d"
        val mine = words.trim()
        return if (mine.isEmpty()) quoted else "$quoted\n\n$mine"
    }

    /** The passage that travels with a question: the sentence and [AROUND] either side. */
    fun passage(pieces: List<Piece>, index: Int): String {
        if (index !in pieces.indices) return ""
        val from = maxOf(0, index - AROUND)
        val to = minOf(pieces.size, index + AROUND + 1)
        return pieces.subList(from, to).joinToString(" ") { it.text }
    }
}
