package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import java.util.Base64
import java.util.Locale

/**
 * A file sent in chat, and the numbers that keep it inside what the PC accepts.
 *
 * ONE FILE, ONE QUESTION, ONE TURN. The file the owner picks rides inside the
 * newest user message as one `attachment` object - `name`, `mime`, `size` and
 * the raw bytes as base64 - with `has_file: true` beside `has_image`
 * (docs/JARVIS-API.md, "A file in chat"; the design is
 * `.dsh-scratch/FILE-UPLOAD-FEASIBILITY-2026-10-29/REPORT.md` section 8).
 * Nothing is uploaded: there is no route for it, no temp folder, no lifetime.
 * It is read on the owner's PC, within the turn it was sent with, and nowhere
 * else.
 *
 * NOTHING HERE IS KEPT. The bytes are held in memory until the send returns,
 * then dropped. They are never written to this app's storage, never in a
 * Bundle, never in a preference, never logged, and never in the conversation
 * ([ChatHistory] keeps the WORDS only, so a later question cannot re-send the
 * file - the owner attaches it again if they want to ask something else).
 *
 * THE PC DOES THE READING. The phone does not extract text, render a page,
 * transcribe a recording or preview anything: the PC turns the bytes into at
 * most 12,000 characters with the same converter `my_files` already uses, and
 * the answer says how much was left out. A RECORDING (`.m4a`, `.mp3`, `.wav`,
 * and the rest of `jarvis_media_read`'s own list) is read on the PC by that
 * reader, never transcribed here - the phone only carries the bytes
 * (2026-11-18: the owner's report that a voice memo could not be attached). A
 * picture is NOT read as one of these, even when it is picked through the same
 * "Attach a file" row: [goesToPicture] decides that, and the picture then takes
 * its own path ([ChatPicture]), which covers secrets with black boxes before
 * any model sees it. Nothing here ever reads a picture's bytes as one of the
 * attached file kinds.
 *
 * THE CAP IS THE REASON THIS FILE EXISTS. Base64 grows the bytes by a third, so
 * 2,500,000 bytes becomes 3,333,336 characters of JSON; with the most
 * conversation this app sends (18,000 characters) that is about 3.35 MB,
 * comfortably under the PC's `MAX_BODY` of 4 MiB ([BACKEND_MAX_BODY], the same
 * number as [ChatPicture.BACKEND_MAX_BODY]). A bigger file is not an upload
 * problem - it is a "put it in a folder Jarvis may look in" problem, which the
 * PC already solves, so a refusal says exactly that.
 *
 * `picked` is pure and takes the bytes the caller read, so a JVM test can hold
 * every refusal and the exact wire shape still. The Android half - the system
 * file picker, `OpenableColumns.DISPLAY_NAME`, reading at most one byte over
 * the cap - is in `MainActivity`, the same way the custom-voice WAV picker is.
 */
object AttachFile {

    /** Most raw bytes one attachment may carry. */
    const val MAX_BYTES = 2_500_000

    /** The PC's `MAX_BODY`: the whole `/api/chat` request, in bytes. */
    const val BACKEND_MAX_BODY = ChatPicture.BACKEND_MAX_BODY

    /**
     * One kind the PC reads, named by its extension.
     *
     * [mime] is the ONE type that goes on the wire and the one the PC's reader
     * knows. [altMimes] are the OTHER type strings providers really report for
     * the same extension (a voice recorder's `.m4a` arrives as `audio/mp4`,
     * `audio/x-m4a` or `application/octet-stream`, depending on the app). They
     * widen the PICKER filter, never the wire: the PC decides what a file IS
     * from its NAME, and [kindOf] runs on the extension before any MIME type is
     * looked at.
     */
    class Kind(
        val extension: String,
        val mime: String,
        val label: String,
        val altMimes: List<String> = emptyList(),
    ) {
        /** Every type string this kind answers to, [mime] first. */
        val allMimes: List<String> get() = listOf(mime) + altMimes
    }

    private const val DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    private const val XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    private const val PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

    /** The eight document extensions - the seven `my_files` kinds, with `.md` written both ways. */
    val DOCUMENT_KINDS: List<Kind> = listOf(
        Kind("pdf", "application/pdf", "PDF"),
        Kind("docx", DOCX, "Word"),
        Kind("xlsx", XLSX, "Excel"),
        Kind("pptx", PPTX, "PowerPoint"),
        Kind("md", "text/markdown", "Markdown"),
        Kind("markdown", "text/markdown", "Markdown"),
        Kind("txt", "text/plain", "text"),
        // Providers name a .csv many ways; the Downloads app's is the second.
        Kind(
            "csv", "text/csv", "CSV",
            listOf(
                "text/comma-separated-values", "text/x-csv", "application/csv",
                "application/x-csv", "application/vnd.ms-excel",
            ),
        ),
    )

