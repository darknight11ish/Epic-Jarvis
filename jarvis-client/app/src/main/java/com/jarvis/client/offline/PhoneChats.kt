package com.jarvis.client.offline

import com.jarvis.client.data.NotificationRedactor
import java.io.File
import java.util.Locale
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

/**
 * The chats this phone answered by itself, kept on this phone (2026-12-27, the
 * owner's pick from the Android competitors study: "saved chats and search").
 *
 * Only what the PHONE answered is here: a "Just this phone" set-up, or a typed
 * question answered while the PC could not be reached. Chats with the PC stay
 * in the PC's own history. Nothing here is ever sent anywhere.
 *
 * The same rules as the PC's history: kept by default with a switch to turn it
 * off, encrypted on disk ([Seal], a key in Android's Keystore), and never for
 * an Incognito chat. Codes, long numbers and "my password is ..." are hidden
 * before anything is written. A photo is never kept, only that there was one.
 *
 * Pure JVM apart from [Seal]: `PhoneChatsTest` runs it on a temporary folder.
 */
class PhoneChats(
    private val file: File,
    private val seal: Seal,
    private val maxKept: Int = MAX_KEPT,
) {

    /** Locks and unlocks the file's words. */
    interface Seal {
        fun seal(plain: String): String

        /**
         * The words again, or null when this blob is damaged and will never
         * open. Throws when it cannot be opened just now (the phone's key store
         * is busy or locked), so the file is left as it is.
         */
        fun open(blob: String): String?
    }

    @Serializable
    data class Entry(val id: Long, val atMillis: Long, val question: String, val answer: String)

    /** One search result: a saved chat, or a note kept on this phone. */
    data class Hit(val note: Boolean, val atMillis: Long, val question: String, val answer: String, val id: Long?)

    /** Every kept chat, newest first. */
    @Synchronized
    fun all(): List<Entry> = read().orEmpty().asReversed()

    /** Keeps one question and its answer. The oldest goes when the list is full. */
    @Synchronized
    fun add(question: String, answer: String, nowMillis: Long): Boolean {
        val q = hide(question).take(MAX_CHARS)
        val a = hide(answer).take(MAX_CHARS)
        if (q.isBlank() || a.isBlank()) return false
        // Never write over chats that could not be read.
        val kept = read() ?: return false
        val id = maxOf(nowMillis, (kept.lastOrNull()?.id ?: 0L) + 1)
        return write((kept + Entry(id, nowMillis, q, a)).takeLast(maxKept))
    }

    /** Deletes one chat. False when it is not there. */
    @Synchronized
    fun delete(id: Long): Boolean {
        val kept = read() ?: return false
        val next = kept.filterNot { it.id == id }
        return next.size != kept.size && write(next)
    }

    /** Deletes every kept chat. */
    @Synchronized
    fun clear() {
        file.delete()
    }

    /** The kept chats, or null when they cannot be read just now. */
    private fun read(): List<Entry>? {
        if (!file.isFile) return emptyList()
        val opened = runCatching { seal.open(file.readText()) }
        if (opened.isFailure) return null
        val plain = opened.getOrNull()
        val entries = plain?.let { runCatching { JSON.decodeFromString(LIST, it) }.getOrNull() }
        if (entries == null) {
            // A file that no longer opens is set aside, never written over.
            file.renameTo(File(file.parentFile, file.name + ".unreadable"))
            return emptyList()
        }
        return entries
    }

    private fun write(entries: List<Entry>): Boolean {
        val blob = runCatching { seal.seal(JSON.encodeToString(LIST, entries)) }.getOrNull() ?: return false
        file.parentFile?.mkdirs()
        val part = File(file.parentFile, file.name + ".part")
        part.writeText(blob)
        if (!part.renameTo(file)) {
            file.delete()
            return part.renameTo(file)
        }
        return true
    }

    companion object {
        const val FILE_NAME = "phone_chats.bin"

        /** How many chats are kept before the oldest goes. */
        const val MAX_KEPT = 500
        const val MAX_CHARS = 4_000

        private val JSON = Json { ignoreUnknownKeys = true }
        private val LIST = ListSerializer(Entry.serializer())

        private val SECRET = Regex("(?i)\\b(password|passcode|pin)(\\s*(?:is|=|:)\\s*)(\\S+)")
        private val LONG_NUMBER = Regex("\\d(?:[\\d -]{6,})\\d")

        /** [text] with codes, long numbers and a stated password blanked out. */
        fun hide(text: String): String {
            var out = SECRET.replace(text.trim()) { "${it.groupValues[1]}${it.groupValues[2]}[hidden]" }
            out = LONG_NUMBER.replace(out) { "[hidden]" }
            return NotificationRedactor.redact(out)
        }

        /** The words of a search: two letters or more, lower case. */
        internal fun words(query: String): List<String> =
            query.lowercase(Locale.ROOT).split(Regex("[^\\p{L}\\p{N}']+")).filter { it.length >= 2 }.distinct()

        /**
         * Chats and notes that hold the words of [query], best first. Every
         * word must be there for a search of one or two words; for a longer one,
         * at least half.
         */
        fun search(query: String, chats: List<Entry>, notes: List<PhoneNotes.Note>): List<Hit> {
            val wanted = words(query)
            if (wanted.isEmpty()) return emptyList()
            val need = if (wanted.size <= 2) wanted.size else (wanted.size + 1) / 2
            val all = chats.map { Hit(false, it.atMillis, it.question, it.answer, it.id) } +
                notes.map { Hit(true, it.savedAtMillis, it.text, "", null) }
            return all.map { hit ->
                val text = (hit.question + " " + hit.answer).lowercase(Locale.ROOT)
                hit to wanted.count { it in text }
            }
                .filter { it.second >= need }
                .sortedWith(compareByDescending<Pair<Hit, Int>> { it.second }.thenByDescending { it.first.atMillis })
                .map { it.first }
        }
    }
}

