package com.jarvis.client

import com.jarvis.client.net.FreeSpace
import java.io.File
import java.nio.file.Files
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Free up space": what starts ticked, what is sent, and what a phone clear may touch. */
class FreeSpaceTest {

    @Test
    fun only_temporary_files_and_cache_start_ticked() {
        assertEquals(listOf("temp_files", "pycache"), FreeSpace.ROWS.filter { it.ticked }.map { it.key })
        assertEquals(7, FreeSpace.ROWS.size)
    }

    @Test
    fun only_ticked_known_categories_are_sent() {
        assertEquals(
            """{"categories":["temp_files","logs"]}""",
            FreeSpace.applyBody(setOf("logs", "temp_files", "downloads")),
        )
    }

    @Test
    fun sizes_are_read_and_paths_are_not_kept() {
        val body = Json.parseToJsonElement(
            """{"items":[{"category":"logs","bytes":5,"path":"x"},{"category":"logs","bytes":7}]}""",
        ) as JsonObject
        val sizes = FreeSpace.sizes(body)!!
        assertEquals(FreeSpace.Size(2, 12L), sizes["logs"])
        assertEquals("Nothing to clear now.", FreeSpace.rowSize(sizes, "pycache"))
        assertEquals("under 1 MB now.", FreeSpace.rowSize(sizes, "logs"))
    }

    @Test
    fun a_phone_clear_leaves_received_files_and_updates_alone() {
        val dir = Files.createTempDirectory("cache").toFile()
        fun put(name: String, age: Long = 0L) = File(dir, name).apply {
            parentFile?.mkdirs()
            writeText("abc")
            setLastModified(System.currentTimeMillis() - age)
        }
        val card = put("cards/a.svg")
        val old = put("story-add-1.tmp", 48L * 3600_000L)
        val fresh = put("story-add-2.tmp")
        val received = put("received/photo.jpg", 90L * 3600_000L)
        val apk = put("updates/jarvis-client.apk", 90L * 3600_000L)
        FreeSpace.clearPhone(dir)
        assertFalse(card.exists())
        assertFalse(old.exists())
        assertTrue(fresh.exists())
        assertTrue(received.exists())
        assertTrue(apk.exists())
        dir.deleteRecursively()
    }
}