    /**
     * The eight RECORDING extensions `jarvis_media_read` genuinely reads, as
     * `my_files read_media` already reads them (2026-11-18, the owner's report
     * that an `.m4a` voice memo could not be attached from this row).
     *
     * THEY GO DOWN THE AUDIO ROAD, NEVER THE DOCUMENT ONE: the PC hands the
     * bytes to that reader, which transcribes them with the local speech model
     * and gives the answer the words as outside text. The phone does no
     * speech-to-text. The wire type is the canonical one ([Kind.mime]); the
     * alternates are picker filters only, because the PC decides by the name.
     *
     * A video is NOT here even though `jarvis_media_read` can read one: the
     * chat attachment row sends ONE file of at most 2.5 MB, and this change is
     * the owner's voice memo, so the chat row keeps offering what a question
     * about a recording needs and no more.
     */
    val RECORDING_KINDS: List<Kind> = listOf(
        Kind("wav", "audio/wav", "recording", listOf("audio/x-wav")),
        Kind("mp3", "audio/mpeg", "recording", listOf("audio/mp3")),
        Kind("m4a", "audio/mp4", "recording", listOf("audio/x-m4a", "audio/m4a")),
        Kind("aac", "audio/aac", "recording"),
        Kind("flac", "audio/flac", "recording", listOf("audio/x-flac")),
        Kind("ogg", "audio/ogg", "recording"),
        Kind("opus", "audio/opus", "recording"),
        Kind("wma", "audio/x-ms-wma", "recording", listOf("audio/x-wma", "audio/wma")),
    )

    /**
     * Every extension the ONE chat "Attach a file" row offers and the PC really
     * reads: the eight documents plus the eight recordings. A picture is still
     * NOT a kind - it takes [goesToPicture]'s own path - and no video is here.
     */
    val KINDS: List<Kind> = DOCUMENT_KINDS + RECORDING_KINDS

    /**
     * The picture extensions the Settings "Send a document or a photo" row may
     * carry as a PLAIN FILE COPY into `From my phone` (2026-11-13: the owner's
     * report that Jarvis denied being able to send a photo to the PC at all).
     *
     * THEY ARE NOT KINDS AND MUST NEVER JOIN [KINDS]. [KINDS] is what the chat
     * "Attach a file" path reads (documents and recordings), and a picture there
     * takes [goesToPicture]'s own road ([ChatPicture], vision, secrets
     * black-boxed).
     * This list is only the Settings row's transport allowlist - the PC saves
     * the bytes as a file, and no model is shown them on that path. So a photo
     * is still `kindOf(...) == null` and still goes to the picture path in
     * chat, while [photoKindOf] lets the folder door accept it unchanged.
     *
     * The eight are [PHOTO_EXTENSIONS]' own set - the same names the picture
     * router already treats as a picture by name alone - so the phone and the
     * PC cannot disagree about what a photo is.
     */
    val PHOTO_KINDS: List<Kind> = listOf(
        Kind("jpg", "image/jpeg", "photo"),
        Kind("jpeg", "image/jpeg", "photo"),
        Kind("png", "image/png", "photo"),
        Kind("webp", "image/webp", "photo"),
        Kind("heic", "image/heic", "photo"),
        Kind("heif", "image/heif", "photo"),
        Kind("gif", "image/gif", "photo"),
        Kind("bmp", "image/bmp", "photo"),
    )

    /** The wire type for a file whose extension is not one this app knows. */
    const val ANY_FILE_MIME = "application/octet-stream"

    /**
     * The system picker's filter for the Settings "Send a file from your phone"
     * row ONLY: every file type, the wildcard MIME filter (2026-11-13, the
     * owner's "any file type").
     *
     * The PC stores the bytes as a plain file under the name the pick has and
     * never opens, runs, parses, indexes or shows it to a model, so the phone
     * must be allowed to pick a `.zip`, an `.exe`, a `.dat` or a file with no
     * extension at all.
     *
     * It is deliberately NOT [MIME_TYPES] and NOT [mimeTypes]: the chat "Attach
     * a file" row keeps its own list, because those bytes ARE read on the PC and
     * a picture there takes the vision path.
     */
    val SEND_FILE_MIME_TYPES: Array<String> = arrayOf("*/*")

