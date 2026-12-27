package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.doubleOrNull
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor

/**
 * Visual cards on the phone (the owner's choice of 2026-12-08, the SAFE version;
 * backend jarvis_visuals.py; slice 3 of 3, the drawing). The desktop draws the
 * same cards in jarvis-desktop/src/visual-card.js (slice 2).
 *
 * A visual card is a small CHECKED DESCRIPTION the PC sends - flashcards, a bar
 * or line chart, a flowchart, a quiz or a step-by-step guide (the last two added
 * 2026-12-12) - never code. The phone has no WebView on
 * purpose and this adds none: [com.jarvis.client.ui.parts.VisualCard] draws the
 * card on a Compose canvas from what [check] hands it.
 *
 * This file holds the words, the menu and the ONE rule for what may be drawn,
 * held to the desktop's and the PC's by contract/visual-cards-cases.json
 * (tools/gen_visual_cases.py; VisualCardsTest). The app checks again what the
 * PC already checked, and fixes nothing: an unknown type, key, shape or size, a
 * web address, a control character or a character the PC strips means the whole
 * card is left out and [WORDS] "unreadable" is shown instead.
 *
 * Five small rules are shared word for word with the desktop through the same
 * file: where a flowchart's steps go ([flowRows]), how one step is said
 * ([stepLine]), the scale a chart is drawn on ([chartScale]), how a value is
 * said ([valueWords]) and the line a quiz shows after a tap ([quizLine]).
 *
 * A quiz is marked on the phone from the answer number the PC checked, and
 * nothing about the taps is kept or sent anywhere (this is not "Quiz me on a
 * text", which the model marks).
 *
 * NOT CONNECTED YET. No route sends a visual card and no screen shows one yet:
 * the PC's [visuals] switch is off and the model call is the next step.
 *
 * Pure Kotlin, no Android types, so the JVM tests run every rule here.
 */
object VisualCards {

    val WORDS: Map<String, String> = linkedMapOf(
        "card_of" to "Card {n} of {total}",
        "front" to "Front",
        "back" to "Back",
        "turn_over" to "Turn over",
        "previous_card" to "Previous card",
        "next_card" to "Next card",
        "step_of" to "Step {n} of {total}",
        "previous_step" to "Previous step",
        "next_step" to "Next step",
        "all_steps" to "All the steps",
        "table_caption" to "The numbers in this chart",
        "table_label" to "Label",
        "table_value" to "Value",
        "tap_a_bar" to "Tap a bar to see its value.",
        "tap_a_point" to "Tap a point to see its value.",
        "model_numbers" to "These numbers came from the model's answer, not from your own data. " +
            "Check them before you rely on them.",
        "unreadable" to "This picture could not be drawn, so it was left out.",
        "question_of" to "Question {n} of {total}",
        "right" to "Right.",
        "not_quite" to "Not quite.",
        "the_answer" to "The answer:",
        "your_answer" to "Your answer",
        "right_answer" to "Right answer",
        "next_question" to "Next question",
        "see_score" to "See your score",
        "score" to "You got {n} of {total} right.",
        "try_again" to "Try again",
        "pick_an_answer" to "Tap an answer to check it.",
        "not_saved" to "Your answers stay on this screen and are not saved.",
    )

    fun word(key: String): String = WORDS.getValue(key)

    /** Fill "{n}" and "{total}" in one of [WORDS]. */
    fun fill(key: String, n: Int, total: Int): String =
        word(key).replace("{n}", n.toString()).replace("{total}", total.toString())

    // The PC's menu (jarvis_visuals.py), held to it by the shared cases file.
    val TYPES = listOf("flashcards", "chart", "flowchart", "quiz", "steps")
    val CHART_KINDS = listOf("bar", "line")
    val SHAPES = listOf("start", "step", "decision", "end")
    val TOP_KEYS = mapOf(
        "flashcards" to listOf("type", "title", "cards"),
        "chart" to listOf("type", "title", "kind", "unit", "points"),
        "flowchart" to listOf("type", "title", "nodes", "edges"),
        "quiz" to listOf("type", "title", "questions"),
        "steps" to listOf("type", "title", "steps"),
    )
    val REQUIRED = mapOf(
        "flashcards" to listOf("type", "title", "cards"),
        "chart" to listOf("type", "title", "kind", "points"),
        "flowchart" to listOf("type", "title", "nodes", "edges"),
        "quiz" to listOf("type", "title", "questions"),
        "steps" to listOf("type", "title", "steps"),
    )
    val LIMITS: Map<String, Double> = linkedMapOf(
        "title" to 60.0, "text" to 80.0, "front" to 120.0, "back" to 300.0, "unit" to 12.0,
        "cards" to 20.0, "points_bar" to 12.0, "points_line" to 24.0, "nodes" to 12.0,
        "edges" to 20.0, "value" to 1e9,
        "question" to 160.0, "choice" to 80.0, "explain" to 240.0, "choices_min" to 2.0,
        "choices" to 4.0, "questions" to 10.0, "step" to 120.0, "detail" to 300.0,
        "steps_min" to 2.0, "steps" to 12.0,
    )
    private fun limit(key: String): Int = LIMITS.getValue(key).toInt()

