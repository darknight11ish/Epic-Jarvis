package com.jarvis.client

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Battery check, 2026-12-12: the reads that only feed what Home draws run only
 * while the app is in sight. EventService keeps JarvisRuntime alive all day, so
 * a plain `while (true)` beat in its scope runs in a pocket too - the preset
 * line was read every 4 seconds that way, about 21,000 requests a day.
 *
 * Source pins, because the runtime is one big object with no seam for a JVM
 * test: each Home-only read sits inside `_inSight.collectLatest`, MainActivity
 * sets the flag from onStart/onStop, and the approval queue's safety beat is
 * NOT gated - cards must keep arriving with the app out of sight.
 */
class InSightPollsTest {

    private val runtime by lazy { repoFile("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt").readText() }
    private val activity by lazy { repoFile("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt").readText() }

    /** The text of the `scope.launch { ... }` block that contains [marker]. */
    private fun launchAround(marker: String): String {
        val at = runtime.indexOf(marker)
        assertTrue("$marker not found in JarvisRuntime.kt", at >= 0)
        val start = runtime.lastIndexOf("scope.launch", at)
        return runtime.substring(start, at)
    }

    @Test
    fun the_preset_line_is_read_only_in_sight() {
        val block = launchAround("delay(PresetLoading.POLL_MS)")
        assertTrue(block, block.contains("_inSight.collectLatest"))
        assertTrue("out of sight the line is cleared", block.contains("_presetLoading.value = null"))
    }

    @Test
    fun the_inbox_tidy_strip_is_read_only_in_sight() {
        val block = launchAround("delay(InboxTidy.POLL_MS)")
        assertTrue(block, block.contains("_inSight.collectLatest"))
    }

    @Test
    fun the_model_check_is_read_only_in_sight() {
        val block = launchAround("delay(com.jarvis.client.ModelWords.POLL_MS)")
        assertTrue(block, block.contains("_inSight.collectLatest"))
        assertTrue(block, block.contains("refreshModelState()") && block.contains("refreshModelLane()"))
    }

    @Test
    fun the_approval_queue_beat_is_not_gated() {
        val block = launchAround("delay(QueueBeat.EVERY_MS)")
        assertTrue(
            "the approval safety beat must keep running with the app out of sight",
            !block.contains("_inSight"),
        )
    }

    @Test
    fun main_activity_sets_the_flag_from_start_and_stop() {
        assertTrue(activity.contains("JarvisRuntime.setInSight(true)"))
        assertTrue(activity.contains("if (!isChangingConfigurations) JarvisRuntime.setInSight(false)"))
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
