package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.JobRecord
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The job list, in either app's field names.
 *
 * jarvis_jobs.py lives only on the owner's PC, and the two apps guessed
 * different names for the same rows: the phone label / capabilities /
 * private, the desktop handler / caps / tainted. Whichever the server really
 * sends, one app was showing a blank row. Both apps now read both; the
 * desktop's rows below are its own test fixture's (tests/uikit.mjs). (The
 * undo shelf this file also covered was retired; Undo now sits under the
 * answer that made the change - see UndoChangeTest.)
 */
class ShelfNamesTest {

    private fun job(json: String) = JarvisJson.decodeFromString(JobRecord.serializer(), json)

    @Test
    fun aJobInTheDesktopsNamesReads() {
        val j = job("""{"id":"j1","handler":"index","state":"running","caps":["fs.read","memory.write"],"tainted":true,"created":1700000000}""")
        assertEquals("index", j.title)
        assertEquals(listOf("fs.read", "memory.write"), j.frozen)
        assertTrue(j.tainted)
        // `tainted` is not `private`: a different promise, shown differently.
        assertFalse(j.private)
    }

    @Test
    fun aJobInThePhonesNamesStillReads() {
        val j = job("""{"id":"j2","label":"weekly digest","capabilities":["memory.read"],"private":true,"progress":0.5}""")
        assertEquals("weekly digest", j.title)
        assertEquals(listOf("memory.read"), j.frozen)
        assertTrue(j.private)
    }

    @Test
    fun aJobWithNoNameFallsBackToItsId() {
        assertEquals("j3", job("""{"id":"j3"}""").title)
    }
}
