package com.jarvis.client

import com.jarvis.client.net.FollowUpQueue
import com.jarvis.client.net.Heard
import com.jarvis.client.net.Provenance
import com.jarvis.client.voice.MicPress
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** "Mic button while Atlas is busy" (2026-12-21): the press rule, and the wiring it cannot reach. */
class MicPressTest {
    private fun decide(mode: MicPress.Mode, turn: Boolean, speaking: Boolean, chat: Boolean = false, capturing: Boolean = false) =
        MicPress.decide(mode, turnRunning = turn, capturing = capturing, speaking = speaking, chatBusy = chat)

    @Test
    fun queueIsTheDefaultAndQueuesWheneverBusy() {
        assertEquals(MicPress.Mode.QUEUE, MicPress.DEFAULT)
        assertEquals(MicPress.Mode.QUEUE, MicPress.of(null))
        assertEquals(MicPress.Press.QUEUE, decide(MicPress.DEFAULT, turn = true, speaking = false))
        assertEquals(MicPress.Press.QUEUE, decide(MicPress.DEFAULT, turn = true, speaking = true))
        assertEquals(MicPress.Press.QUEUE, decide(MicPress.DEFAULT, turn = false, speaking = false, chat = true))
    }

    @Test
    fun idleIsAlwaysAnOrdinaryTurnAndACaptureIsNeverDoubled() {
        MicPress.Mode.entries.forEach {
            assertEquals(MicPress.Press.NORMAL, decide(it, turn = false, speaking = false))
            assertEquals(MicPress.Press.REFUSED, decide(it, turn = true, speaking = false, capturing = true))
        }
    }

    @Test
    fun stopInterruptsOnlyASpokenReplyAndWaitDoesNothing() {
        assertEquals(MicPress.Press.INTERRUPT, decide(MicPress.Mode.STOP, turn = true, speaking = true))
        assertEquals(MicPress.Press.REFUSED, decide(MicPress.Mode.STOP, turn = true, speaking = false))
        assertEquals(MicPress.Press.REFUSED, decide(MicPress.Mode.STOP, turn = false, speaking = false, chat = true))
        assertEquals(MicPress.Press.REFUSED, decide(MicPress.Mode.WAIT, turn = true, speaking = true))
        assertTrue(MicPress.pressable(MicPress.Mode.QUEUE, speaking = false))
        assertTrue(MicPress.pressable(MicPress.Mode.STOP, speaking = true))
        assertFalse(MicPress.pressable(MicPress.Mode.STOP, speaking = false))
        assertFalse(MicPress.pressable(MicPress.Mode.WAIT, speaking = true))
    }

    @Test
    fun aSpokenMessageKeepsWhatThePcSaidAboutIt() {
        val q = FollowUpQueue()
        val spoken = FollowUpQueue.Spoken(Heard(), talkButton = true, unlockedAtPress = true)
        q.add("typed first", Provenance.TYPED)
        q.add("spoken second", Provenance.VOICE, spoken)
        assertEquals(null, q.takeNext()!!.voice)
        assertEquals(spoken, q.takeNext()!!.voice)
        val before = q.stops
        q.dropJump()
        assertEquals("Stop is counted, so a clip still being heard can wait", before + 1, q.stops)
    }

    private fun source(name: String): String =
        File("src/main/java/com/jarvis/client/$name").readText().replace("\r\n", "\n")

    @Test
    fun theVoiceHoldsItsOwnSpeakerAndTheWakeListenerStepsAside() {
        val session = source("voice/VoiceSession.kt")
        val queued = session.substringAfter("private fun beginQueued").substringBefore("private suspend fun queueClip")
        assertTrue("the speaker is held while recording", "speaker.holdForRecording(true)" in queued)
        assertTrue("and released even if the recording fails", "finally {" in queued && "speaker.holdForRecording(false)" in queued)
        assertTrue("a queued clip goes to the same route", "api.utterance(wav, source, waitedMs)" in session)
        assertTrue("voice.queueRecording.value" in source("service/WakeWordService.kt"))
    }
}
