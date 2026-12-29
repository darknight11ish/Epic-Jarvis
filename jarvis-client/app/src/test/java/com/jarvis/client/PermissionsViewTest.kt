package com.jarvis.client

import com.jarvis.client.net.PermissionsView
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PermissionsViewTest {
    private fun read(json: String) = PermissionsView.parse(Json.parseToJsonElement(json).jsonObject)

    @Test
    fun anOlderPcSendsNothing() = assertNull(read("""{"groups":[]}"""))

    @Test
    fun recentAndUnusedAreRead() {
        val v = read(
            """{"permissions":{"recent":[{"at":100,"what":"Send email","how":"You approved","times":2}],
               "unused":[{"action":"web_search","title":"Search the web"}],"unused_days":30}}""",
        )!!
        assertEquals("Send email", v.recent[0].what)
        assertEquals(2, v.recent[0].times)
        assertEquals("web_search", v.unused[0].action)
        assertEquals(30, v.unusedDays)
    }

    @Test
    fun timesAreSaidPlainly() {
        assertEquals("just now", PermissionsView.ago(100.0, 150.0))
        assertEquals("3 h ago", PermissionsView.ago(0.0, 10800.0))
        assertEquals("3 days ago", PermissionsView.ago(0.0, 259200.0))
    }
}
