package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import java.io.InputStream
import java.security.MessageDigest
import java.util.Base64
import java.util.Locale

/**
 * ANY file (2026-11-13) - or a Notion export `.zip` - sent from the phone INTO a
 * folder Jarvis already looks in, in three steps (the owner's ask of 2026-11-05;
 * the design is `.dsh-scratch/DOC-INTAKE-DESIGN-2026-11-05/DESIGN.md`,
 * section C0; the PC's half is `backend/jarvis_upload.py`, built by its own
 * lane). A document, a photo, an archive, a program or a file with no extension
 * all take the same road: the bytes cross, the PC stores them as a plain file,
 * and nothing on this path runs, opens, parses, indexes or models them.
 *
 * A PHOTO ON THIS PATH IS NOT THE CHAT PICTURE PATH. The Settings row sends
 * the bytes exactly as they are, the PC writes them into `From my phone`, and
 * nothing reads them, converts them or shows them to a model. The chat
 * "Attach a file" row is unchanged: a picture picked there still goes to
 * [ChatPicture] ([AttachFile.goesToPicture]), with vision and the secret
 * cleaner. The two doors share a destination list and nothing else.
 *
 * WHY THIS FILE EXISTS AT ALL. The 2026-10-29 record said "an upload endpoint,
 * a resumable or chunked transfer ... not built, now or later"; the owner
 * asked for one on 2026-11-05, so the record is reversed for exactly those
 * words and the `decisions.d/` fragment belongs to the PC's lane. The phone's
 * job is the transport: read the file the owner picked, split it into 1 MiB
 * chunks, post them one at a time, and say in plain words what happened.
 *
 * THE THREE CALLS, and what the PC does with them:
 *  - `POST /api/upload/begin` - the name, size, type, the listed folder to go
 *    into and the purpose. For a document this is where the PC raises its ONE
 *    approval card, before a byte is written; a 202 with `waiting: true` means
 *    "nothing will move until the owner says yes".
 *  - `POST /api/upload/chunk` - one 1 MiB slice as base64. While the card is
 *    waiting the answer is 409 `{"waiting": true}`, so the phone pauses and
 *    tries the SAME slice again; it never skips ahead.
 *  - `POST /api/upload/finish` - the id alone. Only here does a document
 *    become a real file in `<the chosen folder>\From my phone\`, measured from
 *    the bytes that actually arrived.
 *
 * WHY 1 MiB. It keeps every request at about 1.4 MB of base64 + JSON, a third
 * of the PC's 4 MiB body ceiling (`AttachFile.BACKEND_MAX_BODY`), and it is
 * the same chunk size the PC's own history importer uses. The number is not
 * new to the project. 2 GiB is 2,048 such requests - the same loop and the same
 * per-request size that already carry a 4 GiB Notion export.
 *
 * TWO CAPS, AND ONE NUMBER EACH. Files of ANY type go up to 2 GiB (raised from
 * 50 MB on 2026-11-13, the owner's "reasonably large size"): the PC stores the
 * bytes as a plain file, so the ceiling is no longer tied to the reader's own
 * 50 MiB (`jarvis_documents.MAX_DOC_BYTES`), which still applies when the owner
 * asks Jarvis to READ a landed document. A Notion export goes up to 4 GB
 * (raised from 250 MB on 2026-11-09, when the owner chose to send the same
 * export the PC imports). The Notion one is the RAW ZIP BYTES that cross his
 * private network, not the PC's unpacked ceiling - that ceiling is 4 GB too, but
 * it answers a different question (what the archive expands to) and it is
 * checked on the PC. Both are checked here before a byte leaves the phone, and
 * again by the PC.
 *
 * HONEST DEGRADATION. A PC without these routes answers 404 (an older backend,
 * or the upload module missing). Then the answer is [notHere] and NOTHING is
 * sent: [send] asks the PC first and only opens the file after `begin` said
 * yes. That is `net/Handsfree.kt`'s NOT_HERE shape, for the same reason - a
 * state with its own words instead of a feature that looks broken.
 *
 * NOTHING IS KEPT ON THE PHONE. The bytes are read from the provider straight
 * into the chunk being sent, and dropped. They are never written to this app's
 * storage, never in a Bundle, never logged, never in a preference - the same
 * promise [AttachFile] makes, restated for the durable path.
 *
 * PURE KOTLIN, no Android types: [measure], [send] and the four wire bodies
 * are plain functions over an [InputStream], so `UploadTest` runs the whole
 * state machine - chunk boundaries, the retry on 409, every refusal, and the
 * 404 that sends nothing - on a plain JVM.
 */
object Upload {

    /** The PC's three routes (DESIGN.md C0.1). */
    const val BEGIN_PATH = "/api/upload/begin"
    const val CHUNK_PATH = "/api/upload/chunk"
    const val FINISH_PATH = "/api/upload/finish"

