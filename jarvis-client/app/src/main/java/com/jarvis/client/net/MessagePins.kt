package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import java.security.MessageDigest

/**
 * Pinned messages kept on the PC - the phone's side of docs/JARVIS-API.md
 * section 18.8 (the owner's ask of 2026-12-15: "Can atlas pin messages within
 * a conversation? And have a list of pinned messages I can view that puts all
 * of the pinned messages from a variety of conversations?").
 *
 * The PC keeps each pin beside its chat (chat-history.db), so the phone and
 * the desktop show ONE list, and deleting a chat takes its pins with it. The
 * phone sends exactly `{"id", "pinned", "idx"}` (History knows the turn
 * number) or `{"id", "pinned", "text", "role"}` (Home knows only the words on
 * screen), and draws what the PC's list says. No card: a pin is the owner's
 * own bookmark on a chat already kept.
 *
 * The phone's older local list ([com.jarvis.client.data.ChatPins]) stays for
 * what the PC cannot keep - a cloud answer, or a PC without this route - and
 * its pins are moved to the PC when it can take them.
 *
 * Pure Kotlin, no Android types, so `MessagePinsTest` runs it on a plain JVM.
 */
object MessagePins {
    const val LIST_PATH = "/api/history/message-pins"
    const val PIN_PATH = "/api/history/message-pin"

    /** The PC's cap (MESSAGE_PIN_MAX). It refuses past this; nothing is dropped. */
    const val CAP = 200

    /** How many characters of a message identify it (MESSAGE_PIN_MATCH). */
    const val MATCH = 2000

    // ---- words ---------------------------------------------------------------

    const val PIN = "Pin"
    const val UNPIN = "Unpin"
    const val PINNED = "Pinned"
    const val BUSY = "Saving…"
    const val PIN_LABEL = "Pin this message"
    const val UNPIN_LABEL = "Unpin this message"
    const val DONE = "Pinned. It is in History, under Pinned."
    const val UNDONE = "Unpinned."
    const val ERROR_FALLBACK = "That message could not be pinned. Try again."
    const val HIDDEN = "Show your chats first, then pin the message."
    const val OLD_PC =
        "Your PC cannot keep pins yet, so this one is kept on this phone only. Update Atlas on your PC to share pins."

    private val ERRORS = mapOf(
        "bad_request" to "Choose one message in this chat.",
        "not_found" to "That chat is not kept any more, so nothing was pinned.",
        "not_kept" to "That message is not kept in your PC's History, so it cannot be pinned there.",
        "full" to "You can pin up to $CAP messages. Unpin one to make room.",
        "locked" to "Hidden while App lock or \"Hide memory lists and chat history\" is on.",
    )

    // Unicode whitespace, as the PC's str.split() squeezes it. Spelled out
    // instead of the inline `(?U)` flag: Android's regex engine rejects that
    // flag with a PatternSyntaxException at class load, crashing startup.
    private val SPACE = Regex("[\\s\\u0085\\u00A0\\u1680\\u2000-\\u200A\\u2028\\u2029\\u202F\\u205F\\u3000]+")

    /** The words with every run of space made one, both ends trimmed. */
    fun words(text: String): String = text.trim().replace(SPACE, " ")

    /** The words the PC is sent to find a message: squeezed, then cut to [MATCH]. */
    fun requestText(text: String): String = words(text).take(MATCH)

    /**
     * The fingerprint of one message, as the PC's list sends it (`match`): 16
     * hex characters of SHA-256 over [requestText]. "Is the answer on my screen
     * pinned?" is then one comparison, with no whole message sent back.
     */
    fun match(text: String): String {
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(requestText(text).toByteArray(Charsets.UTF_8))
        return digest.take(8).joinToString("") { "%02x".format(it) }
    }

    // ---- requests ------------------------------------------------------------

    /** Pin or unpin turn [idx] of [chatId]: exactly `id`, `pinned`, `idx`. */
    fun byNumber(chatId: String, idx: Int, pinned: Boolean): String = buildJsonObject {
        put("id", chatId)
        put("pinned", pinned)
        put("idx", idx)
    }.toString()

    /** Pin or unpin the message whose words are [text]: `id`, `pinned`, `text`, `role`. */
    fun byWords(chatId: String, text: String, pinned: Boolean, role: String = "assistant"): String =
        buildJsonObject {
            put("id", chatId)
            put("pinned", pinned)
            put("text", requestText(text))
            put("role", role)
        }.toString()

    // ---- answers -------------------------------------------------------------

    /** One pin, as the PC's list sends it. Times are epoch seconds. */
    data class Pin(
        val chatId: String,
        val idx: Int,
        val role: String,
        val text: String,
        val title: String,
        val atSeconds: Long,
        val pinnedAtSeconds: Long,
        /** [match] of the whole message, or "" from a PC that sent none. */
        val match: String,
    ) {
        /** One identity per message, for list keys. */
        val key: String get() = "$chatId#$idx"
    }

