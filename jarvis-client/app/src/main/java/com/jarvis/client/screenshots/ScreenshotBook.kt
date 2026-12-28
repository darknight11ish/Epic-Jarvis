package com.jarvis.client.screenshots

import kotlinx.serialization.Serializable
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * "Screenshots on this phone" (2026-12-27, the owner: "I take a ton of
 * screenshots with tons of information and it's hard to manage", and "I don't
 * want my screenshots to be scanned by a cloud model").
 *
 * The phone reads the words in its own screenshots with Tesseract, on the
 * phone, and keeps them here: search, sorting by kind and date, collections,
 * notes, and a date offered to the calendar. Nothing in this package has any
 * internet code (ScreenshotsStayHereTest pins that).
 *
 * This file is the plain logic, pure JVM, tested by ScreenshotBookTest.
 */
@Serializable
data class Shot(
    /** The picture's id in the phone's media library. */
    val id: Long,
    val name: String,
    val takenAt: Long,
    val size: Long,
    /** The words read from it, with passwords and card numbers hidden. */
    val words: String = "",
    val note: String = "",
    val collections: List<String> = emptyList(),
    /** The picture was deleted from inside Atlas; its words are kept. */
    val pictureGone: Boolean = false,
    /** Reading failed; it is not retried until the picture changes. */
    val failed: Boolean = false,
)

/** A screenshot the media library has, before it is read. */
data class Found(val id: Long, val name: String, val takenAt: Long, val size: Long)

/** What a screenshot looks like it is about, by plain word rules. */
enum class Kind(val label: String) {
    RECEIPT("Receipts"),
    CODE("Codes"),
    EVENT("Dates"),
    PLACE("Places"),
    LINK("Links"),
}

enum class Since(val label: String, val days: Long? = null) {
    ALL("All"),
    WEEK("7 days", 7),
    MONTH("30 days", 30),
    YEAR("Year", 365),
}

object ScreenshotBook {

    /** The most screenshots kept; the oldest are left out past this. */
    const val MAX = 5000
    /** The most words kept per screenshot, in characters. */
    const val MAX_WORDS = 4000
    const val MAX_NOTE = 500
    const val MAX_COLLECTION = 30

    private val TOKEN = Regex("[a-z0-9]+")
    private val SKIP = setOf(
        "a", "an", "the", "of", "in", "on", "with", "and", "or", "my", "me", "to", "for", "by", "some",
        "any", "that", "this", "are", "is", "was", "were", "it", "screenshot", "screenshots", "says",
        "say", "saying", "about", "showing", "phone", "find", "show",
    )

    fun tokens(text: String): List<String> = TOKEN.findAll(text.lowercase()).map { it.value }.toList()

    private val MONEY = Regex("""[$€£]\s?\d|\d[.,]\d{2}\s?(usd|eur|gbp)\b""", RegexOption.IGNORE_CASE)
    private val RECEIPT_WORDS = setOf("total", "subtotal", "receipt", "paid", "order", "tax", "invoice", "payment")
    private val CODE_WORDS = listOf(
        "code", "confirmation", "booking", "reference", "tracking", "order number", "order no", "pin", "ref",
    )
    private val LONGISH = Regex("""\b(?=\w*\d)[A-Z0-9]{4,}\b""")
    private val STREET = Regex(
        """\b\d{1,5}\s+[A-Z][\w']*(\s+[A-Z][\w']*){0,3}\s+(Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Drive|Dr|Lane|Ln|Way|Court|Ct|Place|Pl|Highway|Hwy)\b\.?""",
    )
    private val LINK = Regex("""\b(https?://|www\.)\S+""", RegexOption.IGNORE_CASE)

    fun kinds(shot: Shot): Set<Kind> {
        val text = shot.words
        val lower = text.lowercase()
        val words = tokens(text).toSet()
        val out = mutableSetOf<Kind>()
        if (MONEY.containsMatchIn(text) && words.any { it in RECEIPT_WORDS }) out += Kind.RECEIPT
        if (LONGISH.containsMatchIn(text) && CODE_WORDS.any { Regex("\\b${Regex.escape(it)}\\b").containsMatchIn(lower) }) {
            out += Kind.CODE
        }
        if (ScreenshotDates.mentions(text)) out += Kind.EVENT
        if (STREET.containsMatchIn(text)) out += Kind.PLACE
        if (LINK.containsMatchIn(text)) out += Kind.LINK
        return out
    }

    /** The first line that reads like a heading, else the file name. */
    fun title(shot: Shot): String {
        val line = shot.words.lineSequence().map { it.trim() }.firstOrNull { l ->
            l.length >= 4 && l.count { it.isLetter() } * 2 >= l.length
        } ?: return shot.name.substringBeforeLast('.')
        return if (line.length <= 60) line else line.take(57).trimEnd() + "..."
    }

    /** The line holding the most of the asked words, or "". */
    fun bestLine(words: String, query: String): String {
        val want = tokens(query).filter { it !in SKIP }.toSet()
        if (want.isEmpty()) return ""
        val line = words.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }
            .maxByOrNull { l -> tokens(l).toSet().count { it in want } } ?: return ""
        if (tokens(line).none { it in want }) return ""
        return if (line.length <= 120) line else line.take(117).trimEnd() + "..."
    }

    /**
     * Newest first. With a [query], only shots holding at least half of its
     * words (in what was read, the note, a collection or the file name), the
     * best first.
     */
    fun search(
        shots: List<Shot>,
        query: String = "",
        kind: Kind? = null,
        collection: String? = null,
        since: Since = Since.ALL,
        now: Long = System.currentTimeMillis(),
    ): List<Shot> {
        val from = since.days?.let { now - it * 86_400_000L }
        val kept = shots.filter { s ->
            (from == null || s.takenAt >= from) &&
                (kind == null || kind in kinds(s)) &&
                (collection == null || collection in s.collections)
        }
        val want = tokens(query).filter { it !in SKIP }.toSet()
        if (want.isEmpty()) {
            // A query of only filler words asks for nothing in particular.
            return if (query.isBlank()) kept.sortedByDescending { it.takenAt } else emptyList()
        }
        val phrase = tokens(query).joinToString(" ", " ", " ")
        return kept.mapNotNull { s ->
            val have = tokens(listOf(s.words, s.note, s.collections.joinToString(" "), s.name).joinToString("\n"))
            val set = have.toSet()
            val share = want.count { it in set }.toDouble() / want.size
            if (share < 0.5) return@mapNotNull null
            val exact = if (have.joinToString(" ", " ", " ").contains(phrase)) 1 else 0
            s to share + exact
        }.sortedWith(compareByDescending<Pair<Shot, Double>> { it.second }.thenByDescending { it.first.takenAt })
            .map { it.first }
    }

    /** Collection names with how many are in each, most first. */
    fun collections(shots: List<Shot>): List<Pair<String, Int>> =
        shots.flatMap { it.collections }.groupingBy { it }.eachCount()
            .entries.sortedWith(compareByDescending<Map.Entry<String, Int>> { it.value }.thenBy { it.key })
            .map { it.key to it.value }

    fun cleanCollection(name: String): String = name.trim().replace(Regex("\\s+"), " ").take(MAX_COLLECTION)

    /**
     * What the media library has now, against what is kept: the pictures still
     * to read. A picture removed outside Atlas drops its words; one removed
     * inside Atlas ([Shot.pictureGone]) keeps them. A changed picture (cropped,
     * say) is read again, and keeps its note and collections ([merge]).
     */
    fun plan(kept: List<Shot>, found: List<Found>): Pair<List<Shot>, List<Found>> {
        val newest = found.sortedByDescending { it.takenAt }.take(MAX)
        val byId = newest.associateBy { it.id }
        val stay = kept.filter { s -> s.pictureGone || s.id in byId }
        val sizes = stay.associate { it.id to it.size }
        return stay to newest.filter { sizes[it.id] != it.size }
    }

    /** [kept] with [fresh] readings put in, newest first, keeping each note and collections. */
    fun merge(kept: List<Shot>, fresh: List<Shot>): List<Shot> {
        val old = kept.associateBy { it.id }
        val ids = fresh.map { it.id }.toSet()
        val added = fresh.map { s ->
            val before = old[s.id] ?: return@map s
            s.copy(note = before.note, collections = before.collections)
        }
        return (kept.filter { it.id !in ids } + added).sortedByDescending { it.takenAt }.take(MAX)
    }
}

