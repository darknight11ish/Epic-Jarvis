package com.jarvis.client.modeldl

import com.jarvis.client.localai.PhoneLocalCommands
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class DownloadStatusTest {

    private val mib = 1024L * 1024
    private val running = DownloadNow.Running(
        "a-model.gguf", 500 * mib, 1000 * mib, DownloadPace(5 * mib, 100, atMillis = 60_000),
    )

    private fun ask(
        text: String,
        model: DownloadNow = running,
        pc: Boolean = true,
        speech: DownloadNow = DownloadNow.Nothing,
        now: Long = 60_000,
    ) = DownloadStatus.answer(text, model, speech, pc, now)

    @Test fun nothingIsSaidAboutSpeedUntilItIsSteady() {
        val meter = DownloadMeter()
        assertNull(meter.add(0, 1000 * mib, 0))
        assertNull(meter.add(20 * mib, 1000 * mib, 2_000))
        val pace = meter.add(60 * mib, 1000 * mib, 6_000)!!
        assertEquals(10 * mib, pace.bytesPerSecond)
        assertEquals(94L, pace.secondsLeft)
        assertEquals("10 MB a second, about 2 minutes left", pace.words(6_000))
        assertNull("an old speed is not repeated", pace.words(6_000 + DownloadPace.STALE_MS + 1))
    }

    @Test fun theMeterStartsAgainOnANewFileAndFollowsTheRecentSpeed() {
        val meter = DownloadMeter()
        meter.add(100 * mib, null, 0)
        assertNull(meter.add(1 * mib, null, 10_000))
        var pace: DownloadPace? = null
        for (i in 1..60) pace = meter.add((1 + i * 2) * mib, null, 10_000 + i * 1_000L)
        assertEquals(2 * mib, pace!!.bytesPerSecond)
        assertNull(pace.secondsLeft)
    }

    @Test fun timeLeftIsRounded() {
        assertEquals("under a minute", DownloadPace.timeLeft(30))
        assertEquals("about a minute", DownloadPace.timeLeft(70))
        assertEquals("about 5 minutes", DownloadPace.timeLeft(300))
        assertEquals("about 1 hour 30 min", DownloadPace.timeLeft(5400))
    }

    @Test fun theOwnersQuestionsAreAnswered() {
        for (q in listOf(
            "how far is the download", "How far is the download?", "hey atlas, how far along is my download",
            "what are you downloading", "what's downloading", "what's the status", "download status",
            "how long is left on the download", "how's the download going", "is the download done yet",
        )) {
            val line = ask(q)
            assertTrue("$q -> $line", line!!.startsWith("This phone is downloading a-model.gguf: 500 MB of 1000 MB (50%)."))
            assertTrue(line.contains("about 2 minutes left"))
        }
    }

    @Test fun ordinaryWordsGoOnAsUsual() {
        for (q in listOf("how far is the moon", "download a model", "cancel the download", "what's the weather", "how's it going")) {
            assertNull(q, ask(q))
        }
    }

    @Test fun aGeneralQuestionIsThePhonesOnlyWhileItDownloads() {
        assertTrue(ask("what's the status")!!.endsWith(DownloadStatus.ASK_PC))
        assertFalse(ask("what's the status", pc = false)!!.contains(DownloadStatus.ASK_PC))
        assertNull(ask("what's the status", model = DownloadNow.Nothing))
        assertNull("the sentence offered is the PC's", ask(DownloadStatus.ASK_PC.substringAfter('"').substringBefore('"')))
    }

    @Test fun withNothingDownloadingItSaysSoAndNeverSpeaksForThePc() {
        assertNull(ask("how's the download going", model = DownloadNow.Nothing))
        assertEquals(DownloadStatus.NOTHING, ask("how's the download going", model = DownloadNow.Nothing, pc = false))
        assertEquals(
            "${DownloadStatus.NOTHING} The last one: Downloaded x.gguf. ${DownloadStatus.ASK_PC}",
            ask("what are you downloading", model = DownloadNow.Ended("Downloaded x.gguf.")),
        )
    }

    @Test fun theSpeechModelCountsTooAndCheckingIsNotProgress() {
        val speech = DownloadNow.Running("Atlas's speech model", mib, 40 * mib, null)
        assertTrue(ask("what are you downloading", model = DownloadNow.Nothing, speech = speech)!!.contains("speech model"))
        assertTrue(ask("how far is the download", model = DownloadNow.Checking("b.gguf"))!!.contains("checking the size of b.gguf"))
    }

    @Test fun theSendButtonStaysUsableWithThePcOff() {
        assertTrue(PhoneLocalCommands.matches("how far is the download"))
        assertFalse(PhoneLocalCommands.matches("what's the status"))
    }

    @Test fun aRedactedPhoneShowsNoNameSizeOrChip() {
        val open = DownloadService.plan(running, locked = false, nowMillis = 60_000)
        assertEquals("Downloading a-model.gguf", open.title)
        assertEquals(50, open.percent)
        assertEquals("50%", open.chip)
        val locked = DownloadService.plan(running, locked = true, nowMillis = 60_000)
        assertEquals(DownloadService.Plan(DownloadService.TITLE_PRIVATE, "", 50, null), locked)
    }

    /** Nothing here runs Android: these pin the wiring that keeps a download alive out of sight. */
    @Test fun aDownloadIsHeldByAServiceAndIsNotTiedToAScreen() {
        fun file(path: String) = listOf(path, "app/$path").map { File(it) }.first { it.exists() }
            .readText().replace("\r\n", "\n")
        val manifest = file("src/main/AndroidManifest.xml")
        assertTrue(manifest.contains("android:name=\".modeldl.DownloadService\""))
        assertTrue(manifest.contains("android:foregroundServiceType=\"dataSync\""))
        assertTrue(manifest.contains("android.permission.FOREGROUND_SERVICE_DATA_SYNC"))
        for (name in listOf("ModelDownloadAndroid.kt", "SpeechModelDownload.kt")) {
            val src = file("src/main/java/com/jarvis/client/modeldl/$name")
            assertTrue(name, src.contains("DownloadService.start(app)"))
            assertTrue(name, src.contains("CoroutineScope(SupervisorJob() + Dispatchers.IO)"))
        }
    }
}
