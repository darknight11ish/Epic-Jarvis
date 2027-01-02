package com.jarvis.client.offline

import com.jarvis.client.net.FollowUpQueue
import com.jarvis.client.localai.LocalAiFlagStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

/**
 * Messages for the PC, kept on this phone while the PC cannot be reached, and
 * sent when it is back (the owner's ask of 2026-12-14: "PC-only requests saved
 * and sent when the PC is back, shown as waiting").
 *
 * The rules, each a refusal to guess:
 *  - Only a plain TYPED or PASTED message waits here, and only after the PC
 *    surely did not get it ([PcWaitRules.surelyNotArrived]): the PC refused the
 *    connection, its name did not resolve, or the device is offline. A
 *    connection that dropped mid-send may have reached the PC, so that one is
 *    never kept for a second send. A photo, a file, shared text, a note or a
 *    message the phone itself answered is never kept.
 *  - Words this phone heard while the PC was off are never kept: the PC does
 *    not trust words the phone wrote down (`client_stt_allowed` stays false),
 *    and sending them later as typed words would pass them off as typed.
 *  - A message leaves the list as it is handed to the send. It goes back only
 *    when that send fails in a way that proves the PC never got it; any other
 *    failure holds the list, and nothing is sent again by itself.
 *  - With "send by themselves" on, the list goes when the link is back, one
 *    message at a time, each only after the one before got a real answer. A
 *    message kept for more than [MAX_AGE_MS] waits for the owner's tap instead,
 *    because a day-old "turn the heating on" may no longer be wanted.
 *  - Nothing from an Incognito chat is ever kept (the owner, 2026-12-22), and
 *    nothing is sent from this list while Incognito is on, so a kept message
 *    never joins that chat.
 *  - When the phone's model answered a kept message, its answer goes with it,
 *    tagged as shared (not the owner's words), for the PC to check.
 *  - It is kept in a private file on this phone, so closing the app does not
 *    lose it. Nothing is approved by sending it: the PC asks about anything
 *    risky with its usual card.
 */
