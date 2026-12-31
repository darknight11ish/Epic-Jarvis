package com.jarvis.client.net

import java.util.Base64
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.add
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray

/**
 * The Story desk (backend `jarvis_story_desk.py` and `jarvis_story_people.py`):
 * the owner records family members' life stories, listens back, brainstorms and
 * writes. Atlas never writes the story.
 *
 * Everything here is pure (no Android, no network), so StoryDeskTest.kt can run it.
 * Parsing is forgiving and never throws: a missing or odd value becomes a blank.
 * Every `said` is the PC's own sentence, shown as it came.
 */
object StoryDesk {
    const val PATH = "/api/stories"
    const val TITLE = "Story desk"
    const val MISSING = "Your PC's Atlas does not have the Story desk yet - run apply-patches.ps1 on the PC."
    const val UNREADABLE = "Your PC sent something this phone could not read."
    const val NO_CONSENT = "Ask them first if they are happy to be recorded, and save their yes."

    /** The largest raw piece of a recording sent to the PC. */
    const val CHUNK = 2 * 1024 * 1024
    const val UPLOAD_MAX = 1024L * 1024 * 1024
    const val TOO_BIG = "That file is bigger than 1 GB, the most Atlas can take from the phone. Copy it " +
        "into the person's folder on the PC instead. Nothing was sent."
    const val NOT_COPIED = "That file could not be read. Check the phone has enough free space. Nothing was sent."

    /**
     * Copies [input] to [output] and stops as soon as it is past [max] bytes, so a file the PC
     * would refuse never fills the phone first. True when the whole of it fitted.
     */
    fun copyUpTo(input: java.io.InputStream, output: java.io.OutputStream, max: Long = UPLOAD_MAX): Boolean {
        val buffer = ByteArray(64 * 1024)
        var total = 0L
        while (true) {
            val n = input.read(buffer)
            if (n < 0) return true
            total += n
            if (total > max) return false
            output.write(buffer, 0, n)
        }
    }
    /** The longest dictation clip, and the most bytes its WAV may be (16 kHz mono 16-bit). */
    const val DICTATE_SECONDS = 75f
    const val DICTATE_MAX_BYTES = 80 * 16_000 * 2 + 4096
    /** How many pieces of speech or sound are made ready ahead of the one being heard. */
    const val PREFETCH = 2

    // ------------------------------------------------------------- shapes ----

    data class Choice(val id: String, val name: String, val about: String = "")
    data class Titled(val title: String, val lines: List<String>)

    data class PersonRow(
        val id: String, val name: String, val form: String, val share: String, val called: String,
        val relation: String, val photo: String, val cards: Int, val consent: String, val recordings: Int,
        val pages: Int, val next: String, val broken: Boolean, val tree: Tree, val checkin: CheckinRow,
    )

    /**
     * The story tree to draw. [stage] is 0 (a seed) to 7 (grown) out of [stages]; the counts and
     * [seed] make each person's tree look like their own story. No percent and no deadline.
     */
    data class Tree(
        val stage: Int, val stages: Int, val name: String, val say: String, val next: String, val roots: Int,
        val branches: Int, val leaves: Int, val blossoms: Int, val fruit: Int, val seed: Long,
        /** 0 to 1, from how long the story is. 1, the full-sized tree, when the PC does not say. */
        val fullness: Double = 1.0,
        /** The tree to draw: "orange", "oak" and so on, or "atlas" for one of its own from the seed. */
        val kind: String = "atlas",
        /** What they chose: a tree, "fruit" or "leafy" for any of that group, or "atlas". */
        val picked: String = "atlas",
    )

    /** [every] is "off", "week", "two" or "month". [days] since the last one, or null. */
    data class CheckinRow(val every: String, val last: String, val days: Int?, val due: Boolean)

    data class CheckIn(
        val said: String, val lines: List<String>, val question: String, val step: String, val tree: Tree,
        val checkin: CheckinRow,
    )

    data class Desk(
        val available: Boolean, val state: String, val folder: String, val said: String, val intro: String,
        val choices: List<String>, val people: List<PersonRow>, val forms: List<Choice>, val shares: List<Choice>,
        val consents: List<Choice>, val factKinds: List<Choice>, val prompts: List<Titled>,
        val manners: List<Choice>, val voices: List<Choice>, val columns: List<Choice>, val tags: List<Choice>,
        val careKinds: List<Choice>, val goals: List<Choice>, val noticedKinds: List<Choice>,
        val went: List<Choice>, val pageStates: List<Choice>, val angles: List<Choice>, val guide: List<Titled>,
        val careSaid: String,
        /** The book cover's choices by key: feeling, look, colours, letters, shape, place. */
        val coverChoices: Map<String, List<Choice>>, val coverQuestions: List<CoverQuestion>,
        /** How often a check-in may be asked for, and the names of the tree's stages. */
        val every: List<Choice>, val treeStages: List<Titled>,
        /** Whose eyes a page can be read through, and the family-copy choices. */
        val eyes: List<Choice> = emptyList(), val printSizes: List<Choice> = emptyList(),
        val bindings: List<Choice> = emptyList(), val coverArtFrom: List<Choice> = emptyList(),
        val peopleAnswers: List<Choice> = emptyList(),
        /** The story tree choices: the groups, then the trees in each. Empty from an older PC. */
        val treeKinds: List<Choice> = emptyList(), val fruitTrees: List<Choice> = emptyList(),
        val leafyTrees: List<Choice> = emptyList(),
        /** The PC's one offer to switch preset for story work. Null when there is none. */
        val presetOffer: PresetOffer? = null,
    )

