package com.jarvis.client.screenshots

import java.security.MessageDigest

/**
 * Passwords, keys and card numbers are hidden before a screenshot's words are
 * kept, the same promise the PC's reader makes (jarvis_secrets).
 */
object ScreenshotSecrets {
    const val HIDDEN = "[hidden]"

    private val KEYS = listOf(
        Regex("""-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z0-9 ]*PRIVATE KEY-----|$)"""),
        Regex("""\b(sk|rk)-[A-Za-z0-9_-]{16,}"""),
        Regex("""\bgh[pousr]_[A-Za-z0-9]{20,}"""),
        Regex("""\bgithub_pat_[A-Za-z0-9_]{20,}"""),
        Regex("""\b(AKIA|ASIA)[0-9A-Z]{16}\b"""),
        Regex("""\bAIza[0-9A-Za-z_-]{30,}"""),
        Regex("""\bxox[abprs]-[A-Za-z0-9-]{10,}"""),
        Regex("""\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"""),
    )
    private val PASSWORD = Regex(
        """(?i)\b(password|passcode|passphrase|pwd|secret|recovery (?:code|phrase))\b(\s*[:=]\s*|\s+is\s+)\S+""",
    )
    /** A password label alone on its line: the next line is hidden too. */
    private val PASSWORD_ALONE = Regex("""(?i)^\s*(password|passcode|pwd)\s*:?\s*$""")
    private val DIGITS = Regex("""\d(?:[ -]?\d){12,18}""")

    private fun luhn(digits: String): Boolean {
        var sum = 0
        var double = false
        for (i in digits.indices.reversed()) {
            var d = digits[i] - '0'
            if (double) {
                d *= 2
                if (d > 9) d -= 9
            }
            sum += d
            double = !double
        }
        return sum % 10 == 0
    }

    fun hide(text: String): String {
        var out = text
        for (p in KEYS) out = p.replace(out, HIDDEN)
        out = PASSWORD.replace(out) { it.groupValues[1] + it.groupValues[2] + HIDDEN }
        out = DIGITS.replace(out) { m -> if (luhn(m.value.filter(Char::isDigit))) HIDDEN else m.value }
        val lines = out.split("\n").toMutableList()
        for (i in 0 until lines.size - 1) {
            if (PASSWORD_ALONE.matches(lines[i])) {
                val next = (i + 1 until lines.size).firstOrNull { lines[it].isNotBlank() } ?: continue
                lines[next] = HIDDEN
            }
        }
        return lines.joinToString("\n")
    }
}

/**
 * Screenshot words never reach the free cloud (2026-12-27). A run of six
 * words, or a short line holding a number, from any kept screenshot keeps the
 * question on the phone. The same rule as the PC's jarvis_screenshot_lock.
 */
class ScreenshotPrints(shots: List<Shot>) {

    private val prints = HashSet<String>()

    init {
        for (s in shots) {
            for (text in listOf(s.words, s.note)) add(text)
        }
    }

    private fun add(text: String) {
        val all = ScreenshotBook.tokens(text)
        for (i in 0..all.size - RUN) prints.add(print(all.subList(i, i + RUN)))
        for (line in text.lineSequence()) {
            val words = ScreenshotBook.tokens(line)
            if (words.size in SHORT until RUN && words.any { w -> w.any(Char::isDigit) }) prints.add(print(words))
        }
    }

    fun carries(text: String): Boolean {
        if (prints.isEmpty()) return false
        val words = ScreenshotBook.tokens(text)
        for (size in SHORT..RUN) {
            for (i in 0..words.size - size) {
                if (print(words.subList(i, i + size)) in prints) return true
            }
        }
        return false
    }

    private fun print(words: List<String>): String =
        MessageDigest.getInstance("SHA-256").digest(words.joinToString(" ").toByteArray())
            .take(8).joinToString("") { "%02x".format(it) }

    companion object {
        const val RUN = 6
        const val SHORT = 3
    }
}

/**
 * The owner's own words about this phone's screenshots, typed or said. A
 * question that names the PC or the computer is not the phone's.
 */
object ScreenshotCommand {

    sealed interface Asked {
        data class Search(val query: String) : Asked
        data class Show(val kind: Kind?) : Asked
        data object ReadNew : Asked
        data object Forget : Asked
        data object TurnOff : Asked
    }

    private val PC = Regex("""\b(pc|computer|desktop|laptop)\b""")
    private val SHOTS = """(?:my |the )?(?:phone(?:'s)? )?screen ?shots"""
    private val SEARCH = listOf(
        Regex("""^(?:search|look through|look in|check) $SHOTS for (.+)$"""),
        Regex("""^(?:find|show me|find me)(?: the| a| my)? (?:phone )?screen ?shots? (?:that says?|saying|with|about|of|for) (.+)$"""),
    )
    private val SHOW_KIND = Regex("""^(?:show|open)(?: me)? (?:my )?(receipt|code|date|place|link) screen ?shots$""")
    private val OPEN = Regex("""^(?:open|show(?: me)?) $SHOTS$""")
    private val READ = Regex("""^read (?:my )?(?:new )?(?:phone )?screen ?shots$""")
    private val FORGET = Regex("""^forget (?:my )?(?:phone )?screen ?shot words$""")
    private val OFF = Regex("""^(?:turn off|stop) (?:reading )?(?:my )?(?:phone )?screen ?shot(?: reading)?s?$""")

    fun parse(text: String?): Asked? {
        val said = text?.trim()?.lowercase()?.replace('\u2019', '\'')?.trimEnd('.', '?', '!')?.trim() ?: return null
        if ("screenshot" !in said && "screen shot" !in said) return null
        val clean = said.removePrefix("please ").removePrefix("atlas, ").removePrefix("atlas ")
        for (p in SEARCH) {
            p.find(clean)?.let { m ->
                val q = m.groupValues[1].trim()
                return if (q.isEmpty() || PC.containsMatchIn(clean.substringBefore(q))) null else Asked.Search(q)
            }
        }
        if (PC.containsMatchIn(clean)) return null
        SHOW_KIND.find(clean)?.let { m ->
            val kind = when (m.groupValues[1]) {
                "receipt" -> Kind.RECEIPT
                "code" -> Kind.CODE
                "date" -> Kind.EVENT
                "place" -> Kind.PLACE
                else -> Kind.LINK
            }
            return Asked.Show(kind)
        }
        return when {
            OPEN.matches(clean) -> Asked.Show(null)
            READ.matches(clean) -> Asked.ReadNew
            FORGET.matches(clean) -> Asked.Forget
            OFF.matches(clean) -> Asked.TurnOff
            else -> null
        }
    }
}
