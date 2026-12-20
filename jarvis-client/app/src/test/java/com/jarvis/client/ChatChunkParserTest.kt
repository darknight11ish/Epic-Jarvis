package com.jarvis.client

import com.jarvis.client.net.ChatChunkParser
import com.jarvis.client.net.JarvisApi
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * `/api/chat` is the one route whose framing this app cannot pin down in
 * advance: the server copies the upstream `Content-Type` verbatim, so the same
 * endpoint answers in SSE on one model and in raw tokens on another
 * (`docs/API-DISAGREEMENTS.md` §4). Every case below is a shape that reached
 * the owner's screen wrong at some point, so each one is a regression test
 * rather than a tour of the parser.
 */
class ChatChunkParserTest {

    private fun text(line: String): String {
        val r = ChatChunkParser.consume(line)
        assertTrue("expected text from: $line, got $r", r is ChatChunkParser.Result.Text)
        return (r as ChatChunkParser.Result.Text).delta
    }

    private fun failure(line: String): String {
        val r = ChatChunkParser.consume(line)
        assertTrue("expected a failure from: $line, got $r", r is ChatChunkParser.Result.Failed)
        return (r as ChatChunkParser.Result.Failed).message
    }

    // ------------------------------------------------------------ shapes ---

    @Test
    fun `an SSE delta chunk yields its content`() {
        assertEquals(
            "hi",
            text("""data: {"choices":[{"delta":{"content":"hi"}}]}"""),
        )
    }

    @Test
    fun `DONE ends the stream`() {
        assertEquals(ChatChunkParser.Result.Terminal, ChatChunkParser.consume("data: [DONE]"))
    }

    @Test
    fun `a final word and a finish reason in one chunk give both`() {
        val r = ChatChunkParser.consume(
            """data: {"choices":[{"delta":{"content":"."},"finish_reason":"stop"}]}""",
        )
        assertEquals(ChatChunkParser.Result.Text(".", terminal = true), r)
    }

    /**
     * The text-loss bug, and the reason this test exists rather than a comment
     * claiming it is fixed: the first attempt at it was wrong, and only a test
     * said so. `parseToJsonElement` reads an unquoted token through
     * `consumeStringLenient` WHATEVER `isLenient` is set to, so switching to a
     * strict `Json` instance changed nothing - `Done` still parsed, as a
     * primitive whose `isString` is false, and was still discarded as carrying
     * nothing. Meanwhile `Yes, I did.` rendered fine, because the space leaves
     * trailing input and fails the parse for real, so the loss looked like
     * dropped words rather than a parser bug.
     */
    @Test
    fun `a bare token that happens to look like a JSON literal is still text`() {
        assertEquals("Done", text("Done"))
        assertEquals("Yes", text("Yes"))
        assertEquals("Yes, I did.", text("Yes, I did."))
    }

