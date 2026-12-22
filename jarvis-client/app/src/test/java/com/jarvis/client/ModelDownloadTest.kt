package com.jarvis.client

import com.jarvis.client.net.ModelDownload
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The same cases as the desktop's tests/model-advisor.mjs `downloadLine`. */
class ModelDownloadTest {
    private fun next(prev: ModelDownload.Line?, json: String) =
        ModelDownload.next(prev, Json.parseToJsonElement(json))

    @Test
    fun aDownloadOneLine() {
        var line = next(null, """{"ref":"m:1","status":"pulling","pct":42.4,"total":100}""")
        assertEquals("Downloading m:1… 42%", line!!.text)
        line = next(line, """{"ref":"m:1","words":"Reconnecting.","download":{"state":"reconnecting"}}""")
        assertEquals("Reconnecting.", line!!.text)
        assertEquals(line, next(line, """{"ref":"m:1","status":"reconnecting (try 2 of 8)","pct":42,"total":100}"""))
        line = next(line, """{"ref":"m:1","words":"Stopped.","download":{"state":"stopped"}}""")
        assertTrue(line!!.canContinue)
        assertEquals(line, next(line, """{"ref":"m:1","status":"stopped","pct":42,"total":100}"""))
        assertNull(next(line, """{"ref":"m:1","status":"success","pct":100,"total":100}"""))
        assertNull(next(null, """{"ids":[1]}"""))
    }
}
