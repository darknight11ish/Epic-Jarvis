package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * "Allow, ask or block" - one choice per action, on one screen (the owner's
 * "Start all 5" of 2026-12-19, item 5). The desktop's Settings -> Allow, ask
 * or block (src/action-rules.js), in the same words.
 *
 * It reads the SAME answer as "What asks first" (`GET /api/asks_first`): the
 * PC puts a `rule` on every row - {now, off, card} - and the screen's own words
 * under `rules`. The PC decides everything; this object only turns it into
 * three choices per row:
 *  - Run freely: open only where the PC opens it (the short safe list). It
 *    shows ONE approval card - on the phone, approved with this phone's own
 *    fingerprint or PIN (the owner's ruling of 2026-12-13) - so it is held on
 *    a stale link (rule 4).
 *  - Ask first: at once - unless the row is blocked now, when unblocking is
 *    ONE card, held on a stale link the same way.
 *  - Never: at once and never held: it only makes Atlas do less.
 * A locked choice is drawn disabled with the PC's own reason.
 *
 * The press is `POST /api/asks_first/tier {"action", "choice"}` - the same
 * route as "Ask me first", one more word.
 */
object ActionRules {
    const val TITLE = "Allow, ask or block"
    const val DETAIL =
        "For each kind of action, choose whether Atlas runs it freely, asks you first, or never does it. " +
            "Asking first and blocking happen at once. Running freely, or unblocking something, shows one " +
            "approval card first. A lock means that choice is not open here, and the line under it says why."
    val CHOICES = listOf("allow", "ask", "block")
    val LABELS = mapOf("allow" to "Run freely", "ask" to "Ask first", "block" to "Never")
    const val MISSING =
        "Your PC's Atlas cannot show this screen yet - update Atlas on the PC, then open it again."
    const val STALE = "Waiting for the connection to come back before anything that shows a card."
    const val WAITING = "An approval card from this page is waiting - answer it first."
    val CARD_WORDS = mapOf(
        "allow" to "Needs one approval card first.",
        "ask" to "Unblocking needs one approval card first.",
    )
    const val LOCKED = "Not open here."

    /** One row's choice from the PC. [now] is null for a row Atlas's own code decides. */
    data class Rule(val now: String?, val fixed: String, val off: Map<String, String>, val card: List<String>)

    data class Row(val id: String, val action: String, val title: String, val rule: Rule)

    data class Group(val title: String, val rows: List<Row>)

    data class Words(
        val title: String,
        val detail: String,
        val labels: Map<String, String>,
        val why: Map<String, String>,
        val card: Map<String, String>,
    )

    data class Screen(val words: Words, val waiting: String?, val groups: List<Group>)

    /** One of a row's three choices, as drawn. [card]: the press shows an approval card. */
    data class Choice(
        val choice: String,
        val label: String,
        val checked: Boolean,
        val disabled: Boolean,
        val line: String,
        val card: Boolean,
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun strings(o: JsonObject?): Map<String, String> =
        o?.entries?.mapNotNull { (k, v) ->
            (v as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.let { k to it }
        }?.toMap() ?: emptyMap()

    private fun words(o: JsonObject?): Words {
        val labels = LABELS.toMutableMap()
        strings(o?.get("labels") as? JsonObject).forEach { (k, v) -> if (k in CHOICES && v.isNotBlank()) labels[k] = v }
        val card = CARD_WORDS.toMutableMap()
        strings(o?.get("card") as? JsonObject).forEach { (k, v) -> if (k in card && v.isNotBlank()) card[k] = v }
        return Words(
            title = o?.text("title") ?: TITLE,
            detail = o?.text("detail") ?: DETAIL,
            labels = labels,
            why = strings(o?.get("why") as? JsonObject),
            card = card,
        )
    }

    private fun rule(o: JsonObject?): Rule? {
        if (o == null) return null
        val now = o["now"]
        if (now == null || now is JsonNull) return Rule(null, o.text("fixed") ?: "fixed", emptyMap(), emptyList())
        val n = (now as? JsonPrimitive)?.contentOrNull ?: return null
        if (n !in CHOICES) return null
        val off = strings(o["off"] as? JsonObject).filterKeys { it in CHOICES }
        val card = (o["card"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
            ?.filter { it == "allow" || it == "ask" } ?: emptyList()
        return Rule(n, "", off, card)
    }

    /**
     * The screen from `GET /api/asks_first`, or null for an older PC whose rows
     * carry no `rule` - never a guess at what an older PC would do.
     */
    fun parse(body: JsonObject): Screen? {
        if ((body["available"] as? JsonPrimitive)?.contentOrNull == "false") return null
        val rules = body["rules"] as? JsonObject ?: return null
        val groups = (body["groups"] as? JsonArray)?.mapNotNull { el ->
            val g = el as? JsonObject ?: return@mapNotNull null
            val rows = (g["rows"] as? JsonArray)?.mapNotNull { r ->
                val o = r as? JsonObject ?: return@mapNotNull null
                val rl = rule(o["rule"] as? JsonObject) ?: return@mapNotNull null
                Row(o.text("id") ?: "", o.text("action") ?: "", o.text("title") ?: "", rl)
            } ?: return@mapNotNull null
            if (rows.isEmpty()) null else Group(g.text("title") ?: "", rows)
        } ?: return null
        if (groups.isEmpty()) return null
        val waiting = (body["waiting"] as? JsonObject)?.text("title")
        return Screen(words(rules), waiting, groups)
    }

    /** One row's three choices, in order. [live]: the link to the PC is fresh. */
    fun choices(row: Row, screen: Screen, live: Boolean): List<Choice> = CHOICES.map { c ->
        val label = screen.words.labels[c] ?: LABELS.getValue(c)
        val r = row.rule
        if (r.now == null) {
            val why = screen.words.why[r.fixed] ?: LOCKED
            return@map Choice(c, label, checked = false, disabled = true,
                line = if (c == "allow") why else "", card = false)
        }
        val checked = r.now == c
        val locked = r.off[c]
        if (locked != null) {
            return@map Choice(c, label, checked, disabled = true,
                line = screen.words.why[locked] ?: LOCKED, card = false)
        }
        val card = !checked && c in r.card
        when {
            card && !live -> Choice(c, label, checked, disabled = true, line = STALE, card = true)
            card && screen.waiting != null -> Choice(c, label, checked, disabled = true, line = WAITING, card = true)
            else -> Choice(c, label, checked, disabled = false,
                line = if (card) screen.words.card[c] ?: "" else "", card = card)
        }
    }

    /** The body of one press. */
    fun body(action: String, choice: String): String? =
        if (choice in CHOICES && action.isNotBlank()) {
            buildJsonObject {
                put("action", action)
                put("choice", choice)
            }.toString()
        } else {
            null
        }
}