    /** "This is story work, switch to General?": [choices] ids are switch, not_now and never. */
    data class PresetOffer(val line: String, val why: String, val choices: List<Choice>)

    /** "Through other eyes": what such a reader might wonder, and a question to ask. */
    data class EyeNote(val quote: String, val might: String, val ask: String)
    data class Named(val name: String, val lines: List<String>, val times: Int)

    data class PublishRow(val ok: Boolean, val say: String, val todo: String)
    data class Asked(val name: String, val answer: String)
    data class PhotoOk(val id: String, val name: String, val ok: Boolean)
    data class Publish(
        val rows: List<PublishRow>, val ready: Boolean, val people: List<Asked>, val photos: List<PhotoOk>,
        val size: String, val binding: String, val art: String, val copies: Int, val ownWords: Boolean,
        val pages: Int, val quote: String, val notices: List<String>, val tips: List<String>, val said: String,
    )

    /**
     * "See it as a book" (2026-12-27): the pages as the PC laid them out, which is what its PDF
     * holds. Places are in points; [BookRun.style] is 0 plain, 1 bold, 2 italic, 3 both.
     */
    data class BookRun(val x: Float, val width: Float, val style: Int, val text: String)
    data class BookLine(val y: Float, val size: Float, val runs: List<BookRun>)
    data class Book(
        val pages: List<List<BookLine>>, val width: Float, val height: Float, val font: String,
        val size: String, val warnings: List<String>, val said: String,
    )

    fun book(o: JsonObject?): Book? {
        val width = o.num("width").toFloat()
        val height = o.num("height").toFloat()
        val pages = o.rows("pages") { page ->
            page.rows("lines") { line ->
                val runs = (line["r"] as? JsonArray).orEmpty().mapNotNull { run ->
                    val r = run as? JsonArray ?: return@mapNotNull null
                    if (r.size != 4) return@mapNotNull null
                    BookRun(
                        r[0].text()?.toFloatOrNull() ?: return@mapNotNull null,
                        r[1].text()?.toFloatOrNull() ?: return@mapNotNull null,
                        (r[2].text()?.toIntOrNull() ?: 0).coerceIn(0, 3),
                        r[3].text().orEmpty(),
                    )
                }
                BookLine(line.num("y").toFloat(), line.num("s").toFloat(), runs)
            }
        }
        if (pages.isEmpty() || width <= 0f || height <= 0f) return null
        return Book(pages, width, height, o.str("font"), o.str("size"), o.strings("warnings"), o.str("said"))
    }

    data class CoverQuestion(val id: String, val ask: String, val why: String)

    /** Something that keeps coming back in their story, to tap into the "picture" answer. */
    data class CoverPicture(val words: String, val from: String)
    data class Scene(val name: String, val scene: String, val why: String)
    data class CoverIdeas(val scenes: List<Scene>, val said: String)

    /**
     * The finished prompt. Show [look] and [sent] above any Copy button. [plain] is the
     * version without lettering. Atlas sends none of it anywhere.
     */
    data class CoverPrompt(
        val prompt: String, val plain: String, val look: List<String>, val sent: String,
        val missing: List<String>, val next: List<String>, val how: List<String>, val said: String,
        /** Lines of [look] that quote the owner's private notes. */
        val privateLook: List<String> = emptyList(),
    )

    /** What may be read out on the cover screen: nothing private while family is here. */
    fun looks(p: CoverPrompt, family: Boolean): List<String> =
        if (family) p.look.filter { it !in p.privateLook } else p.look

    /** Whose a board card is, in the board's words. */
    fun whoseCard(by: String): String = when (by) {
        "them" -> "their idea"
        "atlas" -> "Atlas's question"
        else -> "your idea"
    }

    /**
     * The mark to show beside a transcript line running from [at] to [until]. A "Keep out" moment
     * counts wherever it overlaps the line, the PC's own rule; an ordinary mark where it starts.
     */
    fun markFor(marks: List<Mark>, at: Double, until: Double): Mark? =
        marks.firstOrNull { it.out && at <= it.until && until > it.at }
            ?: marks.firstOrNull { !it.out && it.at >= at && it.at < until }

    data class RecordingRow(
        val id: String, val title: String, val about: String, val added: String, val seconds: Double,
        /** "none", "waiting", "working", "failed" or "ready". */
        val transcript: String, val transcriptSaid: String, val marks: Int,
    )

    data class PageRow(
        val id: String, val title: String, val words: Int, val state: String, val since: String,
        val changedSince: Boolean, val changed: String,
    )

    data class Mark(
        val id: String, val rec: String, val at: Double, val words: String, val out: Boolean,
        val until: Double, val title: String,
    )

    data class Fact(
        val id: String, val kind: String, val words: String, val other: String, val from: String,
        val rec: String, val at: Double,
    )

    data class Aside(val id: String, val title: String)

    data class Profile(
        val called: String, val relation: String, val born: String, val place: String, val about: String,
        val photo: String,
    )

    data class Noticed(
        val id: String, val kind: String, val quote: String, val rec: String, val at: Double, val who: String,
        val on: String, val wait: Boolean,
    )

    data class Card(
        val id: String, val text: String, val col: String, val tag: String, val by: String, val on: String,
        val file: String, val page: String, val rec: String, val at: Double,
    )