    /**
     * The system picker's own filter for the chat "Attach a file" row. Narrow on
     * purpose: a file attached to a chat question is READ on the PC, so a type
     * the PC cannot read is not offered there. It is exactly the types the
     * reader knows - every document ([DOCUMENT_KINDS]) and every recording
     * ([RECORDING_KINDS]), each with the aliases a provider may report - and no
     * wildcard.
     *
     * Since 2026-11-01 the one "Attach a file" row opens this list (or
     * [mimeTypes], which adds images) - there is no separate Photo control.
     *
     * Since 2026-11-13 the Settings "Send a file from your phone" row opens
     * [SEND_FILE_MIME_TYPES] (the ANY-file wildcard) instead: that door copies
     * any file as a plain file, so its picker is not this list.
     */
    val MIME_TYPES: Array<String> = KINDS.flatMap { it.allMimes }.distinct().toTypedArray()

    /** The picker's word for "any picture", when the PC's Pictures works. */
    const val IMAGE_MIME = "image/*"

    /**
     * The filter the ONE "Attach a file" row opens (the owner's ask of
     * 2026-11-01: "remove the photo option because ATTach a file on my
     * Android phone will bring up the option to add a photo").
     *
     * [withPictures] is the Photo row's old gate, kept: a PC whose Pictures
     * feature is off must not even be shown images, because it could do
     * nothing with one. The images that ARE offered still go down the
     * picture path ([goesToPicture]), never this file's attachment path.
     */
    fun mimeTypes(withPictures: Boolean): Array<String> =
        if (withPictures) MIME_TYPES + IMAGE_MIME else MIME_TYPES

    /** Photo extensions that are a picture by name alone, when a provider says nothing useful. */
    private val PHOTO_EXTENSIONS: Set<String> = PHOTO_KINDS.map { it.extension }.toSet()

    /**
     * Does one pick go down the PICTURE path ([ChatPicture] - vision and
     * black-boxed secrets, via `MainActivity.attachPicture`) instead of the
     * attachment path here ([picked])?
     *
     * The name decides first, the same way [kindFor] does: an extension this
     * file reads (a document or a recording) is that whatever type a provider
     * claims, so a `.pdf` - or a `.m4a` voice memo - can never be swallowed by a
     * wrong image type. Then a provider's `image/...` type, then the photo's own
     * extension - which is what catches an image a provider typed
     * `application/octet-stream`.
     *
     * Pure on purpose (no Android, no bytes): a JVM test holds every case.
     */
    fun goesToPicture(name: String?, mime: String?): Boolean {
        if (kindOf(name) != null) return false
        val providerType = mime?.trim()?.lowercase(Locale.ROOT)?.substringBefore(';').orEmpty()
        if (providerType.startsWith("image/")) return true
        val ext = extensionOf(name) ?: return false
        return ext in PHOTO_EXTENSIONS
    }

    /**
     * What is said when a picture arrives while the PC's Pictures feature is
     * off - the Photo row's old gate, now asked AFTER the pick instead of
     * before it. Plain words, and never a fall-back to reading it as a
     * document: a photo is not a kind this file reads.
     *
     * [why] is the PC's own sentence where it has one ([ChatPicture.notWorkingWhy]).
     */
    fun photoNeedsPictures(why: String? = null): String =
        "That is a photo. Photos need Pictures on the second graphics card (or a PC that " +
            "reads the words in them), and that is not working right now" +
            (why?.let { " ($it)" } ?: "") +
            ". Nothing was attached. Turn Pictures on in Brain, then try again - or " +
            "attach a document or a recording instead."

    /** A file ready to send, held in memory only. */
    class Ready(
        /** The name shown to the owner and sent to the PC - never a path. */
        val name: String,
        /** Our own type for the extension, not whatever the provider claimed. */
        val mime: String,
        /** The raw size in bytes. */
        val size: Int,
        /** The raw bytes, base64 - the wire field, with no `data:` prefix. */
        val base64: String,
    ) {
        /** Never the bytes: a data class's toString would print the whole file. */
        override fun toString(): String = "AttachFile.Ready($name, $size bytes)"
    }

    /** What one pick came to. */
    sealed interface Picked {
        class Ok(val file: Ready) : Picked
        class Refused(val why: String) : Picked
    }

    /** "Read on your PC." - the chip's own words, and the promise behind them. */
    const val READ_ON_PC = "Read on your PC."

    /**
     * The rest of the chip. The PC records a file as outside text, so a later
     * web search or note in the same chat still asks first - correct, and
     * surprising, so the chip says it.
     */
    const val OUTSIDE_TEXT =
        "The words count as outside text, so a web search in this chat will still ask first."