    /** Raw bytes per chunk: the PC's own number, and a third of its body cap. */
    const val CHUNK_BYTES = 1_048_576

    /** Most raw bytes one file may carry - the PC's `MAX_FILE_BYTES`, any type. */
    const val DOCUMENT_MAX = 2L * 1024 * 1024 * 1024

    /** Most raw bytes one Notion export may carry, as it is sent - the owner's 4 GB (was 250 MB; raised 2026-11-09). */
    const val NOTION_MAX = 4L * 1024 * 1024 * 1024

    /** What the phone is sending. The PC reads this word, and nothing about it is a path. */
    enum class Purpose(val wire: String) {
        DOCUMENT("document"),
        NOTION("notion"),
    }

    // ------------------------------------------------------------- words ---

    /** The Folders screen's own action, under the list (DESIGN.md C0.5). */
    const val TITLE = "Send a file from your phone"

    /** The sentence under the action, and the promise behind it. */
    val DETAIL: String = "Pick one or more files and they go into a folder Jarvis may look in, into " +
        "a new folder called From my phone. Each is saved as a plain file: never run, never " +
        "opened, never added to the search index, and never shown to a model on this path. " +
        "Files up to ${capWords(Purpose.DOCUMENT)} can be sent, and your PC asks you once per file " +
        "before anything lands."

    /** A PC without the upload routes: its own state, in its own words. */
    const val NOT_HERE = "Sending a file from your phone is not available on this PC yet."

    /** The same fact for the Notion door. */
    const val NOT_HERE_NOTION =
        "Bringing in a Notion export from your phone is not available on this PC yet."

    /** The PC is holding the transfer for its ONE approval card. */
    const val WAITING = "Waiting for your yes on the PC - approve the card there and the file will follow."

    /** Everything arrived, and the PC now wants its yes before it writes the file. */
    const val SENT_WAITING = "Sent to your PC - approve the card on your PC."

    /** The card was answered no; nothing was written. */
    const val DENIED = "You said no on the PC, so nothing was saved."

    /** The upload timed out on the PC; nothing was written. */
    const val EXPIRED = "That upload timed out on the PC, so nothing was saved. Pick it again to retry."

    /** The file was empty. */
    const val EMPTY = "That file is empty, so there is nothing to send."

    /** The provider could not give the bytes at all. */
    const val UNREADABLE = "That file could not be read."

    /** The file changed size between reading it and sending it. */
    const val CHANGED = "The file changed while it was being sent. Nothing was saved - try again."

    /** Nothing was sent because the PC answered something this app does not understand. */
    const val STOPPED = "The transfer stopped before the PC had the whole file. Nothing was saved."

    /** The chip while a dropped send waits to carry on (the PC's own switch, off by default). */
    fun reconnectingLine(name: String): String =
        "Lost the connection to your PC - waiting to carry on with $name."

    /** How many times in a row a dropped send tries to carry on before it gives up. */
    const val DROP_RETRIES = 6

    /** The pause before try [attempt] (1-based): 2, 4, 8, 16, 32 and 60 seconds. */
    fun dropPauseMs(attempt: Int): Long =
        minOf(60_000L, 2_000L shl (attempt.coerceIn(1, 6) - 1))

    /**
     * The PC could not be reached at all - thrown by a caller's `begin`,
     * `chunk` or `finish`, and the one failure [send] may carry on from.
     */
    class Dropped(val said: String) : Exception(said)

    /** The PC refused without a sentence of its own. */
    const val REFUSED = "Your PC did not take that file, and did not say why."

    /** A Notion pick that is not a `.zip`. */
    const val WRONG_ZIP = "That is not a .zip. In Notion, choose Settings, Export all workspace " +
        "content, as Markdown & CSV, and pick the .zip it makes."

    /** Why a file is refused for its size: the number, the cap, and the one alternative. */
    fun tooBig(bytes: Long, purpose: Purpose): String =
        "That file is ${AttachFile.sizeWords(bytes)}. " +
            (if (purpose == Purpose.NOTION) "Notion exports" else "Files") +
            " up to ${capWords(purpose)} can be sent from your phone."

    /** The same refusal when the size is not knowable - "bigger than" is then the honest word. */
    fun overCap(purpose: Purpose): String =
        "That file is bigger than ${capWords(purpose)}. " +
            (if (purpose == Purpose.NOTION) "Notion exports" else "Files") +
            " up to ${capWords(purpose)} can be sent from your phone."

