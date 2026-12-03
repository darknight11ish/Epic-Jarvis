package com.jarvis.client

import com.jarvis.client.net.AnswerChoices
import org.junit.Assert.assertEquals
import org.junit.Test

class AnswerChoicesTest {
    @Test
    fun readsTheChoicesAndLeavesJunkOut() {
        val got = AnswerChoices.fromHeader(
            """{"choices":[{"id":"1","label":"a.md","description":"d"},
               {"id":"9","label":"no"},{"id":"2","label":"b.md"},{"id":"3","label":""}]}""",
        )
        assertEquals(listOf("1", "2"), got.map { it.id })
        assertEquals("d", got[0].description)
        assertEquals("", got[1].description)
    }

    @Test
    fun noHeaderOrNoChoicesIsAnEmptyList() {
        assertEquals(emptyList<AnswerChoices.Choice>(), AnswerChoices.fromHeader(null))
        assertEquals(emptyList<AnswerChoices.Choice>(), AnswerChoices.fromHeader("not json"))
        assertEquals(emptyList<AnswerChoices.Choice>(), AnswerChoices.fromHeader("""{"lane":"x"}"""))
    }
}
