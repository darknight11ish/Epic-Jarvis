package com.jarvis.client.story

import android.content.Context
import android.net.Uri
import android.provider.OpenableColumns
import com.jarvis.client.audio.Recorder
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Quiz
import com.jarvis.client.net.StoryDesk
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.OutputStream
import java.io.RandomAccessFile
import java.text.SimpleDateFormat
import java.util.Base64
import java.util.Date
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/** What the controller needs from the app: the PC, and the safety rule on a stale link. */
interface StoryWire {
    /** [body] null is a GET. */
    suspend fun call(path: String, body: String?): ApiResult<Quiz.Reply>

    /** Why nothing may be changed right now, or null. */
    fun blocked(): String?

    fun describe(error: ApiError): String
}

/**
 * Talking into a box: [box] is the screen's own name for the box, "" when nothing is being
 * said. [listening] false with a box set means the PC is turning the sound into words.
 */
data class Dictating(val box: String = "", val listening: Boolean = false, val level: Float = 0f)

/** Marks made while recording: how many, and whether a private stretch is open. */
data class Marking(val count: Int = 0, val keepingOut: Boolean = false)

data class Saved(val ok: Boolean, val said: String, val sha: String = "", val conflict: Boolean = false)

/**
 * Everything the Story desk screens do. Process-wide: a recording, a send or a page
 * being read carries on while screens come and go. Call [leave] when the desk closes.
 *
 * Every verb puts the PC's sentence in [message].
 */
