package com.jarvis.client

import com.jarvis.client.net.AnswerChoices
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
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

    @Test
    fun atlasOwnQuestionComesAtTheEndOfTheStreamAndATapSaysItsWords() {
        val got = AnswerChoices.fromStreamLine(
            """: jarvis-choices {"choices":[{"id":"1","label":"Keep it","description":"(recommended)","say":"Keep it"},""" +
                """{"id":"2","label":"Clear it","say":"Clear it"},{"id":"9","label":"junk","say":"junk"}]}""",
        )!!
        assertEquals(listOf("Keep it", "Clear it"), got.map { it.say })
        assertEquals("(recommended)", got[0].description)
        assertEquals("Keep it", AnswerChoices.buttonText(got[0]))
    }

    @Test
    fun theFastLanesQuestionStillSendsTheNumber() {
        val got = AnswerChoices.fromHeader("""{"choices":[{"id":"1","label":"a.md","say":"ignored"}]}""")
        assertEquals("1", got[0].say)
        assertEquals("1. a.md", AnswerChoices.buttonText(got[0]))
    }

    @Test
    fun otherLinesAreNotChoices() {
        assertNull(AnswerChoices.fromStreamLine(": jarvis-status approval"))
        assertNull(AnswerChoices.fromStreamLine("data: {\"choices\":[{\"delta\":{}}]}"))
        assertNull(AnswerChoices.fromStreamLine(": jarvis-choices not json"))
        assertNull(AnswerChoices.fromStreamLine(""": jarvis-choices {"choices":[]}"""))
    }
}