/** A date written in a screenshot, for "Add to calendar". Month names, 2027-01-05 and US 1/5/2027. */
object ScreenshotDates {

    private const val MONTHS = "jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|" +
        "aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
    private val MONTH_DAY = Regex("""\b($MONTHS)\.?\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(20\d\d))?\b""", RegexOption.IGNORE_CASE)
    private val DAY_MONTH = Regex("""\b(\d{1,2})(?:st|nd|rd|th)?\s+($MONTHS)\b\.?(?:,?\s+(20\d\d))?""", RegexOption.IGNORE_CASE)
    private val ISO = Regex("""\b(20\d\d)-(\d\d)-(\d\d)\b""")
    private val US = Regex("""\b(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)\b""")
    private val TIME = Regex("""\b(\d{1,2})(?::(\d\d))?\s?([ap])\.?m\.?(?!\w)|\b([01]?\d|2[0-3]):([0-5]\d)\b""", RegexOption.IGNORE_CASE)

    fun mentions(text: String): Boolean =
        MONTH_DAY.containsMatchIn(text) || DAY_MONTH.containsMatchIn(text) ||
            ISO.containsMatchIn(text) || US.containsMatchIn(text)

    private fun month(word: String): Int =
        listOf("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
            .indexOf(word.lowercase().take(3)) + 1

    private fun safe(year: Int, month: Int, day: Int): LocalDate? =
        runCatching { LocalDate.of(year, month, day) }.getOrNull()

    private fun yearless(month: Int, day: Int, today: LocalDate): LocalDate? {
        val here = safe(today.year, month, day)
        return if (here != null && !here.isBefore(today)) here else safe(today.year + 1, month, day)
    }

    /** The first date on or after [today], with the time on its line if one is there (else null). */
    fun find(text: String, today: LocalDate): Pair<LocalDate, LocalTime?>? {
        for (line in text.lineSequence()) {
            val date = MONTH_DAY.find(line)?.let { m ->
                val mo = month(m.groupValues[1])
                val d = m.groupValues[2].toInt()
                m.groupValues[3].toIntOrNull()?.let { safe(it, mo, d) } ?: yearless(mo, d, today)
            } ?: DAY_MONTH.find(line)?.let { m ->
                val mo = month(m.groupValues[2])
                val d = m.groupValues[1].toInt()
                m.groupValues[3].toIntOrNull()?.let { safe(it, mo, d) } ?: yearless(mo, d, today)
            } ?: ISO.find(line)?.let { m ->
                safe(m.groupValues[1].toInt(), m.groupValues[2].toInt(), m.groupValues[3].toInt())
            } ?: US.find(line)?.let { m ->
                val y = m.groupValues[3].toInt().let { if (it < 100) 2000 + it else it }
                safe(y, m.groupValues[1].toInt(), m.groupValues[2].toInt())
            }
            if (date == null || date.isBefore(today)) continue
            return date to time(line)
        }
        return null
    }

    private fun time(line: String): LocalTime? {
        val m = TIME.find(line) ?: return null
        val (h12, min12, ap, h24, min24) = m.destructured
        return if (ap.isNotEmpty()) {
            val h = h12.toInt()
            if (h !in 1..12) return null
            LocalTime.of(h % 12 + if (ap.lowercase() == "p") 12 else 0, min12.ifEmpty { "0" }.toInt())
        } else {
            LocalTime.of(h24.toInt(), min24.toInt())
        }
    }

    fun millis(date: LocalDate, time: LocalTime?, zone: java.time.ZoneId = java.time.ZoneId.systemDefault()): Long =
        LocalDateTime.of(date, time ?: LocalTime.of(9, 0)).atZone(zone).toInstant().toEpochMilli()
}