class StoryController(
    context: Context,
    private val wire: StoryWire,
    private val scope: CoroutineScope,
    hidden: () -> Boolean,
) {
    private val app = context.applicationContext

    private val _desk = MutableStateFlow<StoryDesk.Desk?>(null)
    val desk: StateFlow<StoryDesk.Desk?> = _desk.asStateFlow()
    private val _offer = MutableStateFlow<StoryDesk.PresetOffer?>(null)

    /** The preset offer, kept until answered: the PC only sends it once in a while. */
    val presetOffer: StateFlow<StoryDesk.PresetOffer?> = _offer.asStateFlow()
    private val _person = MutableStateFlow<StoryDesk.Person?>(null)
    val person: StateFlow<StoryDesk.Person?> = _person.asStateFlow()
    private val _detail = MutableStateFlow<StoryDesk.RecordingDetail?>(null)

    /** The recording opened for listening, with its transcript lines. */
    val detail: StateFlow<StoryDesk.RecordingDetail?> = _detail.asStateFlow()
    private val _page = MutableStateFlow<StoryDesk.PageDoc?>(null)
    val page: StateFlow<StoryDesk.PageDoc?> = _page.asStateFlow()

    private val _busy = MutableStateFlow(false)
    val busy: StateFlow<Boolean> = _busy.asStateFlow()
    private var working = 0
    private val _message = MutableStateFlow("")
    val message: StateFlow<String> = _message.asStateFlow()

    private val recorder = StoryRecorder(app, scope, onTrouble = { tell(it) })
    val recording: StateFlow<Recording> = recorder.state

    private val _waiting = MutableStateFlow<List<WaitingRecording>>(emptyList())

    /** Recordings still on this phone, with the progress of any being sent. */
    val waiting: StateFlow<List<WaitingRecording>> = _waiting.asStateFlow()

    private val output = StoryOutput(app, hidden)
    private val player = StoryPlayer(scope, output) { person, rec, from -> audioPiece(person, rec, from) }
    val playing: StateFlow<Playing> = player.state
    private val reader = StoryReader(
        scope,
        output,
        say = { text, voice, manner -> sayBytes(text, voice, manner) },
        audio = { person, rec, from -> audioPiece(person, rec, from) },
    )
    val reading: StateFlow<Reading> = reader.state

    private val _dictating = MutableStateFlow(Dictating())
    val dictating: StateFlow<Dictating> = _dictating.asStateFlow()

    @Volatile private var dictateStop = false

    private var noticing: Job? = null
    private var cardWatch: Job? = null
    private val sends = ConcurrentHashMap<String, StoryDesk.SendState>()
    private val sendLock = Mutex()

    init {
        refreshWaiting()
    }

    fun clearMessage() {
        _message.value = ""
    }

    // ------------------------------------------------------------- basics ----

    private fun tell(said: String) {
        if (said.isNotEmpty()) _message.value = said
    }

    private fun count(by: Int) {
        synchronized(_busy) {
            working += by
            _busy.value = working > 0
        }
    }

    private suspend fun <T> busily(block: suspend () -> T): T {
        count(1)
        try {
            return block()
        } finally {
            count(-1)
        }
    }

    private suspend fun get(path: String): StoryDesk.Answer =
        when (val r = wire.call(path, null)) {
            is ApiResult.Ok -> {
                val body = r.value.body
                val ok = r.value.code in 200..299 && body != null
                val said = if (ok) {
                    ""
                } else {
                    StoryDesk.said(body).ifEmpty {
                        if (r.value.code == 404 || r.value.code == 501) StoryDesk.MISSING else StoryDesk.UNREADABLE
                    }
                }
                tell(said)
                StoryDesk.Answer(ok, said, body, r.value.code)
            }
            is ApiResult.Failed -> {
                val said = wire.describe(r.error)
                tell(said)
                StoryDesk.Answer(false, said)
            }
        }

    /** One POST. [hold] stops it on a stale link: everything that changes something on the PC. */
    private suspend fun post(body: String, hold: Boolean = true, loud: Boolean = true): StoryDesk.Answer {
        val refuse = if (hold) wire.blocked() else null
        val answer = if (refuse != null) {
            StoryDesk.Answer(false, refuse)
        } else {
            when (val r = wire.call(StoryDesk.PATH, body)) {
                is ApiResult.Ok -> StoryDesk.answer(r.value)
                is ApiResult.Failed -> StoryDesk.Answer(false, wire.describe(r.error))
            }
        }
        if (loud) tell(answer.said)
        return answer
    }

    /** A change to one person: send it, then read the person again. */
    private suspend fun change(personId: String, body: String, alsoDesk: Boolean = false): StoryDesk.Answer =
        busily {
            val a = post(body)
            if (a.ok) {
                if (_person.value?.id == personId) reload(personId)
                if (alsoDesk) loadDesk()
            }
            a
        }

    private suspend fun change(personId: String, verb: String, more: JsonObjectBuilder.() -> Unit) =
        change(personId, StoryDesk.body(verb, personId, more))

    /** A verb that only reads or thinks on the PC, so a stale link does not hold it. */
    private suspend fun <T> ask(body: String, read: (StoryDesk.Answer) -> T): T? = busily {
        val a = post(body, hold = false)
        if (a.ok) read(a) else null
    }

    // ------------------------------------------------------------ reading ----

    suspend fun loadDesk(): StoryDesk.Answer = busily {
        val a = get(StoryDesk.deskPath())
        if (a.ok) {
            StoryDesk.desk(a.body)?.let { d ->
                _desk.value = d
                d.presetOffer?.let { _offer.value = it }
            }
        } else if (a.code == 404 || a.code == 501) {
            _desk.value = StoryDesk.NO_DESK
        }
        refreshWaiting()
        a
    }

    /** Opens a person. Call [startNoticing] after, and [stopNoticing] when the profile closes. */
    suspend fun openPerson(personId: String): StoryDesk.Answer = busily {
        if (_person.value?.id != personId) {
            _person.value = null
            _detail.value = null
            _page.value = null
        }
        wanted = personId
        reload(personId)
    }

    @Volatile private var wanted = ""

    private suspend fun reload(personId: String): StoryDesk.Answer {
        val a = get(StoryDesk.personPath(personId))
        // An answer for a person no longer on screen is dropped.
        if (a.ok && wanted == personId) StoryDesk.person(a.body)?.let { _person.value = it }
        return a
    }

    suspend fun openRecording(personId: String, rec: String): StoryDesk.Answer = busily {
        val a = get(StoryDesk.recordingPath(personId, rec))
        if (a.ok) StoryDesk.recordingDetail(a.body)?.let { _detail.value = it }
        a
    }

    suspend fun openPage(personId: String, pageId: String): StoryDesk.Answer = busily {
        val a = get(StoryDesk.pagePath(personId, pageId))
        if (a.ok) StoryDesk.page(a.body)?.let { _page.value = it }
        a
    }

    fun closePage() {
        reader.stop()
        _page.value = null
    }

    fun closeRecording() {
        player.stop()
        _detail.value = null
    }

    /** A photo's bytes, put together from the PC's pieces, or null. */
    suspend fun picture(personId: String, fileId: String): ByteArray? {
        var from = 0L
        val all = ByteArrayOutputStream()
        while (true) {
            val a = get(StoryDesk.filePath(personId, fileId, from))
            val piece = if (a.ok) StoryDesk.filePiece(a.body) else null
            if (piece == null || piece.data.isEmpty()) return null
            all.write(piece.data)
            if (piece.next <= from || all.size() > PICTURE_MAX) return all.toByteArray()
            from = piece.next
        }
    }

    // ------------------------------------------------------ desk and people ----

    suspend fun setup(folder: Int): StoryDesk.Answer = busily {
        val a = post(StoryDesk.setupBody(folder))
        if (a.ok) loadDesk()
        a
    }

    /** The new person's id is `StoryDesk.madeId(answer.body, "person")`. */
    suspend fun addPerson(
        name: String, form: String? = null, share: String? = null, consent: String? = null, treeKind: String? = null,
    ): StoryDesk.Answer = busily {
        val a = post(StoryDesk.personAddBody(name, form, share, consent, treeKind))
        if (a.ok) loadDesk()
        a
    }

    /**
     * The one-step start: make the person, send their recordings, then ask (one card) to type
     * them up. Returns the new person's id, or "" when the person could not be made. It carries
     * on if the screen closes.
     */
    suspend fun startFromRecordings(name: String, consent: String, uris: List<Uri>): String =
        scope.async {
            val added = addPerson(name, consent = consent)
            val id = StoryDesk.madeId(added.body, "person")
            if (!added.ok || id.isEmpty()) {
                ""
            } else {
                openPerson(id)
                var all = true
                for (uri in uris) if (!addFile(id, uri, intoFiles = false).ok) all = false
                if (all) make(id, "transcribe")
                id
            }
        }.await()

    /** "Not sure": Atlas does not ask that again. */
    suspend fun skipQuestion(personId: String, questionId: String) =
        change(personId, "skip_question") { put("id", questionId) }

    suspend fun setPerson(
        personId: String, form: String? = null, share: String? = null, consent: String? = null,
        asked: String? = null, treeKind: String? = null,
    ) = change(personId, StoryDesk.personSetBody(personId, form, share, consent, asked, treeKind), alsoDesk = true)

    suspend fun setProfile(
        personId: String, called: String? = null, relation: String? = null, born: String? = null,
        place: String? = null, about: String? = null, photo: String? = null, goal: String? = null,
        notice: Boolean? = null,
    ) = change(
        personId,
        StoryDesk.profileBody(personId, called, relation, born, place, about, photo, goal, notice),
        alsoDesk = true,
    )

    /** Moves a mistaken page out of the story, or puts it back. Nothing is erased. */
    suspend fun setPageAside(personId: String, pageId: String, back: Boolean = false) = change(
        personId,
        StoryDesk.body("page_aside", personId) {
            put("page", pageId)
            if (back) put("back", true)
        },
        alsoDesk = true,
    )

    /** A new name (and folder) for someone. The answer's "person" is their new id. */
    suspend fun renamePerson(personId: String, name: String): StoryDesk.Answer = busily {
        refreshWaiting()
        // A recording still on this phone is addressed to the old name.
        if (_waiting.value.any { it.person == personId }) {
            val said = "Send or delete their recordings on this phone first, then change the name."
            _message.value = said
            return@busily StoryDesk.Answer(false, said)
        }
        val a = post(StoryDesk.body("person_rename", personId) { put("name", name) })
        if (a.ok) loadDesk()
        a
    }

    /** The one tap on the preset offer: "switch" raises the usual approval card on the PC. */
    suspend fun answerPresetOffer(act: String): StoryDesk.Answer = busily {
        _offer.value = null
        val a = post(StoryDesk.presetAnswerBody(act))
        if (a.said.isNotEmpty()) _message.value = a.said
        a
    }

    // ---------------------------------------------------- board and notes ----

    /** Adds ([id] null), changes or moves a card. [before] is the card it goes in front of. */
    suspend fun saveCard(
        personId: String, id: String? = null, text: String? = null, col: String? = null, tag: String? = null,
        by: String? = null, before: String? = null, file: String? = null, page: String? = null,
        rec: String? = null, at: Double? = null,
    ) = change(personId, StoryDesk.cardBody(personId, id, text, col, tag, by, before, file, page, rec, at))

    suspend fun removeCard(personId: String, id: String) =
        change(personId, StoryDesk.removeBody("card", personId, id))

    suspend fun addCare(personId: String, kind: String, words: String) = change(personId, "care") {
        put("kind", kind)
        put("words", words)
    }

    suspend fun removeCare(personId: String, id: String) =
        change(personId, StoryDesk.removeBody("care", personId, id))

    suspend fun saveNote(personId: String, words: String, id: String? = null, mine: Boolean? = null) =
        change(personId, "note") {
            put("words", words)
            if (id != null) put("id", id)
            if (mine != null) put("mine", mine)
        }

    suspend fun removeNote(personId: String, id: String) =
        change(personId, StoryDesk.removeBody("note", personId, id))

    suspend fun addSitting(personId: String, went: String, words: String = "") = change(personId, "sitting") {
        put("went", went)
        put("words", words)
    }

    suspend fun setFile(personId: String, fileId: String, about: String) = change(personId, "file_set") {
        put("file", fileId)
        put("about", about)
    }

    suspend fun putFileAside(personId: String, fileId: String) = change(personId, "file_set") {
        put("file", fileId)
        put("aside", true)
    }

    // ------------------------------------- typing out a handwritten page ----

    /** What the PC has for one photo's words, or null when it could not be asked. */
    suspend fun typed(personId: String, fileId: String): StoryDesk.Typed? {
        val a = get(StoryDesk.typedPath(personId, fileId))
        return if (a.ok) StoryDesk.typed(a.body) else null
    }

    /** Asks the PC to read the photo. It works in the background; ask [typed] how it went. */
    suspend fun typeOut(personId: String, fileId: String): StoryDesk.Answer = busily {
        post(StoryDesk.body("type_start", personId) { put("file", fileId) })
    }

    /** Saves the corrected words. [was] is the version they started from. */
    suspend fun saveTyped(personId: String, fileId: String, text: String, was: String): Saved = busily {
        val a = post(
            StoryDesk.body("typed_save", personId) {
                put("file", fileId)
                put("text", text)
                put("was", was)
            },
        )
        Saved(a.ok, a.said, StoryDesk.sha(a.body), a.code == 409)
    }

    // --------------------------------------------- recordings, on the PC ----

    suspend fun setRecording(personId: String, rec: String, title: String? = null, about: String? = null) =
        change(personId, "recording_set") {
            put("rec", rec)
            if (title != null) put("title", title)
            if (about != null) put("about", about)
        }

    suspend fun setRecordingAside(personId: String, rec: String, back: Boolean = false) = change(
        personId,
        StoryDesk.body("recording_aside", personId) {
            put("rec", rec)
            if (back) put("back", true)
        },
        alsoDesk = true,
    )

    suspend fun addMark(
        personId: String, rec: String, at: Double, words: String = "", keepOut: Boolean = false,
        until: Double? = null,
    ): StoryDesk.Answer {
        val a = change(personId, StoryDesk.markBody(personId, rec, at, words, keepOut, until))
        if (a.ok && _detail.value?.row?.id == rec) openRecording(personId, rec)
        return a
    }

    suspend fun removeMark(personId: String, id: String): StoryDesk.Answer {
        val a = change(personId, StoryDesk.removeBody("mark", personId, id))
        val open = _detail.value?.row?.id
        if (a.ok && open != null) openRecording(personId, open)
        return a
    }

    suspend fun addFact(
        personId: String, kind: String, words: String, other: String? = null, from: String? = null,
        rec: String? = null, at: Double? = null,
    ) = change(personId, StoryDesk.factBody(personId, kind, words, other, from, rec, at))

    suspend fun removeFact(personId: String, id: String) =
        change(personId, StoryDesk.removeBody("fact", personId, id))

    /** Corrects one transcript line. [was] is the line as it is now. */
    suspend fun fixLine(personId: String, rec: String, line: Int, was: String, words: String): StoryDesk.Answer {
        val a = change(personId, "fix_line") {
            put("rec", rec)
            put("line", line)
            put("was", was)
            put("words", words)
        }
        if (a.ok) openRecording(personId, rec)
        return a
    }

    /**
     * "transcribe", "clean", "names" or "book". The PC raises its own approval card;
     * the person is read again while it waits (`person.card`).
     */
    suspend fun make(personId: String, what: String, rec: String? = null, words: String? = null):
        StoryDesk.Answer = busily {
        val a = post(StoryDesk.makeBody(personId, what, rec, words))
        if (a.ok) watchCard(personId)
        a
    }

    private fun watchCard(personId: String) {
        cardWatch?.cancel()
        cardWatch = scope.launch {
            var more = true
            while (more) {
                delay(CARD_EVERY_MS)
                if (wanted != personId || !reload(personId).ok) return@launch
                val now = _person.value
                more = now?.card?.waiting == true ||
                    now?.recordings?.any { it.transcript == "waiting" || it.transcript == "working" } == true
            }
            tell(_person.value?.card?.said.orEmpty())
            val open = _detail.value?.row?.id
            if (open != null) openRecording(personId, open)
        }
    }

    // ----------------------------------------------- noticing and finishing ----

    /** Atlas picks things up from the next unread part of their transcripts, a few seconds apart. */
    fun startNoticing(personId: String) {
        noticing?.cancel()
        noticing = scope.launch {
            var more = true
            while (more) {
                if (wire.blocked() != null) return@launch
                val a = post(StoryDesk.body("notice", personId), loud = false)
                if (!a.ok) return@launch
                fun value(k: String) = (a.body?.get(k) as? JsonPrimitive)?.content
                if ((value("added")?.toIntOrNull() ?: 0) > 0 && wanted == personId) reload(personId)
                more = value("more") == "true"
                if (more) delay(NOTICE_EVERY_MS)
            }
        }
    }

    fun stopNoticing() {
        noticing?.cancel()
        noticing = null
    }

    suspend fun keepNoticed(personId: String, id: String) = change(personId, "notice") { put("keep", id) }

    suspend fun removeNoticed(personId: String, id: String) = change(personId, "notice") { put("remove", id) }

    suspend fun finalCheck(personId: String): StoryDesk.FinalCheck? =
        ask(StoryDesk.body("final_check", personId)) { StoryDesk.finalCheck(it.body) }

    suspend fun finish(personId: String, title: String? = null): StoryDesk.Answer = busily {
        post(StoryDesk.body("finish", personId) { if (title != null) put("title", title) })
    }

    /** A draft Word file on the PC. */
    suspend fun exportDraft(personId: String, title: String? = null): StoryDesk.Answer = busily {
        post(StoryDesk.body("export", personId) { if (title != null) put("title", title) })
    }

    // ------------------------------------------- the story tree, check-ins ----

    /**
     * Where this person's story is, one question and one small step. [every] sets how often
     * Atlas may ask ("off", "week", "two", "month"); [done] notes that you talked about it.
     * A plain look is never held by a stale link.
     */
    suspend fun checkIn(personId: String, every: String? = null, done: Boolean = false): StoryDesk.CheckIn? =
        busily {
            val writes = every != null || done
            val a = post(
                StoryDesk.body("checkin", personId) {
                    if (every != null) put("every", every)
                    if (done) put("done", true)
                },
                hold = writes,
            )
            if (a.ok && writes) {
                if (wanted == personId) reload(personId)
                loadDesk()
            }
            if (a.ok) StoryDesk.checkIn(a.body) else null
        }

    // --------------------------------------------------------- book cover ----

    /** Saves some answers (see [StoryDesk.COVER_KEYS]); a blank value clears one. */
    suspend fun saveCover(personId: String, answers: Map<String, String>) =
        change(personId, StoryDesk.coverBody(personId, answers))

    /** "Give me three ideas", made only from their answers. */
    suspend fun coverIdeas(personId: String): StoryDesk.CoverIdeas? =
        ask(StoryDesk.body("cover_ideas", personId)) { StoryDesk.coverIdeas(it.body) }

    /** The finished prompt. Atlas sends it nowhere; the screen only offers Copy. */
    suspend fun coverPrompt(personId: String): StoryDesk.CoverPrompt? =
        ask(StoryDesk.body("cover_prompt", personId)) { StoryDesk.coverPrompt(it.body) }

    // -------------------------------------------------------------- pages ----

    /** The new page's id is `StoryDesk.madeId(answer.body, "page")`. */
    suspend fun newPage(personId: String, title: String) = change(personId, "page_new") { put("title", title) }

    /** Saves what was typed. On [Saved.conflict] the screen keeps its words. */
    suspend fun savePage(personId: String, pageId: String, text: String, was: String): Saved = busily {
        val a = post(
            StoryDesk.body("page_save", personId) {
                put("page", pageId)
                put("text", text)
                put("was", was)
            },
        )
        val sha = StoryDesk.sha(a.body)
        if (a.ok) _page.update { p -> if (p?.id == pageId) p.copy(text = text, sha = sha) else p }
        Saved(a.ok, a.said, sha, a.code == 409)
    }

    suspend fun setPageState(personId: String, pageId: String, state: String): StoryDesk.Answer {
        val a = change(personId, "page_state") {
            put("page", pageId)
            put("state", state)
        }
        if (a.ok && _page.value?.id == pageId) openPage(personId, pageId)
        return a
    }

    suspend fun orderPages(personId: String, pages: List<String>) =
        change(personId, StoryDesk.pageOrderBody(personId, pages))

    /** [kind]: check, sources, read, outline or questions. [text] is what is on screen. */
    suspend fun feedback(
        personId: String, pageId: String, kind: String, text: String? = null, part: Int = 0, who: String? = null,
    ): StoryDesk.Feedback? = ask(
        StoryDesk.body("feedback", personId) {
            put("page", pageId)
            put("kind", kind)
            if (text != null) put("text", text)
            put("part", part)
            if (who != null) put("who", who)
        },
    ) { StoryDesk.feedback(it.body) }

    // ------------------------------------------------------- as a book ----

    /** The person a chat answer asked to see as a book, until the screen has opened it. */
    val askedBook = MutableStateFlow<String?>(null)

    suspend fun book(personId: String): StoryDesk.Book? = busily {
        val a = get(StoryDesk.bookPath(personId))
        if (a.ok) StoryDesk.book(a.body) else null
    }

    /** Has the PC save a new PDF beside their pages. Returns its file name. */
    suspend fun savePdf(personId: String): String? = busily {
        val a = post(StoryDesk.body("book_pdf", personId))
        if (a.ok) (a.body?.get("file") as? JsonPrimitive)?.contentOrNull else null
    }

    /** Copies that saved PDF to [out], on this phone, in pieces. */
    suspend fun copyPdf(personId: String, file: String, out: OutputStream): Boolean = busily {
        var from = 0L
        var done = false
        while (true) {
            val a = get(StoryDesk.bookPdfPath(personId, file, from))
            val piece = (if (a.ok) StoryDesk.filePiece(a.body) else null) ?: break
            val wrote = runCatching { withContext(Dispatchers.IO) { out.write(piece.data) } }.isSuccess
            if (!wrote || (piece.next != 0L && piece.next <= from)) break
            if (piece.next == 0L) {
                done = true
                break
            }
            from = piece.next
        }
        tell(if (done) "Saved a copy on this phone." else "The copy on this phone is not complete. The PC still has it.")
        done
    }

    // ------------------------------------------------------ family copies ----

    /** What is still needed before printing. Atlas orders nothing. */
    suspend fun publishCheck(personId: String): StoryDesk.Publish? =
        ask(StoryDesk.body("publish_check", personId)) { StoryDesk.publish(it.body) }

    /** Saves one choice or tick, then returns the check again. */
    suspend fun publishSet(personId: String, more: JsonObjectBuilder.() -> Unit): StoryDesk.Publish? {
        val a = busily { post(StoryDesk.body("publish_set", personId, more)) }
        return if (a.ok) publishCheck(personId) else null
    }

    // ------------------------------------------------- marks while recording ----

    private data class LiveMark(val at: Double, val until: Double?)

    private val spots = mutableListOf<LiveMark>()
    private var keptFrom: Double? = null
    private val _marking = MutableStateFlow(Marking())

    /** Marks made during the recording now running, for the recording screen. */
    val marking: StateFlow<Marking> = _marking.asStateFlow()

    /** "Mark this", or ([keepOut]) the start of a private stretch. Sent after the recording is saved. */
    fun markWhileRecording(keepOut: Boolean) {
        if (!recording.value.active) return
        val at = recording.value.elapsedMs / 1000.0
        if (keepOut) keptFrom = at else spots.add(LiveMark(at, null))
        _marking.value = Marking(spots.size, keptFrom != null)
        saveMarks(recorder.runningId)
    }

    fun endKeepOutWhileRecording() {
        val from = keptFrom ?: return
        spots.add(LiveMark(from, recording.value.elapsedMs / 1000.0))
        keptFrom = null
        _marking.value = Marking(spots.size, false)
        saveMarks(recorder.runningId)
    }

    private fun marksFile(id: String) = File(app.noBackupFilesDir, "story-recordings/$id.marks")

    /**
     * Writes the marks beside the recording [id] at once, so they survive the app dying. A private
     * stretch still open is written as lasting to the end (a day): if in doubt, it is kept out.
     */
    private fun saveMarks(id: String) {
        if (id.isEmpty()) return
        val lines = spots.map { "${it.at} ${it.until ?: ""}" } + listOfNotNull(keptFrom?.let { "$it 86400.0" })
        if (lines.isNotEmpty()) StoryFiles.replace(marksFile(id), lines.joinToString("\n"))
    }

    /** The recording [id] has stopped (null: thrown away): settle its marks and start afresh. */
    private fun keepMarks(id: String?) {
        // A private stretch still open is NOT ended here: the recorder has already
        // reset its clock, so saveMarks writes it as lasting to the end.
        if (id != null) saveMarks(id)
        spots.clear()
        keptFrom = null
        _marking.value = Marking()
    }

    private suspend fun sendMarks(personId: String, id: String, rec: String) {
        val file = marksFile(id)
        if (rec.isEmpty() || !file.exists()) return
        var all = true
        file.readLines().forEach { line ->
            val parts = line.split(" ")
            val at = parts[0].toDoubleOrNull() ?: return@forEach
            val until = parts.getOrNull(1)?.toDoubleOrNull()
            all = post(StoryDesk.markBody(personId, rec, at, "", until != null, until), loud = false).ok && all
        }
        if (all) file.delete() else tell("The recording is saved, but some marks were not. Mark them on Listen.")
    }

    // ----------------------------------------------------- help with asking ----

    /** A line worth keeping and one question at [at], or an answer to [question]. */
    suspend fun listenWith(personId: String, rec: String, at: Double, question: String? = null):
        StoryDesk.Listened? = ask(
        StoryDesk.body("listen", personId) {
            put("rec", rec)
            put("at", at)
            if (!question.isNullOrBlank()) put("question", question)
        },
    ) { StoryDesk.listened(it.body) }

    /** One sitting on one card; [minutes] is 20 or 45. */
    suspend fun plan(personId: String, minutes: Int): StoryDesk.Plan? =
        ask(StoryDesk.body("plan", personId) { put("minutes", minutes) }) { StoryDesk.plan(it.body) }

    suspend fun prepare(personId: String, topic: String, tender: Boolean = false): StoryDesk.Prepared? = ask(
        StoryDesk.body("prepare", personId) {
            put("topic", topic)
            put("tender", tender)
        },
    ) { StoryDesk.prepared(it.body) }

    /** Questions about the board, or about the picked [cards] only. */
    suspend fun spark(personId: String, cards: List<String> = emptyList()): StoryDesk.Sparked? =
        ask(StoryDesk.sparkBody(personId, cards)) { StoryDesk.sparked(it.body) }

    // ---------------------------------------------------- record and send ----

    fun hasMicPermission(): Boolean = Recorder(app).hasPermission()

    /**
     * Starts recording [personId]. Only after their "yes" is saved; the PC checks too.
     * Returns "" when recording, else the sentence to show (also in [message]).
     */
    fun startRecording(personId: String, title: String = ""): String {
        val open = _person.value?.takeIf { it.id == personId }
        val row = _desk.value?.people?.firstOrNull { it.id == personId }
        val name = open?.name ?: row?.name.orEmpty()
        val why = when {
            (open?.consent ?: row?.consent) != "yes" -> StoryDesk.NO_CONSENT
            !hasMicPermission() -> "Allow the microphone first, then press Record again."
            _dictating.value.box.isNotEmpty() -> "Finish talking into the box first."
            else -> {
                player.stop()
                reader.stop()
                recorder.start(personId, name, title)
            }
        }
        tell(why)
        return why
    }

    fun pauseRecording() = recorder.pause()

    fun resumeRecording() = recorder.resume()

    /** Stops, keeps it on this phone, and tries to send it. */
    fun stopRecording() {
        val done = recorder.stop()
        keepMarks(done.id)
        refreshWaiting()
        tell(done.said)
        // One that ended badly waits for the owner's Send now: the sentence above is
        // then not replaced by the send's own, and the phone keeps its copy meanwhile.
        if (done.id != null && !done.cut) send(done.id)
    }

    /** Stops and throws the recording away. */
    fun discardRecording() {
        val id = recorder.runningId
        recorder.stop(discard = true)
        if (id.isNotEmpty()) marksFile(id).delete()
        keepMarks(null)
        refreshWaiting()
    }

    fun refreshWaiting() {
        _waiting.update { old ->
            val was = old.associateBy { it.id }
            recorder.waiting().map { w ->
                was[w.id]?.let { w.copy(sending = it.sending, sentBytes = it.sentBytes) } ?: w
            }
        }
    }

    private fun sending(id: String, on: Boolean, sent: Long) {
        _waiting.update { list ->
            list.map { if (it.id == id) it.copy(sending = on, sentBytes = sent) else it }
        }
    }

    /** The owner's Delete: the recording on this phone goes, for good. Ask "are you sure?" first. */
    fun discardWaiting(id: String) {
        if (_waiting.value.any { it.id == id && it.sending }) return
        sends.remove(id)
        recorder.delete(id)
        marksFile(id).delete()
        refreshWaiting()
    }

    /** Sends one waiting recording. It stays on the phone until the PC says it is saved. */
    fun send(id: String) {
        if (_waiting.value.any { it.id == id && it.sending }) return
        sending(id, true, 0)
        scope.launch(Dispatchers.IO) {
            var saved = ""
            sendLock.withLock {
                val item = _waiting.value.firstOrNull { it.id == id } ?: return@withLock
                val refuse = wire.blocked()
                if (refuse != null) {
                    tell("$refuse The recording is kept on this phone.")
                    return@withLock
                }
                val stamp = SimpleDateFormat("yyyy-MM-dd HH-mm", Locale.US).format(Date(item.at))
                val sent = upload(
                    item.person, "Recording $stamp.${recorder.sound(id).extension}", recorder.sound(id), item.title,
                    recorded = true, intoFiles = false,
                    state = sends.getOrPut(id) { StoryDesk.SendState() },
                ) { sending(id, true, it) }
                tell(sent.said)
                if (sent.ok) {
                    sends.remove(id)
                    sendMarks(item.person, id, StoryDesk.madeId(sent.body, "rec"))
                    recorder.delete(id)
                    saved = item.person
                }
            }
            sending(id, false, 0)
            refreshWaiting()
            if (saved.isNotEmpty() && wanted == saved) reload(saved)
        }
    }

    private suspend fun upload(
        personId: String, name: String, file: File, title: String, recorded: Boolean, intoFiles: Boolean,
        state: StoryDesk.SendState, onSent: (Long) -> Unit = {},
    ): StoryDesk.Sent = try {
        RandomAccessFile(file, "r").use { raf ->
            StoryDesk.send(
                startBody = StoryDesk.uploadStartBody(personId, name, raf.length(), title, recorded, intoFiles),
                total = raf.length(),
                source = { start, length ->
                    ByteArray(length).also {
                        raf.seek(start)
                        raf.readFully(it)
                    }
                },
                state = state,
                post = { body -> (wire.call(StoryDesk.PATH, body) as? ApiResult.Ok)?.value },
                pause = { delay(it) },
                onSent = onSent,
            )
        }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        StoryDesk.Sent(false, "The file on this phone could not be read.")
    }

    /**
     * Sends a file picked on this phone: a recording, or ([intoFiles]) a photo, paper or a
     * finished cover picture. It carries on if the screen closes.
     */
    suspend fun addFile(personId: String, uri: Uri, intoFiles: Boolean, title: String = ""): StoryDesk.Answer =
        busily {
            val refuse = wire.blocked()
            if (refuse != null) {
                tell(refuse)
                StoryDesk.Answer(false, refuse)
            } else {
                scope.async(Dispatchers.IO) { copyAndSend(personId, uri, intoFiles, title) }.await()
            }
        }

    private suspend fun copyAndSend(personId: String, uri: Uri, intoFiles: Boolean, title: String):
        StoryDesk.Answer {
        val copy = File.createTempFile("story-add-", ".tmp", app.cacheDir)
        try {
            // null: it could not be read or kept; false: it is over what the PC takes.
            val fitted = runCatching {
                app.contentResolver.openInputStream(uri)!!.use { input ->
                    copy.outputStream().use { StoryDesk.copyUpTo(input, it) }
                }
            }.getOrNull()
            val sent = if (fitted == null) {
                StoryDesk.Sent(false, StoryDesk.NOT_COPIED)
            } else if (!fitted) {
                StoryDesk.Sent(false, StoryDesk.TOO_BIG)
            } else {
                upload(
                    personId, nameOf(uri), copy, title, recorded = false, intoFiles = intoFiles,
                    state = StoryDesk.SendState(),
                )
            }
            tell(sent.said)
            if (sent.ok && wanted == personId) reload(personId)
            return StoryDesk.Answer(sent.ok, sent.said, sent.body)
        } finally {
            copy.delete()
        }
    }

    private fun nameOf(uri: Uri): String = runCatching {
        app.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
            if (it.moveToFirst()) it.getString(0) else null
        }
    }.getOrNull() ?: uri.lastPathSegment?.substringAfterLast('/') ?: "file"

    // ------------------------------------------------------- listening back ----

    private suspend fun audioPiece(personId: String, rec: String, from: Double): StoryDesk.AudioPiece? {
        val a = get(StoryDesk.audioPath(personId, rec, from))
        return if (a.ok) StoryDesk.audioPiece(a.body) else null
    }

    fun play(personId: String, rec: String, fromS: Double = 0.0, untilS: Double? = null) {
        if (recording.value.active) {
            tell("Stop the recording first.")
            return
        }
        reader.stop()
        val length = _detail.value?.row?.takeIf { it.id == rec }?.seconds
            ?: _person.value?.recordings?.firstOrNull { it.id == rec }?.seconds ?: 0.0
        player.play(personId, rec, fromS, length, untilS)
    }

    fun pausePlaying() = player.pause()

    fun resumePlaying() = player.resume()

    fun seek(toS: Double) = player.seek(toS)

    fun setSpeed(speed: Float) = player.setSpeed(speed)

    fun stopPlaying() = player.stop()

    // ---------------------------------------------------------- read aloud ----

    private suspend fun sayBytes(text: String, voice: String, manner: String): ByteArray? {
        val a = post(
            StoryDesk.body("say") {
                put("text", text)
                put("voice", voice)
                put("manner", manner)
            },
            hold = false,
        )
        return if (a.ok) StoryDesk.sound(a.body).takeIf { it.isNotEmpty() } else null
    }

    /** Reads a page aloud. [text] is what is on screen; [real] plays their own recorded quotes. */
    suspend fun readAloud(
        personId: String, pageId: String, text: String? = null, manner: String = "story", voice: String = "same",
        real: Boolean = true,
    ): StoryDesk.Answer {
        if (recording.value.active) {
            val said = "Stop the recording first."
            tell(said)
            return StoryDesk.Answer(false, said)
        }
        player.stop()
        reader.stop()
        val a = busily {
            post(
                StoryDesk.body("aloud", personId) {
                    put("page", pageId)
                    if (text != null) put("text", text)
                    put("manner", manner)
                    put("real", real)
                },
                hold = false,
            )
        }
        if (a.ok) reader.read(personId, StoryDesk.pieces(a.body), voice, manner)
        return a
    }

    fun pauseReading() = reader.pause()

    fun resumeReading() = reader.resume()

    fun stopReading() = reader.stop()

    // ------------------------------------------------------ talking it in ----

    /**
     * Listens until [endDictation] (75 seconds at most), sends the sound to the PC and
     * returns the words for [box], or "" (the reason is in [message]). Never a command.
     */
    suspend fun dictate(box: String): String {
        if (_dictating.value.box.isNotEmpty()) return ""
        if (recording.value.active) {
            tell("Stop the recording first.")
            return ""
        }
        player.stop()
        reader.stop()
        dictateStop = false
        _dictating.value = Dictating(box, listening = true)
        try {
            val got = Recorder(app).record(
                maxSeconds = StoryDesk.DICTATE_SECONDS,
                onLevel = { level -> _dictating.update { it.copy(level = level) } },
                stopWhen = { dictateStop },
            )
            val wav = when (got) {
                is Recorder.Result.Captured -> got.wav
                is Recorder.Result.Refused -> {
                    val why = got.why
                    tell(
                        when (why) {
                            Recorder.Failure.NoPermission -> "Allow the microphone first."
                            Recorder.Failure.TooShort -> "That was too short. Press, say it, then press again."
                            is Recorder.Failure.MicBusy -> why.why
                            Recorder.Failure.Unavailable, is Recorder.Failure.Failed ->
                                "This phone could not use the microphone."
                        },
                    )
                    return ""
                }
            }
            if (!StoryDesk.dictationFits(wav.size)) {
                tell("That was too long. Say it in shorter pieces.")
                return ""
            }
            _dictating.value = Dictating(box, listening = false)
            val a = post(
                StoryDesk.body("dictate") { put("wav", Base64.getEncoder().encodeToString(wav)) },
                hold = false,
            )
            return if (a.ok) StoryDesk.dictated(a.body) else ""
        } finally {
            _dictating.value = Dictating()
        }
    }

    fun endDictation() {
        dictateStop = true
    }

    // ------------------------------------------------------------- closing ----

    /** The desk closed: go quiet. A recording and a send carry on. */
    fun leave() {
        endDictation()
        stopNoticing()
        cardWatch?.cancel()
        player.stop()
        reader.stop()
    }

    /** Also forgets what was on screen, for an app lock or "Family is here". */
    fun forget() {
        leave()
        wanted = ""
        _person.value = null
        _detail.value = null
        _page.value = null
        _message.value = ""
    }

    private companion object {
        const val CARD_EVERY_MS = 3000L
        const val NOTICE_EVERY_MS = 5000L
        const val PICTURE_MAX = 64 * 1024 * 1024
    }
}