    /**
     * The PC's list. [available] false is a PC without the route (it answered
     * 404); [hidden] is the PC's own lock, which withholds every row.
     */
    data class Listing(
        val available: Boolean,
        val hidden: Boolean = false,
        val pins: List<Pin> = emptyList(),
        val count: Int = 0,
        val cap: Int = CAP,
    ) {
        val full: Boolean get() = available && count >= cap

        /** The fingerprints of every pin, "chatId#match", for Home's "is it pinned?". */
        val matchKeys: Set<String> get() =
            pins.filter { it.match.isNotEmpty() }.map { matchKey(it.chatId, it.match) }.toSet()

        /** The pins of one chat, by turn number. */
        fun turnsOf(chatId: String): Set<Int> = pins.filter { it.chatId == chatId }.map { it.idx }.toSet()
    }

    /** "chatId#match": the same shape on both sides of a comparison. */
    fun matchKey(chatId: String, match: String): String = "$chatId#$match"

    /** The key Home looks up for an answer on screen. */
    fun matchKeyFor(chatId: String, text: String): String = matchKey(chatId, match(text))

    /** The pin a key from [Listing.matchKeys] names, or null. */
    fun pinFor(listing: Listing?, key: String): Pin? =
        listing?.pins?.firstOrNull { it.match.isNotEmpty() && matchKey(it.chatId, it.match) == key }

    private fun JsonObject.prim(key: String): JsonPrimitive? = this[key] as? JsonPrimitive

    private fun JsonObject.str(key: String): String? =
        prim(key)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Long? = prim(key)?.takeIf { !it.isString }?.longOrNull

    private fun JsonObject.flag(key: String): Boolean? = prim(key)?.takeIf { !it.isString }?.booleanOrNull

    /** A PC that has no such route: the list reads as not available. */
    val NOT_AVAILABLE = Listing(available = false)

    /**
     * The PC's list, read. A malformed row is dropped, never drawn; a body
     * that is not a list answer is null.
     */
    fun listing(body: JsonObject?): Listing? {
        if (body == null || body.flag("ok") != true) return null
        if (body.flag("hidden") == true) return Listing(available = true, hidden = true)
        val pins = ArrayList<Pin>()
        (body["pins"] as? JsonArray).orEmpty().forEach { el ->
            val o = el as? JsonObject ?: return@forEach
            val id = o.str("id")?.takeIf { ChatHistory.validConversationId(it) } ?: return@forEach
            val idx = o.num("idx")?.takeIf { it in 0..Int.MAX_VALUE.toLong() }?.toInt() ?: return@forEach
            pins += Pin(
                chatId = id,
                idx = idx,
                role = o.str("role").orEmpty(),
                text = o.str("text").orEmpty(),
                title = o.str("title").orEmpty(),
                atSeconds = o.num("at") ?: 0L,
                pinnedAtSeconds = o.num("pinned_at") ?: 0L,
                match = o.str("match").orEmpty(),
            )
        }
        val cap = body.num("cap")?.takeIf { it > 0 }?.toInt() ?: CAP
        val count = body.num("count")?.toInt() ?: pins.size
        return Listing(available = true, pins = pins, count = count, cap = cap)
    }

    /** `pinned_turns` of an opened conversation: whole numbers, each once. */
    fun pinnedTurns(conversation: JsonObject?): Set<Int> {
        val out = sortedSetOf<Int>()
        (conversation?.get("pinned_turns") as? JsonArray).orEmpty().forEach { el ->
            val p = el as? JsonPrimitive ?: return@forEach
            if (p.isString) return@forEach
            val n = p.longOrNull ?: return@forEach
            if (n in 0..Int.MAX_VALUE.toLong()) out += n.toInt()
        }
        return out
    }

    /** What a pin request came to. [code] is the PC's refusal code, when it gave one. */
    data class Result(
        val ok: Boolean,
        val said: String,
        val pinned: Boolean? = null,
        val idx: Int? = null,
        val code: String? = null,
    )

    /** The one sentence for a refusal: the PC's own words, else the code's, else the fallback. */
    fun errorSentence(code: String?, message: String?): String {
        message?.trim()?.takeIf { it.isNotEmpty() }?.let { return it }
        if (code != null) ERRORS[code]?.let { return it }
        return ERROR_FALLBACK
    }

    /** The PC's answer to a pin request. */
    fun result(body: JsonObject?, wanted: Boolean): Result {
        if (body != null && body.flag("ok") == true) {
            val on = body.flag("pinned") ?: wanted
            val idx = body.num("idx")?.takeIf { it >= 0 }?.toInt()
            return Result(ok = true, said = if (on) DONE else UNDONE, pinned = on, idx = idx)
        }
        val code = body?.str("error")
        return Result(ok = false, said = errorSentence(code, body?.str("message")), code = code)
    }
}