    data class Care(val id: String, val kind: String, val words: String, val on: String)
    data class Note(val id: String, val words: String, val on: String, val mine: Boolean)
    data class Sitting(val id: String, val on: String, val went: String, val words: String)
    data class FileRow(
        val id: String, val name: String, val picture: Boolean, val bytes: Long, val about: String,
        /** A photo of a page that already has its words typed out. */
        val typed: Boolean = false,
    )

    /** The words read from one photo: [state] is "none", "reading", "failed" or "done". */
    data class Typed(val state: String, val said: String, val text: String, val sha: String, val marks: Int)

    data class Progress(
        val recordedMinutes: Int, val recordings: Int, val transcripts: Int, val words: Int, val pages: Int,
        val agreed: Int, val sittings: Int, val board: Map<String, Int>,
    )

    data class Years(val years: List<Int>, val gaps: List<Pair<Int, Int>>)

    /** The approval card for a transcript or draft: poll the person while [waiting]. */
    data class CardState(val waiting: Boolean, val said: String)

    /** Something Atlas asks instead of guessing (mostly after recordings come in). */
    data class Unsure(
        val id: String, val kind: String, val question: String, val choices: List<String>,
        val rec: String, val speaker: String, val sample: String, val at: Double,
    )

    data class Person(
        val id: String, val name: String, val form: String, val share: String, val consent: String,
        val consentOn: String, val profile: Profile, val goal: String, val notice: Boolean,
        val noticed: List<Noticed>, val board: List<Card>, val care: List<Care>, val notes: List<Note>,
        val sittings: List<Sitting>, val files: List<FileRow>, val recordings: List<RecordingRow>,
        val pages: List<PageRow>, val facts: List<Fact>, val marks: List<Mark>, val asked: List<String>,
        val aside: List<Aside>, val progress: Progress, val next: String, val years: Years, val card: CardState,
        /** The saved cover answers, by key; see [Desk.coverQuestions] and [COVER_KEYS]. */
        val cover: Map<String, String>, val pictures: List<CoverPicture>,
        val tree: Tree, val checkin: CheckinRow,
        val unsure: List<Unsure> = emptyList(),
        /** Mistaken pages moved out of the story. Nothing is deleted; each can be put back. */
        val pagesAside: List<Aside> = emptyList(),
    )

    /** Every answer the cover verb takes. The first six are choice ids, the rest typed words. */
    val COVER_KEYS = listOf(
        "feeling", "look", "colours", "letters", "shape", "place", "title", "subtitle", "author", "picture",
        "detail", "era", "never", "own_feeling", "own_look", "own_colours", "scene",
    )

    data class Line(val i: Int, val at: Double, val speaker: String, val words: String)

    data class RecordingDetail(
        val row: RecordingRow, val lines: List<Line>, val speakers: List<String>, val piece: Double,
        val marks: List<Mark>,
    )

    data class AudioPiece(val from: Double, val seconds: Double, val last: Boolean, val wav: ByteArray)
    data class FilePiece(val type: String, val size: Long, val from: Long, val next: Long, val data: ByteArray)

    data class Sizes(val words: Int, val minutes: Int, val paragraphs: Int, val sentences: Int, val average: Int)

    data class PageDoc(
        val id: String, val title: String, val text: String, val sha: String, val state: String,
        val since: String, val changedSince: Boolean, val stage: String, val stageSay: String,
        val tryKinds: List<String>, val sizes: Sizes,
    )

    /** One thing a check, a reader or the source check points at. */
    data class PageNote(val kind: String, val para: Int, val quote: String, val say: String, val why: String)
    data class Outline(val n: Int, val kind: String, val does: String)

    data class Feedback(
        val said: String, val notes: List<PageNote>, val good: PageNote?, val paragraphs: List<Outline>,
        val questions: List<String>, val part: Int, val parts: Int, val sizes: Sizes?,
        val eyes: List<EyeNote> = emptyList(), val viewpoint: String = "",
        val people: List<Named> = emptyList(), val differ: List<Fact> = emptyList(),
    )

    data class Listened(
        val said: String, val line: Line?, val why: String, val question: String, val answer: String,
        val lines: List<Line>,
    )

    data class Step(val title: String, val lines: List<String>)
    data class Plan(val steps: List<Step>, val said: String)

    data class Prepared(
        val help: String, val first: String, val easy: List<String>, val deeper: List<String>,
        val wayOut: String, val said: String,
    )

    data class Together(val cards: List<String>, val why: String)
    data class Angle(val id: String, val name: String, val about: String, val why: String)
    data class Sparked(
        val help: String, val questions: List<String>, val together: List<Together>, val angle: Angle?,
        val said: String,
    )

    data class CheckRow(val must: Boolean, val ok: Boolean, val say: String, val todo: String, val page: String)
    data class FinalCheck(val rows: List<CheckRow>, val ready: Boolean, val goal: String, val said: String)

    /** A spot in a page for reading aloud; [real] plays the person's own recording instead. */
    data class Real(val rec: String, val from: Double, val until: Double)
    data class Piece(
        val from: Int, val to: Int, val text: String, val talk: Boolean, val rest: Double, val real: Real?,
    )

    /** One POST's result. [said] is the PC's sentence as it came (blank when it sent none). */
    data class Answer(
        val ok: Boolean, val said: String, val body: JsonObject? = null, val code: Int = 0,
    )

    // ------------------------------------------------------------ reading ----

    private fun JsonObject?.str(k: String): String {
        val p = this?.get(k) as? JsonPrimitive ?: return ""
        return p.contentOrNull.orEmpty()
    }

