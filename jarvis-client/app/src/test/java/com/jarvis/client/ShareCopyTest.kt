package com.jarvis.client

import com.jarvis.client.net.ShareCopy
import com.jarvis.client.net.ShareCopy.Line
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Share a copy, the phone's half; the desktop's is `tests/share-copy.mjs`. */
class ShareCopyTest {
    private fun obj(s: String): JsonObject = Json.parseToJsonElement(s) as JsonObject

    private val lines = listOf(
        Line("Trip plan", emptyList()),
        Line("", emptyList()),
        Line("My door code is 4411.", listOf("password or key")),
        Line("", emptyList()),
        Line("We leave on Friday.", emptyList()),
    )

    @Test
    fun anUntickedLineIsLeftOutAndBlanksNeverPileUp() {
        assertEquals(
            "Trip plan\n\nWe leave on Friday.",
            ShareCopy.chosenText(lines, listOf(true, true, false, true, true)),
        )
        assertEquals("", ShareCopy.chosenText(lines, listOf(false, true, false, true, false)))
        assertEquals(1, ShareCopy.markedKept(lines, List(5) { true }))
        assertEquals(0, ShareCopy.markedKept(lines, listOf(true, true, false, true, true)))
    }

    @Test
    fun thePcsAnswerIsReadAsSentAndItsRefusalKept() {
        val got = ShareCopy.preview(
            obj("""{"ok":true,"title":"idea","warning":"w","notes":["n"],""" +
                """"lines":[{"text":"a","marks":["health"]},{"text":"","marks":[]}]}"""),
        )!!
        assertEquals("idea", got.title)
        assertEquals(listOf(Line("a", listOf("health")), Line("", emptyList())), got.lines)
        assertEquals(listOf("n"), got.notes)
        val refused = obj("""{"ok":false,"error":"That chat is not there any more."}""")
        assertNull(ShareCopy.preview(refused))
        assertEquals("That chat is not there any more.", ShareCopy.refusal(refused))
        val replies = ShareCopy.replies(
            obj("""{"ok":true,"replies":[{"id":"r1","from":"Sam","text":"ok"},{"from":"x"}]}"""),
        )!!
        assertEquals(listOf(ShareCopy.Reply("r1", "Sam", "ok")), replies)
    }

    @Test
    fun theRequestsNameOneThing() {
        assertEquals(
            "/api/share/replies?kind=note&id=Ideas%2FShed+plan.md",
            ShareCopy.repliesPath(ShareCopy.Kind.NOTE, "Ideas/Shed plan.md"),
        )
        assertEquals(
            obj("""{"kind":"page","id":"p1/g1"}"""),
            obj(ShareCopy.body(ShareCopy.Kind.PAGE, "p1/g1")),
        )
        assertEquals(
            obj("""{"reply_id":"r1"}"""),
            obj(ShareCopy.deleteBody("r1")),
        )
    }

    @Test
    fun aPastedReplyGoesInAsSomeoneElsesWords() {
        val text = ShareCopy.replyAsFile(ShareCopy.Reply("r1", "Sam", "Looks good."))
        assertTrue(text.startsWith("A reply from Sam, pasted by me. These are their words, not mine."))
        assertTrue(text.endsWith("Looks good."))
    }

    @Test
    fun theFileNameIsOneAFileCanHave() {
        assertEquals("Trip June July.txt", ShareCopy.fileName("Trip: June/July?"))
        assertEquals("atlas-copy.txt", ShareCopy.fileName("  "))
    }
}
