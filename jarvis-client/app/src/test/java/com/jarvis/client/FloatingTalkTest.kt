package com.jarvis.client

import com.jarvis.client.data.FloatingTalk
import com.jarvis.client.data.HangOut
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Hold the figure to talk, double tap for the menu, Live behind it (the owner, 2026-12-25). */
class FloatingTalkTest {

    private fun main(path: String): String {
        var dir: File? = File("").absoluteFile
        while (dir != null) {
            val f = File(dir, "jarvis-client/app/src/main/$path")
            if (f.isFile) return f.readText().replace("\r\n", "\n")
            dir = dir.parentFile
        }
        error("not found: $path")
    }

    private val service get() = main("java/com/jarvis/client/service/AvatarOverlayService.kt")

    private fun refusal(
        phoneLocked: Boolean = false,
        appWouldLock: Boolean = false,
        micAllowed: Boolean = true,
        pcAnswered: Boolean = true,
        canTalk: Boolean = true,
    ) = FloatingTalk.refusal(phoneLocked, appWouldLock, micAllowed, pcAnswered, canTalk, "why")

    @Test
    fun `a hold never opens the microphone past a lock or without permission`() {
        assertNull(refusal())
        assertEquals(FloatingTalk.LOCKED, refusal(phoneLocked = true))
        assertEquals(FloatingTalk.APP_LOCK, refusal(appWouldLock = true))
        assertEquals(FloatingTalk.NO_MIC, refusal(micAllowed = false))
        assertEquals("why", refusal(canTalk = false))
        // Not heard from the PC yet: the send itself says so if it cannot.
        assertNull(refusal(pcAnswered = false, canTalk = false))
    }

    @Test
    fun `only a long stretch of exact silence reads as a muted microphone`() {
        assertTrue(FloatingTalk.heardNothing(0f, 2_000L))
        assertFalse(FloatingTalk.heardNothing(0f, 200L))
        assertFalse(FloatingTalk.heardNothing(0.001f, 2_000L))
    }

    @Test
    fun `the figure says what Live is doing and whether the mic is on`() {
        assertEquals(FloatingTalk.Live.SPEAKING, FloatingTalk.live(true, true, true))
        assertEquals(FloatingTalk.Live.THINKING, FloatingTalk.live(false, true, true))
        assertEquals(FloatingTalk.Live.LISTENING, FloatingTalk.live(false, false, true))
        assertEquals(FloatingTalk.Live.WAITING, FloatingTalk.live(false, false, false))
        assertTrue(FloatingTalk.liveWords(FloatingTalk.Live.LISTENING, true, "").contains("Mic on"))
        assertTrue(FloatingTalk.liveWords(FloatingTalk.Live.WAITING, false, "Paused").startsWith("Mic off"))
    }

    @Test
    fun `the figure replaces the small window only when it can really show`() {
        assertTrue(HangOut.replacesSmallWindow(wanted = true, mayDrawOverApps = true, hasFace = true))
        assertFalse(HangOut.replacesSmallWindow(false, true, true))
        assertFalse(HangOut.replacesSmallWindow(true, false, true))
        assertFalse(HangOut.replacesSmallWindow(true, true, false))
        val activity = main("java/com/jarvis/client/MainActivity.kt")
        assertTrue(activity.contains("!= PipMode.OFF && !figureTakesOver()"))
    }

    @Test
    fun `hold talks, double tap is the menu, Live is on top and no size is listed`() {
        val s = service
        assertTrue(s.substringAfter("private val hold = Runnable {").substringBefore("\n        }\n")
            .contains("startTalk(held = true)"))
        assertTrue(s.contains("if (second) {"))
        val menu = s.substringAfter("private fun drawMenu(").substringBefore("\n    }\n")
        assertTrue(menu.indexOf("\"Atlas Live\"") in 0 until menu.indexOf("\"Smaller\""))
        assertFalse(menu.contains("Size:"))
        assertTrue(s.contains("R.string.avatar_overlay_talk"))
        assertTrue(s.contains("R.string.avatar_overlay_menu"))
        // It records through the app's talk path and never writes words down itself.
        assertTrue(s.contains("voice.begin(unlockedAtPress = true)"))
        assertFalse(s.contains("SpeechRecognizer"))
    }

    @Test
    fun `Live from the menu does not open the app, and nothing else can start it`() {
        assertTrue(service.contains("Intent(this, FigureLiveActivity::class.java)"))
        val entry = main("AndroidManifest.xml").substringAfter("android:name=\".FigureLiveActivity\"")
            .substringBefore("/>")
        assertTrue(entry.contains("android:exported=\"false\""))
        assertTrue(entry.contains("android:taskAffinity=\"\""))
    }
}
