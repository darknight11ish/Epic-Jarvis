package com.jarvis.client.offline

import java.io.File
import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** No second timer, alarm, reminder or note after a send that broke off (offline/BrokenSend.kt). */
class BrokenSendTest {

    private val now = LocalDateTime.of(2027, 1, 1, 10, 0)

    private fun instead(kind: String?, text: String) = BrokenSend.instead(kind, text, now)

    @Test
    fun `after a broken connection the phone does not do it too`() {
        for ((text, what) in listOf(
            "set a timer for 10 minutes" to "set the timer",
            "set an alarm for 6pm" to "set the alarm",
            "remind me at 6pm to call Sam" to "set the reminder",
            "remind me on Friday at 3pm to call Sam" to "set the reminder",
            // The phone alone would refuse these words; the PC may have set it.
            "remind me Monday night at 12 to lock up" to "set the reminder",
            "make a note: the code is under the mat" to "saved the note",
        )) {
            val line = instead("connection_dropped", text)
            assertTrue("$text -> $line", line != null && line.contains("may already have $what"))
            assertTrue(line!!.contains("I did not"))
        }
    }

    @Test
    fun `when the PC surely never got it the phone does it as before`() {
        for (kind in PcWaitRules.SURELY_NOT_ARRIVED) assertNull(kind, instead(kind, "set a timer for 10 minutes"))
    }

    @Test
    fun `what only reads or asks nothing of the phone is not held up`() {
        for (text in listOf("what notes are on this phone", "what is the capital of France", "what day is it")) {
            assertNull(text, instead("connection_dropped", text))
        }
    }

    @Test
    fun `the send asks this before the phone's own tools`() {
        var directory: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt"
        while (directory != null && !File(directory, path).isFile) directory = directory.parentFile
        val typed = File(directory, path).readText().substringAfter("private suspend fun sendTypedChatNow(")
        assertEquals(true, typed.indexOf("BrokenSend.instead(") in 0 until typed.indexOf("phoneToolAnswer(message"))
    }
}
