package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ToolHistoryTest {
    private fun parse(text: String) =
        ToolHistory.parse(Json.parseToJsonElement(text) as JsonObject)

    @Test
    fun countsAndGroupsTheTools() {
        val view = parse(
            """{"ok":true,"withheld":false,"days":90,"logging":true,"note":"n",
                "changes":[{"at":1700000000,"tool":"file_read","label":"Read a file","on":false}],
                "tools":[
                  {"tool":"web_search","label":"Web search","on":true,"used":3,"failed":1,"last_used":1700000000},
                  {"tool":"calculator","label":"Calculator","on":true,"used":0,"failed":0,"last_used":null},
                  {"tool":"shell_exec","label":"Run a command","on":false,"used":0,"failed":0,"last_used":null}
                ]}""",
        )
        assertNull(view.withheld)
        assertEquals("2 on, 1 off. 1 used in the last 90 days.", view.summary)
        assertEquals(listOf("Web search", "Calculator"), view.shown.map { it.label })
        assertEquals(listOf("Run a command"), view.rest.map { it.label })
        assertEquals("Used 3 times, last 2 d ago · 1 failed", ToolHistory.line(view.shown[0], "2 d ago"))
        assertEquals("Not used", ToolHistory.line(view.shown[1], ""))
        assertEquals(false, view.changes.single().on)
    }

    @Test
    fun aWithheldAnswerCarriesItsReasonAndNoTool() {
        val view = parse("""{"ok":false,"withheld":true,"why":"Hidden now.","tools":[],"changes":[]}""")
        assertEquals("Hidden now.", view.withheld)
        assertTrue(view.tools.isEmpty())
    }
}
