package com.jarvis.client

import com.jarvis.client.net.LooseEnds
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LooseEndsTest {
    private fun obj(text: String) = Json.parseToJsonElement(text) as JsonObject

    @Test
    fun theListIsReadAndGrouped() {
        val v = LooseEnds.parse(
            obj(
                """{"on":true,"show":"sure","count":1,"shown":5,"fade_days":14,
                "items":[{"key":"cards:1","title":"A","guess":false,"older":false},
                {"key":"jobs:2","title":"B","guess":false,"older":true},
                {"key":"asked:c:3","title":"C","guess":true,"older":false}],
                "types":[{"id":"cards","label":"Cards","on":true}],
                "fade_choices":[{"value":7,"label":"1 week"},{"value":14,"label":"2 weeks"}]}""",
            ),
        )!!
        assertEquals(listOf("cards:1"), v.sure.map { it.key })
        assertEquals(listOf("asked:c:3"), v.maybe.map { it.key })
        assertEquals(listOf("jobs:2"), v.old.map { it.key })
        assertEquals("2 weeks", v.fade.single { it.picked }.label)
        assertNull(v.catchUp)
        assertNull(v.oldCards)
        assertEquals(false, LooseEnds.parse(obj("""{"cards":false,"items":[],"types":[]}"""))!!.oldCards)
        assertEquals(false, LooseEnds.parse(obj("""{"catch_up":false,"items":[],"types":[]}"""))!!.catchUp)
        assertNull(LooseEnds.parse(obj("""{"ok":true}""")))
    }

    @Test
    fun aShorterTimeIsAskedAndSentAgain() {
        val body = LooseEnds.setBody("delete_days", JsonPrimitive(30))
        assertEquals("""{"set":{"delete_days":30}}""", body.toString())
        assertEquals("""{"set":{"delete_days":30},"confirm":true}""", LooseEnds.confirmed(body).toString())
        assertTrue(LooseEnds.needsConfirm(obj("""{"needs_confirm":true}""")))
    }
}