class PcWaitList(
    private val store: PcWaitStore,
    private val now: () -> Long = System::currentTimeMillis,
) {
    @Serializable
    data class Item(
        val id: Long,
        val text: String,
        val provenance: String,
        val savedAt: Long,
        /** What the phone's model said, for the PC to check, or null. */
        val phoneAnswer: String? = null,
        /** Kept while a PC at another address was paired: it waits for a tap. */
        val otherPc: Boolean = false,
    )

    enum class Add { ADDED, EMPTY, FULL, TOO_LONG }

    enum class Hold { NONE, FAILED, UNSURE }

    data class State(val items: List<Item> = emptyList(), val hold: Hold = Hold.NONE)

    @Serializable
    private data class Saved(
        val next: Long = 1,
        val items: List<Item> = emptyList(),
        val hold: String = "NONE",
        /** Handed to a send that has not finished. Found again after a crash. */
        val inFlight: Item? = null,
        /** The address of the PC the list was kept for. */
        val pc: String? = null,
    )

    private val lock = Any()
    private var nextId: Long = 1
    private var inFlight: Item? = null
    private var pc: String? = null
    private val _state = MutableStateFlow(State())
    val state: StateFlow<State> = _state.asStateFlow()

    init {
        load()
    }

    /**
     * Reads the kept list from [store]. Called once more when the app's
     * storage becomes reachable; it never replaces messages already kept in
     * this run, and a damaged file starts an empty list rather than a crash.
     */
    fun load(): Unit = synchronized(lock) {
        val saved = runCatching { store.read()?.let { JSON.decodeFromString(Saved.serializer(), it) } }.getOrNull()
            ?: return
        if (_state.value.items.isNotEmpty() || inFlight != null) return
        pc = pc ?: saved.pc
        // A send the app did not live to finish: the PC may or may not have
        // it, so it comes back held and is never resent by itself.
        val cut = saved.inFlight
        val items = (listOfNotNull(cut) + saved.items).filter { it.text.isNotBlank() }.take(MAX_ITEMS + 1)
        nextId = maxOf(nextId, saved.next, (items.maxOfOrNull { it.id } ?: 0L) + 1)
        val hold = when {
            items.isEmpty() -> Hold.NONE
            cut != null -> Hold.UNSURE
            else -> Hold.entries.firstOrNull { it.name == saved.hold } ?: Hold.NONE
        }
        _state.value = State(items, hold)
    }

    /**
     * Says which PC is paired now. At another address nothing kept goes by
     * itself: it may be a different computer, and the owner's words stay on
     * the phone until they tap Send. The same address written another way is
     * the same PC.
     */
    fun bind(host: String): Unit = synchronized(lock) {
        if (host.isBlank()) return
        val old = pc
        if (old == host) return
        pc = host
        val s = _state.value
        val same = old == null || com.jarvis.client.data.PairingKey.sameDesktop(old, host)
        if (!same) inFlight = inFlight?.copy(otherPc = true)
        commit(if (same) s else s.copy(items = s.items.map { it.copy(otherPc = true) }))
    }

    fun add(text: String, provenance: String): Add = synchronized(lock) {
        val words = text.trim()
        val s = _state.value
        when {
            words.isEmpty() -> Add.EMPTY
            words.length > MAX_CHARS -> Add.TOO_LONG
            s.items.size >= MAX_ITEMS -> Add.FULL
            else -> {
                commit(s.copy(items = s.items + Item(nextId++, words, provenance, now())))
                Add.ADDED
            }
        }
    }

    /**
     * Moves the queued messages [eligible] picks onto this saved list, oldest
     * first. One leaves the queue only once it is saved, so a full list leaves
     * the rest where they are. Returns how many moved.
     */
    fun takeOver(queue: FollowUpQueue, eligible: (FollowUpQueue.Item) -> Boolean): Int {
        var moved = 0
        for (item in queue.state.value.items.filter(eligible)) {
            if (add(item.text, item.provenance) != Add.ADDED) break
            queue.remove(item.id)
            moved++
        }
        return moved
    }

    /** The phone model answered the newest kept copy of [text]: its words go with it. */
    fun noteAnswer(text: String, answer: String): Unit = synchronized(lock) {
        val s = _state.value
        val words = text.trim()
        val i = s.items.indexOfLast { it.text == words }
        if (i < 0 || answer.isBlank()) return
        val items = s.items.toMutableList()
        items[i] = items[i].copy(phoneAnswer = answer.trim().take(MAX_ANSWER_CHARS))
        commit(s.copy(items = items))
    }

    fun remove(id: Long): Item? = synchronized(lock) {
        val s = _state.value
        val hit = s.items.firstOrNull { it.id == id } ?: return null
        val left = s.items - hit
        commit(s.copy(items = left, hold = if (left.isEmpty()) Hold.NONE else s.hold))
        hit
    }

    fun clear() = synchronized(lock) {
        inFlight = null
        commit(State())
    }

    /** Kept for longer than [MAX_AGE_MS]: it waits for the owner's tap. */
    fun stale(item: Item): Boolean = isStale(item, now())

    /**
     * The next message to send by itself, taken off the list: null when
     * sending by itself is off, the list is held, nothing is for this PC, or
     * the first one that is is [stale] (order is kept, so nothing jumps past
     * it). It stays on disk until [sent], [putBack] or [keepUnsent].
     */
    fun takeNextAuto(auto: Boolean): Item? = synchronized(lock) {
        val s = _state.value
        if (!auto || s.hold != Hold.NONE) return null
        val first = s.items.firstOrNull { !it.otherPc } ?: return null
        if (stale(first)) return null
        inFlight = first
        commit(s.copy(items = s.items - first))
        first
    }

    /** The owner's "Send" on one message: it goes even if old, and clears a hold. */
    fun takeById(id: Long): Item? = synchronized(lock) {
        val s = _state.value
        val hit = s.items.firstOrNull { it.id == id } ?: return null
        val mine = hit.copy(otherPc = false)
        inFlight = mine
        commit(State(items = s.items - hit, hold = Hold.NONE))
        mine
    }

    /** The PC answered it: gone for good. */
    fun sent(item: Item): Unit = synchronized(lock) {
        if (inFlight?.id != item.id) return
        inFlight = null
        commit(_state.value)
    }

    /** The send proved the PC never got it: back at the front, as it was. */
    fun putBack(item: Item): Unit = synchronized(lock) { restore(item, _state.value.hold) }

    /**
     * The send failed and the PC may have it: back at the front and the list
     * held, so the words are not lost and nothing is sent twice by itself.
     */
    fun keepUnsent(item: Item, why: Hold): Unit = synchronized(lock) { restore(item, why) }

    /** Only the message still out comes back: one cleared by unpairing stays gone. */
    private fun restore(item: Item, hold: Hold) {
        val out = inFlight ?: return
        if (out.id != item.id) return
        inFlight = null
        val s = _state.value
        commit(State(items = listOf(out) + s.items, hold = hold))
    }

    fun hold(why: Hold) = synchronized(lock) {
        val s = _state.value
        commit(s.copy(hold = if (s.items.isEmpty()) Hold.NONE else why))
    }

    private fun commit(next: State) {
        _state.value = next
        val saved = Saved(nextId, next.items, next.hold.name, inFlight, pc)
        runCatching { store.write(JSON.encodeToString(Saved.serializer(), saved)) }
    }

    companion object {
        const val MAX_ITEMS = 20
        const val MAX_CHARS = 4000
        const val MAX_ANSWER_CHARS = 1500
        const val MAX_AGE_MS = 24L * 60 * 60 * 1000
        private val JSON = Json { ignoreUnknownKeys = true }

        /** Kept for longer than [MAX_AGE_MS] at [now]: it waits for the owner's tap. */
        fun isStale(item: Item, now: Long): Boolean = now - item.savedAt > MAX_AGE_MS
    }
}

