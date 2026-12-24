package com.jarvis.client

import com.jarvis.client.net.ReleaseNotes
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ReleaseNotesTest {

    private fun body(complete: Boolean) =
        """{"complete":$complete,"changes":[
           {"at":300,"title":"Third","detail":"c"},
           {"at":200,"title":"Second","detail":"b"},
           {"at":100,"title":"First","detail":"a"}]}"""

    @Test
    fun `every change newer than this build is listed, however many builds were skipped`() {
        val got = ReleaseNotes.since(body(true), 100)!!
        assertEquals(listOf("Third", "Second"), got.changes.map { it.title })
        assertEquals("c", got.changes.first().detail)
        assertEquals(false, got.olderMissing)
    }

    @Test
    fun `a list that was cut short says so only when this build is older than all of it`() {
        assertTrue(ReleaseNotes.since(body(false), 50)!!.olderMissing)
        assertEquals(false, ReleaseNotes.since(body(false), 100)!!.olderMissing)
    }

    @Test
    fun `nothing newer, no own time or an unreadable answer leaves the short list in place`() {
        assertNull(ReleaseNotes.since(body(true), 300))
        assertNull(ReleaseNotes.since(body(true), 0))
        assertNull(ReleaseNotes.since("<html>", 100))
        assertNull(ReleaseNotes.since(null, 100))
    }
}