    sealed interface Visual { val title: String }

    data class Card(val front: String, val back: String)
    data class Flashcards(override val title: String, val cards: List<Card>) : Visual

    data class Point(val label: String, val value: Double)
    data class Chart(
        override val title: String,
        val kind: String,
        val unit: String,
        val points: List<Point>,
    ) : Visual

    data class Node(val id: String, val text: String, val shape: String)
    data class Edge(val from: String, val to: String, val label: String)
    data class Flowchart(override val title: String, val nodes: List<Node>, val edges: List<Edge>) : Visual

    /** [answer] is the index of the right choice (0 is the first); [explain] is "" when there is none. */
    data class Question(val question: String, val choices: List<String>, val answer: Int, val explain: String)
    data class Quiz(override val title: String, val questions: List<Question>) : Visual

    /** [detail] is "" when the step has none. */
    data class Step(val text: String, val detail: String)
    data class Steps(override val title: String, val steps: List<Step>) : Visual

    // ── The check ──────────────────────────────────────────────────────

    private const val STRIPPED = "<>{}`\\"
    private val URL_LIKE = Regex(
        "(?:[a-z][a-z0-9+.\\-]{1,15}://|\\bwww\\.|\\b[a-z0-9\\-]+(?:\\.[a-z0-9\\-]+)*" +
            "\\.(?:com|net|org|io|app|dev|co|uk|ai|me|ly|xyz|info|gov|edu)\\b|\\bdata:|\\bjavascript:)",
        RegexOption.IGNORE_CASE,
    )
    private val NODE_ID = Regex("n[0-9]{1,2}")
    private val SPACES = Regex("[\\p{javaWhitespace}\\p{Z}]+")
    private val WHOLE_NUMBER = Regex("-?[0-9]+")

    private fun isControl(cp: Int): Boolean = when (Character.getType(cp).toByte()) {
        Character.CONTROL, Character.FORMAT, Character.SURROGATE, Character.PRIVATE_USE,
        Character.UNASSIGNED, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR -> true
        else -> false
    }

