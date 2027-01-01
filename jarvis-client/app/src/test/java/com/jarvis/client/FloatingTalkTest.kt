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
    fun `with the PC out of reach the microphone stays shut, as on Home`() {
        fun away(hears: Boolean) = FloatingTalk.refusal(
            phoneLocked = false, appWouldLock = false, micAllowed = true, pcAnswered = true,
            canTalk = false, cannotWhy = "why", linkUp = false, phoneHearsAway = hears,
        )
        assertEquals(FloatingTalk.NO_PC, away(false))
        // The owner's offline speech on this phone: the talk button works there too.
        assertNull(away(true))
        assertTrue(service.contains("phoneHearsAway = PhoneSpeechRules.micWithoutLink("))
    }

    @Test
    fun `outside Live the figure acts out this phone's own turn`() {
        fun now(calm: Boolean = true, hearing: Boolean = false, thinking: Boolean = false, speaking: Boolean = false) =
            FloatingTalk.working(calm, hearing, thinking, speaking)
        assertEquals(FloatingTalk.Live.LISTENING, now(hearing = true))
        assertEquals(FloatingTalk.Live.THINKING, now(thinking = true))
        assertEquals(FloatingTalk.Live.SPEAKING, now(thinking = true, speaking = true))
        assertNull(now())
        // A card, an error or a cut link is never covered.
        assertNull(now(calm = false, thinking = true))
    }

    @Test
    fun `the service behind the figure stops once nothing wants it`() {
        assertTrue(FloatingTalk.stillWanted(true, iconOn = true, hanging = false, hangClosed = false))
        assertTrue(FloatingTalk.stillWanted(true, iconOn = false, hanging = true, hangClosed = false))
        // Not read yet: not a reason to stop.
        assertTrue(FloatingTalk.stillWanted(true, iconOn = false, hanging = null, hangClosed = false))
        assertFalse(FloatingTalk.stillWanted(true, iconOn = false, hanging = false, hangClosed = false))
        assertFalse(FloatingTalk.stillWanted(true, iconOn = false, hanging = true, hangClosed = true))
        assertFalse(FloatingTalk.stillWanted(false, iconOn = true, hanging = true, hangClosed = false))
        assertTrue(service.contains("FloatingTalk.stillWanted("))
    }

    @Test
    fun `the listening line is put beside the figure, never over it`() {
        val chip = service.substringAfter("private fun showListening(").substringBefore("private fun hideListening(")
        assertTrue(chip.contains("placeBeside(view)"))
        assertFalse(chip.contains("Gravity.BOTTOM"))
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

    @Test
    fun `a paused Live takes the mic-on sign down`() {
        // Every way the recorder closes - a pause, a card, a call, the end -
        // goes through close(), which clears what the figure reads.
        val close = main("java/com/jarvis/client/service/LiveService.kt")
            .substringAfter("fun close(keepRing: Boolean = false) {").substringBefore("\n        }\n")
        assertTrue(close.contains("MicNow.closed(MicOwner.Use.LIVE)"))
        assertTrue(close.contains("JarvisRuntime.liveMicWords(null)"))
        val paused = FloatingTalk.live(speaking = false, thinking = false, micOpen = false)
        assertTrue(FloatingTalk.liveWords(paused, false, "Paused.").startsWith("Mic off"))
    }

    @Test
    fun `a recorder that refuses at once gives its own reason`() {
        val mark = "Recording for the queue."
        assertEquals("Another app has the microphone.",
            FloatingTalk.endedWith(false, "Another app has the microphone.", mark))
        assertNull(FloatingTalk.endedWith(false, null, mark))
        assertNull(FloatingTalk.endedWith(true, "An older line.", mark))
        assertNull(FloatingTalk.endedWith(false, mark, mark))
        assertTrue(service.contains("if (!opened && ended(voice) != null) endTalk(send = false)"))
        val end = service.substringAfter("private fun endTalk(").substringBefore("talkDone = scope.launch")
        assertTrue(end.contains("val muted = send && why == null"))
    }
}