    /**
     * The cap in the owner's own words, DERIVED from the one constant - never a
     * second, typed copy of it. A whole number of gigabytes is said as "2 GB"
     * (the PC's `MAX_FILE_BYTES`, pinned by `UploadTest`), so the phone's
     * pre-check, its refusal sentence and the PC's card/sentence agree.
     */
    fun capWords(purpose: Purpose): String {
        val cap = cap(purpose)
        val gib = 1024L * 1024 * 1024
        if (cap >= gib && cap % gib == 0L) return "${cap / gib} GB"
        val mib = 1024L * 1024
        if (cap >= mib && cap % mib == 0L) return "${cap / mib} MB"
        return AttachFile.sizeWords(cap)
    }

    /** The one cap for a purpose. */
    fun cap(purpose: Purpose): Long =
        if (purpose == Purpose.NOTION) NOTION_MAX else DOCUMENT_MAX

    /** What the phone says when the folder list on the PC is empty: the PC's own line. */
    const val NO_FOLDERS = "Folders are added on the PC: Settings, Folders Jarvis may look in."

    /** The line under a disabled button on a stale or missing link (rule 4). */
    const val OFFLINE = "Not connected to the desktop, so nothing can be sent until the link is back."

    /** The progress chip: real chunks sent, never a timer. */
    fun progress(name: String, sent: Int, total: Int): String =
        "Sending $name - $sent of $total"

    /**
     * The chip while the file is still being measured (its size and SHA-256
     * known). A 2 GiB file is read once before a single byte is sent, so the
     * chip says how much of it has been read - a still sentence on a big file
     * looks frozen even when it is working.
     */
    fun preparing(name: String, read: Long = 0L): String =
        if (read <= 0L) {
            "Getting $name ready…"
        } else {
            "Getting $name ready… ${AttachFile.sizeWords(read)} read"
        }

    /** The waiting chip. */
    fun waitingLine(name: String): String = "Waiting for your yes on the PC - $name is not sent yet."

    /**
     * What the screen says after the whole transfer. [said] is the PC's own
     * sentence whenever it sent one, shown verbatim; otherwise the sentence is
     * built from the folder the PC named.
     */
    fun savedText(name: String, folder: String, said: String): String {
        val pc = said.trim()
        if (pc.isNotEmpty()) return pc
        val where = if (folder.isBlank()) "your PC" else "\"$folder\""
        return "Saved in $where. Ask Jarvis about it whenever you like."
    }

    /** The outcome of a whole send, as one plain sentence. */
    fun outcomeText(outcome: Outcome): String = when (outcome) {
        is Outcome.Saved -> savedText(outcome.name, outcome.folder, outcome.said)
        is Outcome.Waiting -> SENT_WAITING
        is Outcome.Refused -> outcome.why
        Outcome.NotHere -> NOT_HERE
        is Outcome.Uploaded -> outcome.said.ifBlank { "Your PC has the file." }
    }

    // ---------------------------------------------- several files at once ---

    /**
     * One picked file waiting its turn in a batch - the owner's ask of
     * 2026-11-23 ("I should be able to send as many files of different kinds as
     * I want to my PC"): the name and type the PC is told, and the way to read
     * the bytes when its turn comes. No bytes are held here.
     */
    class Queued(val name: String, val mime: String?, val open: () -> InputStream?)

    /** What a batch did, file by file, in the order the owner picked them. */
    data class Batch(
        val outcomes: List<Outcome>,
        /** How many the PC saved (or staged, for a Notion export). */
        val saved: Int,
        /** The sentence that stopped the batch early, or null when every file was tried. */
        val stopped: String?,
        /** How many files the owner picked for this batch. */
        val picked: Int,
    ) {
        /** Every file the batch was asked to send. */
        val total: Int get() = picked
    }

    /**
     * Send [files] one after another, each with its own `begin`/`chunk`/`finish`
     * and its own card on the PC. The batch never multiplexes two transfers, so
     * every file keeps the single-file promise: the PC is asked first, and a
     * file whose `begin` was refused is never opened.
     *
     * [onEach] runs before a file starts, so the screen can say "file 2 of 5".
     * A file the PC saved does not stop the batch; a card nobody answered
     * ([Outcome.Waiting]) or a PC without the routes ([Outcome.NotHere]) does -
     * see [stopReason].
     */
    suspend fun sendMany(
        files: List<Queued>,
        upload: suspend (Queued) -> Outcome,
        onEach: (index: Int, file: Queued) -> Unit = { _, _ -> },
    ): Batch {
        val outcomes = ArrayList<Outcome>(files.size)
        var saved = 0
        var stopped: String? = null
        for ((i, file) in files.withIndex()) {
            onEach(i, file)
            val outcome = upload(file)
            outcomes.add(outcome)
            if (outcome is Outcome.Saved || outcome is Outcome.Uploaded) saved += 1
            val why = stopReason(outcome)
            if (why != null) {
                stopped = why
                break
            }
        }
        return Batch(outcomes, saved, stopped, files.size)
    }

