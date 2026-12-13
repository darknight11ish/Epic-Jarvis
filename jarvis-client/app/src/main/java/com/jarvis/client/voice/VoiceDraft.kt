package com.jarvis.client.voice

import com.jarvis.client.audio.Wav
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * A voice draft (2026-12-12; an idea from the Ares chat app): the owner records
 * a message in PIECES, plays each back, throws away the bad ones, and only then
 * sends ONE combined clip to the PC to be written down.
 *
 * What stays true:
 *  - The pieces live in this phone's memory only. Nothing is saved to disk and
 *    nothing leaves the phone until the owner taps "Write it down".
 *  - This phone never turns speech into words (`client_stt_allowed` stays
 *    false): the PC does, on one whole clip, the same route Dictate uses.
 *  - The words go into the chat box. Sending them is still the owner's tap, so
 *    this is not a chat turn and approves nothing.
 *  - At most [MAX_PIECES] pieces and [MAX_TOTAL_SECONDS] seconds in all, the
 *    same length the PC accepts for one dictation.
 */
class VoiceDraft {
    class Piece(val id: Long, val wav: ByteArray, val seconds: Float)

    sealed interface Recorded {
        class Got(val wav: ByteArray, val seconds: Float) : Recorded
        data class No(val why: String) : Recorded
    }

    enum class Add { ADDED, FULL, NO_ROOM }

    data class State(val pieces: List<Piece> = emptyList()) {
        val totalSeconds: Float get() = pieces.sumOf { it.seconds.toDouble() }.toFloat()
        val secondsLeft: Float get() = (MAX_TOTAL_SECONDS - totalSeconds).coerceAtLeast(0f)
    }

    private val lock = Any()
    private var nextId = 1L
    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state.asStateFlow()

    fun add(wav: ByteArray, seconds: Float): Add = synchronized(lock) {
        val s = _state.value
        when {
            s.pieces.size >= MAX_PIECES -> Add.FULL
            s.secondsLeft < MIN_PIECE_SECONDS -> Add.NO_ROOM
            else -> {
                _state.value = s.copy(pieces = s.pieces + Piece(nextId++, wav, seconds))
                Add.ADDED
            }
        }
    }

    fun remove(id: Long) = synchronized(lock) {
        val s = _state.value
        _state.value = s.copy(pieces = s.pieces.filterNot { it.id == id })
    }

    fun clear() = synchronized(lock) { _state.value = State() }

    /** The pieces joined, in order, as ONE clip. Null when there is nothing to send. */
    fun combined(): ByteArray? {
        val pieces = _state.value.pieces
        if (pieces.isEmpty()) return null
        val parts = pieces.map { Wav.decode(it.wav) }
        val all = ShortArray(parts.sumOf { it.size })
        var at = 0
        for (p in parts) {
            p.copyInto(all, at)
            at += p.size
        }
        return Wav.encode(all)
    }

    companion object {
        const val MAX_PIECES = 8
        const val MAX_TOTAL_SECONDS = Dictation.MAX_SECONDS
        const val MIN_PIECE_SECONDS = 1f

        const val TITLE = "Voice draft"
        const val NOT_SENT = "Kept only on this phone until you tap Write it down."
        const val FULL = "That is eight pieces. Remove one or write it down first."
        const val NO_ROOM = "That is all the time one draft can hold. Write it down first."

        fun seconds(s: Float): String = "${Math.round(s)} s"
    }
}
