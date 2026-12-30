package com.jarvis.client

import com.jarvis.client.voice.MicTest
import com.jarvis.client.voice.MicTest.Verdict
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** "Test my microphone": the same rooms and voices as the desktop's mic_test.rs. */
class MicTestTest {

    @Test
    fun theVerdictFollowsTheListenersOwnBar() {
        listOf(
            // A quiet room: the bar is 0.006.
            Triple(0.001f, 0.005f, Verdict.TOO_QUIET),
            Triple(0.001f, 0.008f, Verdict.ONLY_JUST),
            Triple(0.001f, 0.05f, Verdict.GOOD),
            // Some noise: three times it.
            Triple(0.01f, 0.029f, Verdict.TOO_QUIET),
            Triple(0.01f, 0.05f, Verdict.ONLY_JUST),
            Triple(0.01f, 0.07f, Verdict.GOOD),
            // A loud fan: 1.8 times it.
            Triple(0.05f, 0.08f, Verdict.TOO_QUIET),
            Triple(0.05f, 0.12f, Verdict.ONLY_JUST),
            Triple(0.05f, 0.2f, Verdict.GOOD),
            // Very loud: the bar stops at 0.25.
            Triple(0.2f, 0.24f, Verdict.TOO_QUIET),
            Triple(0.2f, 0.3f, Verdict.ONLY_JUST),
            Triple(0f, 0f, Verdict.SILENT),
            // A headset that mutes itself between words is not a dead one.
            Triple(0f, 0.05f, Verdict.GOOD),
        ).forEach { (noise, voice, want) ->
            assertEquals("$noise $voice", want, MicTest.judge(List(5) { noise }, List(5) { voice }))
        }
    }

    @Test
    fun aClickOrAPauseDoesNotChangeTheAnswer() {
        val quiet = listOf(0.001f, 0.6f, 0.001f, 0.001f, 0.001f)
        val talking = listOf(0.001f, 0.05f, 0.05f, 0.001f, 0.05f, 0.05f)
        assertEquals(Verdict.GOOD, MicTest.judge(quiet, talking))
        val five = listOf(4f, 1f, 3f, 2f, 5f)
        assertEquals(3f, MicTest.percentile(five, 0.5f), 0f)
        assertEquals(4f, MicTest.percentile(five, 0.75f), 0f)
        assertEquals(0f, MicTest.percentile(emptyList(), 0.5f), 0f)
    }

    @Test
    fun quietThenTalkThenAVerdict() {
        val meter = MicTest.Meter()
        val first = meter.push(0.001f, 0.1f)
        assertEquals(MicTest.Part.QUIET, first.part)
        assertEquals(5, first.secondsLeft)
        for (i in 2..50) meter.push(0.001f, i / 10f)
        assertEquals(MicTest.Part.TALK, meter.push(0.05f, 5.1f).part)
        assertFalse(meter.done)
        assertEquals("cut short, so no verdict", MicTest.STOPPED, meter.outcome().words)
        for (i in 52..170) meter.push(0.05f, i / 10f)
        assertTrue(meter.done)
        assertEquals(Verdict.GOOD.words, meter.outcome().words)
    }

    @Test
    fun theTestSharesTheMicrophoneByTheAppsOwnRules() {
        val run = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/voice/VoiceSession.kt").readText()
            .substringAfter("suspend fun testMicrophone(").substringBefore("\n    }\n")
        assertTrue("runs beside Atlas Live", run.contains("liveOn()"))
        assertTrue("runs beside the talk button", run.contains("_phase.value != Phase.OFF"))
        assertTrue("runs beside another recording", run.contains("MicNow.state.value.capturing"))
        assertTrue("opens its own recorder", run.contains("recorder.record("))
        assertFalse("sends something", run.contains("api"))
    }

    /** Walks up from Gradle's working folder (`jarvis-client/app`) to the repository. */
    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