    /**
     * The chip under the composer while a file is attached but NOT sent.
     * Choosing a file sends nothing, so [StagedLine.HEAD] says that first;
     * the name, the size and the two promises follow, unchanged.
     */
    fun attachedLine(f: Ready): String =
        "${StagedLine.HEAD} ${f.name} \u2014 ${sizeWords(f.size)}. $READ_ON_PC $OUTSIDE_TEXT"

    /** A sentence for a file the picker could not read at all. */
    const val UNREADABLE = "That file could not be read."

    /**
     * Why a file this big is refused: the number, the cap, and the one thing
     * that does work for a bigger file - a folder the PC may look in.
     */
    fun tooBig(bytes: Long): String =
        "That file is ${sizeWords(bytes)}. Files up to ${sizeWords(MAX_BYTES)} can be attached. " +
            FOLDER_ALTERNATIVE

    /**
     * The same refusal when the real size is not knowable - the provider did
     * not say it, and the cap was reached while reading. Saying "bigger than"
     * is honest; saying an exact number here would be invented.
     */
    fun overCap(): String =
        "That file is bigger than ${sizeWords(MAX_BYTES)}. Files up to ${sizeWords(MAX_BYTES)} " +
            "can be attached. " + FOLDER_ALTERNATIVE

    /** The one thing that works for a file too big for chat. */
    const val FOLDER_ALTERNATIVE = "For a bigger one, put it in a folder Jarvis may look in and ask about it there."

    /** Why this kind is refused: what IS read, and the same folder alternative. */
    fun wrongKind(name: String): String =
        "$name is not a kind Atlas reads in chat. Attach a PDF, Word, Excel, PowerPoint, " +
            "text, Markdown or CSV file, a recording (WAV, MP3, M4A, AAC, FLAC, OGG, OPUS " +
            "or WMA) - or put it in a folder Jarvis may look in."

    /**
     * One pick, decided here rather than in the Activity: the size cap first
     * (a 40 MB file is refused before anything else is said about it), then
     * the kind, then the base64.
     *
     * [mime] is only a fallback for a file whose name has NO extension - a
     * document a provider named "taxes" and typed `application/pdf`. A name
     * that does have an extension is decided by that extension alone, so a
     * `.zip` a provider mislabels cannot be let in on the provider's word.
     * When the extension is one of ours, OUR type goes on the wire, because
     * the PC checks the bytes against the type they claim to be.
     */
    fun picked(bytes: ByteArray, name: String?, mime: String? = null): Picked {
        val shown = shownName(name)
        if (bytes.size > MAX_BYTES) return Picked.Refused(overCap())
        val kind = kindFor(name, mime) ?: return Picked.Refused(wrongKind(shown))
        if (bytes.isEmpty()) return Picked.Refused(UNREADABLE)
        return Picked.Ok(Ready(shown, kind.mime, bytes.size, base64(bytes)))
    }

    /**
     * The kind a pick really is: the name's extension first, and a provider's
     * MIME type only when the name has no extension at all.
     */
    fun kindFor(name: String?, mime: String?): Kind? =
        kindOf(name) ?: (if (hasNoExtension(name)) kindForMime(mime) else null)

    /**
     * The kind the Settings "Send a file from your phone" row accepts: a known
     * kind (a document or a recording) exactly as [kindFor] decides it, a photo
     * by its extension ([photoKindOf]), or - since 2026-11-13 - ANY other file
     * as a plain copy, with [ANY_FILE_MIME] when the provider gave no usable
     * type. A recording through this door is still only STORED: this door never
     * reads anything, and the PC decides what a file is from its name.
     *
     * It therefore never returns null. That is the difference from [kindFor]:
     * the chat row still refuses what the PC cannot READ, while this door only
     * STORES the bytes, and the PC decides what a file is from its name.
     *
     * A photo is decided by its NAME alone - never when the name has no
     * extension - because the PC writes the file under that name. A file with
     * no extension is a plain file there, not a photo.
     */
    fun transferKindFor(name: String?, mime: String?): Kind {
        kindFor(name, mime)?.let { return it }
        photoKindOf(name)?.let { return it }
        val provider = mime?.trim()?.lowercase(Locale.ROOT)?.substringBefore(';')
            ?.takeIf { it.isNotEmpty() }
        return Kind(extensionOf(name).orEmpty(), provider ?: ANY_FILE_MIME, "file")
    }

    /** The raw bytes as the wire's `data` field: base64, no `data:` prefix. */
    fun base64(bytes: ByteArray): String = Base64.getEncoder().encodeToString(bytes)

