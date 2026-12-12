package com.jarvis.client

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Battery check, 2026-12-12: a screen's own repeating read stops while the app
 * is out of sight. Compose keeps a screen composed with the activity stopped,
 * so a plain `while` loop in a LaunchedEffect keeps asking the PC from a
 * pocket. Source pins: each loop sits inside `repeatOnLifecycle(STARTED)`.
 */
class ScreenPollsInSightTest {

    private fun screen(name: String) =
        repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/$name").readText()

    private fun blockBefore(src: String, marker: String): String {
        val at = src.indexOf(marker)
        assertTrue("$marker not found", at >= 0)
        val start = src.lastIndexOf("LaunchedEffect(", at)
        return src.substring(start, at)
    }

    @Test
    fun home_pc_media_reads_only_while_started() {
        val block = blockBefore(screen("HomeScreen.kt"), "delay(com.jarvis.client.net.PcMedia.POLL_MS)")
        assertTrue(block, block.contains("repeatOnLifecycle(Lifecycle.State.STARTED)"))
    }

    @Test
    fun deep_questions_re_read_only_while_started() {
        val block = blockBefore(screen("BigModelPlate.kt"), "delay(BigModel.DEEP_POLL_MS)")
        assertTrue(block, block.contains("repeatOnLifecycle(Lifecycle.State.STARTED)"))
    }

    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
