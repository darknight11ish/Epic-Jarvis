package com.jarvis.client.voice

import com.jarvis.client.audio.Wav
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** [VoiceDraft]: record in pieces, play back, drop pieces, send ONE clip. Pure JVM. */
class VoiceDraftTest {
    private fun clip(samples: Int, value: Short): ByteArray = Wav.encode(ShortArray(samples) { value })
    private fun secs(n: Int) = n * 1f

    @Test
    fun `pieces join in order into one clip with every sample`() {
        val d = VoiceDraft()
        assertEquals(VoiceDraft.Add.ADDED, d.add(clip(16_000, 1), secs(1)))
        assertEquals(VoiceDraft.Add.ADDED, d.add(clip(8_000, 2), 0.5f + 0.5f))
        val one = d.combined()!!
        val pcm = Wav.decode(one)
        assertEquals(24_000, pcm.size)
        assertEquals(1.toShort(), pcm[0])
        assertEquals(1.toShort(), pcm[15_999])
        assertEquals(2.toShort(), pcm[16_000])
        assertEquals(Wav.SAMPLE_RATE, Wav.rateOf(one))
    }

    @Test
    fun `a removed piece is not in the clip`() {
        val d = VoiceDraft()
        d.add(clip(1_600, 1), 1f)
        d.add(clip(1_600, 2), 1f)
        d.remove(d.state.value.pieces.first().id)
        val pcm = Wav.decode(d.combined()!!)
        assertEquals(1_600, pcm.size)
        assertEquals(2.toShort(), pcm[0])
    }

    @Test
    fun `an empty draft has nothing to send`() {
        val d = VoiceDraft()
        assertNull(d.combined())
        d.add(clip(160, 1), 1f)
        d.clear()
        assertNull(d.combined())
        assertTrue(d.state.value.pieces.isEmpty())
    }

    @Test
    fun `eight pieces and sixty seconds are the limits`() {
        val d = VoiceDraft()
        repeat(VoiceDraft.MAX_PIECES) { assertEquals(VoiceDraft.Add.ADDED, d.add(clip(160, 1), 2f)) }
        assertEquals(VoiceDraft.Add.FULL, d.add(clip(160, 1), 2f))
        val long = VoiceDraft()
        long.add(clip(160, 1), 59.5f)
        assertEquals(VoiceDraft.Add.NO_ROOM, long.add(clip(160, 1), 0.4f))
        assertEquals(0.5f, long.state.value.secondsLeft, 0.001f)
    }

    @Test
    fun `the draft is sent as one clip to the PC and the phone never writes words`() {
        val root = File("src/main/java/com/jarvis/client")
        val draft = File(root, "voice/VoiceDraft.kt").readText()
        val session = File(root, "voice/VoiceSession.kt").readText()
        val bar = File(root, "ui/parts/VoiceDraftBar.kt").readText()
        assertFalse(draft.contains("SpeechRecognizer"))
        assertFalse(bar.contains("SpeechRecognizer"))
        val dictateDraft = session.substringAfter("suspend fun dictateDraft(").substringBefore("suspend fun playDraftPiece")
        assertTrue("the draft must go through Dictation.send", dictateDraft.contains("Dictation.send(api, wav, tidyNow())"))
        assertTrue(File(root, "voice/Dictation.kt").readText().contains("SOURCE_DICTATE"))
        // The pieces are cleared only once the words have arrived.
        val write = bar.substringAfter("is Dictated.Words ->").substringBefore("is Dictated.Command")
        assertTrue(write.contains("onWords(got.text)") && write.contains("draft.clear()"))
    }
}