/** Every word the phone's saved chats show or say. */
object PhoneChatsWords {
    const val TITLE = "Chats on this phone"
    const val HELP =
        "What this phone answered by itself. Chats with your PC stay on your PC. These copies are " +
            "locked on this phone. Incognito chats are never kept."
    const val KEEP_LABEL = "Keep these chats"
    const val SEARCH_LABEL = "Search chats and phone notes"
    const val NONE = "Nothing kept yet."
    const val NOTHING_FOUND = "Nothing on this phone matches that."
    const val DELETE = "Delete"
    const val DELETE_ALL = "Delete all"
    const val ASK_ONE = "Delete this chat from this phone? It cannot be undone."
    const val ASK_ALL = "Delete every chat kept on this phone? It cannot be undone."
    const val STAY = "Keep"

    const val SAID_ON = "Chats this phone answers are kept on this phone."
    const val SAID_OFF =
        "New chats are not kept on this phone. The ones already kept stay until you delete them."
    const val HIDDEN_TITLE = "Saved chats"
    const val SEARCH_HIDDEN =
        "Your saved chats are hidden. Show them under More, then Local AI, or in History."
    const val SAID_CLEAR =
        "Nothing was deleted. To delete them, open Chats on this phone and press Delete all."

    fun stateLine(on: Boolean): String =
        if (on) "Yes - chats this phone answers are kept on this phone." else "No - chats are not kept on this phone."

    /** What a search typed in chat says: the best few, each cut short. */
    fun found(hits: List<PhoneChats.Hit>, date: (Long) -> String): String {
        if (hits.isEmpty()) return NOTHING_FOUND
        val lines = hits.take(SHOWN_IN_CHAT).joinToString("\n") { hit ->
            val words = if (hit.note) "note: ${cut(hit.question)}" else "${cut(hit.question)} - ${cut(hit.answer)}"
            "- ${date(hit.atMillis)}: $words"
        }
        val more = hits.size - SHOWN_IN_CHAT
        val tail = if (more > 0) "\nAnd $more more in Chats on this phone." else ""
        return "On this phone:\n$lines$tail"
    }

    internal fun cut(text: String): String {
        val one = text.replace(Regex("\\s+"), " ").trim()
        return if (one.length <= CUT) one else one.take(CUT) + "…"
    }

    private const val SHOWN_IN_CHAT = 5
    private const val CUT = 90
}

/**
 * The sentences about the phone's saved chats, typed in chat. Whole sentences
 * only, the same way as [PhoneToolsCommand].
 */
object PhoneChatsCommand {

    sealed interface Ask {
        data class Keep(val on: Boolean) : Ask
        object State : Ask
        object Clear : Ask

        /** [onlyPhone] is false for "search my chats", which means the PC's when there is one. */
        data class Search(val query: String, val onlyPhone: Boolean) : Ask
    }

    private val PHRASES: Map<String, Ask> = buildMap {
        for (n in listOf("chats on this phone", "phone chats", "my phone chats", "the phone chats")) {
            put("keep $n", Ask.Keep(true)); put("save $n", Ask.Keep(true))
            put("turn on keeping $n", Ask.Keep(true))
            put("stop keeping $n", Ask.Keep(false)); put("don't keep $n", Ask.Keep(false))
            put("turn off keeping $n", Ask.Keep(false))
            put("are $n kept", Ask.State); put("do you keep $n", Ask.State)
            put("delete $n", Ask.Clear); put("delete all $n", Ask.Clear); put("clear $n", Ask.Clear)
        }
        put("are chats kept on this phone", Ask.State)
        put("delete all chats on this phone", Ask.Clear)
    }

    private val PHONE_SEARCH = listOf(
        Regex("^(?:search|look through) (?:my |the )?phone (?:chats|notes|chats and notes) for (.+)$"),
        Regex("^search (?:this|my) phone for (.+)$"),
        Regex("^find (.+) in my phone (?:chats|notes)$"),
    )

    private val ANY_SEARCH = Regex("^search (?:my )?(?:chats|chat history) for (.+)$")

    fun command(text: String?): Ask? {
        val said = PhoneTools.clean(text).lowercase(Locale.ROOT)
        if (said.isEmpty()) return null
        PHRASES[said]?.let { return it }
        for (pattern in PHONE_SEARCH) {
            pattern.find(said)?.let { return Ask.Search(it.groupValues[1], onlyPhone = true) }
        }
        return ANY_SEARCH.find(said)?.let { Ask.Search(it.groupValues[1], onlyPhone = false) }
    }
}
