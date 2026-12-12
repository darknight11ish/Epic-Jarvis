package com.jarvis.client.net

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Follow-up messages typed while Atlas is still answering (the owner's ask of
 * 2026-12-11, an idea taken from the Ares chat app). They wait in a visible
 * list, in order, and go out one at a time after an answer FINISHES.
 *
 * The rules, each one a deliberate refusal to guess:
 *  - Only plain typed words wait here. A photo, a document or shared text is
 *    never queued (it would ride on the wrong question).
 *  - Stop pauses the list. A failed or empty answer pauses it too. A paused
 *    list never sends by itself; only "Send next" (the owner's tap) resumes it.
 *  - A message is taken off the list the moment it is handed to the send, and
 *    never put back or sent twice. If nobody can tell whether it arrived, the
 *    owner decides, not this class ("nothing is resent if unsure").
 *  - Nothing is written to disk: closing the app drops the list, and the list
 *    says so. Approval cards are not touched by any of this.
 *
 * The desktop page has the same rules in `follow-up-queue.js`; the two are
 * kept in step by `jarvis-desktop/tests/follow-up-queue.mjs` and this file's
 * unit test, which read the same cases.
 */
class FollowUpQueue {
    data class Item(val id: Long, val text: String, val provenance: String)

    enum class Pause { NONE, STOPPED, FAILED, OFFLINE }

    enum class Add { ADDED, EMPTY, FULL, TOO_LONG }

    data class State(
        val items: List<Item> = emptyList(),
        val pause: Pause = Pause.NONE,
        /** True from the moment an answer ends until the list has handed over its next message or stopped. */
        val running: Boolean = false,
    )

    private val lock = Any()
    private var nextId = 1L
    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state.asStateFlow()

    fun add(text: String, provenance: String): Add = synchronized(lock) {
        val words = text.trim()
        val s = _state.value
        when {
            words.isEmpty() -> Add.EMPTY
            words.length > MAX_CHARS -> Add.TOO_LONG
            s.items.size >= MAX_ITEMS -> Add.FULL
            else -> {
                _state.value = s.copy(items = s.items + Item(nextId++, words, provenance))
                Add.ADDED
            }
        }
    }

    /** Takes one message off the list for the owner to edit or drop. Null if it already went. */
    fun remove(id: Long): Item? = synchronized(lock) {
        val s = _state.value
        val hit = s.items.firstOrNull { it.id == id } ?: return null
        val left = s.items - hit
        _state.value = s.copy(items = left, pause = if (left.isEmpty()) Pause.NONE else s.pause)
        hit
    }

    fun clear() = synchronized(lock) { _state.value = State() }

    /** Pausing an empty list does nothing: there is nothing waiting to be held back. */
    fun pause(why: Pause) = synchronized(lock) {
        val s = _state.value
        if (why == Pause.NONE || s.items.isEmpty()) {
            _state.value = s.copy(running = false)
        } else {
            _state.value = s.copy(pause = why, running = false)
        }
    }

    /** The owner's "Send next". */
    fun resume() = synchronized(lock) { _state.value = _state.value.copy(pause = Pause.NONE) }

    /** An answer just finished well: if there is something to send and the list is not paused, we are running. */
    fun beginRun(): Boolean = synchronized(lock) {
        val s = _state.value
        if (s.running || s.items.isEmpty() || s.pause != Pause.NONE) return false
        _state.value = s.copy(running = true)
        true
    }

    /** The next message, removed as it is returned; null when the list is empty or paused. */
    fun takeNext(): Item? = synchronized(lock) {
        val s = _state.value
        if (s.pause != Pause.NONE) return null
        val first = s.items.firstOrNull() ?: return null
        _state.value = s.copy(items = s.items.drop(1))
        first
    }

    fun endRun() = synchronized(lock) { _state.value = _state.value.copy(running = false) }

    companion object {
        const val MAX_ITEMS = 5
        const val MAX_CHARS = 4000

        const val TITLE = "Waiting to send"
        const val NOT_SAVED = "Kept only while the app is open."
        const val FULL = "Five messages are already waiting. Wait for one to go, or remove one."
        const val TOO_LONG = "That message is too long to wait in line. Send it when Atlas is done."
        const val ONLY_WORDS = "Only typed words can wait in line. Photos, files, shared text, notes and commands go when Atlas is done."
        const val LINK = "Atlas is not connected, so the waiting messages were held. Nothing was sent."

        /** One plain sentence for why the list is held, or null when it is not. */
        fun pausedLine(p: Pause): String? = when (p) {
            Pause.NONE -> null
            Pause.STOPPED -> "Paused because you pressed Stop. Nothing will send until you tap Send next."
            Pause.FAILED -> "Paused because the last answer did not finish. Nothing was sent. Tap Send next when you are ready."
            Pause.OFFLINE -> LINK
        }
    }
}
