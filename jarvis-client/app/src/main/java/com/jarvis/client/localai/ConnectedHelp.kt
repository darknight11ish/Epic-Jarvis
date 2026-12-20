package com.jarvis.client.localai

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The phone's own model helping while the PC IS connected (the owner's pick of
 * 2026-12-18, option 2: "help while connected: settings that start off. The
 * phone keeps a small copy of your key facts and answers quick things itself
 * when the PC is slow or busy").
 *
 * Two switches, both OFF until the owner turns them on, both on this phone only:
 *
 *  - **Key facts on this phone** ([ConnectedHelpSettings.keyFacts]). While the
 *    PC is connected the phone copies the owner's "Always keep in mind" list
 *    (the facts they pinned themselves, nothing learned in the background) and
 *    keeps it encrypted here, so the phone's model knows them when the PC can't
 *    be reached. Facts whose topic is paused are left out. Turning it off
 *    deletes the copy at once. The copy goes only into the phone's own model,
 *    on this phone; it is never sent anywhere (CLAUDE.md rule 1).
 *  - **Quick answers while your PC is slow** ([ConnectedHelpSettings.quickAnswers]).
 *    When a typed question has had no first word from the PC for longer than
 *    usual ([QuickAnswerTiming]), the phone's model gives a short labelled
 *    answer in the notice line while the PC keeps working. The PC's answer
 *    still comes and is the real one. Skipped while the phone is hot or in
 *    battery saver, and never for a photo or a file. The wait is learned from
 *    how long this PC usually takes to start answering, the way HybridInfer
 *    sets its deadlines from each device's own speed (research of 2026-12-19).
 *
 * Pure Kotlin, no Android types: `ConnectedHelpTest` holds every rule.
 */
class ConnectedHelpSettings(private val store: LocalAiFlagStore) {

    val keyFacts: Boolean get() = store.readBoolean(KEY_FACTS, DEFAULT_KEY_FACTS)

    val quickAnswers: Boolean get() = store.readBoolean(KEY_QUICK, DEFAULT_QUICK)

    fun setKeyFacts(on: Boolean) {
        store.writeBoolean(KEY_FACTS, on)
        writes.value = writes.value + 1
    }

    fun setQuickAnswers(on: Boolean) {
        store.writeBoolean(KEY_QUICK, on)
        writes.value = writes.value + 1
    }

    companion object {
        const val KEY_FACTS = "connected_key_facts"
        const val KEY_QUICK = "connected_quick_answers"

        /** Both OFF until the owner turns them on. */
        const val DEFAULT_KEY_FACTS = false
        const val DEFAULT_QUICK = false

        private val writes = MutableStateFlow(0L)

        /** Climbs on every write, so a screen redraws when a switch changes elsewhere. */
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}

/** Which pinned facts the phone keeps, and how they are put to the phone's model. */
object KeyFacts {

    /** At most this many facts are kept. */
    const val MAX_FACTS = 20

    /** At most this many characters in all - the PC's own "Always keep in mind" limit. */
    const val MAX_CHARS = 1200

    /** One pinned fact as the PC listed it: its words, and whether its topic is paused. */
    data class Pinned(val text: String, val paused: Boolean)

    /**
     * The facts to keep, in the PC's order: paused ones left out, blank ones
     * dropped, and the list cut at [MAX_FACTS] facts or [MAX_CHARS]
     * characters, whichever comes first. A fact is kept whole or not at all.
     */
    fun select(pinned: List<Pinned>): List<String> {
        val out = ArrayList<String>()
        var used = 0
        for (fact in pinned) {
            if (fact.paused) continue
            val text = fact.text.trim().replace(Regex("\\s+"), " ")
            if (text.isEmpty()) continue
            if (out.size >= MAX_FACTS || used + text.length > MAX_CHARS) break
            out += text
            used += text.length
        }
        return out
    }

