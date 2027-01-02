package com.jarvis.client.localai

/**
 * Keeps a phone model's private "thinking" off the screen.
 *
 * Some models (Qwen3 and others) write their reasoning between `<think>` and
 * `</think>` before the answer. The owner saw it in answers on the phone,
 * closing tag and all, and one answer used up its whole length thinking and
 * never got to the answer.
 */
object ThinkText {

    private const val OPEN = "<think>"
    private const val CLOSE = "</think>"

    /** Ends a ChatML prompt for a model that thinks: an empty, already closed thought. */
    const val NO_THINKING = "$OPEN\n\n$CLOSE\n\n"

    /** Said when the model spent its whole reply thinking. */
    const val ONLY_THOUGHT =
        "The phone's model spent its whole reply thinking and never got to an answer. " +
            "Try a shorter question."

    /**
     * [raw] without the thinking. Works on a half-written reply too: an
     * unclosed thought, or half a tag at the end, is held back.
     */
    fun visible(raw: String): String {
        var text = raw
        // A template can put the opening tag in the prompt, so only the
        // closing one comes back: everything before it was thinking.
        val close = text.indexOf(CLOSE)
        val open = text.indexOf(OPEN)
        if (close >= 0 && (open < 0 || open > close)) text = text.substring(close + CLOSE.length)
        while (true) {
            val from = text.indexOf(OPEN)
            if (from < 0) break
            val to = text.indexOf(CLOSE, from)
            text = if (to < 0) text.substring(0, from) else text.removeRange(from, to + CLOSE.length)
        }
        for (tag in listOf(OPEN, CLOSE)) {
            for (n in tag.length - 1 downTo 2) {
                if (text.endsWith(tag.take(n))) {
                    text = text.dropLast(n)
                    break
                }
            }
        }
        return text.trimStart()
    }
}