    /**
     * Why the batch must stop after [outcome], or null when the next file may
     * go. A refusal is that ONE file's own ("you said no", "too big", "that
     * file changed"): the rest are separate files, each with its own card. A
     * card nobody answered, or a PC without the upload routes, stops the batch
     * instead of raising card after card (or failing the same way every time).
     */
    fun stopReason(outcome: Outcome): String? = when (outcome) {
        is Outcome.Saved, is Outcome.Uploaded, is Outcome.Refused -> null
        is Outcome.Waiting -> outcome.said.ifBlank { SENT_WAITING }
        Outcome.NotHere -> NOT_HERE
    }

    /** "name (file 2 of 5)" for the progress chip, or just the name for one file. */
    fun batchName(index: Int, count: Int, name: String): String =
        if (count <= 1) name else "$name (file $index of $count)"

    /**
     * What the screen says after a batch. ONE file keeps the single-file
     * sentence it always had ([outcomeText]). Several say how many arrived
     * first, then - when some did not - the one reason that explains the rest:
     * the card still waiting, the first pick refused before a byte was read
     * ([skipped] files, [firstSkip] the first reason, the same cap refusal a
     * single pick gives), or the first file the PC itself refused.
     */
    fun batchSaid(batch: Batch, skipped: Int = 0, firstSkip: String? = null): String {
        val total = batch.picked + skipped
        if (total == 1 && batch.picked == 1) return outcomeText(batch.outcomes[0])
        val waiting = batch.outcomes.lastOrNull() as? Outcome.Waiting
        if (batch.saved == total) return "Sent $total files to your PC."
        if (waiting != null) {
            // The bytes crossed; only the PC's yes is missing, so "nothing was
            // sent" would be false (that file IS waiting on the PC).
            val said = waiting.said.ifBlank { SENT_WAITING }
            return if (batch.saved == 0) {
                "Nothing is saved yet. $said The rest stay on your phone."
            } else {
                "Sent ${batch.saved} of $total files to your PC. $said The rest stay on your phone."
            }
        }
        val reason = batch.stopped
            ?: firstSkip
            ?: batch.outcomes.filterIsInstance<Outcome.Refused>().firstOrNull()?.why
        return if (batch.saved == 0) {
            "Nothing was sent. ${reason ?: NOT_HERE}"
        } else {
            "Sent ${batch.saved} of $total files to your PC. ${reason ?: ""} " +
                "The rest stay on your phone."
        }
    }

    /** Whether an error means "this PC has no upload routes at all". */
    fun missing(error: ApiError): Boolean = Folders.missing(error)

    // --------------------------------------------------------- wire bodies ---

    /** What one file is, before a byte is sent. */
    class Meta(
        /** The name shown to the owner and sent to the PC - never a path. */
        val name: String,
        /** Our own type for the extension, not whatever the provider claimed. */
        val mime: String,
        /** The size measured from the bytes, not the provider's claim. */
        val size: Long,
        /** SHA-256 of the whole file, lowercase hex. */
        val sha256: String,
        val purpose: Purpose,
    )

    /**
     * `POST /api/upload/begin`'s body, exactly: `name`, `size`, `mime`,
     * `sha256`, `purpose`, and `into` for a document. A document also sends
     * `resume`, and a send that dropped sends `resume_only`.
     *
     * `into` is the chosen listed folder's path, EXACTLY as `GET /api/folders`
     * returned it - it is validated on the PC by equality against that list,
     * so the phone can only use a grant the owner already gave. A Notion
     * export sends no `into`: its destination is a vault, chosen after the
     * zip is on the PC.
     *
     * `sha256` is not in DESIGN.md's begin body. It is additive - the PC can
     * ignore a key it does not read - and it is what lets the PC prove the
     * bytes it assembled are the file the phone read before it moves anything
     * into place.
     *
     * `resume` asks the PC to carry on if it still holds part of this very
     * file; `resume_only` also forbids starting a new transfer, so a dropped
     * send can never raise a second approval card. Both do nothing while the
     * PC's switch is off, and an older PC ignores them.
     */
    fun beginBody(meta: Meta, into: String?, resumeOnly: Boolean = false): String = buildJsonObject {
        put("name", meta.name)
        put("size", meta.size)
        put("mime", meta.mime)
        put("sha256", meta.sha256)
        put("purpose", meta.purpose.wire)
        into?.takeIf { it.isNotBlank() }?.let { put("into", it) }
        if (meta.purpose == Purpose.DOCUMENT) {
            put("resume", true)
            if (resumeOnly) put("resume_only", true)
        }
    }.toString()

    /** `POST /api/upload/chunk`'s body: `id`, `index`, and the slice as base64. */
    fun chunkBody(id: String, index: Int, data: ByteArray): String = buildJsonObject {
        put("id", id)
        put("index", index)
        put("data", Base64.getEncoder().encodeToString(data))
    }.toString()

