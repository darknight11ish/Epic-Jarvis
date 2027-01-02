package com.jarvis.client.audio

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Waits for the sentence the phone's own voice is saying, and always stops waiting.
 *
 * Android reports a STOPPED sentence through `onStop`, not `onDone` or
 * `onError`. Nothing listened for it, so one press of Stop left the voice turn
 * (and Atlas Live) waiting for ever for a sentence that was over.
 *
 * One sentence at a time. A report that names another sentence is ignored: the
 * late "stopped" of the last one must not end, or cut short, the new one.
 * No Android types, so a plain test can play the engine's part.
 */
internal class SpokenLineWait {

    private class Line(val id: String) {
        val over = CompletableDeferred<Unit>()
    }

    @Volatile private var now: Line? = null

    /**
     * Runs [start] (false: the engine did not take the sentence) and waits until
     * the sentence [id] is over, stopped, or longer than [limitMs]. [halt]
     * silences the engine when the caller is cancelled or the time is up - only
     * while this is still the sentence being said.
     */
    suspend fun speak(id: String, limitMs: Long, start: () -> Boolean, halt: () -> Unit) {
        val line = Line(id)
        // The engine drops what it was saying for this one, so nobody waits for it now.
        synchronized(this) { now.also { now = line } }?.over?.complete(Unit)
        var ended = false
        try {
            ended = !start() || withTimeoutOrNull(limitMs) {
                line.over.await()
                true
            } == true
        } finally {
            val mine = synchronized(this) { (now === line).also { if (it) now = null } }
            if (!ended && mine) halt()
        }
    }

    /** The engine is done with [id], however it ended. False when that is not the sentence being said. */
    fun ended(id: String?): Boolean {
        val line = now?.takeIf { it.id == id } ?: return false
        line.over.complete(Unit)
        return true
    }

    /** Is [id] the sentence being said, and not stopped? */
    fun saying(id: String?): Boolean = now?.let { it.id == id && !it.over.isCompleted } == true

    /** Stop was pressed: stop waiting now, whatever the engine reports or never reports. */
    fun stopped() {
        now?.over?.complete(Unit)
    }

    companion object {
        /**
         * The longest one sentence may take: only for an engine that never reports
         * back. Far slower than any real voice, so it never cuts one off.
         */
        fun limitMs(text: String): Long = 30_000L + text.length * 600L
    }
}