/** Where the list is kept: one small private file on the phone. */
interface PcWaitStore {
    fun read(): String?
    fun write(text: String)
}

/** The decisions, pure so a JVM test holds them. */
object PcWaitRules {

    /**
     * Failure kinds ([com.jarvis.client.net.PlainErrors]) that prove the PC
     * never got the message. `connection_dropped` is left out on purpose: the
     * message may have arrived before the connection broke.
     */
    val SURELY_NOT_ARRIVED = setOf("pc_unreachable", "jarvis_not_running", "name_not_found", "device_offline")

    fun surelyNotArrived(kind: String?): Boolean = kind != null && kind in SURELY_NOT_ARRIVED

    /** Only words the owner typed or pasted wait; anything else is not resent as if typed. */
    fun keeps(provenance: String, hasPicture: Boolean, hasFile: Boolean, hasShared: Boolean): Boolean =
        !hasPicture && !hasFile && !hasShared &&
            (provenance == com.jarvis.client.net.Provenance.TYPED || provenance == com.jarvis.client.net.Provenance.PASTED ||
                provenance == com.jarvis.client.net.Provenance.SUGGESTION)

    /**
     * Whether a message lined up behind an answer belongs on the saved list
     * instead of the in-memory line (field test, 2027-01-02: one was lost when
     * the app closed while the phone's own model was still answering). With
     * the PC out of reach the line can never send, so it must not be the only
     * copy. Spoken words, Incognito and "Just this phone" stay where they are.
     */
    fun savesQueued(
        linkUp: Boolean,
        keepOn: Boolean,
        incognito: Boolean,
        phoneOnly: Boolean,
        spoken: Boolean,
        provenance: String,
    ): Boolean = !linkUp && keepOn && !incognito && !phoneOnly && !spoken &&
        keeps(provenance, hasPicture = false, hasFile = false, hasShared = false)

    /** Send may be pressed with the link down while the list is on, so a message can be kept. */
    fun sendsWithoutLink(linkUp: Boolean, keepOn: Boolean): Boolean = !linkUp && keepOn
}