    /** `POST /api/upload/finish`'s body: the id alone. */
    fun finishBody(id: String): String = buildJsonObject { put("id", id) }.toString()

    /** The base64 the wire carries, for a test or a caller that holds the bytes. */
    fun base64(data: ByteArray): String = Base64.getEncoder().encodeToString(data)

    // ------------------------------------------------------------- chunking ---

    /**
     * How many chunks a file of [size] bytes makes at [chunkBytes] each. The
     * size the PC answers in `begin` is honoured ([chunkBytes] defaults to its
     * own number), because a PC that wants smaller slices would refuse a 1 MiB
     * one with a 413.
     */
    fun chunks(size: Long, chunkBytes: Int = CHUNK_BYTES): Int {
        val step = chunkBytes.coerceIn(1, CHUNK_BYTES).toLong()
        return if (size <= 0L) 0 else ((size + step - 1) / step).toInt()
    }

    /** The raw length of chunk [index], for a file of [size] bytes. */
    fun chunkLength(size: Long, index: Int, chunkBytes: Int = CHUNK_BYTES): Int {
        if (size <= 0L || index < 0) return 0
        val step = chunkBytes.coerceIn(1, CHUNK_BYTES).toLong()
        val offset = index.toLong() * step
        if (offset >= size) return 0
        return minOf(step, size - offset).toInt()
    }

    // ------------------------------------------------------------- measure ---

    /** What one pass over the chosen file came to. */
    sealed interface Measured {
        /** [size] bytes and their SHA-256, lowercase hex. */
        data class Ok(val size: Long, val sha256: String) : Measured

        /** Nothing was read: the provider gave no stream. */
        data object Unreadable : Measured

        /** The file is empty. */
        data object Empty : Measured

        /** More than [limit] bytes; reading stopped as soon as that was certain. */
        data class TooBig(val limit: Long) : Measured
    }

    /** How much is read between [measure]'s progress reports, in bytes. */
    const val READ_REPORT = 8L * 1024 * 1024

    /**
     * One pass over the file: its real size and SHA-256, or the first refusal.
     * At most one buffer over [limit] is read, so a 4 GB video is refused
     * without being read in full. Nothing is kept.
     *
     * [onRead] hears how much has been read, at most every [READ_REPORT] bytes;
     * it is what keeps the chip moving during the one unavoidable full read of
     * a big file. Its own failures never fail the measurement.
     */
    fun measure(input: InputStream, limit: Long, onRead: (Long) -> Unit = {}): Measured {
        val digest = MessageDigest.getInstance("SHA-256")
        val buffer = ByteArray(64 * 1024)
        var total = 0L
        var first = true
        var reported = 0L
        try {
            while (true) {
                val n = input.read(buffer)
                if (n < 0) break
                if (n == 0) continue
                first = false
                total += n
                if (total > limit) return Measured.TooBig(limit)
                digest.update(buffer, 0, n)
                if (total - reported >= READ_REPORT) {
                    reported = total
                    try {
                        onRead(total)
                    } catch (_: Exception) {
                        // The chip is cosmetic; a listener that throws must not
                        // turn a good measurement into an "unreadable" file.
                    }
                }
            }
        } catch (e: Exception) {
            return Measured.Unreadable
        }
        if (total == 0L) return Measured.Empty
        return Measured.Ok(total, hex(digest.digest()))
    }

    private fun hex(bytes: ByteArray): String {
        val out = StringBuilder(bytes.size * 2)
        for (b in bytes) {
            val v = b.toInt() and 0xff
            out.append(HEX[v ushr 4]).append(HEX[v and 0x0f])
        }
        return out.toString()
    }

    private const val HEX = "0123456789abcdef"

    // -------------------------------------------------------------- answers ---

    /** What the PC answered: the status and the JSON body. */
    data class Reply(val code: Int, val body: JsonObject?)

    /** What `begin` came to. */
    sealed interface Begin {
        data class Ok(
            val id: String,
            val waiting: Boolean,
            val chunkBytes: Int,
            val maxBytes: Long,
            val said: String,
            /** The PC will let a dropped send of this file carry on. */
            val resumable: Boolean = false,
            /** The next piece to send; above zero only when carrying on. */
            val index: Int = 0,
            /** The bytes the PC already holds. */
            val received: Long = 0L,
        ) : Begin

        /** A send that dropped had already been saved on the PC. */
        data class Saved(val name: String, val folder: String, val said: String) : Begin

        /** The PC's own refusal, in its own sentence. */
        data class Refused(val why: String) : Begin

        /** This PC has no upload routes. Nothing has been sent. */
        data object NotHere : Begin
    }

    /** What one chunk came to. */
    sealed interface Chunk {
        data class Sent(val received: Long) : Chunk

        /** The PC's card is still waiting: pause and send this SAME chunk again. */
        data class Waiting(val said: String) : Chunk

