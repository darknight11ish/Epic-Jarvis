package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.UndoChange
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The Undo button under an answer ([UndoChange]; docs/JARVIS-API.md section
 * 132). Mirrors `jarvis-desktop/tests/undo-change.mjs`: the same ids, the same
 * reading of the PC's answers, the same words.
 */
class UndoChangeTest {

    private val repo: File = run {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null && !File(dir, "features/features.json").isFile) dir = dir.parentFile
        requireNotNull(dir) { "features/features.json not found" }
        dir
    }

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject
    private fun reply(code: Int, json: String?) = UndoChange.Reply(code, json?.let { obj(it) })

    @Test
    fun `ids are checked, kept once, and at most five`() {
        assertEquals(
            listOf("rc0000000001", "rc0000000002"),
            UndoChange.checkIds(listOf(" rc0000000001 ", "rc0000000001", "a/b", null, "", "rc0000000002")),
        )
        val many = (1..9).map { "rc00000000%02d".format(it) }
        assertEquals(UndoChange.MAX_IDS, UndoChange.checkIds(many).size)
        assertFalse(UndoChange.validId("x".repeat(65)))
        assertFalse(UndoChange.validId("abc"))
    }

    @Test
    fun `the route key and the note follow name receipts, and junk names none`() {
        assertEquals(
            listOf("rc0000000001"),
            UndoChange.idsFromRoute("""{"kind":"quick","undo":["rc0000000001", 7, "../x"]}"""),
        )
        assertEquals(emptyList<String>(), UndoChange.idsFromRoute("""{"undo":"rc0000000001"}"""))
        assertEquals(emptyList<String>(), UndoChange.idsFromRoute("not json"))
        assertEquals(emptyList<String>(), UndoChange.idsFromRoute(null))
        assertEquals("rc0000000003", UndoChange.idFromJob(obj("""{"state":"done","receipt":"rc0000000003"}""")))
        assertNull(UndoChange.idFromJob(obj("""{"state":"done"}""")))
        assertNull(UndoChange.idFromJob(obj("""{"receipt":"a b"}""")))
    }

    @Test
    fun `the paths are the PC's own receipts routes`() {
        assertEquals("/api/receipts?limit=5&ids=rc0000000001,rc0000000002",
            UndoChange.readPath(listOf("rc0000000001", "rc0000000002")))
        assertNull(UndoChange.readPath(listOf("a/b")))
        assertEquals("/api/receipts/rc0000000001/undo", UndoChange.undoPath("rc0000000001"))
        assertNull(UndoChange.undoPath("../undo"))
    }

    @Test
    fun `a read keeps only what the button needs`() {
        val r = UndoChange.parseRead(reply(200, """{"ok":true,"waiting":false,
            "last":{"receipt_id":"rc0000000001","outcome":"undone","message":"Approved. The change was put back."},
            "receipts":[{"receipt_id":"rc0000000001","undoable":false,"undone":true,"summary":"Renamed a note"},
                        {"receipt_id":"rc0000000002","undoable":true,"undone":false,"summary":"Moved a note"},
                        {"receipt_id":"bad id","undoable":true}]}"""))
        assertTrue(r.available)
        assertEquals(listOf("rc0000000001", "rc0000000002"), r.rows.map { it.id })
        assertTrue(r.rows[1].undoable)
        assertEquals("rc0000000001", r.last?.id)
        // A locked PC withholds the rows: the button says to unlock.
        assertTrue(UndoChange.parseRead(reply(200, """{"ok":true,"withheld":true,"receipts":[]}""")).hidden)
        // A failed read offers nothing.
        assertFalse(UndoChange.parseRead(reply(500, null)).available)
    }

    @Test
    fun `pressing Undo reads the PC's answer, refusals included`() {
        val asked = UndoChange.pressFor(reply(202, """{"ok":true,"status":"waiting","message":"Waiting for your yes."}"""))
        assertTrue(asked.waiting)
        assertEquals("Waiting for your yes.", asked.text)
        val gone = UndoChange.pressFor(reply(404, """{"ok":false,"error":"not found"}"""))
        assertEquals(UndoChange.w("gone"), gone.text)
        assertFalse(gone.keepsButton)
        assertEquals(UndoChange.w("already"), UndoChange.pressFor(reply(409, """{"ok":false}""")).text)
        // A PC without the routes answers 404 without the module's own `ok`.
        assertEquals(UndoChange.w("missing"), UndoChange.pressFor(reply(404, null)).text)
        val other = UndoChange.pressFor(reply(503, """{"ok":false,"error":"The receipts store is busy."}"""))
        assertEquals("The receipts store is busy.", other.text)
        assertTrue(other.keepsButton)
    }

    @Test
    fun `the card's outcome ends the button once, unless the change was never asked about`() {
        val waiting = UndoChange.Read(available = true, waiting = true)
        assertNull(UndoChange.outcomeFor(waiting, "rc0000000001"))
        val said = UndoChange.Read(available = true,
            last = UndoChange.Last("rc0000000001", "declined", "You said no, so nothing was put back."))
        val out = UndoChange.outcomeFor(said, "rc0000000001")!!
        assertEquals("You said no, so nothing was put back.", out.text)
        assertFalse(out.again)
        // Another card was in the way: this one was not asked about.
        val other = UndoChange.Read(available = true,
            last = UndoChange.Last("rc0000000009", "undone", "Approved."))
        assertTrue(UndoChange.outcomeFor(other, "rc0000000001")!!.again)
    }

    @Test
    fun `the words are the desktop's word for word`() {
        val js = File(repo, "jarvis-desktop/src/undo-change.js").readText()
        val rust = File(repo, "jarvis-desktop/src-tauri/src/brain/undo_change.rs").readText()
        for ((key, text) in UndoChange.WORDS) {
            val where = if (key == "missing") rust else js
            assertTrue("$key: \"$text\" is not in the desktop's copy", where.contains("\"$text\""))
        }
    }
}
