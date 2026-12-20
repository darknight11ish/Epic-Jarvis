package com.jarvis.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [FollowUpQueue]: messages typed while Atlas answers. The same rules as the desktop's follow-up-queue.js. */
class FollowUpQueueTest {
    private fun q(vararg words: String) = FollowUpQueue().also { for (w in words) it.add(w, Provenance.TYPED) }

    @Test
    fun `messages wait in the order they were typed and go one at a time`() {
        val queue = q("first", "second")
        assertEquals("first", queue.takeNext()?.text)
        assertEquals("second", queue.takeNext()?.text)
        assertNull(queue.takeNext())
    }

    @Test
    fun `a message that was handed over is never in the list again`() {
        val queue = q("only")
        queue.takeNext()
        assertTrue(queue.state.value.items.isEmpty())
        queue.pause(FollowUpQueue.Pause.FAILED)
        queue.resume()
        assertNull(queue.takeNext())
    }

    @Test
    fun `Stop or a failed answer holds the list and nothing goes until the owner resumes`() {
        for (why in listOf(FollowUpQueue.Pause.STOPPED, FollowUpQueue.Pause.FAILED, FollowUpQueue.Pause.OFFLINE)) {
            val queue = q("a", "b")
            queue.pause(why)
            assertFalse(queue.beginRun())
            assertNull(queue.takeNext())
            assertEquals(2, queue.state.value.items.size)
            assertNotNull(FollowUpQueue.pausedLine(why))
            queue.resume()
            assertEquals("a", queue.takeNext()?.text)
        }
    }

    @Test
    fun `pausing an empty list holds nothing back`() {
        val queue = FollowUpQueue()
        queue.pause(FollowUpQueue.Pause.STOPPED)
        assertEquals(FollowUpQueue.Pause.NONE, queue.state.value.pause)
        assertEquals(FollowUpQueue.Add.ADDED, queue.add("later", Provenance.TYPED))
        assertTrue(queue.beginRun())
    }

    @Test
    fun `removing the last waiting message clears the hold`() {
        val queue = q("a")
        queue.pause(FollowUpQueue.Pause.STOPPED)
        val id = queue.state.value.items.first().id
        assertEquals("a", queue.remove(id)?.text)
        assertEquals(FollowUpQueue.Pause.NONE, queue.state.value.pause)
        assertNull(queue.remove(id))
    }

    @Test
    fun `only five wait, blanks and very long messages are refused, and the list says so`() {
        val queue = q("1", "2", "3", "4", "5")
        assertEquals(FollowUpQueue.Add.FULL, queue.add("6", Provenance.TYPED))
        assertEquals(FollowUpQueue.Add.EMPTY, FollowUpQueue().add("   ", Provenance.TYPED))
        assertEquals(
            FollowUpQueue.Add.TOO_LONG,
            FollowUpQueue().add("x".repeat(FollowUpQueue.MAX_CHARS + 1), Provenance.TYPED),
        )
    }

    @Test
    fun `a second run cannot start while one is running`() {
        val queue = q("a", "b")
        assertTrue(queue.beginRun())
        assertFalse(queue.beginRun())
        queue.endRun()
        assertTrue(queue.beginRun())
    }

    @Test
    fun `a pasted message keeps its tag`() {
        val queue = FollowUpQueue()
        queue.add("pasted words", Provenance.PASTED)
        assertEquals(Provenance.PASTED, queue.takeNext()?.provenance)
    }

    @Test
    fun `a fresh conversation drops everything waiting`() {
        val queue = q("a", "b")
        queue.pause(FollowUpQueue.Pause.STOPPED)
        queue.clear()
        assertEquals(FollowUpQueue.State(), queue.state.value)
    }

    @Test
    fun `Send now moves one message to the front and it goes next, through a hold`() {
        val queue = q("a", "b", "c")
        queue.pause(FollowUpQueue.Pause.FAILED)
        assertTrue(queue.jumpTo(queue.state.value.items[2].id))
        assertEquals(listOf("c", "a", "b"), queue.state.value.items.map { it.text })
        assertTrue(queue.beginRun())
        assertEquals("c", queue.takeNext()?.text)
        // Only that one: the list that was held stays held.
        assertEquals(FollowUpQueue.Pause.FAILED, queue.state.value.pause)
        assertNull(queue.takeNext())
    }

    @Test
    fun `the answer Send now cuts off does not hold the picked message`() {
        val queue = q("a", "b")
        queue.jumpTo(queue.state.value.items[1].id)
        queue.pause(FollowUpQueue.Pause.STOPPED)
        assertEquals(FollowUpQueue.Pause.NONE, queue.state.value.pause)
        assertEquals("b", queue.takeNext()?.text)
        assertEquals("a", queue.takeNext()?.text)
    }

    @Test
    fun `a lost link or the owner's Stop still holds after Send now`() {
        val offline = q("a", "b")
        offline.jumpTo(offline.state.value.items[1].id)
        offline.pause(FollowUpQueue.Pause.OFFLINE)
        assertFalse(offline.state.value.jump)
        assertNull(offline.takeNext())

        val stopped = q("a", "b")
        stopped.jumpTo(stopped.state.value.items[1].id)
        stopped.dropJump()
        stopped.pause(FollowUpQueue.Pause.STOPPED)
        assertNull(stopped.takeNext())
    }

    @Test
    fun `removing the picked message cancels the jump and unknown ids do nothing`() {
        val queue = q("a", "b")
        queue.pause(FollowUpQueue.Pause.STOPPED)
        queue.jumpTo(queue.state.value.items[1].id)
        queue.remove(queue.state.value.items[0].id)
        assertFalse(queue.state.value.jump)
        assertNull(queue.takeNext())
        assertFalse(queue.jumpTo(999L))
    }
}
