package com.jarvis.client.modeldl

import com.jarvis.client.localai.ModelStore
import com.jarvis.client.offline.speech.MoonshineSpeech
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.net.URI
import java.nio.file.Files

/**
 * Atlas's speech model, downloaded on the owner's tap (2026-12-19, "Phone
 * downloads on tap"). These hold the fixed files, the rule that a file counts
 * as here only at its exact size, that nothing starts it but a tap, and the
 * words. Not tested here: a real download, which needs a phone with internet
 * (docs/field-tests/2026-12-14-phone-speech-pc-off.md, row F8).
 */
class SpeechModelFilesTest {

    @Test
    fun theTwoFilesArePinnedToOneCommitWithTheirSizesAndFingerprints() {
        assertEquals(listOf(MoonshineSpeech.ENCODER_FILE, MoonshineSpeech.DECODER_FILE), SpeechModelFiles.PARTS.map { it.name })
        assertEquals(7_937_661L, SpeechModelFiles.ENCODER.bytes)
        assertEquals(20_243_286L, SpeechModelFiles.DECODER.bytes)
        assertEquals(28_180_947L, SpeechModelFiles.TOTAL_BYTES)
        assertEquals("c6fc4b7bc5af75c0591fd157a1f3829b533d18e9769a888fd95a62e470dd4f4a", SpeechModelFiles.ENCODER.sha256)
        assertEquals("eed87831c3a6103534aae7d47a5d485025c659a1323901513961c39fe8a1a367", SpeechModelFiles.DECODER.sha256)
        for (part in SpeechModelFiles.PARTS) {
            assertNotNull("fingerprint of ${part.name}", ModelDownloadRules.fingerprint(part.sha256))
            val uri = URI(part.link)
            assertEquals("https", uri.scheme)
            assertEquals("huggingface.co", uri.host)
            assertTrue(ModelDownloadRules.publicHostName(uri.host))
            assertTrue("pinned to a commit, not main: ${part.link}", part.link.contains("/resolve/${SpeechModelFiles.COMMIT}/"))
            assertTrue(part.link.endsWith("/onnx/merged/tiny/quantized/${part.name}"))
            assertEquals(40, SpeechModelFiles.COMMIT.length)
        }
    }

    @Test
    fun aFileCountsAsHereOnlyAtItsExactSize() {
        val folder = Files.createTempDirectory("speech").toFile()
        try {
            assertEquals(SpeechModelFiles.PARTS, SpeechModelFiles.missing(folder))
            assertFalse(SpeechModelFiles.allHere(folder))
            // A half file under the temporary name never counts.
            File(folder, SpeechModelFiles.ENCODER.name + ".part").writeBytes(ByteArray(10))
            assertEquals(SpeechModelFiles.PARTS, SpeechModelFiles.missing(folder))
            // The right size counts; a wrong size does not.
            sized(File(folder, SpeechModelFiles.ENCODER.name), SpeechModelFiles.ENCODER.bytes)
            sized(File(folder, SpeechModelFiles.DECODER.name), SpeechModelFiles.DECODER.bytes - 1)
            assertEquals(listOf(SpeechModelFiles.DECODER), SpeechModelFiles.missing(folder))
            assertEquals(SpeechModelFiles.DECODER.bytes, SpeechModelFiles.bytesToGet(SpeechModelFiles.missing(folder)))
            sized(File(folder, SpeechModelFiles.DECODER.name), SpeechModelFiles.DECODER.bytes)
            assertTrue(SpeechModelFiles.allHere(folder))
        } finally {
            folder.deleteRecursively()
        }
    }

    @Test
    fun thereMustBeRoomBesidesTheStoresReserve() {
        val need = SpeechModelFiles.TOTAL_BYTES
        assertNull(SpeechModelFiles.spaceProblem(need, need + ModelStore.MIN_FREE_BYTES))
        assertNotNull(SpeechModelFiles.spaceProblem(need, need + ModelStore.MIN_FREE_BYTES - 1))
        assertNotNull(SpeechModelFiles.spaceProblem(1L, 0L))
    }

    @Test
    fun aDifferentFileIsRefusedByTheFingerprint() {
        val bytes = ByteArray(32) { it.toByte() }
        val stream = CheckedStream(bytes.inputStream(), bytes.size.toLong(), SpeechModelFiles.ENCODER.sha256)
        val failure = runCatching { stream.readBytes() }.exceptionOrNull()
        assertNotNull(failure)
        assertTrue(stream.mismatch)
    }

    @Test
    fun itStartsOnlyFromATapAndUsesTheSameClient() {
        val download = source("SpeechModelDownload.kt")
        assertTrue("through the shared client", download.contains("ModelDownloadAndroid.fetchPinned("))
        assertTrue("the same Wi-Fi and network rule", download.contains("ModelDownloadAndroid.networkProblem(app, allowed)"))
        for (word in listOf("WorkManager", "AlarmManager", "BOOT_COMPLETED", "JobScheduler", "OkHttpClient")) {
            assertFalse("$word in SpeechModelDownload", download.contains(word))
        }
        val part = source("SpeechModelPart.kt")
        assertEquals(1, Regex(Regex.escape("SpeechModelDownload.download(")).findAll(part).count())
        // The button's own tap, asked "Allow this once" first while the phone is offline.
        assertTrue(part.contains("offlineGate.run(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD) { SpeechModelDownload.download(context) }"))
        val screen = File("src/main/java/com/jarvis/client/localai/LocalAiScreen.kt").readText()
        // The screen starts it only inside the switch's own tap.
        assertEquals(1, Regex(Regex.escape("SpeechModelDownload.download(")).findAll(screen).count())
        assertTrue(screen.contains("onCheckedChange = { on ->"))
        val net = source("ModelDownloadAndroid.kt")
        assertTrue("written under a temporary name first", net.contains("target.name + \".part\""))
        assertTrue("renamed only at the end", net.contains("part.renameTo(target)"))
        // The engine itself still never fetches.
        val phone = File("src/main/java/com/jarvis/client/offline/speech/MoonshinePhone.kt").readText()
        assertFalse(phone.contains("SpeechModelDownload"))
        assertFalse(phone.contains("fetchPinned"))
    }

    @Test
    fun theWordsArePlainAndSayAtlas() {
        val words = source("SpeechModelFiles.kt").substringAfter("object SpeechModelWords")
        assertFalse(words.contains("Jarvis"))
        assertEquals("Download (26 MB)", SpeechModelWords.button())
        assertTrue(SpeechModelWords.notHere().contains("nothing about you, your PC or your chats is sent"))
        assertTrue(SpeechModelWords.notHere().contains("SHA-256 fingerprint"))
        assertTrue(SpeechModelWords.MISMATCH.contains("nothing was kept"))
        assertTrue(com.jarvis.client.offline.speech.PhoneSpeechWords.NO_MODEL.contains(SpeechModelWords.TITLE))
    }

    private fun sized(file: File, bytes: Long) {
        java.io.RandomAccessFile(file, "rw").use { it.setLength(bytes) }
    }

    private fun source(name: String): String = File("src/main/java/com/jarvis/client/modeldl/$name").readText()
}
