package com.jarvis.client.offline

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The list of what a phone with no PC can do must not overstate it. */
class PhoneCanTest {

    private fun status(name: String, setup: PhoneCan.Setup) =
        PhoneCan.ALL.single { it.name == name }.status(setup)

    @Test
    fun `chat and talk are not promised before they are set up`() {
        val bare = PhoneCan.Setup(modelOn = false, speechChosen = false)
        assertEquals(PhoneCan.Status.ADD_MODEL, status("Chat", bare))
        assertEquals(PhoneCan.Status.PICK_SPEECH, status("Talk button", bare))
        assertTrue(PhoneCan.WORKS_LINE.contains("once you add a model"))
    }

    @Test
    fun `what needs a PC or is not built says so`() {
        val all = PhoneCan.Setup(modelOn = true, speechChosen = true)
        assertEquals(PhoneCan.Status.NEEDS_PC, status("Email, files and web search", all))
        assertEquals(PhoneCan.Status.OFF, status("Cloud help", all))
        assertEquals(PhoneCan.Status.WORKS, status("Cloud help", all.copy(cloudOn = true)))
        assertEquals(PhoneCan.Status.NOT_YET, status("Memory of you", all))
        assertEquals(PhoneCan.Status.WORKS, status("Saved chats", all))
    }
}
