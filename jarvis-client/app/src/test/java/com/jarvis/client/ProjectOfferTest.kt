package com.jarvis.client

import com.jarvis.client.net.ChatProject
import com.jarvis.client.net.ProjectOffer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * "Atlas offers a project when your words name one" (2026-12-11): the phone's
 * matcher must give the desktop's answer on every case of the ONE shared table,
 * `contract/project-offer-cases.json` (jarvis-desktop/tests/chat-project.mjs
 * reads the same file).
 */
class ProjectOfferTest {
    private val table = Json.parseToJsonElement(
        checkNotNull(javaClass.classLoader?.getResourceAsStream("contract/project-offer-cases.json")) {
            "contract/project-offer-cases.json is missing"
        }.bufferedReader().readText(),
    ).jsonObject

    @Test
    fun `the rule's numbers and stoplist are the shared table's`() {
        assertEquals(table["min_len"]!!.jsonPrimitive.int, ProjectOffer.MIN_LEN)
        assertEquals(
            table["stoplist"]!!.jsonArray.map { it.jsonPrimitive.content }.toSet(),
            ProjectOffer.STOPLIST,
        )
    }

    @Test
    fun `every shared case gives the desktop's answer`() {
        for ((i, c) in table["cases"]!!.jsonArray.withIndex()) {
            val o = c.jsonObject
            val projects = o["projects"]!!.jsonArray.mapIndexed { n, name ->
                ChatProject.Pick(n.toString(), name.jsonPrimitive.content)
            }
            val expect = o["expect"]?.takeIf { it.toString() != "null" }?.jsonPrimitive?.content
            val got = ProjectOffer.match(o["text"]!!.jsonPrimitive.content, projects)?.name
            assertEquals("case $i: ${o["text"]}", expect, got)
        }
    }

    @Test
    fun `the offer is a question, in plain words`() {
        val line = ProjectOffer.line("Atlas")
        assertEquals(true, line.contains("Chat inside it?"))
        assertEquals(true, line.contains("new chat"))
        assertNull(ProjectOffer.match("hello", emptyList()))
    }
}
