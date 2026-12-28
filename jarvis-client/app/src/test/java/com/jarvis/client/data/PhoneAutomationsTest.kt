package com.jarvis.client.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhoneAutomationsTest {

    private fun parse(text: String) = PhoneAutomations.parse(text) { "id" }

    private fun draft(text: String): PhoneAutomation {
        val p = parse(text)
        assertNotNull("not read: $text", p)
        return (p as PhoneAutomations.Parsed.Draft).automation
    }

    @Test
    fun `the gym sentence is read, with or without the comma`() {
        for (text in listOf(
            "When I get to the gym, start a 45 minute timer",
            "when i get to the gym start a 45 minute timer",
            "Hey Atlas, when I arrive at the gym then set a timer for 45 minutes.",
        )) {
            val a = draft(text)
            assertEquals(text, "the gym", a.place)
            assertTrue(a.onArrive)
            assertEquals(PhoneAutomation.Kind.TIMER, a.kind)
            assertEquals(45 * 60, a.seconds)
            assertTrue(a.everyTime)
            assertFalse("a draft never starts approved", a.approved)
        }
    }

    @Test
    fun `the action may come first, and home needs no to`() {
        val a = draft("start a 10 minute timer when I get home")
        assertEquals("home", a.place)
        assertTrue(a.onArrive)
        val b = draft("when I leave work, add a note check the mail")
        assertFalse(b.onArrive)
        assertEquals("work", b.place)
        assertEquals("check the mail", b.text)
        assertEquals(PhoneAutomation.Kind.NOTE, b.kind)
    }

    @Test
    fun `a reminder is once unless the owner says every time`() {
        val once = draft("remind me to buy milk when I get to the shop")
        assertEquals(PhoneAutomation.Kind.REMIND, once.kind)
        assertEquals("buy milk", once.text)
        assertFalse(once.everyTime)
        assertTrue(draft("every time I get to the shop, remind me to buy milk").everyTime)
        assertFalse(draft("the next time I get to the gym, start a 5 minute timer").everyTime)
    }

    @Test
    fun `the place may sit in the middle of a reminder`() {
        val a = draft("remind me when I get to the shop to buy milk")
        assertEquals("the shop", a.place)
        assertEquals("buy milk", a.text)
        assertEquals(PhoneAutomation.Kind.REMIND, a.kind)
        assertEquals("home", draft("remind me when I get home to call mom").place)
    }

    @Test
    fun `what it cannot do is left for the PC`() {
        for (text in listOf(
            "when I get home, turn off the lights",
            "when I get to the gym, text mom",
            "when I get a minute, start a 5 minute timer",
            "start a 45 minute timer",
            "what do I do when I get to the gym?",
            "remind me to stretch in 10 minutes",
        )) {
            assertNull(text, parse(text))
        }
    }

    @Test
    fun `a timer that is too long is refused in words`() {
        assertTrue(parse("when I get home, start a 30 hour timer") is PhoneAutomations.Parsed.Refuse)
    }

    @Test
    fun `summaries say the place and whether it repeats`() {
        assertEquals(
            "When you get to the gym, start a timer for 45 minutes. Every time.",
            PhoneAutomations.summary(draft("when I get to the gym, start a 45 minute timer")),
        )
        assertTrue("your desk" in PhoneAutomations.summary(draft("when I leave my desk, add a note log off")))
    }

    @Test
    fun `nothing runs before approval and staying put never runs it twice`() {
        val a = draft("when I get to the gym, start a 45 minute timer")
        assertFalse(PhoneAutomations.crossed(a, true).first)

        val standing = PhoneAutomations.approve(a, 47.0, -122.0, standingThere = true)
        val (again, kept) = PhoneAutomations.crossed(standing, true)
        assertFalse("saved while standing there", again)
        val (_, left) = PhoneAutomations.crossed(kept, false)
        val (next, _) = PhoneAutomations.crossed(left, true)
        assertTrue(next)

        val away = PhoneAutomations.approve(a, 47.0, -122.0, standingThere = false)
        assertTrue(PhoneAutomations.crossed(away, true).first)
    }

    @Test
    fun `seen clearly outside, a missed leaving does not stop the next arrival`() {
        val a = PhoneAutomations.approve(draft("when I get to the gym, start a 5 minute timer"), 47.0, -122.0, true)
        assertTrue("still there", PhoneAutomations.seenAt(a, 47.001, -122.0, 20.0).inside)
        val away = PhoneAutomations.seenAt(a, 47.1, -122.0, 20.0)
        assertFalse(away.inside)
        assertTrue(PhoneAutomations.crossed(away, true).first)
    }

    @Test
    fun `a leaving rule runs on the way out only`() {
        val a = PhoneAutomations.approve(draft("when I leave work, add a note x y"), 1.0, 2.0, true)
        assertFalse(PhoneAutomations.crossed(a, true).first)
        assertTrue(PhoneAutomations.crossed(a, false).first)
    }

    @Test
    fun `the same one is not kept twice and a saved spot is found`() {
        val a = draft("when I get to the gym, start a 45 minute timer")
        val list = (PhoneAutomations.add(emptyList(), a) as PhoneAutomations.Added.Yes).list
        assertTrue(PhoneAutomations.add(list, a.copy(id = "2", place = "gym")) is PhoneAutomations.Added.Already)
        assertNull(PhoneAutomations.savedSpot("gym", list, emptyList()))
        val approved = list.map { PhoneAutomations.approve(it, 3.0, 4.0, false) }
        assertEquals(3.0 to 4.0, PhoneAutomations.savedSpot("my gym", approved, emptyList()))
        assertEquals(PhoneAutomations.decode(PhoneAutomations.encode(approved)), approved)
        assertTrue(PhoneAutomations.decode("not json").isEmpty())
    }

    @Test
    fun `chat can list, switch and delete but never approve`() {
        assertEquals(PhoneAutomationCommand.Ask.Show, PhoneAutomationCommand.command("show my automations"))
        assertEquals(PhoneAutomationCommand.Ask.Turn(false), PhoneAutomationCommand.command("turn off automations"))
        assertEquals(PhoneAutomationCommand.Ask.Turn(true), PhoneAutomationCommand.command("turn my automations on"))
        assertEquals(PhoneAutomationCommand.Ask.State, PhoneAutomationCommand.command("are my automations on?"))
        assertEquals(
            PhoneAutomationCommand.Ask.Delete("gym"),
            PhoneAutomationCommand.command("delete the gym automation"),
        )
        assertNull(PhoneAutomationCommand.command("approve my automations"))
        assertNull(PhoneAutomationCommand.command("delete my movie night routine"))
    }
}
