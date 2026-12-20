package com.jarvis.client.net

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Side questions (the owner's ask of 2026-12-15: "asking atlas in chat
 * without disrupting the tasks being completed").
 *
 * **The problem it solves.** While Atlas is answering, a typed message waits
 * in [FollowUpQueue] until the answer ends. That is right for an ordinary
 * answer, which takes seconds. But a PLAN TASK (Atlas working through steps,
 * like controlling the computer) runs inside that same answer and can take
 * minutes, and the owner could not ask anything until it ended. Sending the
 * message the normal way was not an option either: a new chat send cancels
 * the answer that is streaming, and when the phone's stream goes away the PC
 * stops the running plan.
 *
 * **What happens instead.** While a plan task runs ([shouldAskOnTheSide]),
 * the typed words go as their OWN request to the PC, on their own coroutine
 * ([ChatSession.askOnTheSide]). The main answer and the task are never
 * touched. The question and its answer are shown above the chat box, marked
 * "Side question", and they are NOT added to the conversation that is sent
 * back to the PC with later questions - so the task's own chat stays clean.
 *
 * Kept in memory only (closing the app drops them), and at most [MAX_KEPT]
 * at a time. Only ONE side question is asked at a time, to keep the PC's load
 * light: a second one typed while the first is still being answered waits in
 * the ordinary follow-up list instead.
 *
 * The decision and this list are plain Kotlin, tested on the computer
 * (SideQuestionsTest.kt).
 */
class SideQuestions {

    enum class Phase { ASKING, ANSWERED, FAILED }

    data class Item(
        val id: Long,
        val question: String,
        /** The answer so far (it fills in as it arrives), or the whole answer. */
        val answer: String = "",
        val phase: Phase = Phase.ASKING,
        /** Plain words for why it failed, when [phase] is FAILED. */
        val failLine: String? = null,
    )

    /** How one side question ended. */
    sealed interface Outcome {
        data class Answered(val text: String) : Outcome
        data class Failed(val line: String) : Outcome
    }

    private val lock = Any()
    private var nextId = 1L
    private val _items = MutableStateFlow<List<Item>>(emptyList())

    /** Oldest first, as a chat reads. */
    val items: StateFlow<List<Item>> = _items.asStateFlow()

    /** True while a side question is still waiting for its answer. */
    fun inFlight(): Boolean = _items.value.any { it.phase == Phase.ASKING }

    /**
     * A new side question. Returns its id, or null when one is already being
     * answered (the caller then queues the words the ordinary way) or the
     * words are empty.
     */
    fun start(question: String): Long? = synchronized(lock) {
        val words = question.trim()
        if (words.isEmpty() || inFlight()) return null
        val id = nextId++
        // Keep the newest few; the oldest finished one goes first.
        _items.value = (_items.value + Item(id, words)).takeLast(MAX_KEPT)
        id
    }

    /** The answer so far, while it is still arriving. */
    fun update(id: Long, soFar: String) = change(id) {
        if (it.phase == Phase.ASKING) it.copy(answer = soFar) else it
    }

    fun finish(id: Long, outcome: Outcome) = change(id) {
        when (outcome) {
            is Outcome.Answered -> it.copy(answer = outcome.text, phase = Phase.ANSWERED, failLine = null)
            // Any words that had arrived are kept beside the failure line.
            is Outcome.Failed -> it.copy(phase = Phase.FAILED, failLine = outcome.line)
        }
    }

    /** The owner's Dismiss on one side question. */
    fun dismiss(id: Long) = synchronized(lock) { _items.value = _items.value.filterNot { it.id == id } }

    fun clear() = synchronized(lock) { _items.value = emptyList() }

    private fun change(id: Long, f: (Item) -> Item) = synchronized(lock) {
        _items.value = _items.value.map { if (it.id == id) f(it) else it }
    }

    companion object {
        /** Side questions kept on screen at once. */
        const val MAX_KEPT = 3

        const val LABEL = "Side question"
        const val ASKING = "Asking on the side…"
        const val NOTE = "Asked on the side so your task keeps running. Not added to this chat."
        const val EMPTY = "The side question came back with no answer. Nothing else was changed."
        const val FAILED_PREFIX = "The side question did not go through."

        /** The Queue button's label while a typed message would go on the side. */
        const val BUTTON = "Ask now"

        /**
         * Whether words typed now go as a side question instead of waiting in
         * the follow-up list.
         *
         * Only while an answer is streaming ([streaming]) AND that answer is a
         * running plan task ([taskRunning], read from the PC's `now` list):
         * then waiting could mean minutes, and a normal send would stop the
         * task. With no task running the old behaviour stays - the message
         * waits its turn - because an ordinary answer ends in seconds and the
         * question then gets the whole conversation with it. [sideInFlight]
         * keeps it to one side question at a time.
         */
        fun shouldAskOnTheSide(
            streaming: Boolean,
            taskRunning: Boolean,
            sideInFlight: Boolean = false,
        ): Boolean = streaming && taskRunning && !sideInFlight
    }
}