    /** The lines added to a system prompt, or "" when there are none. */
    fun block(facts: List<String>): String =
        if (facts.isEmpty()) {
            ""
        } else {
            "\n\nThe owner asked Atlas to always keep these in mind (copied from their PC):\n" +
                facts.joinToString("\n") { "- $it" }
        }
}

/**
 * How long to wait for the PC's first word before the phone steps in.
 *
 * It remembers the last [WINDOW] waits this PC needed before its first word,
 * and waits for twice the middle one, never less than [MIN_WAIT_MS] and never
 * more than [MAX_WAIT_MS]. With fewer than [MIN_SAMPLES] waits recorded it
 * uses [DEFAULT_WAIT_MS]. Kept in memory only: nothing about the owner's
 * questions is stored, only how many milliseconds the PC took.
 */
class QuickAnswerTiming {

    private val waits = ArrayDeque<Long>()

    /** Records one wait, in milliseconds, before the PC's first word. */
    @Synchronized
    fun record(millis: Long) {
        if (millis <= 0L) return
        waits.addLast(millis)
        while (waits.size > WINDOW) waits.removeFirst()
    }

    /** How long to wait now before the phone may give a quick answer. */
    @Synchronized
    fun waitMillis(): Long {
        if (waits.size < MIN_SAMPLES) return DEFAULT_WAIT_MS
        val sorted = waits.sorted()
        val middle = sorted[sorted.size / 2]
        return (middle * 2).coerceIn(MIN_WAIT_MS, MAX_WAIT_MS)
    }

    @get:Synchronized
    val samples: Int get() = waits.size

    companion object {
        const val WINDOW = 20
        const val MIN_SAMPLES = 3
        const val DEFAULT_WAIT_MS = 8_000L
        const val MIN_WAIT_MS = 4_000L
        const val MAX_WAIT_MS = 20_000L
    }
}

/** Whether the phone may step in now. Every input is a plain fact, so the rule is testable. */
object QuickAnswerPolicy {

    /** May a quick answer be STARTED for this question at all? */
    fun eligible(
        quickOn: Boolean,
        localAiOn: Boolean,
        typed: Boolean,
        hasPicture: Boolean,
        hasFile: Boolean,
    ): Boolean = quickOn && localAiOn && typed && !hasPicture && !hasFile

    /** After the wait: step in only if the PC still has not said a word and the phone is fine to work. */
    fun stepIn(pcStillSilent: Boolean, phoneHot: Boolean, batterySaver: Boolean): Boolean =
        pcStillSilent && !phoneHot && !batterySaver
}

/** Every sentence of the two switches. Plain words, held still by `ConnectedHelpTest`. */
object ConnectedHelpWords {
    const val TITLE = "While your PC is connected"
    const val HELP =
        "Two ways the model on this phone can help even when your PC is there. Both are off " +
            "until you turn them on, and both need Local AI on and a model on this phone."

    const val FACTS_LABEL = "Keep my key facts on this phone"
    const val FACTS_ON =
        "On. This phone keeps an encrypted copy of your \"Always keep in mind\" list from your PC, " +
            "so its model knows them when your PC can't be reached. It is never sent anywhere."
    const val FACTS_OFF = "Off. The phone's model knows nothing about you."

    fun factsCount(count: Int): String = when (count) {
        0 -> "No facts copied yet. Pin facts under Mind, then they are copied while your PC is connected."
        1 -> "1 fact copied to this phone."
        else -> "$count facts copied to this phone."
    }

    const val QUICK_LABEL = "Quick answers while your PC is slow"
    const val QUICK_ON =
        "On. When your PC takes longer than usual to start answering, the model on this phone " +
            "gives a short answer while it works. Your PC's answer still comes. Not while the " +
            "phone is hot or in battery saver."
    const val QUICK_OFF = "Off. You wait for your PC's answer."

    /** First thing in every quick answer. */
    const val QUICK_PREFIX = "Quick answer from this phone while your PC works (it may be less accurate): "

