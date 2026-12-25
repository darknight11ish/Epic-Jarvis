package com.jarvis.client.voice

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.launch

/**
 * The quoted line above the typing box: what the PC heard, so a mis-hearing
 * can be seen. It belongs to one spoken turn and goes once that turn is over
 * (the owner saw words said hours earlier still sitting there, 2026-12-25).
 *
 * @param idle true while no voice turn is running.
 * @param now a clock that keeps counting while the phone sleeps
 *   (`SystemClock.elapsedRealtime`).
 */
class HeardLine(
    scope: CoroutineScope,
    idle: Flow<Boolean>,
    private val now: () -> Long,
    private val wait: suspend (Long) -> Unit = { delay(it) },
) {
    private val _text = MutableStateFlow<String?>(null)
    val text: StateFlow<String?> = _text.asStateFlow()

    /** When the turn that said [text] ended, or null while it is running. */
    @Volatile private var overSince: Long? = null

    init {
        scope.launch {
            combine(idle, _text) { isIdle, words -> words.takeIf { isIdle } }
                .distinctUntilChanged()
                .collectLatest { over ->
                    if (over == null) {
                        overSince = null
                    } else {
                        overSince = now()
                        wait(LINGER_MS)
                        _text.compareAndSet(over, null)
                    }
                }
        }
    }

    fun show(words: String?) {
        _text.value = words
    }

    /** Another message was sent, or another chat is on screen. */
    fun clear() {
        _text.value = null
    }

    /**
     * The app came back into sight. A `delay` does not count the time the
     * phone slept, so the age is checked here too.
     */
    fun returned() {
        val since = overSince ?: return
        if (now() - since >= LINGER_MS) clear()
    }

    companion object {
        /** Long enough after the answer to read the line. */
        const val LINGER_MS = 8_000L
    }
}