        /** The card was answered no. Nothing will be written. */
        data class Denied(val said: String) : Chunk

        /** The upload id expired. */
        data class Expired(val said: String) : Chunk

        /** A refusal: the PC's own sentence, or this app's. */
        data class Refused(val why: String) : Chunk
    }

    /** What `finish` came to. */
    sealed interface Finish {
        /** A document is now a real file, [name] in [folder]. */
        data class Saved(val name: String, val folder: String, val said: String) : Finish

        /** The staging copy is complete, and the next step is the caller's. */
        data class Staged(val said: String) : Finish

        /** The PC still wants its yes before it writes. */
        data class Waiting(val said: String) : Finish

        data class Refused(val why: String) : Finish

        data object NotHere : Finish
    }

    /** What a whole [send] came to. */
    sealed interface Outcome {
        data class Saved(val name: String, val folder: String, val said: String) : Outcome

        /** Every byte is on the PC, and its card is still waiting. */
        data class Waiting(val said: String) : Outcome

        /** A Notion export is staged on the PC under [id]; the import is the next call. */
        data class Uploaded(val id: String, val said: String) : Outcome

        data class Refused(val why: String) : Outcome

        /** This PC has no upload routes. Nothing was read and nothing was sent. */
        data object NotHere : Outcome
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()
            ?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.booleanOrNull

    private fun JsonObject.whole(key: String): Long? =
        (this[key] as? JsonPrimitive)?.longOrNull

    private fun JsonObject.wholeInt(key: String): Int? =
        (this[key] as? JsonPrimitive)?.intOrNull

    /** The PC's reason, from the fields its routes use for one. */
    private fun reason(body: JsonObject?): String? =
        (body?.text("said") ?: body?.text("reason") ?: body?.text("error") ?: body?.text("message"))

    /**
     * `begin` read. 404 (and 501/503, the same "no such route / not running"
     * family [Folders.missing] uses) is [Begin.NotHere]; any other answered
     * status with a sentence is the PC's own refusal, shown as sent.
     */
    fun readBegin(reply: Reply): Begin {
        val body = reply.body
        if (reply.code == 404 || reply.code == 501 || reply.code == 503) return Begin.NotHere
        if (reply.code in 200..299) {
            if (body?.flag("saved") == true) {
                return Begin.Saved(
                    name = body.text("name").orEmpty(),
                    folder = body.text("folder").orEmpty(),
                    said = reason(body).orEmpty(),
                )
            }
            val id = body?.text("id") ?: return Begin.Refused(reason(body) ?: REFUSED)
            return Begin.Ok(
                id = id,
                waiting = body.flag("waiting") ?: (reply.code == 202),
                chunkBytes = body.wholeInt("chunk_bytes")?.takeIf { it in 1..CHUNK_BYTES }
                    ?: CHUNK_BYTES,
                maxBytes = body.whole("max_bytes") ?: 0L,
                said = reason(body).orEmpty(),
                resumable = body.flag("resumable") ?: false,
                index = body.wholeInt("index")?.coerceAtLeast(0) ?: 0,
                received = body.whole("received")?.coerceAtLeast(0L) ?: 0L,
            )
        }
        return Begin.Refused(reason(body) ?: if (reply.code == 403) DENIED else REFUSED)
    }

    /**
     * One chunk read. A 409 whose body says `waiting` (or says nothing else) is
     * the card, not a failure: the caller retries the same slice. A 403 that
     * says `denied` is the owner's no; a 403 without it is a refusal like any
     * other (the pairing token is checked a layer above, by `JarvisApi`).
     */
    fun readChunk(reply: Reply): Chunk {
        val body = reply.body
        if (reply.code == 404) return Chunk.Expired(reason(body) ?: EXPIRED)
        if (reply.code in 200..299) {
            if (body?.flag("ok") == false) {
                if (body.flag("waiting") == true) return Chunk.Waiting(reason(body) ?: WAITING)
                return Chunk.Refused(reason(body) ?: REFUSED)
            }
            if (body?.flag("waiting") == true) return Chunk.Waiting(reason(body) ?: WAITING)
            return Chunk.Sent(body?.whole("received") ?: 0L)
        }
        return when (reply.code) {
            403 -> if (body?.flag("denied") == true) {
                Chunk.Denied(reason(body) ?: DENIED)
            } else {
                Chunk.Refused(reason(body) ?: REFUSED)
            }
            409 -> if (body?.flag("waiting") == false) {
                Chunk.Refused(reason(body) ?: STOPPED)
            } else {
                Chunk.Waiting(reason(body) ?: WAITING)
            }
            410 -> Chunk.Expired(reason(body) ?: EXPIRED)
            413 -> Chunk.Refused(reason(body) ?: "That file is bigger than this PC takes.")
            else -> Chunk.Refused(reason(body) ?: REFUSED)
        }
    }

