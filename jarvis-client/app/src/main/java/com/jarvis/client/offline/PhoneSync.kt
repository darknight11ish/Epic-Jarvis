package com.jarvis.client.offline

import com.jarvis.client.data.PairingKey
import kotlin.math.abs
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
 * reminders and chats the phone's own model answered, and (2026-12-30) the
 * typed reminders, repeating ones and list items in the phone's own My day.
 * Typed messages waiting for the PC are not here; they stay in [PcWaitList].
 *
 * THE PC STAYS THE MAIN COPY. This is a "to send" list: an item leaves it when
 * the PC says it has it. The PC (backend/jarvis_phone_sync.py) remembers every
 * id, so sending twice adds nothing. A My day item is copied, not moved, and
 * its id is remembered here so it is not queued again. All of this belongs to
 * one PC ([bind]).
 *
 * Nothing from an Incognito chat is ever listed, and nothing the phone itself
 * heard (the talk button while the PC is off sends nothing, the owner's rule):
 * callers check both, and [offerMyDay] takes only what is marked typed.
 * Nothing here goes anywhere but the owner's own PC, over the same private link as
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
        /** "reminder", "alarm", "timer", "note", "chat", "repeating" or "list_item". */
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
        /** Which list (list_item). */
        val list: String? = null,
        /** "daily", "weekdays", "weekly", "monthly" or "yearly" (repeating). */
        val repeat: String? = null,
        /** The first date of a repeating reminder: a monthly one on the 31st stays on the 31st. */
        val first: String? = null,
    )

    /** A PC reminder this phone's Clock app already rings: the phone must not ring it too. */
    @Serializable
    data class Rung(
        val job: String,
        val due: Double,
        val repeats: Boolean = false,
        /** The phone's own My day reminder this is a copy of, when it is one. */
        val day: String? = null,
    )

    @Serializable
    data class State(
        val items: List<Item> = emptyList(),
        /** The last "what synced" line, until the owner taps OK. */
        val summary: String? = null,
        val rung: List<Rung> = emptyList(),
        /** The PC answered 404: its copy of Atlas cannot take these yet. Said once. */
        val pcOld: Boolean = false,
        /** My day ids already copied to the PC, or that the owner said not to send. */
        val sentDay: List<String> = emptyList(),
        /** The address of the PC everything above belongs to. */
        val pc: String? = null,
    ) {
        /**
         * The PC notices this phone already rings itself, for PhoneRing. A copy
         * of a My day reminder counts only while the phone still has that
         * reminder and rings it at the PC's time: one deleted on the phone, or
         * moved on the PC, rings from the PC too. Ringing twice is better than
         * not at all. [around] are the PC's times being asked about.
         */
        fun rungPairs(
            day: MyDay.Data,
            zone: java.time.ZoneId,
            around: List<Pair<String, Double>>,
        ): List<Pair<String, Double>> {
            val byId = day.reminders.associateBy { it.id }
            val out = ArrayList<Pair<String, Double>>()
            for (r in rung) {
                if (r.day == null) {
                    out.add(r.job to r.due)
                    continue
                }
                val own = byId[r.day] ?: continue
                for ((job, due) in around) {
                    if (job != r.job || (!r.repeats && abs(due - r.due) >= 1.0)) continue
                    if (ringsAt(own, due, zone)) out.add(job to due)
                }
            }
            return out
        }

        private fun ringsAt(r: MyDay.Reminder, due: Double, zone: java.time.ZoneId): Boolean {
            val at = MyDay.localAt((due * 1000).toLong(), zone)
            return MyDay.nextTimes(r, at.withSecond(0).withNano(0).minusMinutes(1), 1).firstOrNull() ==
                at.withSecond(0).withNano(0)
        }
    }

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

    /**
     * Says which PC is paired now. At another address nothing counts as
     * copied, so My day goes to it. Everything else that was waiting is held:
     * it may be the same PC under another name, or a different computer, so it
     * goes only when the owner says. The same address written another way is
     * the same PC. The first PC seen takes what is already listed.
     */
    fun bind(pc: String): Unit = synchronized(lock) {
        if (pc.isBlank()) return
        val s = _state.value
        val old = s.pc
        when {
            old == pc -> Unit
            old == null || PairingKey.sameDesktop(old, pc) -> commit(s.copy(pc = pc))
            else -> commit(
                State(
                    pc = pc,
                    items = s.items.filterNot { it.id.startsWith(DAY_PREFIX) }.map {
                        it.copy(held = OTHER_PC, why = PhoneSyncWords.OTHER_PC, waiting = false, retry = false)
                    },
                ),
            )
        }
    }

    /** The owner's "Send all here" for what was held because the address changed. */
    fun sendHeldHere(): Unit = synchronized(lock) {
        val s = _state.value
        commit(s.copy(items = s.items.map { if (it.held == OTHER_PC) it.copy(held = null, why = null) else it }))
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

    /**
     * Queues the reminders and list items in the phone's own My day that the PC
     * does not have yet (the owner's pick of 2026-12-30: copied by itself). The
     * phone keeps its own. One deleted before it went is taken off the list; a
     * reminder that is over and a ticked-off item are not sent. Calendar
     * entries are not part of this.
     */
    fun offerMyDay(
        data: MyDay.Data,
        at: java.time.LocalDateTime,
        zone: java.time.ZoneId,
    ): Unit = synchronized(lock) {
        val s = _state.value
        val wanted = LinkedHashMap<String, Item>()
        for (r in data.reminders) {
            if (!r.typed) continue
            val next = MyDay.nextTimes(r, at, 1).firstOrNull() ?: continue
            val once = r.repeat == MyDay.Repeat.NONE
            // The PC takes nothing more than a year ahead: it goes nearer the time.
            if (once && next > at.plusDays(MAX_AHEAD_DAYS)) continue
            wanted[DAY_PREFIX + r.id] = Item(
                DAY_PREFIX + r.id,
                if (once) REMINDER else REPEATING,
                r.text.take(MAX_TEXT),
                now(),
                due = MyDay.toEpochMillis(next, zone),
                repeat = if (once) null else r.repeat.name.lowercase(),
                first = if (once) null else r.date,
            )
        }
        for (i in data.items) {
            if (i.done || !i.typed) continue
            wanted[DAY_PREFIX + i.id] =
                Item(DAY_PREFIX + i.id, LIST_ITEM, i.text.take(MAX_TEXT), now(), list = i.list)
        }
        val items = ArrayList<Item>()
        for (item in s.items) {
            if (!item.id.startsWith(DAY_PREFIX)) {
                items.add(item)
                continue
            }
            val fresh = wanted[item.id] ?: continue
            items.add(
                item.copy(
                    text = fresh.text, due = fresh.due, list = fresh.list,
                    repeat = fresh.repeat, first = fresh.first,
                ),
            )
        }
        val have = items.mapTo(HashSet()) { it.id }
        val sent = s.sentDay.toHashSet()
        for ((id, item) in wanted) {
            if (items.size >= MAX_ITEMS) break
            if (id !in have && id !in sent) items.add(item)
        }
        if (items != s.items) commit(s.copy(items = items))
    }

    private fun add(item: Item) {
        val s = _state.value
        var items = s.items + item
        while (items.size > MAX_ITEMS || items.count { it.kind == CHAT } > MAX_CHATS) {
            // Over the total, a My day copy goes first: the phone still has
            // that one, so it is listed again when there is room.
            val day = if (items.size > MAX_ITEMS) items.indexOfFirst { it.id.startsWith(DAY_PREFIX) } else -1
            val drop = if (day >= 0) day else items.indexOfFirst { it.kind == CHAT }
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
        val sent = if (id.startsWith(DAY_PREFIX)) (s.sentDay + id).takeLast(MAX_SENT) else s.sentDay
        commit(s.copy(items = s.items - hit, sentDay = sent))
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
        val sent = ArrayList(s.sentDay)
        for (item in s.items) {
            val r = byId[item.id]
            val ofDay = item.id.startsWith(DAY_PREFIX)
            if (ofDay && r?.state in setOf("saved", "rang", "dropped")) sent.add(item.id)
            when (r?.state) {
                null -> items.add(item)
                "saved" -> {
                    saved.add(item)
                    // What this phone rings itself does not ring from the PC too.
                    if (r.job != null && r.due != null) {
                        rung.add(Rung(r.job, r.due, item.kind == REPEATING, dayRef(item.id)))
                    }
                }
                // A dropped note itself stays in the phone's notes.
                "rang", "dropped" -> Unit
                "refused", "unsure" ->
                    items.add(item.copy(held = r.state, why = r.why, retry = false, waiting = false))
                else -> items.add(item.copy(why = r.why ?: r.state, retry = false, waiting = r.state == "waiting"))
            }
        }
        // Deleted on the phone while the send was on its way: still not rung here.
        val listed = s.items.mapTo(HashSet()) { it.id }
        for (r in results) {
            if (r.id !in listed && r.job != null && r.due != null) {
                rung.add(Rung(r.job, r.due, day = dayRef(r.id)))
            }
        }
        val keep = now() / 1000.0 - DAY_S
        commit(
            s.copy(
                items = items,
                rung = rung.filter { it.repeats || it.due > keep }.takeLast(MAX_ITEMS),
                sentDay = sent.takeLast(MAX_SENT),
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
        const val REMINDER = "reminder"
        const val REPEATING = "repeating"
        const val LIST_ITEM = "list_item"
        const val DAY_PREFIX = "day-"
        private const val MAX_AHEAD_DAYS = 365L
        private const val MAX_SENT = 2000
        const val OTHER_PC = "other_pc"
        const val NOTE = "note"
        const val CHAT = "chat"
        const val MAX_ITEMS = 200
        const val MAX_CHATS = 100
        const val MAX_PER_SEND = 50
        const val MAX_TEXT = 4000
        private const val DAY_S = 24 * 60 * 60.0

        private fun dayRef(id: String): String? =
            if (id.startsWith(DAY_PREFIX)) id.removePrefix(DAY_PREFIX) else null

        private val JSON = Json { ignoreUnknownKeys = true }

        private fun order(kind: String): Int = when (kind) {
            NOTE, LIST_ITEM -> 1
            CHAT -> 2
            else -> 0
        }

        /** The same note always gets the same id, so it is never filed twice. */
        fun noteId(note: PhoneNotes.Note): String =
            "note-${note.savedAtMillis}-${note.text.hashCode().toUInt().toString(16)}"
    }
}

/**
 * One send at a time, and none forgotten: a change made while one is running
 * makes it run once more.
 */
class SyncTurn {
    private val running = java.util.concurrent.atomic.AtomicBoolean(false)
    private val asked = java.util.concurrent.atomic.AtomicBoolean(false)
    private val tapped = java.util.concurrent.atomic.AtomicBoolean(false)

    /** True when the caller is the one to run now. */
    fun ask(byTap: Boolean): Boolean {
        if (byTap) tapped.set(true)
        asked.set(true)
        return running.compareAndSet(false, true)
    }

    /** At the start of a run: whether the owner tapped for it. */
    fun begin(): Boolean {
        asked.set(false)
        return tapped.getAndSet(false)
    }

    /** At the end of a run: true when something was asked meanwhile. */
    fun end(): Boolean {
        running.set(false)
        return asked.get()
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
                            i.list?.let { put("list", it) }
                            i.repeat?.let { put("repeat", it) }
                            i.first?.let { put("first", it) }
                            if (i.retry) put("retry", true)
                        },
                    )
                }
            },
        )
    }.toString()

    private fun tooOld(why: String?) = why?.contains("does not know that kind") == true

    /** The PC's answer, or null when it is not one. */
    fun results(answer: JsonObject?): List<Result>? {
        if (answer == null || (answer["ok"] as? JsonPrimitive)?.booleanOrNull != true) return null
        val list = answer["results"] as? kotlinx.serialization.json.JsonArray ?: return null
        return list.mapNotNull { e ->
            val o = e as? JsonObject ?: return@mapNotNull null
            fun str(k: String) = (o[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
            Result(
                id = str("id") ?: return@mapNotNull null,
                // An older PC drops a kind it does not know. Kept here instead,
                // so it goes once the PC is updated.
                state = str("state")?.let { if (tooOld(str("why"))) "kept" else it } ?: return@mapNotNull null,
                why = if (tooOld(str("why"))) PhoneSyncWords.PC_TOO_OLD_FOR_THIS else str("why"),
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
        val added = ArrayList<String>()
        val rang = ArrayList<String>()
        val still = LinkedHashMap<Pair<String, String>, MutableList<String>>()
        for (r in results) {
            val item = items[r.id] ?: continue
            when (r.state) {
                "saved" ->
                    if (item.id.startsWith(PhoneSyncList.DAY_PREFIX)) added.add(item.text) else saved.add(item.kind)
                "rang" -> rang.add(item.kind)
                else -> {
                    if (r.state != "dropped" && item.why == (r.why ?: r.state)) continue
                    still.getOrPut(r.state to (r.why ?: "")) { ArrayList() }.add(item.kind)
                }
            }
        }
        if (saved.isEmpty() && added.isEmpty() && rang.isEmpty() && still.isEmpty()) return null
        val parts = ArrayList<String>()
        if (added.isNotEmpty()) parts.add(PhoneSyncWords.added(added))
        if (saved.isNotEmpty()) parts.add("Sent ${PhoneSyncWords.count(saved)}.")
        if (rang.isNotEmpty()) parts.add("${PhoneSyncWords.count(rang)} had already rung on this phone.")
        for ((key, kinds) in still) {
            val (state, why) = key
            val what = PhoneSyncWords.count(kinds)
            parts.add(PhoneSyncWords.problem(state, what, why, kinds.size))
        }
        // Only My day was copied: it may never have been away.
        val onlyAdded = saved.isEmpty() && rang.isEmpty() && still.isEmpty()
        return (if (onlyAdded) "" else PhoneSyncWords.LEAD + " ") + parts.joinToString(" ")
    }
}

/** Every sentence the resync shows. Plain words, held still by `PhoneSyncTest`. */
object PhoneSyncWords {
    const val LEAD = "Back with your PC."
    const val TITLE = "Waiting to go to your PC"
    const val PC_OLD =
        "Your PC's Atlas is older, so phone notes, reminders and chats stay on this phone. " +
            "Update Atlas on your PC."
    const val PC_TOO_OLD_FOR_THIS = "update Atlas on your PC first"
    const val OK = "OK"
    const val SEND_NOW = "Send now"
    const val TRY_AGAIN = "Try again"
    const val SEND_HERE = "Send all to this PC"
    const val OTHER_PC = "Kept for a PC at another address."
    const val DONT_SEND = "Don't send"

    private val ORDER = listOf("reminder", "repeating", "list_item", "alarm", "timer", "note", "chat")
    private val NAMES = mapOf("repeating" to "repeating reminder", "list_item" to "list item")
    private const val NAMED = 6

    /** What was copied from My day, by name. */
    fun added(texts: List<String>): String {
        val more = texts.size - NAMED
        return "Now on your PC: " + texts.take(NAMED).joinToString("; ") +
            (if (more > 0) "; and $more more" else "") + "."
    }

    /** "2 reminders, 1 note and 3 chats". */
    fun count(kinds: List<String>): String {
        val parts = ORDER.mapNotNull { k ->
            val n = kinds.count { it == k }
            if (n == 0) null else "$n ${NAMES[k] ?: k}" + if (n == 1) "" else "s"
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
