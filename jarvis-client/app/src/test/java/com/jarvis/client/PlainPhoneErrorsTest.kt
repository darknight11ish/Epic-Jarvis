package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.FocusPresets
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Plain error words on the phone (2026-12-12): no error object, status
 * number or platform text reaches a screen, and a PC that is off is not
 * called "catching up".
 */
class PlainPhoneErrorsTest {

    @Test
    fun `focus presets never print the error object`() {
        val failures = listOf(
            ApiError.Unreachable("Your PC isn't answering.", "connect_timeout"),
            ApiError.Server(500, """{"error":"boom"}"""),
            ApiError.BadToken,
        )
        for (e in failures) {
            val read = FocusPresets.readOf(ApiResult.Failed(e)) as FocusPresets.Read.Failed
            assertFalse(read.words, read.words.contains("Unreachable(") || read.words.contains("Server("))
            assertFalse(read.words, read.words.contains("500"))
            assertTrue(read.words, read.words.startsWith("Could not read the focus presets. "))
            val line = FocusPresets.replyLine(ApiResult.Failed(e))
            assertFalse(line, line.contains("(") || line.contains("500"))
            assertTrue(line, line.startsWith("Not changed. "))
        }
    }

    @Test
    fun `Home's status line puts the stream's reason codes in plain words`() {
        assertEquals("Offline", LinkWords.statusLine(null))
        assertEquals("Your PC didn't accept this phone's key", LinkWords.statusLine("Token refused"))
        assertEquals("Atlas on your PC ran into a problem", LinkWords.statusLine("Server said 502"))
        assertEquals("Reconnecting to your PC", LinkWords.statusLine("Stream ended after 812ms"))
        assertEquals("Your PC sent back nothing", LinkWords.statusLine("Empty response"))
        assertEquals("That address isn't an Atlas PC", LinkWords.statusLine("This server has no event stream"))
        // A reason already in plain words is shown as it came.
        assertEquals("Your PC isn't answering.", LinkWords.statusLine("Your PC isn't answering."))
        val home = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt")
        assertTrue(home.contains("LinkWords.statusLine(state.linkDetail)"))
    }

    @Test
    fun `a PC that is off is not 'catching up', and crash text stays in the log`() {
        val runtime = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt")
        val blocker = runtime.substringAfter("fun actionBlocker(): String? =").substringBefore("// ----")
        assertTrue(blocker, blocker.indexOf("LinkState.OFFLINE") < blocker.indexOf("\"link_stale\""))
        assertTrue(blocker, blocker.contains("\"pc_unreachable\""))
        val crash = runtime.substringAfter("private val crashes").substringBefore("private val scope")
        assertFalse(crash, crash.contains("t.message"))
        val service = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/service/EventService.kt")
        assertFalse(service.contains("-> \"Something went wrong\""))
    }
}
