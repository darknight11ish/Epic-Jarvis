package com.jarvis.client.audio

import java.io.File
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.async
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Bug audit 2: Stop during the phone's own voice left the voice turn waiting for ever. */
class SpokenLineWaitTest {

    private val wait = SpokenLineWait()
    private val halted = mutableListOf<String>()

    private suspend fun say(id: String, limitMs: Long = 60_000, takes: Boolean = true) =
        wait.speak(id, limitMs, { takes }) { halted += id }

    @Test
    fun `a sentence that is said ends the wait and silences nothing`() = runBlocking {
        val turn = async(start = CoroutineStart.UNDISPATCHED) { say("a") }
        assertTrue(wait.saying("a"))
        assertTrue(wait.ended("a"))
        withTimeout(2_000) { turn.await() }
        assertTrue(halted.isEmpty())
        assertFalse(wait.saying("a"))
    }

    @Test
    fun `stop ends the wait even when the engine never reports back`() = runBlocking {
        val turn = async(start = CoroutineStart.UNDISPATCHED) { say("a") }
        wait.stopped()
        assertFalse("nothing is being said after a stop", wait.saying("a"))
        withTimeout(2_000) { turn.await() }
    }

    @Test
    fun `a late report about the stopped sentence does not end the next one`() = runBlocking {
        val first = async(start = CoroutineStart.UNDISPATCHED) { say("a") }
        wait.stopped()
        first.await()
        val next = async(start = CoroutineStart.UNDISPATCHED) { say("b") }
        assertFalse(wait.ended("a"))
        assertFalse(wait.ended(null))
        assertTrue(wait.saying("b"))
        assertTrue(wait.ended("b"))
        withTimeout(2_000) { next.await() }
    }

    @Test
    fun `a sentence pushed out by another is no longer waited for, and cannot silence it`() = runBlocking {
        val first = async(start = CoroutineStart.UNDISPATCHED) { say("a") }
        val second = async(start = CoroutineStart.UNDISPATCHED) { say("b") }
        withTimeout(2_000) { first.await() }
        assertTrue(wait.saying("b"))
        assertTrue(halted.isEmpty())
        wait.ended("b")
        second.await()
    }

    @Test
    fun `a cancelled turn silences its own sentence`() = runBlocking {
        val turn = launch(start = CoroutineStart.UNDISPATCHED) { say("a") }
        turn.cancelAndJoin()
        assertEquals(listOf("a"), halted)
    }

    @Test
    fun `an engine that goes quiet is given up on, and a refused sentence is not waited for`() = runBlocking {
        withTimeout(2_000) {
            say("a", limitMs = 50)
            say("b", takes = false)
        }
        assertEquals(listOf("a"), halted)
        // Slower than a voice at half speed: 200 letters get over two minutes.
        assertTrue(SpokenLineWait.limitMs("x".repeat(200)) >= 120_000)
    }

    @Test
    fun `the speaker listens for the stopped report and every report goes by its own sentence`() {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/audio/Speaker.kt"
        while (dir != null && !File(dir, path).isFile) dir = dir.parentFile
        val speaker = File(requireNotNull(dir), path).readText()
        val own = speaker.substringAfter("private suspend fun speakThrough(").substringBefore("fun release()")
        assertTrue(own.contains("override fun onStop(utteranceId: String?, interrupted: Boolean)"))
        assertEquals("onDone, onStop and both onError", 4, Regex("""\n\s+(if \(!)?over\(utteranceId\)""").findAll(own).count())
        assertTrue(own.substringAfter("fun stop()").contains("lineWait.stopped()"))
    }
}
