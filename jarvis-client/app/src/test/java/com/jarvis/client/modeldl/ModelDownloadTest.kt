package com.jarvis.client.modeldl

import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.localai.ModelStore
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.File
import java.net.InetAddress
import java.nio.file.Files
import java.security.MessageDigest

/**
 * Step 4 of "the phone works with the PC off" (2026-12-14): a model fetched
 * from a link the owner pastes. These hold the rules that keep it a plain,
 * owner-started request for one public file, checked for size and fit first,
 * and kept only through the model store's own copy.
 */
class ModelDownloadTest {

    private val hf = "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf"

    @Test
    fun onlyAnHttpsLinkToAPublicGgufFileIsAccepted() {
        assertNull(ModelDownloadRules.linkProblem(hf))
        assertNull(ModelDownloadRules.linkProblem("  $hf  "))
        assertEquals("qwen2.5-0.5b-instruct-q4_k_m.gguf", ModelDownloadRules.fileName(hf))

        assertEquals(ModelDownloadWords.LINK_EMPTY, ModelDownloadRules.linkProblem("  "))
        assertEquals(ModelDownloadWords.LINK_NOT_HTTPS, ModelDownloadRules.linkProblem(hf.replace("https://", "http://")))
        assertEquals(ModelDownloadWords.LINK_NOT_HTTPS, ModelDownloadRules.linkProblem("ftp://example.com/a.gguf"))
        assertEquals(ModelDownloadWords.LINK_HAS_LOGIN, ModelDownloadRules.linkProblem("https://me:secret@example.com/a.gguf"))
        assertEquals(ModelDownloadWords.LINK_NOT_GGUF, ModelDownloadRules.linkProblem("https://example.com/a.zip"))
        assertEquals(ModelDownloadWords.LINK_NOT_GGUF, ModelDownloadRules.linkProblem("https://example.com/"))
        assertEquals(ModelDownloadWords.LINK_BAD, ModelDownloadRules.linkProblem("not a link at all"))
    }

    @Test
    fun noAddressOnThePhoneTheHomeNetworkOrAMeshNetworkIsUsed() {
        for (host in listOf(
            "localhost", "127.0.0.1", "10.0.0.5", "192.168.1.20", "172.16.4.4", "169.254.1.1",
            "100.100.1.2", "0.0.0.0", "[::1]", "[fd00::1]", "my-pc.local", "desk.lan", "pc.home.arpa",
            "pc.tail1234.ts.net", "router.internal", "desktop", "thing.nord",
        )) {
            assertEquals(host, ModelDownloadWords.LINK_PRIVATE, ModelDownloadRules.linkProblem("https://$host/m.gguf"))
        }
        assertTrue(ModelDownloadRules.publicHostName("huggingface.co"))
        assertTrue(ModelDownloadRules.publicAddress(InetAddress.getByName("8.8.8.8")))
        assertFalse(ModelDownloadRules.publicAddress(InetAddress.getByName("100.64.0.1")))
        assertFalse(ModelDownloadRules.publicAddress(InetAddress.getByName("fc00::2")))
        assertFalse(ModelDownloadRules.publicAddress(InetAddress.getByName("::")))
    }

    @Test
    fun aFingerprintIs64HexCharactersOrNothing() {
        val good = "A".repeat(64)
        assertEquals("a".repeat(64), ModelDownloadRules.fingerprint(" $good "))
        assertNull(ModelDownloadRules.fingerprint("a".repeat(63)))
        assertNull(ModelDownloadRules.fingerprint("g".repeat(64)))
    }

    @Test
    fun theSizeAndFitAreCheckedBeforeAnything() {
        val gb = 1024L * 1024 * 1024
        val fits = ModelDownloadRules.sizeCheck(gb / 2, 2 * gb, 10 * gb)
        assertTrue(fits is ModelDownloadRules.SizeCheck.Fits)
        assertTrue(fits.words.contains("It fits"))

        val tooBig = ModelDownloadRules.sizeCheck(3 * gb, 2 * gb, 10 * gb)
        assertTrue(tooBig is ModelDownloadRules.SizeCheck.Refused)
        assertTrue(tooBig.words.contains("Nothing was downloaded"))

        val noRoom = ModelDownloadRules.sizeCheck(gb, 2 * gb, gb)
        assertTrue(noRoom is ModelDownloadRules.SizeCheck.Refused)

        val unknown = ModelDownloadRules.sizeCheck(null, 2 * gb, 10 * gb)
        assertTrue(unknown is ModelDownloadRules.SizeCheck.Fits)
        assertTrue(unknown.words.contains("didn't say how big"))

        assertEquals(gb, ModelDownloadRules.byteCap(gb, 2 * gb))
        assertEquals(2 * gb, ModelDownloadRules.byteCap(null, 2 * gb))
        assertEquals(2 * gb, ModelDownloadRules.byteCap(5 * gb, 2 * gb))
    }