    /**
     * The `attachment` object, exactly: `name`, `mime`, `size`, `data`. No
     * `type`, no `data:` prefix, no nesting - the PC reads these four keys.
     */
    fun part(f: Ready): JsonObject = buildJsonObject {
        put("name", f.name)
        put("mime", f.mime)
        put("size", f.size)
        put("data", f.base64)
    }

    /** The kind a file's extension names, or null when the list does not read it. */
    fun kindOf(name: String?): Kind? {
        val ext = extensionOf(name) ?: return null
        return KINDS.firstOrNull { it.extension == ext }
    }

    /**
     * The photo kind a file's extension names, for the Settings folder door
     * only ([transferKindFor]) - or null. Never part of [KINDS], so a photo is
     * still routed to the picture path in chat.
     */
    fun photoKindOf(name: String?): Kind? {
        val ext = extensionOf(name) ?: return null
        return PHOTO_KINDS.firstOrNull { it.extension == ext }
    }

    /** A file's extension, lowercased, or null when its name has none to speak of. */
    private fun extensionOf(name: String?): String? {
        val base = baseName(name) ?: return null
        val dot = base.lastIndexOf('.')
        if (dot <= 0 || dot == base.length - 1) return null
        return base.substring(dot + 1).lowercase(Locale.ROOT)
    }

    /** The kind a provider's MIME type names, for a file with no usable extension. */
    fun kindForMime(mime: String?): Kind? {
        val m = mime?.trim()?.lowercase(Locale.ROOT)?.substringBefore(';') ?: return null
        if (m.isEmpty()) return null
        return KINDS.firstOrNull { m == it.mime || m in it.altMimes }
    }

    /**
     * Whether a name has no extension at all, which is the ONLY case where a
     * provider's MIME type is trusted ([picked]). `.env` and `taxes.zip` both
     * have a dot, so neither gets the fallback.
     */
    fun hasNoExtension(name: String?): Boolean {
        val base = baseName(name) ?: return true
        return !base.contains('.')
    }

    /**
     * The name to show and to send: the file's own basename, with any folder
     * taken off (a `DISPLAY_NAME` from a provider can be a full path), every
     * control character removed, and a sane length - keeping the extension
     * when it has to cut, because the PC decides what a file IS from its name.
     * Never blank.
     */
    fun shownName(raw: String?): String {
        val base = baseName(raw) ?: return NO_NAME
        val cleaned = base.filter { it.code >= 0x20 && it.code != 0x7f }.trim()
        val capped = if (cleaned.length <= NAME_MAX) {
            cleaned
        } else {
            val dot = cleaned.lastIndexOf('.')
            val ext = if (dot > 0 && cleaned.length - dot <= MAX_EXTENSION) cleaned.substring(dot) else ""
            cleaned.substring(0, NAME_MAX - ext.length) + ext
        }
        return capped.ifBlank { NO_NAME }
    }

    /** Longest extension kept when a name has to be cut. */
    const val MAX_EXTENSION = 12

    /** What a file with no usable name is called on screen and on the wire. */
    const val NO_NAME = "file"

    /** Longest name kept. Long enough for a real document, short enough for a chip. */
    const val NAME_MAX = 120

    private fun baseName(raw: String?): String? {
        val s = raw?.trim()?.takeIf { it.isNotEmpty() } ?: return null
        val cut = maxOf(s.lastIndexOf('/'), s.lastIndexOf('\\'))
        return s.substring(cut + 1).takeIf { it.isNotEmpty() }
    }

    /**
     * A size in the words the owner reads: decimal units, so 2,500,000 bytes
     * is "2.5 MB" - the same number the cap says. A large file is said in GB
     * (a 3 GiB one is "3.2 GB"), because "3221.2 MB" is a true number that
     * nobody can read.
     */
    fun sizeWords(bytes: Long): String {
        val n = bytes.coerceAtLeast(0)
        if (n >= 1_000_000_000L) {
            val tenths = (n + 50_000_000L) / 100_000_000L
            return if (tenths % 10L == 0L) "${tenths / 10} GB" else "${tenths / 10}.${tenths % 10} GB"
        }
        if (n >= 1_000_000) {
            val tenths = (n + 50_000L) / 100_000L
            return if (tenths % 10L == 0L) "${tenths / 10} MB" else "${tenths / 10}.${tenths % 10} MB"
        }
        if (n >= 1_000) return "${(n + 500L) / 1_000L} KB"
        return "$n bytes"
    }

    /** The same, for the byte counts this app holds as an `Int`. */
    fun sizeWords(bytes: Int): String = sizeWords(bytes.toLong())
}
