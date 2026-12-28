package com.jarvis.client.screenshots

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The owner, 2026-12-27: screenshots are never scanned by a cloud model. The
 * code that reads and keeps them has no internet code at all.
 */
class ScreenshotsStayHereTest {

    private val banned = listOf(
        "okhttp", "java.net.", "javax.net.", "HttpURLConnection", "JarvisApi", "PhoneCloud", "ChatSession",
        "com.jarvis.client.net", "com.jarvis.client.cloud", "mlkit", "com.google.android.gms",
    )

    private fun sources(): List<File> {
        val root = sequenceOf(File("src/main/java"), File("app/src/main/java")).first { it.isDirectory }
        val dir = File(root, "com/jarvis/client/screenshots")
        return dir.listFiles().orEmpty().toList() + File(root, "com/jarvis/client/ui/screens/ScreenshotsScreen.kt")
    }

    @Test
    fun `the screenshot code cannot send anything`() {
        val files = sources()
        assertTrue(files.size >= 5)
        for (f in files) {
            val text = f.readText()
            for (word in banned) assertTrue("${f.name} mentions $word", !text.contains(word))
        }
    }
}
