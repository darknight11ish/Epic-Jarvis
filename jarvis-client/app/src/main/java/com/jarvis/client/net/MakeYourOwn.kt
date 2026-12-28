package com.jarvis.client.net

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * "Make your own" (the owner's ask, 2026-12-27): say an idea, see how to build
 * it or what is in the way, and the sentence for the chat box.
 *
 * The rule and every word are `backend/jarvis_make_your_own.py`'s, copied into
 * this app's assets as `make-your-own.json` by `tools/gen_make_your_own.py`.
 * `MakeYourOwnTest` holds these functions to the PC's own answers
 * (`contract/make-cases.json`). Nothing here touches the network or the PC, so
 * it works on a phone with no PC.
 */
object MakeYourOwn {

    /** The asset the phone reads. The desktop page fetches its own copy. */
    const val ASSET = "make-your-own.json"

    data class Way(
        val id: String,
        val title: String,
        val words: List<String>,
        val names: List<String>,
        val how: String,
        val needs: String,
        val example: String,
        val starters: List<String>,
        val box: String,
        val drop: List<String>,
    )

    data class Blocked(val words: List<String>, val why: String)

    data class Data(
        /** The page's labels, by the PC's own key ("line", "intro", "send"...). */
        val labels: Map<String, String>,
        val maxIdea: Int,
        val named: Int,
        val examples: List<String>,
        val chips: List<String>,
        val fillers: List<String>,
        val ways: List<Way>,
        val other: Way,
        val blocked: List<Blocked>,
    ) {
        fun label(key: String): String = labels[key].orEmpty()
    }

    data class Plan(
        val way: String,
        val title: String,
        val how: String,
        val needs: String,
        val blocked: List<String>,
        val example: String,
        val box: String,
    )

    fun read(text: String): Data {
        val o = Json.parseToJsonElement(text).jsonObject
        return Data(
            labels = o.filterValues { it is kotlinx.serialization.json.JsonPrimitive }
                .mapValues { it.value.jsonPrimitive.content },
            maxIdea = o.getValue("max_idea").jsonPrimitive.int,
            named = o.getValue("named").jsonPrimitive.int,
            examples = strings(o, "examples"),
            chips = strings(o, "chips"),
            fillers = strings(o, "fillers"),
            ways = o.getValue("ways").jsonArray.map { way(it.jsonObject) },
            other = way(o.getValue("other").jsonObject),
            blocked = o.getValue("blocked").jsonArray.map {
                val b = it.jsonObject
                Blocked(strings(b, "words"), b.getValue("why").jsonPrimitive.content)
            },
        )
    }

    private fun strings(o: JsonObject, key: String): List<String> =
        o.getValue(key).jsonArray.map { it.jsonPrimitive.content }

    private fun way(o: JsonObject): Way {
        fun s(key: String) = o.getValue(key).jsonPrimitive.content
        return Way(
            id = s("id"), title = s("title"), words = strings(o, "words"),
            names = strings(o, "names"), how = s("how"), needs = s("needs"),
            example = s("example"), starters = strings(o, "starters"), box = s("box"),
            drop = strings(o, "drop"),
        )
    }

    private val notWord = Regex("[^a-z0-9]+")
    private val spaces = Regex("\\s+")

    fun normalise(text: String): String = text.lowercase().replace(notWord, " ").trim()

    /** The idea as one line, at most [max] characters. */
    fun clean(idea: String, max: Int): String =
        idea.split(spaces).filter { it.isNotEmpty() }.joinToString(" ").take(max).trim()

    private fun has(hay: String, phrase: String) = " $hay ".contains(" ${normalise(phrase)} ")

    private fun starts(hay: String, way: Way) = way.starters.any {
        val lead = normalise(it)
        hay == lead || hay.startsWith("$lead ")
    }

    fun wayFor(data: Data, idea: String): Way {
        val hay = normalise(idea)
        data.ways.firstOrNull { starts(hay, it) }?.let { return it }
        var best = data.other
        var bestScore = 0
        for (way in data.ways) {
            var score = way.words.filter { has(hay, it) }.sumOf { normalise(it).split(" ").size }
            if (way.names.any { has(hay, it) }) score += data.named
            if (score > bestScore) {
                best = way
                bestScore = score
            }
        }
        return best
    }

    fun blockedFor(data: Data, idea: String): List<String> {
        val hay = normalise(idea)
        return data.blocked.filter { b -> b.words.any { has(hay, it) } }.map { it.why }
    }

    private fun stripLead(text: String, leads: List<String>): String {
        val ordered = leads.sortedByDescending { it.length }
        var out = text
        while (true) {
            val low = out.lowercase()
            val lead = ordered.firstOrNull { low == it || low.startsWith("$it ") } ?: return out
            out = out.drop(lead.length).trim()
        }
    }

    fun boxFor(data: Data, idea: String, way: Way): String {
        val said = clean(idea, data.maxIdea)
        if (said.isEmpty()) return ""
        if (starts(normalise(said), way)) return said
        if (!way.box.contains("{idea}")) return ""
        val rest = stripLead(stripLead(said, data.fillers), way.drop).trimEnd(' ', '.', '!', '?')
        return if (rest.isEmpty()) "" else way.box.replace("{idea}", rest)
    }

    fun plan(data: Data, idea: String): Plan {
        val said = clean(idea, data.maxIdea)
        val way = wayFor(data, said)
        return Plan(
            way = way.id,
            title = way.title,
            how = way.how,
            needs = way.needs,
            blocked = blockedFor(data, said),
            example = way.example,
            box = boxFor(data, said, way),
        )
    }
}