    private fun JsonObject?.num(k: String): Double = (this?.get(k) as? JsonPrimitive)?.doubleOrNull ?: 0.0
    private fun JsonObject?.int(k: String): Int = num(k).toInt()
    private fun JsonObject?.long(k: String): Long = num(k).toLong()
    private fun JsonObject?.yes(k: String): Boolean = (this?.get(k) as? JsonPrimitive)?.booleanOrNull == true
    private fun JsonObject?.obj(k: String): JsonObject? = this?.get(k) as? JsonObject

    private fun JsonElement?.text(): String? = (this as? JsonPrimitive)?.contentOrNull

    private fun JsonObject?.strings(k: String): List<String> =
        (this?.get(k) as? JsonArray).orEmpty().mapNotNull { it.text() }

    private fun <T> JsonObject?.rows(k: String, read: (JsonObject) -> T): List<T> =
        (this?.get(k) as? JsonArray).orEmpty().mapNotNull { (it as? JsonObject)?.let(read) }

    private fun choices(o: JsonObject?, k: String): List<Choice> =
        o.rows(k) { Choice(it.str("id"), it.str("name"), it.str("about").ifEmpty { it.str("tip") }) }

    fun desk(o: JsonObject?): Desk? {
        if (o == null || o.str("state").isEmpty()) return null
        return Desk(
            available = true, state = o.str("state"), folder = o.str("folder"), said = o.str("said"),
            intro = o.str("intro"), choices = o.strings("choices"),
            people = o.rows("people") { p ->
                PersonRow(
                    p.str("id"), p.str("name"), p.str("form"), p.str("share"), p.str("called"), p.str("relation"),
                    p.str("photo"), p.int("cards"), p.str("consent"), p.int("recordings"), p.int("pages"),
                    p.str("next"), p.yes("broken"), tree(p.obj("tree")), checkinRow(p.obj("checkin")),
                )
            },
            forms = choices(o, "forms"), shares = choices(o, "shares"), consents = choices(o, "consents"),
            factKinds = choices(o, "fact_kinds"),
            prompts = o.rows("prompts") { Titled(it.str("title"), it.strings("questions")) },
            manners = choices(o, "manners"), voices = choices(o, "voices"), columns = choices(o, "columns"),
            tags = choices(o, "tags"), careKinds = choices(o, "care_kinds"), goals = choices(o, "goals"),
            noticedKinds = choices(o, "noticed_kinds"), went = choices(o, "went"),
            pageStates = choices(o, "page_states"), angles = choices(o, "angles"),
            guide = o.rows("guide") { Titled(it.str("title"), it.strings("lines")) },
            careSaid = o.str("care_said"),
            coverChoices = o.obj("cover_choices")?.let { c -> c.keys.associateWith { choices(c, it) } }.orEmpty(),
            coverQuestions = o.rows("cover_questions") {
                CoverQuestion(it.str("id"), it.str("ask"), it.str("why"))
            },
            every = choices(o, "every"),
            treeStages = o.rows("tree_stages") { Titled(it.str("name"), listOf(it.str("say"))) },
            eyes = choices(o, "eyes"), printSizes = choices(o, "print_sizes"), bindings = choices(o, "bindings"),
            coverArtFrom = choices(o, "cover_art_from"), peopleAnswers = choices(o, "people_answers"),
            treeKinds = choices(o, "tree_kinds"), fruitTrees = choices(o, "fruit_trees"),
            leafyTrees = choices(o, "leafy_trees"),
            presetOffer = o.obj("preset_offer")?.let { f ->
                PresetOffer(
                    f.str("line"), f.str("why"),
                    f.rows("choices") { Choice(it.str("id"), it.str("label"), "") },
                )
            },
        )
    }

    /** A PC without the feature: the screen shows [MISSING]. */
    val NO_DESK = Desk(
        false, "", "", MISSING, "", emptyList(), emptyList(), emptyList(), emptyList(), emptyList(), emptyList(),
        emptyList(), emptyList(), emptyList(), emptyList(), emptyList(), emptyList(), emptyList(), emptyList(),
        emptyList(), emptyList(), emptyList(), emptyList(), "", emptyMap(), emptyList(),
        emptyList(), emptyList(),
    )

    fun recordingRow(o: JsonObject) = RecordingRow(
        o.str("id"), o.str("title"), o.str("about"), o.str("added"), o.num("seconds"), o.str("transcript"),
        o.str("transcript_said"), o.int("marks"),
    )

    private fun mark(o: JsonObject) = Mark(
        o.str("id"), o.str("rec"), o.num("at"), o.str("words"), o.yes("out"), o.num("until"), o.str("title"),
    )

    private fun line(o: JsonObject) = Line(o.int("i"), o.num("at"), o.str("speaker"), o.str("words"))

    fun cardState(o: JsonObject?) = CardState(o.yes("waiting"), o.str("said"))

