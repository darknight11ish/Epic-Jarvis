package com.jarvis.client

import com.jarvis.client.net.AttachFile
import com.jarvis.client.net.SharedFile
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A document or recording from another app's Share menu - `net/SharedFile.kt` and its wiring. */
class SharedFileTest {

    private val own = "com.jarvis.client"

    private fun read(path: String): String =
        File("src/main/$path").readText().replace("\r\n", "\n")

    private val activity by lazy { read("java/com/jarvis/client/MainActivity.kt") }

    /** The manifest filter that names a PDF, and nothing around it. */
    private fun documentFilter(): String =
        read("AndroidManifest.xml").split("<intent-filter>")
            .single { it.contains("\"application/pdf\"") }
            .substringBefore("</intent-filter>")

    @Test
    fun `only another app's content address is opened`() {
        assertTrue(SharedFile.mayOpen("content", "com.android.providers.downloads.documents", own))
        assertTrue(SharedFile.mayOpen("content", "10@media", own))
        assertFalse(SharedFile.mayOpen("file", "", own))
        assertFalse(SharedFile.mayOpen(null, "media", own))
        assertFalse(SharedFile.mayOpen("content", null, own))
        assertFalse(SharedFile.mayOpen("content", own, own))
        assertFalse(SharedFile.mayOpen("content", "$own.sendfile", own))
        assertFalse(SharedFile.mayOpen("content", "0@$own.updates", own))
    }

    @Test
    fun `the Share menu offers every document kind, and recordings`() {
        val filter = documentFilter()
        assertTrue(filter.contains("android.intent.action.SEND\""))
        // text/plain has its own filter already.
        for (kind in AttachFile.DOCUMENT_KINDS.filter { it.mime != "text/plain" }) {
            assertTrue("${kind.extension} is missing", filter.contains("\"${kind.mime}\""))
        }
        assertTrue(filter.contains("\"audio/*\""))
    }

    @Test
    fun `the Share menu does not offer every file, or several at once`() {
        val manifest = read("AndroidManifest.xml")
        val filter = documentFilter()
        assertFalse(filter.contains("\"*/*\""))
        assertFalse(filter.contains("application/octet-stream"))
        assertFalse(manifest.contains("android.intent.action.SEND_MULTIPLE"))
    }

    @Test
    fun `a shared file is held under the chat box and never sent`() {
        val body = activity.substringAfter("private fun attachSharedFile(")
            .substringBefore("\n    }\n")
        assertTrue(body.contains("readAttachFile(uri, info)"))
        assertTrue(body.contains("attachedFile.value = out.file"))
        assertTrue(body.contains("SharedFile.refused(out.why)"))
        assertFalse("sharing must not send", body.contains("sendTypedChat"))
    }

    @Test
    fun `the share intent checks the address and ignores a replay`() {
        val body = activity.substringAfter("private fun readShareIntent(")
            .substringBefore("private fun readRewriteIntent(")
        val check = body.indexOf("SharedFile.mayOpen(")
        assertTrue(check >= 0)
        assertTrue(check < body.indexOf("sharedFile.value = stream"))
        assertTrue(check < body.indexOf("sharedPicture.value = stream"))
        assertTrue(body.contains("FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY"))
    }

    @Test
    fun `a refusal says nothing was sent`() {
        assertEquals("Too big. Nothing was sent.", SharedFile.refused("Too big."))
        assertTrue(SharedFile.NOT_OPENED.contains("nothing was sent"))
        assertTrue(SharedFile.LIVE_TAKES_WORDS.contains("Nothing was sent."))
    }
}