    private fun sha(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    private fun store(): Pair<ModelStore, File> {
        val dir = Files.createTempDirectory("modeldl").toFile()
        return ModelStore(dir, freeSpace = { Long.MAX_VALUE / 4 }) to dir
    }

    @Test
    fun aMatchingFingerprintKeepsTheFileAndAWrongOneKeepsNothing() {
        val bytes = ByteArray(300_000) { (it % 251).toByte() }
        val (good, goodDir) = store()
        val ok = CheckedStream(ByteArrayInputStream(bytes), bytes.size.toLong(), sha(bytes))
        val kept = good.import("m.gguf", bytes.size.toLong(), ok)
        assertTrue(kept is ModelStore.ImportResult.Ok)
        assertEquals(sha(bytes), ok.hex)
        assertEquals(bytes.size.toLong(), File(goodDir, "m.gguf").length())

        val (bad, badDir) = store()
        val wrong = CheckedStream(ByteArrayInputStream(bytes), bytes.size.toLong(), "0".repeat(64))
        val refused = bad.import("m.gguf", bytes.size.toLong(), wrong)
        assertTrue(refused is ModelStore.ImportResult.Refused)
        assertTrue(wrong.mismatch)
        assertEquals("nothing kept, not even a half file", 0, badDir.listFiles().orEmpty().size)
    }

    @Test
    fun aFileLargerThanItSaidIsCutOffAndKeepsNothing() {
        val bytes = ByteArray(200_000) { 7 }
        val (store, dir) = store()
        val stream = CheckedStream(ByteArrayInputStream(bytes), 100_000L, null)
        val refused = store.import("m.gguf", null, stream)
        assertTrue(refused is ModelStore.ImportResult.Refused)
        assertTrue(stream.overCap)
        assertFalse(stream.mismatch)
        assertEquals(0, dir.listFiles().orEmpty().size)
    }

    @Test
    fun wifiOnlyIsOnUntilTheOwnerTurnsItOff() {
        val flags = mutableMapOf<String, Boolean>()
        val store = object : LocalAiFlagStore {
            override fun readBoolean(key: String, fallback: Boolean) = flags[key] ?: fallback
            override fun writeBoolean(key: String, value: Boolean) { flags[key] = value }
        }
        val settings = ModelDownloadSettings(store)
        assertTrue(settings.wifiOnly)
        val before = ModelDownloadSettings.changes.value
        settings.wifiOnly = false
        assertFalse(settings.wifiOnly)
        assertTrue(ModelDownloadSettings.changes.value > before)
    }

    private fun source(name: String): String =
        File("src/main/java/com/jarvis/client/modeldl/$name").readText()

    @Test
    fun theRequestCarriesNothingAboutTheOwnerAndEveryHopIsChecked() {
        val forbidden = listOf("TokenStore", "X-Jarvis-Client", "JarvisApi", "Authorization", "http://", "Cookie:")
        for (file in File("src/main/java/com/jarvis/client/modeldl").listFiles().orEmpty().filter { it.name.endsWith(".kt") }) {
            val text = file.readText()
            for (word in forbidden) assertFalse("${file.name} must contain no $word", text.contains(word))
        }
        val net = source("ModelDownloadAndroid.kt")
        for (pin in listOf(
            ".addNetworkInterceptor(publicOnly)", ".dns(publicDns)", "CookieJar.NO_COOKIES",
            ".followSslRedirects(false)", ".cache(null)", "ModelStoreAndroid.forApp(app).import(",
        )) {
            assertTrue("ModelDownloadAndroid must keep $pin", net.contains(pin))
        }
        // It starts only from the owner's tap: nothing schedules it.
        for (word in listOf("WorkManager", "AlarmManager", "BOOT_COMPLETED", "JobScheduler")) {
            assertFalse(net.contains(word))
        }
    }

    @Test
    fun theScreenOffersItOnlyThroughTheLinkPlate() {
        val screen = File("src/main/java/com/jarvis/client/localai/LocalAiScreen.kt").readText()
        assertEquals(1, Regex(Regex.escape("ModelFromLinkPlate(")).findAll(screen).count())
        val plate = source("ModelFromLinkPlate.kt")
        assertTrue("the fetch starts only from the Download button", plate.contains("onClick = { ModelDownloadAndroid.download(context) }"))
        assertEquals(1, Regex(Regex.escape("ModelDownloadAndroid.download(")).findAll(plate).count())
        assertTrue("Download is shown only after a check that fitted", plate.contains("is ModelDownloadAndroid.State.Checked ->"))
    }

    @Test
    fun theWordsSayAtlasNotTheOldName() {
        val words = source("ModelDownload.kt").substringAfter("object ModelDownloadWords")
        assertFalse(words.contains("Jarvis"))
        assertTrue(ModelDownloadWords.HELP.contains("nothing about you, your PC or your chats"))
        assertTrue(ModelDownloadWords.done("m.gguf", false).contains("not checked"))
    }
}
