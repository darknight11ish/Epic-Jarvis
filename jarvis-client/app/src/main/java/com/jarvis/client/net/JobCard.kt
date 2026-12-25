package com.jarvis.client.net

/**
 * The job card under an answer (2026-12-19, one of the Claude Duet ideas the
 * owner chose): while a long answer of THIS phone's is being worked on, a
 * small card under it says what the PC is doing for it - the PC's own title
 * ("GitHub: merging pull request #2191"), "Step 2 of 5" with a bar when the PC
 * counts steps, and the time so far - and when the answer ends it closes to
 * "Done · took 48 s". On by default since 2026-12-24 ([com.jarvis.client.data.Look.jobCard]).
 *
 * The words are the PC's: the `answer` item of `GET /api/task`'s `now` list,
 * which this phone already reads every few seconds ([PresetLoading],
 * [ActivityPanel]). Only an item the PC marks as the phone's turn, or an
 * unmarked one, is used. The card has no buttons: Stop is the chat's own.
 * The desktop's `job-card.js` builds the same card from the same item.
 */
object JobCard {

    /** A card only for work that has run this long, so a quick answer stays plain. */
    const val MIN_SECONDS = 5.0

    const val TITLE = "Job cards under answers"
    const val CAPTION =
        "While a long answer is being worked on, a small card under it shows what your PC " +
            "is doing for it, step by step, then \"Done\" with how long it took. Stop stays " +
            "the chat's own button."

    data class Card(
        val title: String,
        val step: String,
        /** 0..1, or null when the PC counts no steps. */
        val fraction: Float?,
        val seconds: Double,
        val note: String,
    ) {
        val time: String get() = "${PresetLoading.span(seconds)} so far"
        val meta: String get() = listOf(step, time, note).filter { it.isNotEmpty() }.joinToString(" · ")
    }

    /** The card for this phone's turn in the `now` list, or null. */
    fun cardFor(items: List<ActivityPanel.NowItem>): Card? {
        val item = items.firstOrNull { it.kind == "answer" && (it.device == null || it.device == "phone") }
            ?: return null
        val seconds = item.seconds ?: return null
        if (seconds < MIN_SECONDS || item.title.isBlank()) return null
        val counted = item.step != null && item.of != null && item.of > 0
        val fraction = when {
            item.percent != null -> (item.percent / 100.0).coerceIn(0.0, 1.0).toFloat()
            counted -> (item.step!!.toDouble() / item.of!!).coerceIn(0.0, 1.0).toFloat()
            else -> null
        }
        return Card(
            title = item.title.trim(),
            step = if (counted) "Step ${minOf(item.step!!, item.of!!)} of ${item.of}" else "",
            fraction = fraction,
            seconds = seconds,
            note = if (item.stuck) item.note ?: "It may be stuck" else "",
        )
    }

    /** "Done · took 48 s", the desktop's `JOB_WORDS.done`. */
    fun doneLine(card: Card): String = "Done · took ${PresetLoading.span(card.seconds)}"
}
