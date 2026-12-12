package com.jarvis.client

import com.jarvis.client.net.ChatLog
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Renaming ONE chat from the phone's History (2026-12-12, the owner: "dozens
 * upon dozens of conversations"; docs/JARVIS-API.md section 18.8).
 *
 * The wire contract held here, as the backend half builds it
 * (backend/test_chat_rename.py proves the PC's side):
 * - `POST /api/conversations/rename` body exactly `{"id", "title"}`;
 * - 200 `{"ok": true, "id", "title", "was", "changed"}`;
 * - a refusal is `{"ok": false, "error", "message"}` with a plain sentence:
 *   400 bad title, 404 a chat that is gone, 409 a crisis chat, 423 while the
 *   private lists are hidden. A bodyless 404 is an older PC with no route.
 */
class HistoryRenameTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    @Test
    fun `the body is exactly the id and the title`() {
        val body = obj(ChatLog.renameBody("conv-aaaa", "Boiler quotes"))
        assertEquals(setOf("id", "title"), body.keys)
        assertEquals("/api/conversations/rename", ChatLog.RENAME_PATH)
    }

    @Test
    fun `a title is folded and trimmed, and one that could never be is refused`() {
        assertEquals("Boiler quotes", ChatLog.cleanTitle("  Boiler   quotes "))
        assertEquals("x".repeat(80), ChatLog.cleanTitle("x".repeat(80)))
        for (bad in listOf(null, "", "   ", "two\nlines", "x".repeat(81), "a\u0007b")) {
            assertNull(bad.toString(), ChatLog.cleanTitle(bad))
        }
    }

    @Test
    fun `a yes carries the new title and the old one, and says both`() {
        val yes = ChatLog.renameAnswer(
            200,
            obj("""{"ok": true, "id": "conv-aaaa", "title": "Boiler", "was": "how much", "changed": true}"""),
        )
        assertTrue(yes.ok)
        assertEquals("Boiler", yes.title)
        assertEquals("how much", yes.was)
        assertEquals("Renamed to \"Boiler\". It was \"how much\".", ChatLog.renameSaid("Boiler", "how much"))
        assertEquals("Renamed to \"Boiler\".", ChatLog.renameSaid("Boiler", "Boiler"))
        // A 2xx without the title is not a yes: the row must not change on it.
        assertFalse(ChatLog.renameAnswer(200, obj("""{"ok": true}""")).ok)
    }

    @Test
    fun `a refusal says the PC's own sentence, and an older PC says to update`() {
        val crisis = ChatLog.renameAnswer(
            409,
            obj("""{"ok": false, "error": "crisis", "message": "This chat keeps its title."}"""),
        )
        assertFalse(crisis.ok)
        assertEquals("This chat keeps its title.", crisis.said)
        assertEquals(ChatLog.RENAME_OLD_PC, ChatLog.renameAnswer(404, null).said)
        assertEquals(ChatLog.RENAME_REFUSED, ChatLog.renameAnswer(500, null).said)
    }

    @Test
    fun `the screen offers Rename and the runtime guards it like the other History writes`() {
        val screen = repoFile("$MAIN/ui/screens/HistoryScreen.kt").readText()
        assertTrue(screen.contains("HistoryView.Action.RENAME -> onRename()"))
        assertTrue(screen.contains("private fun RenameChatCard("))
        assertTrue(screen.contains("JarvisRuntime.renameHistory(row.id, title)"))
        val runtime = repoFile("$MAIN/JarvisRuntime.kt").readText()
        val at = runtime.indexOf("suspend fun renameHistory(")
        assertTrue(at >= 0)
        val body = runtime.substring(at, runtime.indexOf("\n    }\n", at))
        // Held on a stale link (rule 4) and refused while the lists are hidden,
        // both before anything is sent.
        val blocker = body.indexOf("actionBlocker()")
        val hidden = body.indexOf("privateListsHidden")
        val send = body.indexOf("api.historyRename(")
        assertTrue(blocker in 0 until send && hidden in 0 until send)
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

    private companion object {
        const val MAIN = "jarvis-client/app/src/main/java/com/jarvis/client"
    }
}