    /** `finish` read: a saved file, a staged export, a waiting card, or the PC's refusal. */
    fun readFinish(reply: Reply): Finish {
        val body = reply.body
        if (reply.code == 404) return Finish.NotHere
        val ok = body?.flag("ok")
        if (reply.code in 200..299 && ok != false) {
            if (body?.flag("waiting") == true) return Finish.Waiting(reason(body) ?: WAITING)
            if (body?.flag("saved") == true) {
                return Finish.Saved(
                    name = body.text("name").orEmpty(),
                    folder = body.text("folder").orEmpty(),
                    said = reason(body).orEmpty(),
                )
            }
            return Finish.Staged(reason(body).orEmpty())
        }
        if (reply.code == 403 && body?.flag("denied") == true) {
            return Finish.Refused(reason(body) ?: DENIED)
        }
        if (reply.code == 409) return Finish.Waiting(reason(body) ?: WAITING)
        if (reply.code == 410) return Finish.Refused(reason(body) ?: EXPIRED)
        if (reply.code == 413) return Finish.Refused(reason(body) ?: "That file is bigger than this PC takes.")
        return Finish.Refused(reason(body) ?: REFUSED)
    }

    // ------------------------------------------------------------ the send ---

    /**
     * How many times one chunk is re-tried while the PC's card waits, by
     * default. The PC's own approval window is 900 s; the runtime's pause
     * backs off to 30 s, so 450 is far more than the ~33 retries that window
     * really takes, and the PC's own expiry answers 403/410 first when the
     * owner never answers.
     */
    const val WAITS = 450

    /**
     * The whole transfer, in the only order that is honest: ASK THE PC FIRST
     * ([begin]), then read the file and send its chunks, then [finish].
     *
     * [open] is called only after `begin` answered - so a 404 or a refusal
     * means the file was never opened. That is the "nothing is sent" state
     * this class promises, and `UploadTest` holds it with a counter.
     *
     * A 409 while the card waits does NOT fail the transfer: [pause] runs and
     * the same slice is posted again, up to [waits] times. When the budget is
     * spent the outcome is [Outcome.Waiting] and the screen says so; the PC
     * deletes its staging copy when its id expires.
     *
     * A [Dropped] connection carries on only when the PC said this send may
     * ([Begin.Ok.resumable]): [retryPause] runs, the PC is asked with
     * `resume_only`, and the file is opened again from the piece the PC names.
     * Otherwise, and after [DROP_RETRIES] tries with no progress, the
     * [Dropped] goes to the caller as before.
     */
    suspend fun send(
        meta: Meta,
        into: String?,
        open: () -> InputStream?,
        begin: suspend (String) -> Reply,
        chunk: suspend (String) -> Reply,
        finish: suspend (String) -> Reply,
        onProgress: (sent: Int, total: Int) -> Unit = { _, _ -> },
        onWaiting: (String) -> Unit = {},
        waits: Int = WAITS,
        pause: suspend () -> Unit = {},
        onDropped: (attempt: Int) -> Unit = {},
        retryPause: suspend (attempt: Int) -> Unit = {},
    ): Outcome {
        // 1. The PC first. A PC without the routes never sees the file.
        var start = when (val began = readBegin(begin(beginBody(meta, into)))) {
            Begin.NotHere -> return Outcome.NotHere
            is Begin.Refused -> return Outcome.Refused(began.why)
            is Begin.Saved -> return Outcome.Saved(began.name.ifBlank { meta.name }, began.folder, began.said)
            is Begin.Ok -> began
        }
        var drops = 0
        while (true) {
            try {
                return transfer(meta, start, open, chunk, finish, onProgress, onWaiting, waits, pause) {
                    drops = 0
                }
            } catch (lost: Dropped) {
                if (!start.resumable) throw lost
                var again: Begin? = null
                while (again == null) {
                    drops += 1
                    if (drops > DROP_RETRIES) throw lost
                    onDropped(drops)
                    retryPause(drops)
                    again = try {
                        readBegin(begin(beginBody(meta, into, resumeOnly = true)))
                    } catch (_: Dropped) {
                        null
                    }
                }
                start = when (again) {
                    is Begin.Ok -> again
                    is Begin.Saved ->
                        return Outcome.Saved(again.name.ifBlank { meta.name }, again.folder, again.said)
                    is Begin.Refused -> return Outcome.Refused(again.why)
                    Begin.NotHere -> return Outcome.NotHere
                }
            }
        }
    }

