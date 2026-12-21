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

/**
 * The undo window for deleting a chat, on the phone (the owner's pick of
 * 2026-12-13: a setting, 10 minutes, 1 hour or off, starting at 10 minutes;
 * docs/JARVIS-API.md section 18.11).
 *
 * The wire contract held here, as the backend half builds it
 * (backend/test_chat_undo_delete.py proves the PC's side):
 * - `POST /api/history/settings` `{"undo_minutes": 0|10|60}`, no card;
 * - `GET /api/conversations/deleted` 200 `{"ok", "undo_minutes",
 *   "conversations": [{"id", "title", "deleted", "seconds_left"}]}`;
 * - `POST /api/conversations/restore` body exactly `{"id"}`, 200
 *   `{"ok": true, "id", "title"}`, a refusal `{"ok": false, "error",
 *   "message"}` with a plain sentence. A bodyless 404 is an older PC.
 */
class HistoryUndoDeleteTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    @Test
    fun `the setting sends only the three values the PC accepts`() {
        assertEquals(listOf(10, 60, 0), ChatLog.UNDO_MINUTES)
        assertEquals("""{"undo_minutes":60}""", ChatLog.undoMinutesBody(60))
        assertEquals("""{"undo_minutes":0}""", ChatLog.undoMinutesBody(0))
        assertNull("not one of 0, 10 or 60", ChatLog.undoMinutesBody(5))
        assertEquals(10, ChatLog.UNDO_DEFAULT)
    }

    @Test
    fun `the labels match the desktop's choice list`() {
        assertEquals(listOf("10 minutes", "1 hour", "Off (delete at once)"),
            ChatLog.UNDO_MINUTES.map(ChatLog::undoLabel))
    }

    @Test
    fun `only a shorter window or off asks first`() {
        assertTrue(ChatLog.undoNeedsConfirm(10, 0))
        assertTrue(ChatLog.undoNeedsConfirm(60, 0))
        assertTrue(ChatLog.undoNeedsConfirm(60, 10))
        assertFalse(ChatLog.undoNeedsConfirm(10, 60))
        assertFalse(ChatLog.undoNeedsConfirm(0, 10))
        assertTrue(ChatLog.undoConfirm(0).contains("cannot be undone"))
    }

    @Test
    fun `the status carries the window, and an older PC carries none`() {
        val st = ChatLog.status(obj("""{"enabled": true, "recording": true, "keep_days": 0, "undo_minutes": 60}"""))
        assertEquals(60, st.undoMinutes)
        assertNull(ChatLog.status(obj("""{"enabled": true, "keep_days": 0}""")).undoMinutes)
        assertNull("a value the PC never sends", ChatLog.status(obj("""{"undo_minutes": 7}""")).undoMinutes)
    }

    @Test
    fun `the delete confirm follows the window, and off keeps the old words`() {
        assertEquals(ChatLog.DELETE_CONFIRM, ChatLog.deleteConfirmFor(0))
        assertEquals(ChatLog.DELETE_CONFIRM, ChatLog.deleteConfirmFor(null))
        val ten = ChatLog.deleteConfirmFor(10)
        assertFalse(ten.contains("cannot be undone"))
        assertTrue(ten.contains("For 10 minutes you can bring it back from Recently deleted"))
        assertTrue(ChatLog.deleteConfirmFor(60).contains("For an hour"))
    }

    @Test
    fun `Recently deleted is read newest first, and a row with no id is left out`() {
        val rows = ChatLog.deletedList(obj("""{"ok": true, "undo_minutes": 10, "conversations": [
            {"id": "conv-bbbb", "title": "Boiler quotes", "deleted": 1700000100, "seconds_left": 540},
            {"title": "no id"},
            {"id": "conv-aaaa", "deleted": 1700000000, "seconds_left": 30}]}"""))
        assertEquals(listOf("conv-bbbb", "conv-aaaa"), rows.map { it.id })
        assertEquals("Boiler quotes", rows[0].title)
        assertEquals(ChatLog.UNTITLED, rows[1].title)
        assertEquals("9 minutes left", ChatLog.timeLeft(rows[0].secondsLeft))
        assertEquals("less than a minute left", ChatLog.timeLeft(rows[1].secondsLeft))
        assertEquals("1 minute left", ChatLog.timeLeft(60))
        assertEquals("/api/conversations/deleted", ChatLog.DELETED_PATH)
    }

    @Test
    fun `the restore body is exactly the id, and only an ok answer is a yes`() {
        val body = obj(ChatLog.restoreBody("conv-aaaa"))
        assertEquals(setOf("id"), body.keys)
        assertEquals("/api/conversations/restore", ChatLog.RESTORE_PATH)
        val ok = ChatLog.restoreAnswer(200, obj("""{"ok": true, "id": "conv-aaaa", "title": "Boiler quotes"}"""))
        assertTrue(ok.ok)
        assertEquals("Restored \"Boiler quotes\". It is back in your chats.", ok.said)
        val gone = ChatLog.restoreAnswer(404, obj("""{"ok": false, "error": "not_found",
            "message": "That chat is no longer in Recently deleted, so it cannot be brought back."}"""))
        assertFalse(gone.ok)
        assertTrue(gone.said.startsWith("That chat is no longer"))
        assertEquals(ChatLog.RESTORE_OLD_PC, ChatLog.restoreAnswer(404, null).said)
        assertEquals(ChatLog.RESTORE_REFUSED, ChatLog.restoreAnswer(500, obj("""{"ok": false}""")).said)
    }

    @Test
    fun `an empty list says why, by the window`() {
        assertTrue(ChatLog.deletedEmpty(0).contains("off"))
        assertEquals("No chats were deleted recently.", ChatLog.deletedEmpty(10))
    }
}