    /** The quick helper's instructions. Short on purpose: every prompt word costs time here. */
    const val QUICK_SYSTEM =
        "You are Atlas, giving a quick first answer on the owner's phone while their PC works on " +
            "the full one. Answer in one to three short sentences, in plain words. If you are not " +
            "sure, say the full answer is coming. You have no files, no internet and no tools: never " +
            "claim you did anything. Nothing you say leaves this phone."

    fun quickLabel(answer: String): String = QUICK_PREFIX + answer.trim()
}

/**
 * "turn on quick answers" / "turn off key facts on the phone" / "are quick
 * answers on?", typed or said: the owner's rule of 2026-12-12 that a new phone
 * feature is adjustable in Settings, by chat and by Live. Whole sentences only,
 * like [LocalAiCommand]: a miss goes to the PC as an ordinary question.
 */
object ConnectedHelpCommand {

    enum class Which { FACTS, QUICK }

    enum class Change { ON, OFF, ASK }

    data class Asked(val which: Which, val change: Change)

    private val FACT_NAMES = listOf(
        "key facts on the phone", "key facts on this phone", "my key facts on the phone",
        "my key facts on this phone", "key facts on my phone", "my key facts on my phone",
        "phone key facts", "the phone's key facts", "the phones key facts",
    )

    private val QUICK_NAMES = listOf(
        "quick answers", "the quick answers", "quick answers from the phone",
        "quick answers from this phone", "quick answers on the phone", "phone quick answers",
    )

    private val PHRASES: Map<String, Asked> = buildMap {
        fun add(names: List<String>, which: Which) {
            for (n in names) {
                put("turn on $n", Asked(which, Change.ON)); put("switch on $n", Asked(which, Change.ON))
                put("enable $n", Asked(which, Change.ON)); put("turn $n on", Asked(which, Change.ON))
                put("turn off $n", Asked(which, Change.OFF)); put("switch off $n", Asked(which, Change.OFF))
                put("disable $n", Asked(which, Change.OFF)); put("turn $n off", Asked(which, Change.OFF))
                put("are $n on", Asked(which, Change.ASK)); put("are $n off", Asked(which, Change.ASK))
                put("is $n on", Asked(which, Change.ASK))
            }
        }
        add(FACT_NAMES, Which.FACTS)
        add(QUICK_NAMES, Which.QUICK)
        put("keep my key facts on the phone", Asked(Which.FACTS, Change.ON))
        put("keep my key facts on this phone", Asked(Which.FACTS, Change.ON))
        put("delete my key facts from the phone", Asked(Which.FACTS, Change.OFF))
        put("delete my key facts from this phone", Asked(Which.FACTS, Change.OFF))
    }

    fun command(text: String?): Asked? {
        val said = text.orEmpty().trim().trimEnd('.', '?', '!').trim().lowercase()
            .replace('\u2019', '\'').replace(Regex("\\s+"), " ")
        if (said.isEmpty()) return null
        return PHRASES[said]
    }

    const val SAID_FACTS_ON =
        "Key facts are kept on this phone now. While your PC is connected, your \"Always keep in " +
            "mind\" list is copied here, encrypted, so the phone's model knows it when your PC can't " +
            "be reached. It is never sent anywhere."
    const val SAID_FACTS_OFF = "Key facts are off, and the copy on this phone is deleted."
    const val SAID_QUICK_ON =
        "Quick answers are on. When your PC is slower than usual to start answering, the model on " +
            "this phone gives a short answer while it works. It needs Local AI on and a model on " +
            "this phone."
    const val SAID_QUICK_OFF = "Quick answers are off. You'll wait for your PC's answer."

    fun stateLine(which: Which, on: Boolean): String = when (which) {
        Which.FACTS -> if (on) {
            "Yes - your key facts are kept on this phone. Say \"turn off key facts on the phone\" to delete the copy."
        } else {
            "No - your key facts are not kept on this phone. Say \"keep my key facts on the phone\" to turn it on."
        }
        Which.QUICK -> if (on) {
            "Yes - quick answers are on. Say \"turn off quick answers\" to change that."
        } else {
            "No - quick answers are off. Say \"turn on quick answers\" to have this phone answer while your PC is slow."
        }
    }
}