    fun person(o: JsonObject?): Person? {
        if (o == null || o.str("id").isEmpty()) return null
        val prof = o.obj("profile")
        val prog = o.obj("progress")
        val yrs = o.obj("years")
        return Person(
            id = o.str("id"), name = o.str("name"), form = o.str("form"), share = o.str("share"),
            consent = o.str("consent"), consentOn = o.str("consent_on"),
            profile = Profile(
                prof.str("called"), prof.str("relation"), prof.str("born"), prof.str("place"), prof.str("about"),
                prof.str("photo"),
            ),
            goal = o.str("goal"), notice = (o["notice"] as? JsonPrimitive)?.booleanOrNull != false,
            noticed = o.rows("noticed") {
                Noticed(
                    it.str("id"), it.str("kind"), it.str("quote"), it.str("rec"), it.num("at"), it.str("who"),
                    it.str("on"), it.yes("wait"),
                )
            },
            board = o.rows("board") {
                Card(
                    it.str("id"), it.str("text"), it.str("col"), it.str("tag"), it.str("by"), it.str("on"),
                    it.str("file"), it.str("page"), it.str("rec"), it.num("at"),
                )
            },
            care = o.rows("care") { Care(it.str("id"), it.str("kind"), it.str("words"), it.str("on")) },
            notes = o.rows("notes") { Note(it.str("id"), it.str("words"), it.str("on"), it.yes("mine")) },
            sittings = o.rows("sittings") {
                Sitting(it.str("id"), it.str("on"), it.str("went"), it.str("words"))
            },
            files = o.rows("files") {
                FileRow(
                    it.str("id"), it.str("name"), it.yes("picture"), it.long("bytes"), it.str("about"),
                    it.yes("typed"),
                )
            },
            recordings = o.rows("recordings", ::recordingRow),
            pages = o.rows("pages") {
                PageRow(
                    it.str("id"), it.str("title"), it.int("words"), it.str("state"), it.str("since"),
                    it.yes("changed_since"), it.str("changed"),
                )
            },
            facts = o.rows("facts") {
                Fact(
                    it.str("id"), it.str("kind"), it.str("words"), it.str("other"), it.str("from"), it.str("rec"),
                    it.num("at"),
                )
            },
            marks = o.rows("marks", ::mark), asked = o.strings("asked"),
            aside = o.rows("aside") { Aside(it.str("id"), it.str("title")) },
            pagesAside = o.rows("pages_aside") { Aside(it.str("id"), it.str("title")) },
            progress = Progress(
                prog.int("recorded_minutes"), prog.int("recordings"), prog.int("transcripts"), prog.int("words"),
                prog.int("pages"), prog.int("agreed"), prog.int("sittings"),
                prog.obj("board")?.mapValues { (_, v) -> v.text()?.toDoubleOrNull()?.toInt() ?: 0 }.orEmpty(),
            ),
            next = o.str("next"),
            years = Years(
                yrs.strings("years").mapNotNull { it.toDoubleOrNull()?.toInt() },
                (yrs?.get("gaps") as? JsonArray).orEmpty().mapNotNull { g ->
                    val two = (g as? JsonArray).orEmpty().mapNotNull { it.text()?.toDoubleOrNull()?.toInt() }
                    if (two.size == 2) two[0] to two[1] else null
                },
            ),
            card = cardState(o.obj("card")),
            cover = o.obj("cover")?.mapValues { (_, v) -> v.text().orEmpty() }.orEmpty(),
            pictures = o.rows("pictures") { CoverPicture(it.str("words"), it.str("from")) },
            tree = tree(o.obj("tree")), checkin = checkinRow(o.obj("checkin")),
            unsure = o.rows("unsure") {
                Unsure(
                    it.str("id"), it.str("kind"), it.str("question"), it.strings("choices"), it.str("rec"),
                    it.str("speaker"), it.str("sample"), it.num("at"),
                )
            },
        )
    }

    fun recordingDetail(o: JsonObject?): RecordingDetail? {
        if (o == null || o.str("id").isEmpty()) return null
        return RecordingDetail(
            recordingRow(o), o.rows("lines", ::line), o.strings("speakers"), o.num("piece"),
            o.rows("marks", ::mark),
        )
    }

    private fun bytes(b64: String): ByteArray =
        runCatching { Base64.getDecoder().decode(b64) }.getOrDefault(ByteArray(0))

    fun audioPiece(o: JsonObject?): AudioPiece? {
        if (o == null || o["from"] == null) return null
        return AudioPiece(o.num("from"), o.num("seconds"), o.yes("last"), bytes(o.str("wav")))
    }

    fun filePiece(o: JsonObject?): FilePiece? {
        if (o == null || o["data"] == null) return null
        return FilePiece(o.str("type"), o.long("size"), o.long("from"), o.long("next"), bytes(o.str("data")))
    }

    fun typed(o: JsonObject?): Typed? {
        if (o == null || o.str("state").isEmpty()) return null
        return Typed(o.str("state"), o.str("said"), o.str("text"), o.str("sha"), o.int("marks"))
    }

    fun sizes(o: JsonObject?) = Sizes(
        o.int("words"), o.int("minutes"), o.int("paragraphs"), o.int("sentences"), o.int("average"),
    )

    fun page(o: JsonObject?): PageDoc? {
        if (o == null || o.str("id").isEmpty() || o["text"] == null) return null
        val ed = o.obj("editor")
        return PageDoc(
            o.str("id"), o.str("title"), o.str("text"), o.str("sha"), o.str("state"), o.str("since"),
            o.yes("changed_since"), ed.str("stage"), ed.str("say"), ed.strings("try"), sizes(o.obj("sizes")),
        )
    }

    private fun pageNote(o: JsonObject) =
        PageNote(o.str("kind"), o.int("para"), o.str("quote"), o.str("say"), o.str("why"))

