package com.jarvis.client.ui

import com.jarvis.client.net.Features
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/**
 * The words, destinations and reading of the phone's Help screen (the owner's
 * screen rework of 2026-12-30; the desktop's half is
 * `jarvis-desktop/src/help-page.js`). Pure - no Android.
 */
object HelpPage {

    const val TITLE = "Help"
    const val SUBTITLE = "Start here, everything Atlas can do, the tutorials and FAQ, and the rules."

    enum class Tab(val label: String) {
        START("Start here"),
        EVERYTHING("Everything Atlas can do"),
        TUTORIALS("Tutorials and the FAQ"),
        RULES("Rules"),
    }

    /** Where a row goes: another screen (and section), or one of Help's tabs. */
    data class Row(
        val id: String,
        val label: String,
        val screen: Screen? = null,
        val section: String? = null,
        val tab: Tab? = null,
    )

    data class Card(val title: String, val rows: List<Row>)

    /** "Is the PC connected?": its word is the link's state, never a destination. */
    const val CONNECTED_ID = "connected"

    val CARDS: List<Card> = listOf(
        Card(
            "Start here",
            listOf(
                Row("set-up", "Set up Atlas", Screen.SETTINGS, "welcome-setup"),
                Row("first-things", "First things to try", Screen.BRAIN, "tutorials"),
            ),
        ),
        Card(
            "Something is wrong",
            listOf(
                Row(CONNECTED_ID, "Is the PC connected?"),
                Row("checks", "Check this phone's setup", Screen.CHECKS),
            ),
        ),
        Card(
            "About Atlas",
            listOf(
                Row("rules", "Atlas's rules", tab = Tab.RULES),
                Row("built", "What's built and tested", Screen.BRAIN, "roadmap"),
                Row("new", "What's new", Screen.BRAIN, "tutorials"),
            ),
        ),
    )

    /**
     * The cards with only the rows that lead somewhere on this phone. With no
     * PC paired, a row whose screen needs one would lead back to pairing, so it
     * is not offered; a card left empty goes too.
     */
    fun cards(paired: Boolean): List<Card> =
        if (paired) {
            CARDS
        } else {
            CARDS.map { card ->
                card.copy(rows = card.rows.filter { it.screen?.reach() != Reach.NEEDS_PC })
            }.filter { it.rows.isNotEmpty() }
        }

    const val ASK_LINE = "Or ask in chat: how do I ..."
    const val SEARCH_HINT = "Search everything Atlas can do"

    /** The most results shown under the box on "Start here". */
    const val SEARCH_LIMIT = 8

    /** The features whose words hold every word of [query]; all of them for none. */
    fun matching(entries: List<Features.Entry>, query: String): List<Features.Entry> {
        val words = query.lowercase().split(Regex("\\s+")).filter { it.isNotEmpty() }
        return entries.filter { e ->
            val text = "${e.title} ${e.what} ${e.where} ${e.group}".lowercase()
            words.all { text.contains(it) }
        }
    }

    /** The built-in rules file, written by `tools/gen_built_in_rules.py`. */
    const val RULES_ASSET = "built-in-rules.json"

    const val RULES_NOTE =
        "The rules Atlas is built to follow. Rules you gave Atlas yourself are not here: " +
            "say \"show my rules\" for those. In chat you can ask \"what are your rules?\"."

    data class Rule(val title: String, val what: String)

    data class RuleGroup(val title: String, val rules: List<Rule>)

    fun readRules(text: String): List<RuleGroup> =
        JarvisJson.parseToJsonElement(text).jsonObject.getValue("groups").jsonArray.map { g ->
            val group = g.jsonObject
            RuleGroup(
                group.getValue("title").jsonPrimitive.content,
                group.getValue("rules").jsonArray.map { r ->
                    val rule = r.jsonObject
                    Rule(
                        rule.getValue("title").jsonPrimitive.content,
                        rule.getValue("what").jsonPrimitive.content,
                    )
                },
            )
        }
}
