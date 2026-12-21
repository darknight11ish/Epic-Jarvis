package com.jarvis.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [SideQuestions]: asking Atlas something while a plan task runs, without stopping it. */
class SideQuestionsTest {

    @Test
    fun `words go on the side only while a task's answer is streaming`() {
        assertTrue(SideQuestions.shouldAskOnTheSide(streaming = true, taskRunning = true))
        // An ordinary answer: the words wait in line, as before.
        assertFalse(SideQuestions.shouldAskOnTheSide(streaming = true, taskRunning = false))
        // Nothing streaming: a normal send cuts nothing off, so it goes the normal way.
        assertFalse(SideQuestions.shouldAskOnTheSide(streaming = false, taskRunning = true))
        assertFalse(SideQuestions.shouldAskOnTheSide(streaming = false, taskRunning = false))
    }

    @Test
    fun `only one side question at a time`() {
        assertFalse(SideQuestions.shouldAskOnTheSide(streaming = true, taskRunning = true, sideInFlight = true))
        val side = SideQuestions()
        val first = side.start("what time is it?")
        assertNotNull(first)
        assertTrue(side.inFlight())
        assertNull(side.start("and the weather?"))
        side.finish(first!!, SideQuestions.Outcome.Answered("Three o'clock."))
        assertFalse(side.inFlight())
        assertNotNull(side.start("and the weather?"))
    }

    @Test
    fun `the answer fills in, and a failure keeps what arrived and says why`() {
        val side = SideQuestions()
        val id = side.start("  how far is it?  ")!!
        assertEquals("how far is it?", side.items.value.single().question)
        side.update(id, "About")
        assertEquals("About", side.items.value.single().answer)
        side.finish(id, SideQuestions.Outcome.Failed("The link dropped."))
        val item = side.items.value.single()
        assertEquals(SideQuestions.Phase.FAILED, item.phase)
        assertEquals("About", item.answer)
        assertEquals("The link dropped.", item.failLine)
        // A late piece of answer after the end changes nothing.
        side.update(id, "About ten")
        assertEquals("About", side.items.value.single().answer)
    }

    @Test
    fun `empty words are not asked, the list keeps the newest few, and Dismiss removes one`() {
        val side = SideQuestions()
        assertNull(side.start("   "))
        val ids = (1..SideQuestions.MAX_KEPT + 1).map { n ->
            side.start("question $n")!!.also { side.finish(it, SideQuestions.Outcome.Answered("answer $n")) }
        }
        assertEquals(SideQuestions.MAX_KEPT, side.items.value.size)
        assertEquals("question 2", side.items.value.first().question)
        side.dismiss(ids.last())
        assertEquals(SideQuestions.MAX_KEPT - 1, side.items.value.size)
        side.clear()
        assertTrue(side.items.value.isEmpty())
    }
}
