package com.jarvis.client

import com.jarvis.client.voice.HeardLine
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The "heard" quote above the typing box does not outlive its spoken turn. */
class HeardLineTest {
    private val scope = CoroutineScope(Dispatchers.Unconfined)
    private val idle = MutableStateFlow(true)
    private var clock = 0L
    private var timer = CompletableDeferred<Unit>()
    private val line = HeardLine(scope, idle, { clock }) { ms ->
        assertEquals(HeardLine.LINGER_MS, ms)
        timer = CompletableDeferred()
        timer.await()
    }

    @After fun stop() = scope.cancel()

    private fun spoken(words: String) {
        idle.value = false
        line.show(words)
    }

    @Test fun staysWhileTheTurnRunsAndGoesAfterTheWait() {
        spoken("what time is it")
        timer.complete(Unit)
        assertEquals("what time is it", line.text.value)
        idle.value = true
        assertEquals("what time is it", line.text.value)
        timer.complete(Unit)
        assertNull(line.text.value)
    }

    @Test fun aNewTurnStopsTheOldTimer() {
        spoken("first")
        idle.value = true
        val old = timer
        spoken("second")
        old.complete(Unit)
        assertEquals("second", line.text.value)
    }

    @Test fun clearedAtOnceForAnotherMessageOrChat() {
        spoken("first")
        line.clear()
        assertNull(line.text.value)
    }

    @Test fun returningAfterALongPauseClearsIt() {
        spoken("first")
        idle.value = true
        clock += HeardLine.LINGER_MS - 1
        line.returned()
        assertEquals("first", line.text.value)
        clock += 3_600_000
        line.returned()
        assertNull(line.text.value)
    }

    @Test fun returningDuringALongTurnKeepsIt() {
        spoken("first")
        clock += 3_600_000
        line.returned()
        assertEquals("first", line.text.value)
    }
}