    /** Text exactly as the PC's checker leaves it, or null. */
    private fun text(e: JsonElement?, cap: Int, allowEmpty: Boolean = false): String? {
        val p = e as? JsonPrimitive ?: return null
        if (!p.isString) return null
        val v = p.content
        if (v.codePointCount(0, v.length) > cap) return null
        if (v.isEmpty() && !allowEmpty) return null
        if (v.any { it in STRIPPED }) return null
        if (v.codePoints().anyMatch { isControl(it) }) return null
        if (URL_LIKE.containsMatchIn(v)) return null
        if (v != v.split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")) return null
        return v
    }

    private fun number(e: JsonElement?): Double? {
        val p = e as? JsonPrimitive ?: return null
        if (p.isString || p.content == "true" || p.content == "false" || p.content == "null") return null
        val d = p.doubleOrNull ?: return null
        if (d.isNaN() || d.isInfinite() || abs(d) > LIMITS.getValue("value")) return null
        return d
    }

    private fun obj(e: JsonElement?, allowed: List<String>, required: List<String>): JsonObject? {
        val o = e as? JsonObject ?: return null
        if (o.keys.any { it !in allowed }) return null
        if (required.any { it !in o }) return null
        return o
    }

    private fun list(e: JsonElement?, lo: Int, hi: Int): JsonArray? {
        val a = e as? JsonArray ?: return null
        return if (a.size in lo..hi) a else null
    }

    /** A whole number as the PC writes one (never true, a fraction or text), or null. */
    private fun wholeNumber(e: JsonElement?): Int? {
        val p = e as? JsonPrimitive ?: return null
        if (p.isString || !WHOLE_NUMBER.matches(p.content)) return null
        return p.content.toIntOrNull()
    }

    private fun quiz(title: String, o: JsonObject): Quiz? {
        val raw = list(o["questions"], 1, limit("questions")) ?: return null
        val keys = listOf("question", "choices", "answer", "explain")
        return Quiz(title, raw.map { q ->
            val qo = obj(q, keys, listOf("question", "choices", "answer")) ?: return null
            val question = text(qo["question"], limit("question")) ?: return null
            val rawChoices = list(qo["choices"], limit("choices_min"), limit("choices")) ?: return null
            val seen = mutableSetOf<String>()
            val choices = rawChoices.map { c ->
                val choice = text(c, limit("choice")) ?: return null
                if (!seen.add(choice.lowercase(Locale.ROOT))) return null
                choice
            }
            val answer = wholeNumber(qo["answer"]) ?: return null
            if (answer !in choices.indices) return null
            // The PC drops an empty explanation, so one that arrives empty was not checked by it.
            val explain = if ("explain" in qo) text(qo["explain"], limit("explain")) ?: return null else ""
            Question(question, choices, answer, explain)
        })
    }

    private fun steps(title: String, o: JsonObject): Steps? {
        val raw = list(o["steps"], limit("steps_min"), limit("steps")) ?: return null
        return Steps(title, raw.map { st ->
            val so = obj(st, listOf("text", "detail"), listOf("text")) ?: return null
            val stepText = text(so["text"], limit("step")) ?: return null
            val detail = if ("detail" in so) text(so["detail"], limit("detail")) ?: return null else ""
            Step(stepText, detail)
        })
    }

    // ── The product list (jarvis_products.py, 2026-12-27) ──────────────

    /** The PC's code pairs each name with its address; the model writes none of it. */
    data class Product(
        val name: String,
        val url: String,
        val site: String,
        val ad: Boolean,
        val why: String,
        val price: Double?,
        val priceWords: String,
        val rating: Double?,
        val reviews: Int?,
        /** "data:image/…;base64,…" or "": the phone fetches no picture itself. */
        val image: String,
    )

    data class Products(
        override val title: String,
        val items: List<Product>,
        val note: String,
        val next: List<String>,
        val cloud: String,
    ) : Visual

    val PRODUCT_WORDS: Map<String, String> = linkedMapOf(
        "own_order" to "Atlas's order",
        "cheapest" to "Cheapest",
        "best_rated" to "Best rated",
        "sort_by" to "Sort:",
        "ad" to "Ad",
        "next" to "Next:",
        "ask_cloud" to "Ask a cloud model to rank these",
    )

    private val PRODUCT_URL =
        Regex("""https://[^\s"<>\\`{}@/]+\.[^\s"<>\\`{}@/]+(?:[/?#][^\s"<>\\`{}]*)?""")
    private val PICTURE = Regex("data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}")

    /** Words from a web page or shop, cleaned by the PC: no markup, one line. */
    private fun outsideText(e: JsonElement?, cap: Int, allowEmpty: Boolean = false): String? {
        val p = e as? JsonPrimitive ?: return null
        if (!p.isString) return null
        val v = p.content
        if (v.codePointCount(0, v.length) > cap) return null
        if (v.isEmpty() && !allowEmpty) return null
        if (v.any { it in STRIPPED } || v.codePoints().anyMatch { isControl(it) }) return null
        if (v != v.split(SPACES).filter { it.isNotEmpty() }.joinToString(" ")) return null
        return v
    }

    /** A number in range, or null for JSON null; `Result` failure for anything else. */
    private fun optional(e: JsonElement?, hi: Double): Result<Double?> {
        val p = e as? JsonPrimitive ?: return Result.failure(IllegalArgumentException())
        if (p.content == "null" && !p.isString) return Result.success(null)
        val d = number(p)
        return if (d != null && d >= 0 && d <= hi) Result.success(d)
        else Result.failure(IllegalArgumentException())
    }

    private fun products(e: JsonElement?): Products? {
        val top = listOf("type", "title", "items", "note", "next", "cloud")
        val o = obj(e, top, top) ?: return null
        val title = outsideText(o["title"], 61) ?: return null
        val note = outsideText(o["note"], 400) ?: return null
        val cloud = outsideText(o["cloud"], 600, allowEmpty = true) ?: return null
        val next = (list(o["next"], 0, 5) ?: return null).map { outsideText(it, 120) ?: return null }
        val keys = listOf("name", "url", "site", "ad", "why", "price", "price_words", "rating",
            "reviews", "image")
        val items = (list(o["items"], 2, 6) ?: return null).map { raw ->
            val row = obj(raw, keys, keys) ?: return null
            val url = (row["url"] as? JsonPrimitive)?.takeIf { p -> p.isString }?.content ?: return null
            if (url.length > 600 || !PRODUCT_URL.matches(url)) return null
            val ad = (row["ad"] as? JsonPrimitive)?.takeIf { p -> !p.isString }?.content
            if (ad != "true" && ad != "false") return null
            val image = (row["image"] as? JsonPrimitive)?.takeIf { p -> p.isString }?.content ?: return null
            if (image.isNotEmpty() && (image.length > 220_000 || !PICTURE.matches(image))) return null
            val price = optional(row["price"], 1e7).getOrElse { return null }
            val rating = optional(row["rating"], 5.0).getOrElse { return null }
            val reviews = optional(row["reviews"], 1e9).getOrElse { return null }
            Product(
                name = outsideText(row["name"], 111) ?: return null,
                url = url,
                site = outsideText(row["site"], 100) ?: return null,
                ad = ad == "true",
                why = outsideText(row["why"], 181, allowEmpty = true) ?: return null,
                price = price,
                priceWords = outsideText(row["price_words"], 21, allowEmpty = true) ?: return null,
                rating = rating,
                reviews = reviews?.toInt(),
                image = image,
            )
        }
        return Products(title, items, note, next, cloud)
    }

    /** The items in one of the three orders; unknown prices or stars go last. */
    fun sortProducts(items: List<Product>, how: String): List<Product> = when (how) {
        "cheapest" -> items.sortedBy { it.price ?: Double.MAX_VALUE }
        "best_rated" -> items.sortedByDescending { it.rating ?: -1.0 }
        else -> items
    }

    /** "4.4 of 5 (28)". */
    fun starWords(p: Product): String = when {
        p.rating == null -> ""
        p.reviews == null -> "${valueWords(p.rating)} of 5"
        else -> "${valueWords(p.rating)} of 5 (${p.reviews})"
    }

    /** A visual card exactly as the PC checked it, or null (draw [WORDS] "unreadable"). */
    fun check(e: JsonElement?): Visual? {
        val t = ((e as? JsonObject)?.get("type") as? JsonPrimitive)
            ?.takeIf { it.isString }?.content ?: return null
        if (t == "products") return products(e)
        if (t !in TYPES) return null
        val o = obj(e, TOP_KEYS.getValue(t), REQUIRED.getValue(t)) ?: return null
        val title = text(o["title"], limit("title")) ?: return null
        return when (t) {
            "quiz" -> quiz(title, o)
            "steps" -> steps(title, o)
            "flashcards" -> {
                val cards = list(o["cards"], 1, limit("cards")) ?: return null
                Flashcards(title, cards.map { c ->
                    val co = obj(c, listOf("front", "back"), listOf("front", "back")) ?: return null
                    Card(text(co["front"], limit("front")) ?: return null,
                        text(co["back"], limit("back")) ?: return null)
                })
            }
            "chart" -> {
                val kind = (o["kind"] as? JsonPrimitive)?.takeIf { it.isString }?.content
                if (kind !in CHART_KINDS) return null
                val hi = if (kind == "line") limit("points_line") else limit("points_bar")
                val points = list(o["points"], 1, hi) ?: return null
                val unit = if ("unit" in o) text(o["unit"], limit("unit"), allowEmpty = true) ?: return null else ""
                Chart(title, kind!!, unit, points.map { p ->
                    val po = obj(p, listOf("label", "value"), listOf("label", "value")) ?: return null
                    Point(text(po["label"], limit("text")) ?: return null, number(po["value"]) ?: return null)
                })
            }
            else -> {
                val rawNodes = list(o["nodes"], 1, limit("nodes")) ?: return null
                val rawEdges = list(o["edges"], 0, limit("edges")) ?: return null
                val ids = mutableSetOf<String>()
                val nodes = rawNodes.map { n ->
                    val no = obj(n, listOf("id", "text", "shape"), listOf("id", "text", "shape")) ?: return null
                    val id = (no["id"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
                    if (!NODE_ID.matches(id) || !ids.add(id)) return null
                    val shape = (no["shape"] as? JsonPrimitive)?.takeIf { it.isString }?.content
                    if (shape !in SHAPES) return null
                    Node(id, text(no["text"], limit("text")) ?: return null, shape!!)
                }
                val seen = mutableSetOf<Pair<String, String>>()
                val edges = rawEdges.map { ed ->
                    val eo = obj(ed, listOf("from", "to", "label"), listOf("from", "to")) ?: return null
                    val a = (eo["from"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
                    val b = (eo["to"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
                    if (a !in ids || b !in ids || a == b || !seen.add(a to b)) return null
                    val label = if ("label" in eo) text(eo["label"], limit("text")) ?: return null else ""
                    Edge(a, b, label)
                }
                val hasIn = edges.map { it.to }.toSet()
                if (nodes.size > 1 && nodes.none { it.id !in hasIn || it.shape == "start" }) return null
                Flowchart(title, nodes, edges)
            }
        }
    }

    // ── The five shared rules ──────────────────────────────────────────

    /**
     * The line a quiz shows once choice [picked] is tapped: "Right." or "Not quite.
     * The answer: <the right choice>." (no second full stop when the choice already
     * ends in one), then the explanation, if any, after a space.
     */
    fun quizLine(q: Question, picked: Int): String {
        val out = StringBuilder()
        if (picked == q.answer) {
            out.append(word("right"))
        } else {
            val answer = q.choices[q.answer]
            out.append("${word("not_quite")} ${word("the_answer")} $answer")
            if (answer.last() !in ".?!") out.append('.')
        }
        if (q.explain.isNotEmpty()) out.append(' ').append(q.explain)
        return out.toString()
    }

    /** One guide step in the list of all the steps: its text, then its detail. */
    fun stepWords(s: Step): String = when {
        s.detail.isEmpty() -> s.text
        s.text.last() in ".?!:" -> "${s.text} ${s.detail}"
        else -> "${s.text}. ${s.detail}"
    }

    data class FlowRows(val rows: List<List<String>>, val order: List<String>)

    /** Rows of a flowchart, top to bottom, and the order "Next step" walks. */
    fun flowRows(f: Flowchart): FlowRows {
        val ids = f.nodes.map { it.id }
        val shape = f.nodes.associate { it.id to it.shape }
        val hasIn = f.edges.map { it.to }.toSet()
        val starts = ids.filter { shape[it] == "start" }.toMutableList()
        ids.filter { it !in hasIn && it !in starts }.forEach { starts += it }
        if (starts.isEmpty()) starts += ids.take(1)
        val row = linkedMapOf<String, Int>()
        starts.forEach { row[it] = 0 }
        val queue = ArrayDeque(starts)
        while (queue.isNotEmpty()) {
            val a = queue.removeFirst()
            for (e in f.edges) {
                if (e.from == a && e.to !in row) {
                    row[e.to] = row.getValue(a) + 1
                    queue.addLast(e.to)
                }
            }
        }
        val last = row.values.maxOrNull() ?: -1
        ids.forEach { if (it !in row) row[it] = last + 1 }
        val deepest = row.values.max()
        val rows = (0..deepest).map { r -> ids.filter { row[it] == r } }.filter { it.isNotEmpty() }
        return FlowRows(rows, rows.flatten())
    }

    /** One step in words: its text, then each labelled arrow out of it. */
    fun stepLine(f: Flowchart, id: String): String {
        val text = f.nodes.associate { it.id to it.text }
        val out = StringBuilder(text.getValue(id))
        for (e in f.edges) if (e.from == id && e.label.isNotEmpty()) out.append("; ${e.label}: ${text.getValue(e.to)}")
        return out.toString()
    }

    data class Scale(val lo: Double, val hi: Double)

    /** The range a chart is drawn on: always includes zero; a flat chart gets one. */
    fun chartScale(c: Chart): Scale {
        val lo = minOf(0.0, c.points.minOf { it.value })
        var hi = maxOf(0.0, c.points.maxOf { it.value })
        if (hi == lo) hi = lo + 1.0
        return Scale(lo, hi)
    }

    /** How a value is said: hundredths, no trailing zeros, thousands commas, the unit. */
    fun valueWords(value: Double, unit: String = ""): String {
        val cents = floor(abs(value) * 100 + 0.5).toLong()
        val whole = cents / 100
        val frac = cents % 100
        var text = String.format(Locale.US, "%,d", whole)
        if (frac != 0L) text += "." + frac.toString().padStart(2, '0').trimEnd('0')
        if (value < 0 && cents != 0L) text = "-$text"
        return if (unit.isEmpty()) text else "$text $unit"
    }

    /** One plain sentence for a screen reader (the PC's describe(), the same words). */
    fun describe(v: Visual): String = when (v) {
        is Flashcards -> "${v.title}: ${v.cards.size} flashcard${if (v.cards.size != 1) "s" else ""}"
        is Chart -> "${v.title}: a ${v.kind} chart of ${v.points.size} value${if (v.points.size != 1) "s" else ""}"
        is Flowchart -> "${v.title}: a flowchart of ${v.nodes.size} step${if (v.nodes.size != 1) "s" else ""}"
        is Quiz -> "${v.title}: a quiz of ${v.questions.size} question${if (v.questions.size != 1) "s" else ""}"
        is Steps -> "${v.title}: a guide of ${v.steps.size} steps"
        is Products -> "${v.title}: a list of ${v.items.size} results to tap"
    }
}