    /** The three literals and a number really do carry nothing, though. */
    @Test
    fun `a genuine bare literal still carries nothing`() {
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("true"))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("false"))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("null"))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("42"))
    }

    // ------------------------------------------------------------ errors ---

    @Test
    fun `an error string is reported`() {
        assertEquals("model not loaded", failure("""{"error":"model not loaded"}"""))
    }

    @Test
    fun `an error object is reported by its message`() {
        assertEquals(
            "context length exceeded",
            failure("""{"error":{"message":"context length exceeded","code":400}}"""),
        )
    }

    /**
     * The silent one. An error with no message returned null, null meant "not
     * an error", and the chunk came back `Ignored` - so the stream ran on to a
     * closed socket and `send` returned an empty reply with no error set. On
     * screen that is a question that visibly did nothing.
     */
    @Test
    fun `an error with nothing readable in it is still an error`() {
        assertTrue(failure("""{"error":{}}""").isNotBlank())
        assertTrue(failure("""{"error":[]}""").isNotBlank())
        // A type or a detail is worth showing when there is no message.
        assertEquals("overloaded", failure("""{"error":{"type":"overloaded"}}"""))
        assertEquals("no model", failure("""{"error":{"detail":"no model"}}"""))
    }

    /**
     * The other half of the same function. The old comment claimed `false` and
     * `0` were read as "no error"; they were rendered as the strings "false"
     * and "0", both non-blank, so a chunk that said there was NO error was
     * shown to the owner as an error called "false".
     */
    @Test
    fun `a falsy error field is not an error`() {
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("""{"error":false}"""))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("""{"error":0}"""))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("""{"error":null}"""))
        assertEquals(ChatChunkParser.Result.Ignored, ChatChunkParser.consume("""{"error":""}"""))
    }

    @Test
    fun `an error alongside text still fails rather than rendering the text`() {
        assertEquals(
            "boom",
            failure("""{"error":{"message":"boom"},"choices":[{"delta":{"content":"hi"}}]}"""),
        )
    }

    // ------------------------------------------------------------- token ---

    /**
     * Not the parser, but the same request path and a standing rule: never log
     * the token. OkHttp validates header values and, on a bad character,
     * throws with the value in the exception message - it withholds values only
     * for the four headers it knows are sensitive, and `X-Jarvis-Token` is not
     * one of them. That message is logged and, in `ChatSession`, shown on
     * screen.
     */
    @Test
    fun `a token with characters illegal in a header is stripped, not thrown`() {
        assertEquals("abc123", JarvisApi.headerSafe("abc123"))
        assertEquals("abc123", JarvisApi.headerSafe("abc\n123"))
        assertEquals("abc123", JarvisApi.headerSafe("abc 123"))
        assertEquals("abc123", JarvisApi.headerSafe("abc​123"))
        assertEquals("abc123", JarvisApi.headerSafe("abc’123"))
        // Everything printable and non-space survives untouched: a pairing
        // token is base64url or hex, and stripping any of that would turn a
        // working pairing into a 401 nobody could explain.
        val real = "aB3-_.~+/=abcdefghijklmnopqrstuvwxyz0123456789"
        assertEquals(real, JarvisApi.headerSafe(real))
        assertFalse(JarvisApi.headerSafe("abc\n123").contains('\n'))
    }

    // ------------------------------------------------------ spending table ---

    private val tableId = "3f9c0a5e1d7b4c2a8e6f01b2c3d4e5f6"

    /**
     * `: jarvis-table <32 hex>` (docs/JARVIS-API.md section 100.2) comes right
     * before the answer's sentence. It is an SSE comment: it must never become
     * text, must not stop the stream, and must leave the id for the caller.
     */
    @Test
    fun `a spending table line gives its id and is never text`() {
        assertEquals(
            ChatChunkParser.Result.Table(tableId),
            ChatChunkParser.consume(": jarvis-table $tableId"),
        )
        // Trailing spaces and a carriage return, as a proxy may leave them.
        assertEquals(
            ChatChunkParser.Result.Table(tableId),
            ChatChunkParser.consume(": jarvis-table $tableId \r"),
        )
        // The status comment next to it still reads as before.
        assertEquals(ChatChunkParser.Result.Status("working"), ChatChunkParser.consume(": jarvis-status working"))
    }

    /**
     * `: jarvis-undo <id>` (docs/JARVIS-API.md section 132) names a change the
     * answer made, for its Undo button. A comment: never text, and a malformed
     * one is no id.
     */
    @Test
    fun `an undo line gives its receipt id and is never text`() {
        assertEquals(
            ChatChunkParser.Result.Undo("rc0123456789ab"),
            ChatChunkParser.consume(": jarvis-undo rc0123456789ab"),
        )
        assertEquals(
            ChatChunkParser.Result.Undo("rc0123456789ab"),
            ChatChunkParser.consume(": jarvis-undo rc0123456789ab \r"),
        )
        for (bad in listOf(": jarvis-undo", ": jarvis-undo ", ": jarvis-undo a/b/c", ": jarvis-undo rc1 extra")) {
            assertEquals(bad, ChatChunkParser.Result.Ignored, ChatChunkParser.consume(bad))
        }
        assertFalse(ChatChunkParser.consume("jarvis-undo rc0123456789ab") is ChatChunkParser.Result.Undo)
    }

    @Test
    fun `a malformed spending table line is ignored, never text and never an id`() {
        for (bad in listOf(
            ": jarvis-table",
            ": jarvis-table ",
            ": jarvis-table ${tableId.take(31)}",
            ": jarvis-table ${tableId}0",
            ": jarvis-table ${tableId.uppercase()}",
            ": jarvis-table not-a-hex-id-not-a-hex-id-nope!",
            ": jarvis-table $tableId extra",
        )) {
            assertEquals(bad, ChatChunkParser.Result.Ignored, ChatChunkParser.consume(bad))
        }
        // Without the leading colon it is not a comment at all, so it is text
        // and NOT a table: only the comment form carries an id.
        assertFalse(ChatChunkParser.consume("jarvis-table $tableId") is ChatChunkParser.Result.Table)
    }

    @Test
    fun `the table line does not disturb the sentence that follows it`() {
        val lines = listOf(
            ": jarvis-table $tableId",
            "",
            """data: {"choices":[{"delta":{"content":"You spent 89.24 in March."}}]}""",
            "data: [DONE]",
        )
        var id: String? = null
        val said = StringBuilder()
        for (l in lines) {
            when (val r = ChatChunkParser.consume(l)) {
                is ChatChunkParser.Result.Table -> id = r.id
                is ChatChunkParser.Result.Text -> said.append(r.delta)
                else -> {}
            }
        }
        assertEquals(tableId, id)
        assertEquals("You spent 89.24 in March.", said.toString())
    }
}