    /** The chunks and the finish of one [send], from wherever [start] says. */
    private suspend fun transfer(
        meta: Meta,
        start: Begin.Ok,
        open: () -> InputStream?,
        chunk: suspend (String) -> Reply,
        finish: suspend (String) -> Reply,
        onProgress: (sent: Int, total: Int) -> Unit,
        onWaiting: (String) -> Unit,
        waits: Int,
        pause: suspend () -> Unit,
        onSent: () -> Unit,
    ): Outcome {
        if (start.waiting) onWaiting(start.said.ifBlank { WAITING })

        // 2. The bytes, one chunk at a time, from a stream that is never kept.
        val input = try {
            open()
        } catch (e: Exception) {
            null
        } ?: return Outcome.Refused(UNREADABLE)

        val total = chunks(meta.size, start.chunkBytes)
        // Carrying on: the PC holds whole pieces only, so its count of bytes
        // must be exactly the pieces before `index`.
        val done = minOf(start.index.toLong() * start.chunkBytes, meta.size)
        if (start.index > total || start.received != done) {
            input.close()
            return Outcome.Refused(STOPPED)
        }
        onProgress(start.index, total)
        input.use { stream ->
            var index = start.index
            var waitingSpent = 0
            var read = 0L
            val buffer = ByteArray(start.chunkBytes)
            // Read past what the PC already has (a provider's skip() is not
            // to be trusted), keeping none of it.
            while (read < done) {
                val n = try {
                    stream.read(buffer, 0, minOf(buffer.size.toLong(), done - read).toInt())
                } catch (e: Exception) {
                    -1
                }
                if (n < 0) return Outcome.Refused(CHANGED)
                read += n
            }
            while (index < total) {
                val want = chunkLength(meta.size, index, start.chunkBytes)
                val data = try {
                    readExactly(stream, buffer, want)
                } catch (e: Exception) {
                    null
                } ?: return Outcome.Refused(if (read == 0L) UNREADABLE else CHANGED)
                read += want
                while (true) {
                    val reply = chunk(chunkBody(start.id, index, data))
                    when (val answer = readChunk(reply)) {
                        is Chunk.Sent -> {
                            index += 1
                            onSent()
                            onProgress(index, total)
                            break
                        }
                        is Chunk.Waiting -> {
                            onWaiting(answer.said.ifBlank { WAITING })
                            if (waitingSpent >= waits) return Outcome.Waiting(answer.said.ifBlank { WAITING })
                            waitingSpent += 1
                            pause()
                        }
                        is Chunk.Denied -> return Outcome.Refused(answer.said)
                        is Chunk.Expired -> return Outcome.Refused(answer.said)
                        is Chunk.Refused -> return Outcome.Refused(answer.why)
                    }
                }
            }
            // No extra byte may be waiting: that would mean the file grew.
            val extra = try {
                stream.read()
            } catch (e: Exception) {
                -1
            }
            if (extra != -1) return Outcome.Refused(CHANGED)
        }

        // 3. Only now does the PC make it real (or answer the Notion plan).
        return when (val end = readFinish(finish(finishBody(start.id)))) {
            is Finish.Saved -> {
                // A missing name/folder in the answer is not a failure: the PC's
                // sentence is the outcome, and the screen shows it as sent.
                if (meta.purpose == Purpose.NOTION) {
                    Outcome.Uploaded(start.id, end.said)
                } else {
                    Outcome.Saved(
                        name = end.name.ifBlank { meta.name },
                        folder = end.folder,
                        said = end.said,
                    )
                }
            }
            is Finish.Staged -> Outcome.Uploaded(start.id, end.said)
            is Finish.Waiting -> Outcome.Waiting(end.said)
            is Finish.Refused -> Outcome.Refused(end.why)
            Finish.NotHere -> Outcome.NotHere
        }
    }

    /** Exactly [want] bytes, or null when the stream ended first. */
    private fun readExactly(input: InputStream, buffer: ByteArray, want: Int): ByteArray? {
        val out = ByteArray(want)
        var got = 0
        while (got < want) {
            val n = input.read(buffer, 0, minOf(buffer.size, want - got))
            if (n < 0) return null
            if (n == 0) continue
            System.arraycopy(buffer, 0, out, got, n)
            got += n
        }
        return out
    }

    /**
     * The first refusal for a pick, said before a byte is read, or null when
     * the pick is worth measuring.
     *
     * Since 2026-11-13 the DOCUMENT door takes ANY file type (the owner's "any
     * file type"): the only early refusal left is the size, and the PC stores
     * an unfamiliar extension as a plain file. The Notion door is unchanged:
     * still a `.zip` and nothing else.
     */
    fun refusal(name: String?, mime: String?, stated: Long, purpose: Purpose): String? {
        val shown = AttachFile.shownName(name)
        if (stated > cap(purpose)) return tooBig(stated, purpose)
        if (purpose == Purpose.NOTION) {
            val ext = shown.substringAfterLast('.', "").lowercase(Locale.ROOT)
            if (ext != "zip") return WRONG_ZIP
        }
        return null
    }
}
