package com.jarvis.client

import com.jarvis.client.data.PendingText
import com.jarvis.client.net.SmsSend
import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.w3c.dom.Element

/**
 * The contacts backup (2026-12-06): with no permission to read contacts, a voice
 * text waits IN MEMORY for two minutes and the owner picks the person and taps
 * Send. These tests hold the rules that keep that safe: the words expire, they
 * are never written down, only ONE file asks Android to send a text, the screen
 * is not exported, and nothing is sent without the owner's tap.
 */
class PickContactBackupTest {

    @After
    fun clear() = PendingText.clear()

    private fun src(path: String): String =
        repoFile("jarvis-client/app/src/main/java/com/jarvis/client/$path").readText()

    @Test
    fun `held words come back until the two minutes are up`() {
        PendingText.hold("running ten late", nowMs = 1_000)
        assertEquals("running ten late", PendingText.peek(nowMs = 1_000 + PendingText.HOLD_MS - 1))
    }

    @Test
    fun `held words are gone at two minutes and stay gone`() {
        PendingText.hold("running ten late", nowMs = 1_000)
        assertNull(PendingText.peek(nowMs = 1_000 + PendingText.HOLD_MS))
        assertNull(PendingText.peek(nowMs = 1_000))
    }

    @Test
    fun `two minutes is exactly 120 seconds`() {
        assertEquals(120_000L, PendingText.HOLD_MS)
    }

    @Test
    fun `a newer text replaces the older one and clear removes it`() {
        PendingText.hold("first", 0)
        PendingText.hold("second", 10)
        assertEquals("second", PendingText.peek(20))
        PendingText.clear()
        assertNull(PendingText.peek(20))
    }

    @Test
    fun `blank words are never held`() {
        PendingText.hold("   ", 0)
        assertNull(PendingText.peek(1))
    }

    @Test
    fun `what the PC is told says nothing was sent`() {
        assertTrue(SmsSend.PICK_WAITING.contains("Nothing has been sent"))
        assertFalse(SmsSend.PICK_WAITING.contains("sent to", ignoreCase = true))
    }

    @Test
    fun `a command is taken off the flow before it is acted on`() {
        // A StateFlow hands its last value to every new collector, so a command
        // left there was texted again when hands-free was switched off and on.
        val code = src("service/HandsfreeService.kt")
        val taken = code.indexOf("JarvisRuntime.takeHandsfreeCommand(command)")
        assertTrue("the command is never taken off the flow", taken > 0)
        assertTrue("taken only after the send", taken < code.indexOf("SmsDispatch.send("))
        assertFalse("a delivered-twice command would be sent twice", code.contains("lastCommand = null"))
    }

    @Test
    fun `a long text is split by Android's own count`() {
        // 71 to 160 characters with an emoji or a curly quote do not fit one part.
        val code = src("net/SmsDispatch.kt")
        assertTrue(code.contains("val parts = manager.divideMessage(text)"))
        assertFalse(code.contains("text.length >"))
    }

    @Test
    fun `PendingText is memory only`() {
        val code = src("data/PendingText.kt")
        for (banned in listOf("File(", "SharedPreferences", "DataStore", "openFileOutput", "Room", "writeText")) {
            assertFalse("PendingText must not touch storage ($banned)", code.contains(banned))
        }
    }

    @Test
    fun `only SmsDispatch asks Android to send a text`() {
        val owners = repoDir("jarvis-client/app/src/main/java")
            .walkTopDown().filter { it.extension == "kt" }
            .filter { f -> f.readText().let { "sendTextMessage(" in it || "sendMultipartTextMessage(" in it } }
            .map { it.name }.toList()
        assertEquals(listOf("SmsDispatch.kt"), owners)
    }

    @Test
    fun `the voice path and the pick screen both send through SmsDispatch`() {
        assertTrue(src("service/HandsfreeService.kt").contains("SmsDispatch.send("))
        assertTrue(src("PickContactActivity.kt").contains("SmsDispatch.send("))
    }

    @Test
    fun `the pick screen sends only from the Send button and clears the words first`() {
        val code = src("PickContactActivity.kt")
        // exactly one send call, inside the function the Send button calls
        assertEquals(1, Regex("SmsDispatch\\.send\\(").findAll(code).count())
        assertTrue(code.contains("setPositiveButton(R.string.pick_contact_send) { _, _ -> send(name, number, text) }"))
        val body = code.substringAfter("private fun send(")
        assertTrue(
            "the words must be cleared before the send, so a second tap cannot send twice",
            body.indexOf("PendingText.clear()") in 0 until body.indexOf("SmsDispatch.send("),
        )
    }

    @Test
    fun `the pick screen uses Android's own picker and asks for no permission`() {
        val code = src("PickContactActivity.kt")
        assertTrue(code.contains("Intent.ACTION_PICK"))
        assertFalse(code.contains("READ_CONTACTS"))
        assertFalse(code.contains("requestPermissions"))
    }

    @Test
    fun `the notification line names nobody and quotes nothing`() {
        assertFalse(SmsSend.PICK_READY.contains("Alex"))
        val service = src("service/HandsfreeService.kt")
        val body = service.substringAfter("private fun notifyPick()").substringBefore("private fun lockedWords")
        assertTrue(body.contains("SmsSend.PICK_READY"))
        assertFalse("the words themselves must never go in the notification", body.contains("command.text"))
    }

    @Test
    fun `the held path never sends and tells the PC it did not`() {
        val service = src("service/HandsfreeService.kt")
        val block = service.substringAfter("PendingText.hold(").substringBefore("return")
        assertTrue(block.contains("SmsSend.PICK_WAITING"))
        assertTrue(block.contains("ok = false"))
        assertFalse(block.contains("SmsDispatch"))
    }

    @Test
    fun `the pick screen is declared, not exported, and kept out of recents`() {
        val factory = DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }
        val doc = factory.newDocumentBuilder().parse(repoFile("jarvis-client/app/src/main/AndroidManifest.xml"))
        val android = "http://schemas.android.com/apk/res/android"
        val nodes = doc.getElementsByTagName("activity")
        val mine = (0 until nodes.length).map { nodes.item(it) as Element }
            .single { it.getAttributeNS(android, "name") == ".PickContactActivity" }
        assertEquals("false", mine.getAttributeNS(android, "exported"))
        assertEquals("true", mine.getAttributeNS(android, "excludeFromRecents"))
    }

    /** Walks up from Gradle's working folder (`jarvis-client/app`) to the repository. */
    private fun repoFile(rel: String): File = find(rel) { it.isFile }

    private fun repoDir(rel: String): File = find(rel) { it.isDirectory }

    private fun find(rel: String, ok: (File) -> Boolean): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (ok(f)) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
