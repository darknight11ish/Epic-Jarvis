package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Notes
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Rename and move ONE note from the phone (2026-12-01, parity with the
 * desktop's Notes plate; JARVIS-API section 170.10). Proves the bodies are the
 * PC's own shapes, a folder is only ever created when asked, a bad name never
 * reaches a card, and only the PC's `saved` says done.
 */
class NoteRenameMoveTest {
    private fun json(text: String): JsonObject = JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun theRoutesAreThePcsOwn() {
        assertEquals("/api/notes/rename", Notes.RENAME_PATH)
        assertEquals("/api/notes/move", Notes.MOVE_PATH)
        assertEquals("/api/notes/change?id=ab12", Notes.changeStatusPath("ab12"))
    }

    @Test
    fun theRenameBodyCarriesThePathAndTheNewName() {
        val body = json(Notes.renameBody("Inbox/Welcome.md", " Home ")!!)
        assertEquals("Inbox/Welcome.md", body["path"]!!.jsonPrimitive.content)
        assertEquals("Home", body["title"]!!.jsonPrimitive.content)
        assertNull(Notes.renameBody("", "Home"))
        assertNull(Notes.renameBody("A.md", "bad/name"))
    }

    @Test
    fun aBadNameIsSaidBeforeAnyCard() {
        assertNull(Notes.nameProblem("Grocery list"))
        assertNotNull(Notes.nameProblem(""))
        assertNotNull(Notes.nameProblem(".hidden"))
        assertNotNull(Notes.nameProblem("a/b"))
        assertNotNull(Notes.nameProblem("a:b"))
        assertNotNull(Notes.nameProblem("x".repeat(Notes.MAX_NAME + 1)))
    }

    @Test
    fun aFolderIsCreatedOnlyWhenAsked() {
        val no = json(Notes.moveBody("A.md", "/Archive/", false)!!)
        assertEquals("Archive", no["folder"]!!.jsonPrimitive.content)
        assertEquals(false, no["create_folder"]!!.jsonPrimitive.booleanOrNull)
        val yes = json(Notes.moveBody("A.md", "Archive", true)!!)
        assertEquals(true, yes["create_folder"]!!.jsonPrimitive.booleanOrNull)
        assertNull(Notes.moveBody("A.md", "", false))
        assertNull(Notes.moveBody("A.md", "../outside", false))
    }

    @Test
    fun onlyFoldersTheListProvesAreOffered() {
        val notes = listOf(
            Notes.Note("Top.md", "Top", 1, 0.0),
            Notes.Note("Work/Plans/Q1.md", "Q1", 1, 0.0),
            Notes.Note("Home\\Recipes.md", "Recipes", 1, 0.0),
        )
        assertEquals(listOf("Home", "Work", "Work/Plans"), Notes.foldersOf(notes))
    }

    @Test
    fun onlyThePcsSavedSaysDone() {
        val waiting = Notes.describeChange(json("""{"ok":true,"state":"waiting","id":"j1"}"""))
        assertFalse(waiting.final)
        assertFalse(waiting.saved)
        assertTrue(waiting.text.contains("approval"))
        val saved = Notes.describeChange(json("""{"ok":true,"state":"saved","target":"Home.md","message":"Renamed."}"""))
        assertTrue(saved.final && saved.saved)
        assertEquals("Renamed.", saved.text)
        assertEquals("Home.md", Notes.changedTo(json("""{"state":"saved","target":"Home.md"}""")))
        val denied = Notes.describeChange(json("""{"ok":false,"state":"denied"}"""))
        assertTrue(denied.final && !denied.saved)
        val refused = Notes.describeChange(json("""{"ok":false,"error":"a note with that name already exists"}"""))
        assertTrue(refused.final && !refused.saved)
        assertTrue(refused.text.startsWith("A note with that name"))
    }
}
