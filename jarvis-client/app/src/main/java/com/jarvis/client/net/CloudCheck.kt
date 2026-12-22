package com.jarvis.client.net

/**
 * The local answer check and the "what leaves" words, for the phone
 * (2026-12-11, the owner's choices: "local self-check first" and "show the
 * exact words before every cloud send").
 *
 * A word-for-word port of `backend/jarvis_cloud_check.py`'s `answer_verdict`
 * and `NOT_SENT`. The desktop has the same port (`jarvis-desktop/src/cloud-check.js`).
 * All three are held to ONE set of cases, `backend/cloud_check_cases.json`
 * (see `CloudCheckTest`): a change made in one language and not the others
 * fails a test.
 *
 * Pure: no network, no storage. The question and the answer are used for the
 * one call and kept nowhere. It is a WORD check, not understanding - it says
 * "looks wrong", and it can miss a wrong answer that sounds sure of itself.
 */
object CloudCheck {

    data class Verdict(val ok: Boolean, val reason: String, val words: String)

    /** What never goes with a cloud question, as the card reads it out. */
    val NOT_SENT = listOf(
        "your saved memory",
        "your earlier messages in this chat",
        "files, email, notes and the calendar",
        "your screen or any picture",
        "passwords, keys and account details",
        "anything the tools on this PC read",
    )

    /** The card's fixed words: the same sentence on the bar, the HUD and here. */
    const val CARD_LABEL = "This exact text would be sent to the cloud:"
    const val SEND = "Send it"

    /**
     * The local second try (2026-12-12): shown under an answer that failed its
     * quick check, once per question, before any cloud offer. It asks the SAME
     * model on this PC to think first ([Thinking.ONE_SHOT]) and sends nothing
     * anywhere else. Word for word the desktop's.
     */
    const val THINK_AGAIN = "Think harder and try again"
    const val CANCEL = "Cancel"

    fun notSentLine(): String = "Not sent: " + NOT_SENT.joinToString(", ") + "."

    private const val SHORT = 400
    private const val HEAD = 160

    private val GAVE_UP = Regex(
        """\b(?:i\s+(?:do\s*n[o']?t|don't|cannot|can't|can\s+not|am\s+unable\s+to|""" +
            """'m\s+unable\s+to|am\s+not\s+able\s+to)\s+(?:know|have\s+(?:enough|access|that)|""" +
            """help|answer|provide|find|see|tell)|""" +
            """i'?m\s+not\s+sure|i\s+am\s+not\s+sure|i'?m\s+sorry,?\s+but\s+i\s+(?:can|do)|""" +
            """as\s+an\s+ai(?:\s+language\s+model)?,?\s+i|no\s+idea)\b""",
        RegexOption.IGNORE_CASE,
    )

    private fun top(list: List<String>): Int =
        list.groupingBy { it }.eachCount().values.maxOrNull() ?: 0

    private fun loops(text: String): Boolean {
        val lines = text.split(Regex("\r\n|\n|\r"))
            .map { it.trim().lowercase() }
            .filter { it.length >= 8 }
        if (lines.size >= 4 && top(lines) >= 4) return true
        val words = text.lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        if (words.size >= 40) {
            for (size in intArrayOf(3, 4, 5)) {
                val grams = (0..words.size - size).map { i -> words.subList(i, i + size).joinToString(" ") }
                if (grams.isNotEmpty() && top(grams) >= 8) return true
            }
        }
        return false
    }

    /** Never throws; an answer that cannot be read is a failed one. */
    fun verdict(answer: String?, finishReason: String = ""): Verdict = try {
        val text = (answer ?: "").trim()
        val finish = finishReason.trim().lowercase()
        when {
            text.isEmpty() -> Verdict(false, "empty", "The local answer came back blank.")
            finish == "length" -> Verdict(false, "cut_off", "The local answer was cut off before it finished.")
            loops(text) -> Verdict(false, "loop", "The local answer got stuck repeating itself.")
            GAVE_UP.containsMatchIn(text.take(HEAD)) || (text.length <= SHORT && GAVE_UP.containsMatchIn(text)) ->
                Verdict(false, "gave_up", "The local model said it could not answer this one.")
            else -> Verdict(true, "ok", "The local answer looks complete.")
        }
    } catch (e: Exception) {
        Verdict(false, "unreadable", "The local answer could not be checked.")
    }
}
