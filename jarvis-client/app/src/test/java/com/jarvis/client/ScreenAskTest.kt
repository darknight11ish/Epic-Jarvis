package com.jarvis.client

import com.jarvis.client.data.ScreenAsk
import com.jarvis.client.data.ScreenAsk.Asked
import com.jarvis.client.net.ScreenLook
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The owner's words that read or scroll this phone's screen (2026-12-30). */
class ScreenAskTest {

    private fun read(app: String = "") = Asked.Read(app)

    private fun down(app: String = "", thenRead: Boolean = false) = Asked.Scroll(false, app, thenRead)

    @Test
    fun readingShapes() {
        for (said in listOf(
            "Read my screen",
            "Hey Atlas, read the screen.",
            "what's on my screen?",
            "What is going on on my phone",
            "What’s on my phone screen",
            "can you read what's on my phone",
            "read this page to me",
            "what am I looking at?",
        )) assertEquals(said, read(), ScreenAsk.parse(said))
    }

    @Test
    fun readingANamedApp() {
        assertEquals(read("chrome"), ScreenAsk.parse("Read the screen in Chrome"))
        assertEquals(read("chrome"), ScreenAsk.parse("Open Chrome and read it"))
        assertEquals(read("google maps"), ScreenAsk.parse("read my screen on Google Maps"))
    }

    @Test
    fun scrollingShapes() {
        for (said in listOf(
            "scroll down",
            "Scroll down a bit",
            "atlas, scroll down on my phone",
            "keep scrolling",
            "page down",
            "swipe down",
            "could you scroll down please",
        )) assertEquals(said, down(), ScreenAsk.parse(said))
        assertEquals(Asked.Scroll(true, "", false), ScreenAsk.parse("scroll up"))
        assertEquals(down("chrome"), ScreenAsk.parse("scroll down in Chrome"))
        assertEquals(down("chrome"), ScreenAsk.parse("In Chrome, scroll down"))
        assertEquals(down("chrome"), ScreenAsk.parse("open Chrome and scroll down"))
        assertEquals(down(thenRead = true), ScreenAsk.parse("scroll down and read it"))
        // "Open ..., scroll and read" names the app, not "chrome and scroll down".
        for (said in listOf(
            "open Chrome and scroll down and read it",
            "open Chrome, scroll down and then tell me what's there",
            "open Chrome and scroll down a bit and read it",
        )) assertEquals(said, down("chrome", thenRead = true), ScreenAsk.parse(said))
        assertEquals(down(thenRead = true), ScreenAsk.parse("scroll down and then tell me what's there"))
    }

    @Test
    fun theSettingByChatAndLive() {
        assertEquals(Asked.Free(true), ScreenAsk.parse("turn on free scrolling"))
        assertEquals(Asked.Free(false), ScreenAsk.parse("turn free scrolling off"))
        assertEquals(Asked.Free(false), ScreenAsk.parse("ask me every time before you scroll"))
        assertEquals(Asked.Free(true), ScreenAsk.parse("you can scroll without asking"))
        assertEquals(Asked.IsFree, ScreenAsk.parse("is free scrolling on?"))
    }

    @Test
    fun wordsReadForOneQuestionNeverGoWithAnother() {
        ScreenLook.resetForTests()
        ScreenLook.hold("Chrome", "words", consume = true, askedFor = "read my screen")
        assertNull(ScreenLook.forQuestion("what's the weather"))
        assertNull("thrown away", ScreenLook.forQuestion("read my screen"))
        ScreenLook.hold("Chrome", "words", consume = true, askedFor = "read my screen")
        assertEquals("words", ScreenLook.forQuestion("read my screen", live = true)?.words)
        // A look from the assistant gesture still never goes in Live.
        ScreenLook.hold("Chrome", "words")
        assertNull(ScreenLook.forQuestion("anything", live = true))
        ScreenLook.resetForTests()
    }

    @Test
    fun ordinaryMessagesStayMessages() {
        for (said in listOf(
            "",
            "how do I scroll down in Excel?",
            "scroll down to the bottom of my list of chores and tell me the last one",
            "what's on my calendar",
            "what's on my PC screen",
            "read the screen on my computer",
            "open Chrome and press 7",
            "read my email",
            "read the page about otters",
            "can you look at my screen settings",
            "turn on app control",
        )) assertNull(said, ScreenAsk.parse(said))
    }
}
