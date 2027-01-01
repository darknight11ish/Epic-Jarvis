package com.jarvis.client

import com.jarvis.client.voice.LiveEcho
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Atlas's own voice never goes back to the PC as the owner's ([LiveEcho]). */
class LiveEchoTest {

    private fun audible(
        speaking: Boolean = false,
        sounded: Boolean = false,
        silenced: Boolean = false,
        line: Boolean = false,
        moment: Boolean = false,
    ) = LiveEcho.audible(speaking, sounded, silenced, line, moment)

    @Test
    fun `a fixed line and One moment are sounds to keep out`() {
        // "Okay, I'll wait." after an earlier answer was talked over.
        assertTrue(audible(line = true, silenced = true, sounded = true))
        assertTrue(audible(moment = true))
        assertTrue(audible(speaking = true, sounded = true))
    }

    @Test
    fun `a reply with no sound yet, or silenced, is not a sound`() {
        // The PC is still making the first sentence: the owner is heard.
        assertFalse(audible(speaking = true))
        // Stopped: nothing is playing any more.
        assertFalse(audible(speaking = true, sounded = true, silenced = true))
        assertFalse(audible())
    }

    @Test
    fun `heard over Atlas is sent only when the owner's voice stopped the reply`() {
        assertTrue(LiveEcho.maySend(overSound = false, ownerCut = false))
        assertTrue(LiveEcho.maySend(overSound = true, ownerCut = true))
        assertFalse(LiveEcho.maySend(overSound = true, ownerCut = false))
    }
}
