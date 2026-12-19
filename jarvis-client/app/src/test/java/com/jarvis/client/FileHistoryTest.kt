package com.jarvis.client

import com.jarvis.client.net.FileHistory
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** File history on the phone (the owner's ruling of 2026-12-12; JARVIS-API section 140.6). */
class FileHistoryTest {
    private fun obj(s: String): JsonObject = Json.parseToJsonElement(s).jsonObject

    private fun repoRoot(): File {
        var dir: File? = File("").absoluteFile
        while (dir != null && !File(dir, "backend").isDirectory) dir = dir.parentFile
        return dir ?: error("repository root not found")
    }

    @Test
    fun `the paths are the PC's three guardian routes`() {
        assertEquals("/api/guardian/snapshots", FileHistory.SNAPSHOTS_PATH)
        assertEquals("/api/guardian/diff", FileHistory.DIFF_PATH)
        assertEquals("/api/guardian/restore", FileHistory.RESTORE_PATH)
    }

    @Test
    fun `a page is read newest first with the PC's own words`() {
        val page = FileHistory.page(obj(
            """{"ok": true, "more": true, "snapshots": [
                 {"path": "C:/p/a.md", "label": "a.md", "before_sha256": "AA", "size": 2048,
                  "timestamp": 100, "when": "yesterday", "reason": "before a write"},
                 {"path": "C:/p/b.md", "label": "b.md", "before_sha256": "bb", "size": 10,
                  "timestamp": 200, "when": "today", "reason": ""},
                 {"path": "", "before_sha256": "cc"}
               ]}""",
        ))
        assertEquals(listOf("b.md", "a.md"), page.rows.map { it.label })
        assertEquals("aa", page.rows[1].sha256)
        assertEquals("yesterday", page.rows[1].whenWords)
        assertTrue(page.more)
        assertFalse(page.withheld)
    }

    @Test
    fun `a withheld answer carries no rows and the PC's sentence`() {
        val page = FileHistory.page(obj(
            """{"ok": false, "withheld": true, "why": "Hidden while App lock is on.",
               "words": "Hidden while App lock is on.", "snapshots": []}""",
        ))
        assertTrue(page.withheld)
        assertTrue(page.rows.isEmpty())
        assertEquals("Hidden while App lock is on.", page.words)
    }

    @Test
    fun `the privacy flags are sent only while the private view is on`() {
        assertEquals("?limit=30", FileHistory.snapshotsQuery(false))
        assertTrue(FileHistory.snapshotsQuery(true).endsWith("&app_locked=1&hide_memory_lists=1"))
        val row = FileHistory.Row("C:/My notes/a b.md", "a b.md", "abc", 1, 1.0, "", "")
        val q = FileHistory.diffQuery(row, false)
        assertTrue(q, q.startsWith("?path=C%3A%2FMy+notes%2Fa+b.md&sha_before=abc"))
        assertFalse(q.contains("app_locked"))
    }

    @Test
    fun `a restore sends the row's own path and version and nothing else`() {
        val row = FileHistory.Row("C:/p/\"q\".md", "q", "abc", 1, 1.0, "", "")
        assertEquals("""{"path":"C:/p/\"q\".md","sha_before":"abc"}""", FileHistory.restoreBody(row))
    }

    @Test
    fun `only a real change counts as changed`() {
        val denied = FileHistory.restored(obj(
            """{"ok": false, "refused": true, "gated": true, "words": "You said no, so nothing changed."}""",
        ))
        assertFalse(denied.changed)
        assertEquals("You said no, so nothing changed.", denied.words)
        val same = FileHistory.restored(obj("""{"ok": true, "changed": false, "same": true}"""))
        assertTrue(same.ok)
        assertFalse(same.changed)
        assertTrue(FileHistory.restored(obj("""{"ok": true, "changed": true}""")).changed)
    }

    @Test
    fun `an older PC's refusal reads as update the PC, never as a bad key`() {
        val old = FileHistory.Reply(403, obj("""{"ok": false, "why": "not_this_pc"}"""))
        assertEquals(FileHistory.PC_ONLY_STILL, FileHistory.problem(old))
        assertEquals(FileHistory.BAD_KEY, FileHistory.problem(FileHistory.Reply(401, null)))
        assertEquals(FileHistory.WORDS.OLD_PC, FileHistory.problem(FileHistory.Reply(404, null)))
        assertEquals(FileHistory.WORDS.NOT_NOW, FileHistory.problem(FileHistory.Reply(0, null)))
        assertNull(FileHistory.problem(FileHistory.Reply(200, obj("""{"ok": true}"""))))
        assertNull(FileHistory.problem(FileHistory.Reply(400, obj("""{"ok": false, "words": "Say which file."}"""))))
    }

    @Test
    fun `a long diff is cut on the phone and says so, and an empty one says why`() {
        val long = "x".repeat(FileHistory.MAX_DIFF_VIEW_CHARS + 5)
        val d = FileHistory.diff(obj("""{"ok": true, "diff": "$long"}"""))
        assertEquals(FileHistory.MAX_DIFF_VIEW_CHARS, d.text.length)
        assertTrue(d.truncated)
        assertEquals(FileHistory.WORDS.DIFF_CUT, d.words)
        assertEquals(FileHistory.WORDS.SAME, FileHistory.diff(obj("""{"ok": true, "diff": "", "same": true}""")).words)
        assertEquals(" kept leading space", FileHistory.diff(obj("""{"ok": true, "diff": " kept leading space"}""")).text)
    }

    @Test
    fun `the plate is drawn under Projects, not guarded, and is not a -hidden plate`() {
        val root = repoRoot()
        val brain = File(root, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/BrainScreen.kt").readText()
        val sections = File(root, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/BrainSections.kt").readText()
        assertTrue(brain.contains("plate(\"file-history\""))
        assertTrue(brain.contains("FileHistorySection(canAct = canAct, hidden = privateHidden)"))
        assertTrue(sections.contains("Plate(\"file-history\""))
        assertFalse("file-history".endsWith("-hidden"))
    }

    @Test
    fun `the restore rides the long card client and is held on a stale link`() {
        val root = repoRoot()
        val api = File(root, "jarvis-client/app/src/main/java/com/jarvis/client/net/JarvisApi.kt").readText()
        val runtime = File(root, "jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val restore = api.substringAfter("suspend fun fileHistoryRestore").substringBefore("private suspend fun guardianCall")
        assertTrue(restore.contains("cardCall"))
        val held = runtime.substringAfter("suspend fun fileHistoryRestore").substringBefore("\n    }\n")
        assertTrue(held.contains("actionBlocker()"))
    }
}
