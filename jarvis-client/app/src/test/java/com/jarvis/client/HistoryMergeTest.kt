package com.jarvis.client

import com.jarvis.client.net.ChatLog
import com.jarvis.client.net.HistoryView
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Merging chats from the phone's History, and undoing a merge (2026-12-12,
 * the owner: "consolidate or merge them ... so they don't pile up but don't get
 * erased accidently"; docs/JARVIS-API.md section 18.10).
 *
 * The wire contract held here, as the backend half builds it
 * (backend/test_chat_merge.py proves the PC's side):
 * - `POST /api/conversations/merge` body `{"ids": [a, b]}` -> 200 `{"ok", "id", "title", ...}`;
 * - `POST /api/conversations/unmerge` body exactly `{"id"}` -> 200 `{"ok", "id", "restored"}`;
 * - a refusal is `{"ok": false, "error", "message"}`; a bodyless 404 is an older PC.
 */
class HistoryMergeTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    private fun row(id: String, kind: String = "chat", title: String = id, updated: Long = 1L,
                    archived: Boolean = false, merged: Boolean = false) =
        ChatLog.Summary(
            id = id, title = title, started = 1L, updated = updated, turns = 2, device = "desktop",
            hasVoice = false, tainted = false, kind = kind, archived = archived, merged = merged,
        )

    @Test
    fun `the bodies are exactly the two ids, and the one id`() {
        val merge = obj(ChatLog.mergeBody("conv-aaaa", "conv-bbbb"))
        assertEquals(setOf("ids"), merge.keys)
        assertEquals(
            JsonArray(listOf(JsonPrimitive("conv-aaaa"), JsonPrimitive("conv-bbbb"))),
            merge["ids"],
        )
        assertEquals(setOf("id"), obj(ChatLog.unmergeBody("merge-1")).keys)
        assertEquals("/api/conversations/merge", ChatLog.MERGE_PATH)
        assertEquals("/api/conversations/unmerge", ChatLog.UNMERGE_PATH)
    }

    @Test
    fun `the list says which chats a merge made`() {
        val page = ChatLog.page(
            obj("""{"conversations": [{"id": "merge-1", "title": "Merged: x", "merged": true},
                   {"id": "conv-a", "title": "a"}]}"""),
        )
        assertTrue(page.conversations[0].merged)
        assertFalse(page.conversations[1].merged)
    }

    @Test
    fun `only own chats and Live sessions are offered, most recent first`() {
        val me = row("conv-me")
        val rows = listOf(
            me,
            row("conv-old", updated = 5),
            row("conv-new", updated = 9),
            row("conv-live", kind = "live", updated = 7),
            row("conv-support", kind = "support", updated = 99),
            row("conv-crisis", title = "A difficult moment", updated = 98),
            row("conv-away", archived = true, updated = 97),
        )
        assertEquals(
            listOf("conv-new", "conv-live", "conv-old"),
            ChatLog.mergeChoices(me, rows).map { it.id },
        )
        val many = (1..20).map { row("conv-$it", updated = it.toLong()) }
        assertEquals(ChatLog.MERGE_CHOICES, ChatLog.mergeChoices(me, many).size)
    }

    @Test
    fun `the menu offers Merge, or Undo merge on a chat a merge made`() {
        val plain = HistoryView.menu(emptyList(), filing = false, row = row("conv-a"))
        assertTrue(HistoryView.Action.MERGE in plain)
        assertFalse(HistoryView.Action.UNMERGE in plain)
        val made = HistoryView.menu(emptyList(), filing = false, row = row("merge-1", merged = true))
        assertTrue(HistoryView.Action.UNMERGE in made)
        assertFalse(HistoryView.Action.MERGE in made)
        val support = HistoryView.menu(emptyList(), filing = false, row = row("s-1", kind = "support"))
        assertFalse(HistoryView.Action.MERGE in support)
        // Without a row (an older caller) the menu is what it was.
        assertFalse(HistoryView.Action.MERGE in HistoryView.menu(emptyList(), filing = false))
        assertEquals("Merge with…", HistoryView.actionLabel(HistoryView.Action.MERGE, false))
        assertEquals("Undo merge", HistoryView.actionLabel(HistoryView.Action.UNMERGE, false))
    }

    @Test
    fun `the question says nothing is lost, and answers are read plainly`() {
        assertTrue(ChatLog.mergeQuestion("a", "b").contains("archived, not deleted, and Undo merge puts them back"))
        val yes = ChatLog.mergeAnswer(200, obj("""{"ok": true, "id": "merge-1", "title": "Merged: a"}"""))
        assertTrue(yes.ok)
        assertEquals("Merged: a", yes.title)
        assertFalse(ChatLog.mergeAnswer(200, obj("""{"ok": true}""")).ok)
        val changed = ChatLog.mergeAnswer(
            409,
            obj("""{"ok": false, "error": "changed", "message": "It has new messages."}"""),
            ChatLog.UNMERGE_REFUSED,
        )
        assertEquals("It has new messages.", changed.said)
        assertEquals(ChatLog.MERGE_OLD_PC, ChatLog.mergeAnswer(404, null).said)
        assertEquals(ChatLog.UNMERGE_REFUSED, ChatLog.mergeAnswer(500, null, ChatLog.UNMERGE_REFUSED).said)
    }

    @Test
    fun `the screen offers both and the runtime guards them like the other History writes`() {
        val screen = repoFile("$MAIN/ui/screens/HistoryScreen.kt").readText()
        assertTrue(screen.contains("HistoryView.Action.MERGE, HistoryView.Action.UNMERGE -> onMerge()"))
        assertTrue(screen.contains("private fun MergeChatCard("))
        assertTrue(screen.contains("JarvisRuntime.mergeHistory(row.id, other?.id)"))
        val runtime = repoFile("$MAIN/JarvisRuntime.kt").readText()
        val at = runtime.indexOf("suspend fun mergeHistory(")
        assertTrue(at >= 0)
        val body = runtime.substring(at, runtime.indexOf("\n    }\n", at))
        val blocker = body.indexOf("actionBlocker()")
        val hidden = body.indexOf("privateListsHidden")
        val send = body.indexOf("api.historyUnmerge(")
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
