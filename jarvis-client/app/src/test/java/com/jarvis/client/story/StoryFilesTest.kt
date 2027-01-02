package com.jarvis.client.story

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** Bug audit 7: a story recording that ended badly was deleted, or could not be played. */
class StoryFilesTest {

    @get:Rule
    val temp = TemporaryFolder()

    private lateinit var files: StoryFiles

    @Before
    fun start() {
        files = StoryFiles(temp.newFolder("story-recordings"))
    }

    private fun save(id: String, finished: Boolean, at: Long = 1, ms: Long = 60_000) =
        files.save(id, "p1", "Nonna", "The war", ms, at, finished)

    @Test
    fun `a recorder that fails to close never costs a real recording`() {
        val hour = 3_600_000L
        assertEquals(StoryFiles.Ending.KEPT_CUT, StoryFiles.ending(stopped = false, ms = hour, bytes = 29_000_000))
        assertEquals(StoryFiles.Ending.KEPT, StoryFiles.ending(stopped = true, ms = hour, bytes = 29_000_000))
        // A short one that closed is kept too, as before.
        assertEquals(StoryFiles.Ending.KEPT, StoryFiles.ending(stopped = true, ms = 800, bytes = 4_000))
        // Android's own case: stopped before there was anything.
        assertEquals(StoryFiles.Ending.NOTHING, StoryFiles.ending(stopped = false, ms = 400, bytes = 100))
        assertEquals(StoryFiles.Ending.NOTHING, StoryFiles.ending(stopped = false, ms = hour, bytes = 0))
    }

    @Test
    fun `a recording cut off by the app dying is listed with its length and plays to the cut`() {
        files.fresh("a", StoryFiles.SAFE).writeBytes(ByteArray(500))
        save("a", finished = false, ms = 754_000)
        val w = files.waiting(running = "").single()
        assertEquals("p1", w.person)
        assertEquals(754.0, w.seconds, 0.01)
        assertTrue(w.unfinished && w.survives)
        assertFalse(w.cutWords.contains("may not play"))
    }

    @Test
    fun `recordings made before this change are still listed, sent and deleted`() {
        files.fresh("old", StoryFiles.OLD).writeBytes(ByteArray(10))
        files.fresh("new", StoryFiles.SAFE).writeBytes(ByteArray(10))
        files.fresh("now", StoryFiles.SAFE).writeBytes(ByteArray(10))
        save("old", finished = false, at = 1)
        save("new", finished = true, at = 2)
        File(files.folder, "old.marks").writeText("1.0 ")
        assertEquals(listOf("new", "old"), files.waiting(running = "now").map { it.id })
        assertEquals("m4a", files.sound("old").extension)
        assertEquals("aac", files.sound("new").extension)
        assertTrue(files.waiting("now").last().cutWords.contains("may not play"))
        assertEquals("", files.waiting("now").first().cutWords)
        files.delete("old")
        assertEquals(listOf("new", "now"), files.waiting("").map { it.id }.sorted())
        assertFalse(File(files.folder, "old.m4a").exists())
    }

    @Test
    fun `a note that cannot be rewritten keeps its old words`() {
        val note = File(files.folder, "a.json")
        assertTrue(StoryFiles.replace(note, "first"))
        // Nothing can be written beside it: the same failure as a full phone.
        File(files.folder, "a.json.part").mkdir()
        File(files.folder, "a.json.part/x").writeText("x")
        assertFalse(StoryFiles.replace(note, "second"))
        assertEquals("first", note.readText())
    }

    @Test
    fun `making a recording safe never brings a deleted one back`() {
        files.settle("gone")
        assertTrue(files.folder.listFiles().orEmpty().isEmpty())
    }

    @Test
    fun `a recording that stops growing is noticed once, and a pause is not one`() {
        val watch = SavingWatch()
        assertFalse(watch.look(1_000, 8_000))
        assertFalse(watch.look(60_000, 480_000))
        // Paused: recorded time stands still, however long.
        repeat(600) { assertFalse(watch.look(60_000, 480_000)) }
        assertFalse(watch.look(74_000, 480_000))
        assertTrue(watch.look(75_000, 480_000))
        assertFalse(watch.look(76_000, 480_000))
        assertEquals(60_000, watch.savedMs)
        assertTrue(SavingWatch.words(watch.savedMs, survives = true).contains("up to 1:00 is kept"))
        assertFalse(SavingWatch.words(watch.savedMs, survives = false).contains("1:00"))
        // It grows again: not in trouble any more.
        assertFalse(watch.look(77_000, 490_000))
        assertFalse(watch.stalled)
    }

    /** The recorder itself needs a phone; these are the lines the fix stands on. */
    @Test
    fun `the recorder tries the kind that survives a cut and only falls back to the other`() {
        val code = source("StoryRecorder.kt")
        val safe = code.indexOf("open(StoryFiles.SAFE, MediaRecorder.OutputFormat.AAC_ADTS)")
        val old = code.indexOf("open(StoryFiles.OLD, MediaRecorder.OutputFormat.MPEG_4)")
        assertTrue(safe in 1 until old)
        val stop = code.substringAfter("fun stop(discard: Boolean = false)").substringBefore("private fun stopService()")
        assertFalse("a failed close alone never deletes", stop.contains("|| !closed"))
        // What goes to the PC is named for what it is.
        assertTrue(source("StoryController.kt").contains("recorder.sound(id).extension"))
    }

    private fun source(name: String): String {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/story/$name"
        while (dir != null && !File(dir, path).isFile) dir = dir.parentFile
        return File(requireNotNull(dir), path).readText()
    }
}
