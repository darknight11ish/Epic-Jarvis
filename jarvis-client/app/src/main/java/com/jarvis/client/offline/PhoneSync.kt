package com.jarvis.client.offline

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.Serializable
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * What this phone did while the PC could not be reached, handed to the PC when
 * the two meet again (the owner's pick of 2026-12-27): notes, timers, alarms,
 * reminders and chats the phone's own model answered. Typed messages waiting
 * for the PC are not here; they stay in [PcWaitList].
 *
 * THE PC STAYS THE MAIN COPY. This is a "to send" list: an item leaves it when
 * the PC says it has it. The PC (backend/jarvis_phone_sync.py) remembers every
 * id, so sending twice adds nothing.
 *
 * Nothing from an Incognito chat is ever listed, and nothing the phone itself
 * heard (the talk button while the PC is off sends nothing, the owner's rule):
 * callers check both. Nothing here goes anywhere but the owner's own PC, over the same private link as
 * everything else.
 *
 * Kept in one private file in the no-backup folder. Pure JVM: `PhoneSyncTest`
 * runs it with a fake store.
 */
class PhoneSyncList(
    private val store: PcWaitStore,
    private val now: () -> Long = System::currentTimeMillis,
    private val newId: () -> String = { java.util.UUID.randomUUID().toString() },
) {
    @Serializable
    data class Item(
        val id: String,
        /** "reminder", "alarm", "timer", "note" or "chat". */
        val kind: String,
        val text: String,
        val made: Long,
        /** When it rings (reminder, alarm, timer). */
        val due: Long? = null,
        /** What the phone's model said (chat). */
        val answer: String? = null,
        /** Set while it is not resent by itself: the PC said "refused" or "unsure". */
        val held: String? = null,
        /** Why it is still here, in the PC's words, for the owner. */
        val why: String? = null,
        /** The owner tapped "Try again": the PC is asked to forget its no. */
        val retry: Boolean = false,
        /** An approval card on the PC is waiting for it: ask again once a card is decided. */
        val waiting: Boolean = false,
    )

    /** A PC reminder this phone's Clock app already rings: the phone must not ring it too. */
    @Serializable
    data class Rung(val job: String, val due: Double)

    @Serializable
    data class State(
        val items: List<Item> = emptyList(),
        /** The last "what synced" line, until the owner taps OK. */
        val summary: String? = null,
        val rung: List<Rung> = emptyList(),
        /** The PC answered 404: its copy of Atlas cannot take these yet. Said once. */
        val pcOld: Boolean = false,
    )

    private val lock = Any()
    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state.asStateFlow()

    init {
        load()
    }

    /** Reads the file; called again once the app's storage is known. Never replaces what this run holds. */
    fun load(): Unit = synchronized(lock) {
        val saved = runCatching { store.read()?.let { JSON.decodeFromString<State>(it) } }.getOrNull() ?: return
        if (_state.value == State()) _state.value = saved
    }

    private fun commit(next: State) {
        _state.value = next
        runCatching { store.write(JSON.encodeToString(next)) }
    }

    /** A timer, alarm or reminder the phone set while the PC was off. */
    fun addRing(kind: String, text: String, due: Long): Unit = synchronized(lock) {
        add(Item(newId(), kind, text.take(MAX_TEXT), now(), due = due))
    }

    /** A chat the phone's model answered while the PC was off. */
    fun addChat(question: String, answer: String): Unit = synchronized(lock) {
        if (question.isBlank() || answer.isBlank()) return
        add(Item(newId(), CHAT, question.trim().take(MAX_TEXT), now(), answer = answer.trim().take(MAX_TEXT)))
    }

    /** A note the owner typed while the PC was off. It stays in the phone's notes until the PC has it. */
    fun addNote(note: PhoneNotes.Note): Unit = synchronized(lock) {
        val id = noteId(note)
        if (_state.value.items.none { it.id == id }) add(Item(id, NOTE, note.text, note.savedAtMillis))
    }

    private fun add(item: Item) {
        val s = _state.value
        var items = s.items + item
        while (items.size > MAX_ITEMS || items.count { it.kind == CHAT } > MAX_CHATS) {
            val drop = items.indexOfFirst { it.kind == CHAT }
            items = if (drop >= 0) items.filterIndexed { i, _ -> i != drop } else items.drop(1)
        }
        commit(s.copy(items = items))
    }

    /** What the next send carries: rings first (soonest first), then notes, then chats. */
    fun nextBatch(already: Set<String> = emptySet()): List<Item> = synchronized(lock) {
        _state.value.items
            .filter { it.held == null && it.id !in already }
            .sortedWith(compareBy<Item> { order(it.kind) }.thenBy { it.due ?: it.made })
            .take(MAX_PER_SEND)
    }

    /**
     * The phone was unpaired: what was waiting was for that PC, so it is
     * dropped. Notes stay in the phone's own notes.
     */
    fun clear(): Unit = synchronized(lock) { commit(State()) }

    /** The owner's "Try again" on a refused or unsure item. */
    fun tryAgain(id: String): Unit = synchronized(lock) {
        val s = _state.value
        commit(s.copy(items = s.items.map { if (it.id == id) it.copy(held = null, retry = true) else it }))
    }

    /** The owner's "Don't send": a note stays on the phone; anything else is dropped. */
    fun forget(id: String): Unit = synchronized(lock) {
        val s = _state.value
        val hit = s.items.firstOrNull { it.id == id } ?: return
        commit(s.copy(items = s.items - hit))
    }

    fun dismissSummary(): Unit = synchronized(lock) { commit(_state.value.copy(summary = null)) }

    /**
     * Takes in the PC's answers. Returns the items the PC now has, so the caller
     * can drop the phone's own copy of a note.
     */
    fun apply(results: List<PhoneSyncRules.Result>): List<Item> = synchronized(lock) {
        val s = _state.value
        val byId = results.associateBy { it.id }
        val saved = ArrayList<Item>()
        val items = ArrayList<Item>()
        val rung = ArrayList(s.rung)
        for (item in s.items) {
            val r = byId[item.id]
            when (r?.state) {
                null -> items.add(item)
                "saved" -> {
                    saved.add(item)
                    if (r.job != null && r.due != null) rung.add(Rung(r.job, r.due))
                }
                // A dropped note itself stays in the phone's notes.
                "rang", "dropped" -> Unit
                "refused", "unsure" ->
                    items.add(item.copy(held = r.state, why = r.why, retry = false, waiting = false))
                else -> items.add(item.copy(why = r.why ?: r.state, retry = false, waiting = r.state == "waiting"))
            }
        }
        val keep = now() / 1000.0 - DAY_S
        commit(
            s.copy(
                items = items,
                rung = rung.filter { it.due > keep }.takeLast(MAX_ITEMS),
                pcOld = false,
            ),
        )
        saved
    }

    /** The "what synced" line for one whole send: [before] is the list it started from. */
    fun summarize(before: List<Item>, results: List<PhoneSyncRules.Result>): Unit = synchronized(lock) {
        val line = PhoneSyncRules.summary(before, results) ?: return
        commit(_state.value.copy(summary = line))
    }

    /**
     * Takes "Back with your PC..." down once the PC is gone again (field test,
     * 2026-12-29: it stayed up while disconnected). What still waits is on the
     * list itself, so nothing is lost with the line.
     */
    fun pcLost(): Unit = synchronized(lock) {
        val s = _state.value
        if (s.summary?.startsWith(PhoneSyncWords.LEAD) == true) commit(s.copy(summary = null))
    }

    /** The PC has no such route: say so once, keep everything. */
    fun pcTooOld(): Unit = synchronized(lock) {
        val s = _state.value
        if (!s.pcOld) commit(s.copy(pcOld = true, summary = PhoneSyncWords.PC_OLD))
    }

    companion object {
        const val NOTE = "note"
        const val CHAT = "chat"
        const val MAX_ITEMS = 200
        const val MAX_CHATS = 100
        const val MAX_PER_SEND = 50
        const val MAX_TEXT = 4000
        private const val DAY_S = 24 * 60 * 60.0

        private val JSON = Json { ignoreUnknownKeys = true }

        private fun order(kind: String): Int = when (kind) {
            NOTE -> 1
            CHAT -> 2
            else -> 0
        }

        /** The same note always gets the same id, so it is never filed twice. */
        fun noteId(note: PhoneNotes.Note): String =
            "note-${note.savedAtMillis}-${note.text.hashCode().toUInt().toString(16)}"
    }
}

/** The request, the answers and the "what synced" line. Pure, so a JVM test holds them. */
object PhoneSyncRules {

    const val PATH = "/api/phone-sync"

    /** When the Clock app will ring [hour]:[minute] (today, or [tomorrow]). */
    fun alarmDue(hour: Int, minute: Int, tomorrow: Boolean, now: java.time.ZonedDateTime): Long {
        val at = now.withHour(hour).withMinute(minute).withSecond(0).withNano(0)
        return (if (tomorrow) at.plusDays(1) else at).toInstant().toEpochMilli()
    }

    data class Result(val id: String, val state: String, val why: String?, val job: String?, val due: Double?)

    /** The body of one send. Times go as seconds, the PC's way. */
    fun body(items: List<PhoneSyncList.Item>): String = buildJsonObject {
        put(
            "items",
            buildJsonArray {
                for (i in items) {
                    add(
                        buildJsonObject {
                            put("id", i.id)
                            put("kind", i.kind)
                            put("text", i.text)
                            put("made", i.made / 1000.0)
                            i.due?.let { put("due", it / 1000.0) }
                            i.answer?.let { put("answer", it) }
                            if (i.retry) put("retry", true)
                        },
                    )
                }
            },
        )
    }.toString()

    /** The PC's answer, or null when it is not one. */
    fun results(answer: JsonObject?): List<Result>? {
        if (answer == null || (answer["ok"] as? JsonPrimitive)?.booleanOrNull != true) return null
        val list = answer["results"] as? kotlinx.serialization.json.JsonArray ?: return null
        return list.mapNotNull { e ->
            val o = e as? JsonObject ?: return@mapNotNull null
            fun str(k: String) = (o[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
            Result(
                id = str("id") ?: return@mapNotNull null,
                state = str("state") ?: return@mapNotNull null,
                why = str("why"),
                job = str("job"),
                due = (o["due"] as? JsonPrimitive)?.doubleOrNull,
            )
        }
    }

    /**
     * The one line shown after a send, or null when there is nothing new: a
     * note still waiting for the same reason is not announced again.
     * [before] is the list as it was when the send went.
     */
    fun summary(before: List<PhoneSyncList.Item>, results: List<Result>): String? {
        val items = before.associateBy { it.id }
        val saved = ArrayList<String>()
        val rang = ArrayList<String>()
        val still = LinkedHashMap<Pair<String, String>, MutableList<String>>()
        for (r in results) {
            val item = items[r.id] ?: continue
            when (r.state) {
                "saved" -> saved.add(item.kind)
                "rang" -> rang.add(item.kind)
                else -> {
                    if (r.state != "dropped" && item.why == (r.why ?: r.state)) continue
                    still.getOrPut(r.state to (r.why ?: "")) { ArrayList() }.add(item.kind)
                }
            }
        }
        if (saved.isEmpty() && rang.isEmpty() && still.isEmpty()) return null
        val parts = ArrayList<String>()
        if (saved.isNotEmpty()) parts.add("Sent ${PhoneSyncWords.count(saved)}.")
        if (rang.isNotEmpty()) parts.add("${PhoneSyncWords.count(rang)} had already rung on this phone.")
        for ((key, kinds) in still) {
            val (state, why) = key
            val what = PhoneSyncWords.count(kinds)
            parts.add(PhoneSyncWords.problem(state, what, why, kinds.size))
        }
        return PhoneSyncWords.LEAD + " " + parts.joinToString(" ")
    }
}

/** Every sentence the resync shows. Plain words, held still by `PhoneSyncTest`. */
object PhoneSyncWords {
    const val LEAD = "Back with your PC."
    const val TITLE = "Waiting to go to your PC"
    const val PC_OLD =
        "Your PC's Atlas is older, so phone notes, reminders and chats stay on this phone. " +
            "Update Atlas on your PC."
    const val OK = "OK"
    const val SEND_NOW = "Send now"
    const val TRY_AGAIN = "Try again"
    const val DONT_SEND = "Don't send"

    private val ORDER = listOf("reminder", "alarm", "timer", "note", "chat")

    /** "2 reminders, 1 note and 3 chats". */
    fun count(kinds: List<String>): String {
        val parts = ORDER.mapNotNull { k ->
            val n = kinds.count { it == k }
            if (n == 0) null else "$n $k" + if (n == 1) "" else "s"
        }
        return when (parts.size) {
            0 -> "nothing"
            1 -> parts[0]
            else -> parts.dropLast(1).joinToString(", ") + " and " + parts.last()
        }
    }

    fun problem(state: String, what: String, why: String, n: Int): String {
        val stays = if (n == 1) "stays" else "stay"
        val because = if (why.isBlank()) "" else ": $why"
        return when (state) {
            "waiting" -> "$what ${if (n == 1) "is" else "are"} waiting for your yes on your PC."
            "dropped" -> "$what not kept$because."
            "unsure" -> "$what may already be on your PC, so check there."
            else -> "$what $stays on this phone$because."
        }
    }

    /** The waiting line while the PC is away. */
    fun waiting(kinds: List<String>): String = "$TITLE: ${count(kinds)}."
}
