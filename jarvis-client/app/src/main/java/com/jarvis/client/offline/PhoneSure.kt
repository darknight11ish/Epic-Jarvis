package com.jarvis.client.offline

import java.util.Locale

/**
 * How sure the phone can be when it answers by itself (2026-12-31): fixed
 * rules, never the small model rating itself. Nothing is sent, saved or logged.
 *
 * The risky-question words are the PC's own ([PhoneRiskWords], generated from
 * `backend/jarvis_confidence.py`), so the two warn about the same questions.
 */
object PhoneSure {

    private val asks = Regex(PhoneRiskWords.ASKS)
    private val creative = Regex(PhoneRiskWords.CREATIVE)
    private val kinds = PhoneRiskWords.KINDS.map { (kind, pattern) -> kind to Regex(pattern) }

    private fun plain(text: String?): String = text.orEmpty()
        .replace('\u2019', '\'')
        .lowercase(Locale.US)
        .replace(Regex("\\s+"), " ")
        .trim()

    /** The PC's `risk_of`: the risky kind of question, or "". */
    fun riskOf(question: String?): String {
        val q = plain(question)
        if (q.isEmpty() || creative.containsMatchIn(q)) return ""
        val kind = kinds.firstOrNull { (_, rx) -> rx.containsMatchIn(q) }?.first ?: return ""
        return if (kind == "emergency" || asks.containsMatchIn(q)) kind else ""
    }

    const val UNCHECKED = "Not checked: this phone can't look things up."

    /** The line under the phone model's answer to [question], or "" for an ordinary one. */
    fun warning(question: String?): String {
        val advice = PhoneRiskWords.ADVICE[riskOf(question)] ?: return ""
        return "$UNCHECKED $advice"
    }

    /** [answer] with the warning under it when [question] is a risky one. */
    fun withWarning(question: String?, answer: String): String {
        val line = warning(question)
        return if (line.isEmpty()) answer else "$answer\n\n$line"
    }

    private val HOW_SURE = Regex(
        "(?:hey )?(?:atlas[, ]+)?(?:how (?:sure|certain|confident) are you(?: about (?:that|this|it))?" +
            "|are you (?:sure|certain)(?: about (?:that|this|it))?|can i trust (?:that|this)(?: answer)?)",
    )

    /** "How sure are you?" and its plain cousins, as a whole sentence. */
    fun asksHowSure(text: String?): Boolean = HOW_SURE.matches(plain(text).trimEnd('?', '.', '!', ' '))

    const val CANNOT_RATE =
        "I can't rate it. This phone's small model answered by itself: it can't look anything up " +
            "and it can be wrong, even when it sounds certain."

    /** What "how sure are you?" gets while the phone is the one answering. */
    fun howSure(lastQuestion: String?): String {
        val advice = PhoneRiskWords.ADVICE[riskOf(lastQuestion)]
        return if (advice == null) CANNOT_RATE else "$CANNOT_RATE $advice"
    }

    // Jobs only the PC can do. Timers, alarms, reminders, notes, lists and the
    // phone's calendar are done before this is reached (PhoneTools).
    private const val LEAD = "(?:(?:hey )?atlas[, ]+)?(?:please )?(?:(?:can|could|will|would) you )?(?:please )?"
    private val PC_JOBS: List<Pair<Regex, String>> = listOf(
        "(?:send|reply to|forward)\\b.*\\b(?:e-?mails?|messages?|texts?)\\b.*|(?:e-?mail|text|message) \\w+(?: (?:that|saying|to say|and say)\\b.*)?" to
            "send anything",
        "(?:check|read|show|open|search)\\b.*\\b(?:e-?mails?|inbox)\\b.*" to "read your email",
        "(?:search|browse|google)(?! (?:my|this|the phone)\\b)\\b.*|look (?:it |this |that )?up\\b.*|look up .*" to "search the web",
        "(?:what(?:'s| is) (?:the )?(?:weather|forecast|news)|(?:show|read|tell) me the (?:weather|news))\\b.*" to
            "get the weather or news",
        "(?:turn|switch) (?:on|off) .*\\b(?:lights?|lamp|fan|heater|heating|plug|tv)\\b.*|" +
            "(?:turn|switch) .*\\b(?:lights?|lamp|fan|heater|heating|plug|tv)\\b (?:on|off)|" +
            "(?:lock|unlock) .*\\bdoor\\b.*|(?:open|close) .*\\bgarage\\b.*|set .*\\bthermostat\\b.*" to
            "control your home",
        "(?:read|open|find|delete|move)\\b.*\\b(?:files?|documents?|folders?)\\b.*" to "reach your PC's files",
    ).map { (pattern, job) -> Regex("$LEAD(?:$pattern)") to job }

    /**
     * The plain refusal for a job only the PC can do, or null. [noPc] is a phone
     * set up with no PC at all.
     */
    fun cannot(text: String?, noPc: Boolean = false): String? {
        val said = plain(text).trimEnd('?', '.', '!', ' ')
        val job = PC_JOBS.firstOrNull { (rx, _) -> rx.matches(said) }?.second ?: return null
        val until = if (noPc) "That needs a PC, and this phone has none." else "That has to wait until your PC is back."
        return "I can't $job from this phone, so nothing was done. $until"
    }
}
