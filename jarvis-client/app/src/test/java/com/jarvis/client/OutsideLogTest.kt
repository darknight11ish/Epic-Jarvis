package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.OutsideLog
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** "What left this PC" (backend/jarvis_outside_log.py): the phone reads the PC's list. */
class OutsideLogTest {
    private fun parse(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    @Test
    fun `a row reads as feature, service, where and size`() {
        val v = OutsideLog.view(
            parse(
                """{"ok":true,"days":7,"bytes_out":150,"bytes_in":2048,"items":[{"at":1800000000,"feature":"News","service":"Open-Meteo","host":"api.open-meteo.com","where":"internet","connections":2,"bytes_out":150,"bytes_in":2048}],"cannot_see":["Your phone's own connections are not here."]}""",
            ),
        )
        assertEquals(1, v.rows.size)
        val r = v.rows[0]
        assertEquals("News", r.feature)
        assertEquals("Open-Meteo", r.service)
        assertEquals("Internet", r.where)
        assertEquals("150 B out, 2.0 KB in", r.size)
        assertEquals(2, r.connections)
        assertEquals(listOf("Your phone's own connections are not here."), v.cannotSee)
    }

    @Test
    fun `an older PC reads as not available, in its own words`() {
        val v = OutsideLog.view(parse("""{"available":false,"items":[],"why":"Your PC does not keep this list yet."}"""))
        assertFalse(v.available)
        assertEquals("Your PC does not keep this list yet.", v.why)
    }

    @Test
    fun `a home network row and odd rows`() {
        val v = OutsideLog.view(parse("""{"items":[{"at":1,"feature":"Home","host":"192.168.1.5","where":"home"},"junk"]}"""))
        assertEquals(1, v.rows.size)
        assertTrue(v.rows[0].home)
        assertEquals("Home network", v.rows[0].where)
        assertEquals("192.168.1.5", v.rows[0].service)
    }

    @Test
    fun `sizes read in plain units`() {
        assertEquals("12 B", OutsideLog.bytes(12))
        assertEquals("5.0 MB", OutsideLog.bytes(5L * 1048576))
        assertEquals("120 KB", OutsideLog.bytes(120L * 1024))
    }

    @Test
    fun `the send record reads as words, and an older PC has none`() {
        val v = OutsideLog.view(
            parse(
                """{"days":7,"items":[],"sends":{"title":"Sent","note":"n","none":"","limits":"l","items":[
                {"at":1,"feature":"Web search","host":"api.tavily.com","kind":"search words","bytes":40,"allowed":"the web search rules","status":"Sent"}]}}""",
            ),
        )
        val row = v.sends!!.rows.single()
        assertEquals("Web search: search words", row.what)
        assertEquals("Sent · 40 B · Allowed by the web search rules", row.detail)
        assertNull(OutsideLog.view(parse("""{"days":7,"items":[]}""")).sends)
    }
}