/** Two switches in the Local AI preference file; no new storage. */
class PcWaitSettings(private val store: LocalAiFlagStore) {

    /** Keep messages for the PC while it is off. */
    var keep: Boolean
        get() = store.readBoolean(KEY_KEEP, DEFAULT_KEEP)
        set(value) {
            store.writeBoolean(KEY_KEEP, value)
            writes.value = writes.value + 1
        }

    /** Send them by themselves when the PC is back; off means they wait for a tap. */
    var auto: Boolean
        get() = store.readBoolean(KEY_AUTO, DEFAULT_AUTO)
        set(value) {
            store.writeBoolean(KEY_AUTO, value)
            writes.value = writes.value + 1
        }

    companion object {
        const val KEY_KEEP = "pc_wait"
        const val KEY_AUTO = "pc_wait_auto"

        /** On: the owner asked for it, and it does nothing while the PC answers. */
        const val DEFAULT_KEEP = true

        /** On: "sent when the PC is back" is the ask. */
        const val DEFAULT_AUTO = true

        private val writes = MutableStateFlow(0L)
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}

/** Every sentence this feature shows. Plain words, held still by `PcWaitTest`. */
object PcWaitWords {
    const val TITLE = "Waiting for your PC"
    const val LABEL = "Keep my messages while my PC is off"
    const val DETAIL =
        "When your PC can't be reached, a typed message is kept on this phone and listed on " +
            "Home. If the phone's model answered it, that answer goes too so your PC can check it. " +
            "Photos, files, timers and notes the phone did itself, and Incognito chats are not kept."
    const val AUTO_LABEL = "Send them by themselves when my PC is back"
    const val AUTO_DETAIL =
        "Off: they wait until you tap Send. A message kept for more than a day always waits " +
            "for your tap. The same switch covers reminders, notes and chats made on this phone."

    fun saved(auto: Boolean): String =
        if (auto) "Kept for your PC. It goes by itself when your PC is back." else "Kept for your PC. Tap Send when it is back."

    const val REMOVED = "Removed. It will not be sent to your PC."

    /** An answer with its "Kept for your PC" line taken off, once it is removed. */
    fun unkept(shown: String): String {
        for (line in listOf(saved(true), saved(false))) {
            if (shown == line) return REMOVED
            if (shown.endsWith("\n\n$line")) return shown.removeSuffix("\n\n$line")
        }
        return shown
    }

    const val FULL =
        "Your PC can't be reached, and 20 messages are already waiting for it, so this one was " +
            "not kept. Remove one, or send it again when your PC is back."
    const val TOO_LONG =
        "Your PC can't be reached, and this message is too long to keep on the phone. Send it " +
            "again when your PC is back."

    const val STALE = "Kept over a day ago, so it waits for your tap."
    const val OTHER_PC = "Kept for a PC at another address. Tap Send only if this is the same PC."
    const val KEPT_NOTE = "Kept on this phone until sent or removed."
    const val INCOGNITO = "Not kept for later: this is an Incognito chat."
    const val INCOGNITO_WAIT = "Kept messages wait while Incognito is on. End it to send them."
    const val INCOGNITO_NOTE = "This is an Incognito chat, so the note was not saved."

    /** Sent beside a kept message the phone's model answered, tagged as shared text. */
    fun check(phoneAnswer: String): String =
        "My phone's small model answered the message below while my PC was off. Check its answer " +
            "and say what was wrong, if anything. Its answer:\n" + phoneAnswer

    fun holdLine(hold: PcWaitList.Hold): String? = when (hold) {
        PcWaitList.Hold.NONE -> null
        PcWaitList.Hold.FAILED ->
            "Paused: your PC didn't answer the last one, so nothing more was sent. Tap Send on a message to go on."
        PcWaitList.Hold.UNSURE ->
            "Paused: the connection broke while sending, so I can't tell whether your PC got it. " +
                "It was not sent again. Tap Send on a message to go on."
    }
}
