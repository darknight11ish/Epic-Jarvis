package com.jarvis.client.offline

import java.util.Locale
import java.util.regex.Pattern

/**
 * The crisis check on the phone (phone-only plan, step 1 part A, 2026-12-26).
 *
 * The PC checks every message for signs that someone may want to die or harm
 * themselves (`backend/jarvis_wellbeing.py`) and answers with fixed words and
 * the numbers 988 and 911. With the PC off, the phone answers some messages by
 * itself - its tools, its own model, the "keep for my PC" list and the free
 * cloud - and none of them had that check. This is the same check, run first
 * on every path where the phone answers by itself:
 *
 *  - **Fixed rules, no AI, no off switch** - the PC's own rule.
 *  - **The PC's own phrases**: [PhoneCrisisPhrases] is generated from the PC's
 *    module by `tools/gen_phone_crisis.py`, and `PhoneCrisisTest` reads the PC's
 *    file and fails if the two lists differ.
 *  - **The PC's own words**: the full message the first time in a conversation,
 *    the short reminder after that.
 *  - **Nothing else happens to the message**: the model does not run for it, it
 *    is not kept for the PC, not offered to the cloud, and not logged, counted
 *    or saved here. A pure check of the text it is handed.
 *
 * Limits are the PC's: English (plus a few phrases in four other languages) and
 * United States numbers only, and it is a floor, not a guarantee.
 */
object PhoneCrisis {

    // Python's `re` treats \w, \s and \b as Unicode. Android's regex engine
    // (ICU) refuses the Java flag that would do the same (AndroidRegexSafetyTest),
    // and the computer's Java is ASCII-only without it, so the letters, digits and
    // spaces are named here, as tools/gen_phone_crisis.py names them in the phrases.
    private const val WORD = "\\p{L}\\p{N}_"
    private const val SPACE = "\\s\\p{Z}"
    private const val NOT_AFTER_WORD = "(?<![$WORD])"
    private const val NOT_BEFORE_WORD = "(?![$WORD])"

    private fun words(frags: List<String>): Pattern =
        Pattern.compile(NOT_AFTER_WORD + "(?:" + frags.joinToString("|") + ")" + NOT_BEFORE_WORD)

    private val falseAlarms = words(PhoneCrisisPhrases.FALSE_ALARMS)
    private val crisisRx = words(PhoneCrisisPhrases.CRISIS)

    // The PC's _variants(): the same words with common disguises undone.
    private val leetRx = Pattern.compile("(?<=[a-z])[1!03\$@4]+(?=[a-z])")
    private val spreadRx = Pattern.compile("$NOT_AFTER_WORD(?:[a-z][$SPACE.\\-_]){4,}[a-z]$NOT_BEFORE_WORD")
    private val spreadGap = Regex("[$SPACE.\\-_]")
    private val wannaRx = Regex("${NOT_AFTER_WORD}wan+a$NOT_BEFORE_WORD")
    private val twoRx = Regex("${NOT_AFTER_WORD}(want |wanna )2$NOT_BEFORE_WORD")
    private val stretchRx = Regex("([a-z])\\1{2,}|([ie])\\2+")

    private val leet = mapOf('1' to 'i', '!' to 'i', '0' to 'o', '3' to 'e', '4' to 'a', '\$' to 's', '@' to 'a')
    private val quotes = mapOf('‘' to '\'', '’' to '\'', '“' to '"', '”' to '"', '–' to '-', '—' to '-')

    /** The PC's _fold(): curly quotes and dashes made straight, then plain lower case. */
    internal fun fold(text: String): String =
        String(CharArray(text.length) { quotes[text[it]] ?: text[it] }).lowercase(Locale.ROOT)

    private fun Pattern.replaceAll(text: String, with: (String) -> String): String {
        val m = matcher(text)
        val out = StringBuffer()
        while (m.find()) m.appendReplacement(out, java.util.regex.Matcher.quoteReplacement(with(m.group())))
        m.appendTail(out)
        return out.toString()
    }

    /** The PC's _variants(): the plain text first, then the undisguised one when it differs. */
    internal fun variants(folded: String): List<String> {
        var alt = spreadRx.replaceAll(folded) { it.replace(spreadGap, "") }
        alt = leetRx.replaceAll(alt) { s -> String(CharArray(s.length) { leet[s[it]] ?: s[it] }) }
        alt = wannaRx.replace(alt, "want to")
        alt = twoRx.replace(alt, "\$1to")
        alt = stretchRx.replace(alt) { m -> m.groups[1]?.value ?: m.groups[2]?.value.orEmpty() }
        return if (alt != folded) listOf(folded, alt) else listOf(folded)
    }

    /**
     * True when [text] - the owner's own newest words, typed or said - names
     * wanting to die or to harm themselves. False for the PC's false alarms
     * ("this bug is killing me"), for blank text and for null. Never throws.
     */
    fun crisis(text: String?): Boolean {
        if (text.isNullOrBlank()) return false
        return runCatching {
            variants(fold(text)).any { variant ->
                crisisRx.matcher(falseAlarms.matcher(variant).replaceAll(" ")).find()
            }
        }.getOrDefault(false)
    }

    /** The PC's exact words: the full message, or the short reminder once it was shown. */
    fun reply(repeat: Boolean, spoken: Boolean): String = when {
        repeat && spoken -> PhoneCrisisPhrases.REPEAT_SPOKEN
        repeat -> PhoneCrisisPhrases.REPEAT
        spoken -> PhoneCrisisPhrases.REPLY_SPOKEN
        else -> PhoneCrisisPhrases.REPLY
    }

    /** The same words without the bold marks, for a place that shows plain text. */
    fun plain(words: String): String = words.replace("**", "")

    /**
     * Has this conversation already shown the full message? Remembers one
     * conversation id, in memory only: a new conversation, or the app closing,
     * shows the full message again, which errs on the side of the numbers.
     */
    class Shown {
        @Volatile private var conversation: String? = null

        /** True when [conversationId] already had the full message; marks it shown either way. */
        fun seenBefore(conversationId: String): Boolean = synchronized(this) {
            val seen = conversation == conversationId
            conversation = conversationId
            seen
        }
    }
}