    fun feedback(o: JsonObject?) = Feedback(
        said = o.str("said"), notes = o.rows("notes", ::pageNote), good = o.obj("good")?.let(::pageNote),
        paragraphs = o.rows("paragraphs") { Outline(it.int("n"), it.str("kind"), it.str("does")) },
        questions = o.strings("questions"), part = o.int("part"), parts = o.int("parts"),
        sizes = o.obj("sizes")?.let(::sizes),
        eyes = if (o.str("viewpoint").isEmpty()) {
            emptyList()
        } else {
            o.rows("notes") { EyeNote(it.str("quote"), it.str("might"), it.str("ask")) }
        },
        viewpoint = o.str("viewpoint"),
        people = o.rows("people") { Named(it.str("name"), it.strings("lines"), it.int("times")) },
        differ = o.rows("differ") {
            Fact(
                it.str("id"), it.str("kind"), it.str("words"), it.str("other"), it.str("from"), it.str("rec"),
                it.num("at"),
            )
        },
    )

    fun publish(o: JsonObject?): Publish {
        val kept = o.obj("kept")
        return Publish(
            rows = o.rows("rows") { PublishRow(it.yes("ok"), it.str("say"), it.str("do")) },
            ready = o.yes("ready"),
            people = o.rows("people") { Asked(it.str("name"), it.str("answer")) },
            photos = o.rows("photos") { PhotoOk(it.str("id"), it.str("name"), it.yes("ok")) },
            size = kept.str("size"), binding = kept.str("binding"), art = kept.str("art"),
            copies = kept.int("copies"), ownWords = kept.yes("own_words"), pages = o.int("pages"),
            quote = o.str("quote"), notices = o.strings("notices"), tips = o.strings("tips"), said = o.str("said"),
        )
    }

    fun listened(o: JsonObject?) = Listened(
        o.str("said"), o.obj("line")?.let(::line), o.str("why"), o.str("question"), o.str("answer"),
        o.rows("lines", ::line),
    )

    fun plan(o: JsonObject?) = Plan(o.rows("steps") { Step(it.str("title"), it.strings("lines")) }, o.str("said"))

    fun prepared(o: JsonObject?) = Prepared(
        o.str("help"), o.str("first"), o.strings("easy"), o.strings("deeper"), o.str("way_out"), o.str("said"),
    )

    fun sparked(o: JsonObject?) = Sparked(
        o.str("help"), o.strings("questions"),
        o.rows("together") { Together(it.strings("cards"), it.str("why")) },
        o.obj("angle")?.let { Angle(it.str("id"), it.str("name"), it.str("about"), it.str("why")) },
        o.str("said"),
    )

    fun finalCheck(o: JsonObject?) = FinalCheck(
        o.rows("rows") { CheckRow(it.yes("must"), it.yes("ok"), it.str("say"), it.str("do"), it.str("page")) },
        o.yes("ready"), o.str("goal"), o.str("said"),
    )

    fun pieces(o: JsonObject?): List<Piece> = o.rows("pieces") { p ->
        val r = p.obj("real")
        Piece(
            p.int("from"), p.int("to"), p.str("text"), p.yes("talk"), p.num("rest"),
            r?.let { Real(it.str("rec"), it.num("from"), it.num("until")) },
        )
    }

    fun tree(o: JsonObject?) = Tree(
        o.int("stage"), o.int("stages").takeIf { it > 0 } ?: 8, o.str("name"), o.str("say"), o.str("next"),
        o.int("roots"), o.int("branches"), o.int("leaves"), o.int("blossoms"), o.int("fruit"), o.long("seed"),
        (o?.get("fullness") as? JsonPrimitive)?.doubleOrNull ?: 1.0, o.str("kind").ifEmpty { "atlas" },
        o.str("picked").ifEmpty { "atlas" },
    )

    fun checkinRow(o: JsonObject?) = CheckinRow(
        o.str("every").ifEmpty { "off" }, o.str("last"),
        (o?.get("days") as? JsonPrimitive)?.doubleOrNull?.toInt(), o.yes("due"),
    )

    fun checkIn(o: JsonObject?) = CheckIn(
        o.str("said"), o.strings("lines"), o.str("question"), o.str("step"), tree(o.obj("tree")),
        checkinRow(o.obj("checkin")),
    )

    fun presetAnswerBody(act: String): String = buildJsonObject {
        put("do", "preset_answer")
        put("act", act)
    }.toString()

    fun coverIdeas(o: JsonObject?) = CoverIdeas(
        o.rows("scenes") { Scene(it.str("name"), it.str("scene"), it.str("why")) }, o.str("said"),
    )

    fun coverPrompt(o: JsonObject?) = CoverPrompt(
        o.str("prompt"), o.str("plain"), o.strings("look"), o.str("sent"), o.strings("missing"),
        o.strings("next"), o.strings("how"), o.str("said"), o.strings("private_look"),
    )

    fun dictated(o: JsonObject?): String = o.str("words")
    fun sound(o: JsonObject?): ByteArray = bytes(o.str("wav"))
    fun uploadId(o: JsonObject?): String = o.str("upload")
    fun said(o: JsonObject?): String = o.str("said")
    fun madeId(o: JsonObject?, key: String): String = o.str(key)
    fun sha(o: JsonObject?): String = o.str("sha")

    /** One POST's reading. The PC's sentence is kept as it came. */
    fun answer(reply: Quiz.Reply): Answer {
        val o = reply.body
        val ok = reply.code in 200..299 && o.yes("ok")
        var said = said(o)
        if (said.isEmpty() && !ok) {
            said = if (reply.code == 404 || reply.code == 501) MISSING else UNREADABLE
        }
        return Answer(ok, said, o, reply.code)
    }

    // ------------------------------------------------------------- reads ----

    private fun q(s: String) = java.net.URLEncoder.encode(s, "UTF-8")

    fun deskPath() = "$PATH?what=desk"
    fun personPath(person: String) = "$PATH?what=person&person=${q(person)}"
    fun recordingPath(person: String, rec: String) = "$PATH?what=recording&person=${q(person)}&rec=${q(rec)}"
    fun audioPath(person: String, rec: String, from: Double) =
        "$PATH?what=audio&person=${q(person)}&rec=${q(rec)}&from=${Math.round(from * 1000) / 1000.0}"
    fun filePath(person: String, file: String, from: Long) =
        "$PATH?what=file&person=${q(person)}&file=${q(file)}&from=$from"
    fun pagePath(person: String, page: String) = "$PATH?what=page&person=${q(person)}&page=${q(page)}"
    fun typedPath(person: String, file: String) = "$PATH?what=typed&person=${q(person)}&file=${q(file)}"
    fun bookPath(person: String) = "$PATH?what=book&person=${q(person)}"
    fun bookPdfPath(person: String, file: String, from: Long) =
        "$PATH?what=book_pdf&person=${q(person)}&file=${q(file)}&from=$from"

    /**
     * "Show me Nana's story as a book" asked in chat: `story_book` in X-Jarvis-Route names the
     * person by their opaque desk id. Returns the place to open, or null.
     */
    fun bookFromRoute(header: String?): String? {
        if (header.isNullOrBlank()) return null
        val o = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }.getOrNull()
        val id = o.str("story_book")
        return if (id.matches(Regex("p_[0-9a-f]{1,40}"))) BOOK_PLACE + id else null
    }

    const val BOOK_PLACE = "story-book:"

    // ------------------------------------------------------------ bodies ----

    /** Any verb. Null values are left out. */
    fun body(verb: String, person: String? = null, more: JsonObjectBuilder.() -> Unit = {}): String =
        buildJsonObject {
            put("do", verb)
            if (person != null) put("person", person)
            more()
        }.toString()

    private fun JsonObjectBuilder.opt(k: String, v: String?) {
        if (v != null) put(k, v)
    }

    fun setupBody(folder: Int) = body("setup") { put("folder", folder) }

    fun personAddBody(name: String, form: String?, share: String?, consent: String?, treeKind: String? = null) =
        body("person_add") {
            put("name", name)
            opt("form", form)
            opt("share", share)
            opt("consent", consent)
            opt("tree_kind", treeKind)
        }

    fun personSetBody(
        person: String, form: String?, share: String?, consent: String?, asked: String?, treeKind: String? = null,
    ) = body("person_set", person) {
        opt("tree_kind", treeKind)
        opt("form", form)
        opt("share", share)
        opt("consent", consent)
        opt("asked", asked)
    }

    fun profileBody(
        person: String, called: String?, relation: String?, born: String?, place: String?, about: String?,
        photo: String?, goal: String?, notice: Boolean?,
    ) = body("profile", person) {
        opt("called", called)
        opt("relation", relation)
        opt("born", born)
        opt("place", place)
        opt("about", about)
        opt("photo", photo)
        opt("goal", goal)
        if (notice != null) put("notice", notice)
    }

    fun uploadStartBody(
        person: String, name: String, bytes: Long, title: String, recorded: Boolean, intoFiles: Boolean,
    ) = body("upload_start", person) {
        put("name", name)
        put("bytes", bytes)
        put("title", title)
        put("recorded", recorded)
        if (intoFiles) put("into", "files")
    }

    fun uploadChunkBody(upload: String, seq: Int, data: ByteArray, count: Int = data.size) = body("upload_chunk") {
        put("upload", upload)
        put("seq", seq)
        put("data", Base64.getEncoder().encodeToString(if (count == data.size) data else data.copyOf(count)))
    }

    /** [bytes] is every byte sent: the PC refuses to save when it does not match. */
    fun uploadFinishBody(upload: String, bytes: Long, cancel: Boolean = false) = body("upload_finish") {
        put("upload", upload)
        put("bytes", bytes)
        if (cancel) put("cancel", true)
    }

    fun makeBody(person: String, what: String, rec: String?, words: String?) = body("make", person) {
        put("what", what)
        opt("rec", rec)
        opt("words", words)
    }

    fun markBody(person: String, rec: String, at: Double, words: String, out: Boolean, until: Double?) =
        body("mark", person) {
            put("rec", rec)
            put("at", at)
            put("words", words)
            if (out) put("out", true)
            if (until != null) put("until", until)
        }

    fun removeBody(verb: String, person: String, id: String) = body(verb, person) { put("remove", id) }

    fun factBody(
        person: String, kind: String, words: String, other: String?, from: String?, rec: String?, at: Double?,
    ) = body("fact", person) {
        put("kind", kind)
        put("words", words)
        opt("other", other)
        opt("from", from)
        opt("rec", rec)
        if (at != null) put("at", at)
    }

    fun cardBody(
        person: String, id: String?, text: String?, col: String?, tag: String?, by: String?, before: String?,
        file: String?, page: String?, rec: String?, at: Double?,
    ) = body("card", person) {
        opt("id", id)
        opt("text", text)
        opt("col", col)
        opt("tag", tag)
        opt("by", by)
        opt("before", before)
        opt("file", file)
        opt("page", page)
        opt("rec", rec)
        if (at != null) put("at", at)
    }

    fun pageOrderBody(person: String, pages: List<String>) = body("page_order", person) {
        putJsonArray("pages") { pages.forEach { add(it) } }
    }

    /** Saves some cover answers; a blank value clears that one. Unknown keys are left out. */
    fun coverBody(person: String, answers: Map<String, String>) = body("cover", person) {
        answers.forEach { (k, v) -> if (k in COVER_KEYS) put(k, v) }
    }

    fun sparkBody(person: String, cards: List<String>) = body("spark", person) {
        if (cards.isNotEmpty()) putJsonArray("cards") { cards.forEach { add(it) } }
    }

    // --------------------------------------------------- sizes and timing ----

    /** How many pieces of at most [CHUNK] bytes a file of [bytes] makes. */
    fun chunkCount(bytes: Long): Int = if (bytes <= 0) 0 else ((bytes + CHUNK - 1) / CHUNK).toInt()

    /** Where piece [seq] (from 1) starts and how long it is. */
    fun chunkAt(bytes: Long, seq: Int): Pair<Long, Int> {
        val start = (seq - 1L) * CHUNK
        return start to (bytes - start).coerceIn(0L, CHUNK.toLong()).toInt()
    }

    /** True when the WAV may be sent for dictation. */
    fun dictationFits(wavBytes: Int): Boolean = wavBytes in 45..DICTATE_MAX_BYTES

    enum class Retry { DONE, AGAIN, RESTART, GIVE_UP }

    /**
     * What to do after one upload call. No answer (PC off) or a busy PC is tried
     * again with the same `seq`; "start it again" (404 or a missing piece, 409)
     * starts the upload over; anything else is a plain refusal.
     */
    fun retryAfter(code: Int?, tries: Int, ok: Boolean): Retry = when {
        ok -> Retry.DONE
        code == null || code == 0 || code >= 500 -> if (tries < 3) Retry.AGAIN else Retry.GIVE_UP
        code == 404 || code == 409 -> Retry.RESTART
        else -> Retry.GIVE_UP
    }

    /** The wait before try number [tries] (1, 2, 3...). */
    fun retryWaitMs(tries: Int): Long = 1000L * (1 shl (tries - 1).coerceIn(0, 4))

    /** The start of the next 15 second piece to ask for after [piece], or null at the end. */
    fun nextFrom(piece: AudioPiece, until: Double?): Double? {
        val next = piece.from + piece.seconds
        return when {
            piece.last || piece.seconds <= 0 -> null
            until != null && next >= until - 0.05 -> null
            else -> next
        }
    }

    // ------------------------------------------------------------ sending ----

    /** Where the bytes of the file being sent come from. */
    fun interface Source {
        /** Exactly [length] bytes from [start]. */
        fun read(start: Long, length: Int): ByteArray
    }

    /** Kept by the caller so that a send that stopped half way carries on. */
    class SendState(var upload: String = "", var seq: Int = 0, var finishing: Boolean = false)

    data class Sent(val ok: Boolean, val said: String, val body: JsonObject? = null)

    const val NO_ANSWER = "Your PC did not answer, so it is still on this phone. Press Send when the PC is on."
    const val MAYBE_SENT = "The PC may already have it. Open the person on the PC before sending it again."

    /**
     * upload_start, the pieces in order, then upload_finish. A piece that gets no answer is
     * sent again with the same `seq`; the PC answers "already have it" if it did arrive.
     * [post] returns null when the PC did not answer.
     */
    suspend fun send(
        startBody: String,
        total: Long,
        source: Source,
        state: SendState,
        post: suspend (String) -> Quiz.Reply?,
        pause: suspend (Long) -> Unit,
        onSent: (Long) -> Unit = {},
    ): Sent {
        var restarts = 0
        var tries = 0
        while (true) {
            val body: String
            var seq = 0
            val finishing = state.upload.isNotEmpty() && state.seq >= chunkCount(total)
            when {
                state.upload.isEmpty() -> body = startBody
                !finishing -> {
                    seq = state.seq + 1
                    val (start, length) = chunkAt(total, seq)
                    body = uploadChunkBody(state.upload, seq, source.read(start, length))
                }
                else -> body = uploadFinishBody(state.upload, total)
            }
            val reply = post(body)
            val got = reply?.let(::answer)
            if (finishing && got?.ok != true && (reply == null || reply.code >= 500)) state.finishing = true
            tries++
            when (retryAfter(reply?.code, tries, got?.ok == true)) {
                Retry.DONE -> {
                    tries = 0
                    when {
                        finishing -> {
                            state.upload = ""
                            state.seq = 0
                            state.finishing = false
                            return Sent(true, got!!.said, got.body)
                        }
                        seq > 0 -> {
                            state.seq = seq
                            onSent(minOf(total, seq.toLong() * CHUNK))
                        }
                        else -> {
                            state.upload = uploadId(got!!.body)
                            state.seq = 0
                            if (state.upload.isEmpty()) return Sent(false, UNREADABLE)
                        }
                    }
                }
                Retry.AGAIN -> pause(retryWaitMs(tries))
                Retry.RESTART -> {
                    val starting = state.upload.isEmpty()
                    // A finish the PC no longer knows may have been done, so it is not sent twice.
                    // 409 is the PC saying it is not saved ("not all of it arrived"): start over.
                    val maybe = state.finishing && reply?.code == 404
                    if (reply?.code == 409 && state.upload.isNotEmpty()) {
                        post(uploadFinishBody(state.upload, total, cancel = true))
                    }
                    state.upload = ""
                    state.seq = 0
                    state.finishing = false
                    tries = 0
                    if (maybe) return Sent(false, MAYBE_SENT)
                    if (starting || ++restarts > 1) return Sent(false, got!!.said, got.body)
                }
                Retry.GIVE_UP -> return Sent(false, got?.said?.ifEmpty { null } ?: NO_ANSWER, got?.body)
            }
        }
    }
}
