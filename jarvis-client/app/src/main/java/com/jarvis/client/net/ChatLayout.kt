package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Rearranging the phone's Home by CHAT (screens-by-chat step 3, 2026-12-06).
 *
 * THE OWNER'S ASK: "talk to atlas through chat to reorganize the UI on the
 * desktop and Android app actively". The PC keeps a small queue of layout
 * commands (`backend/jarvis_ui_layout.py`); each app reads the ones waiting for
 * it, applies them through its OWN rules and answers once. This file is the
 * phone's half, and it has no Android in it, so every rule runs on a plain JVM
 * in `ChatLayoutTest`.
 *
 * THE PHONE'S OWN WORDS (the owner's choice, 2026-12-06). The phone's Home has
 * no left or right and no card sizes: it has four groups of cards
 * ([HudLayout.SECTIONS]). So the PC speaks the phone's own card titles and
 * groups to it ("move Today to the bottom", "hide Coming up"), and a request
 * for a bigger card is answered on the PC with "the phone has no sizes" - it
 * never reaches this file.
 *
 * WHAT A COMMAND CAN DO. Move a card to the END of a group, hide a card (take
 * it off the Home layout), show a card again (back in its own group), and
 * undo/redo the changes CHAT made. Every one goes through [HudLayout]'s own
 * reducer and [HudLayout.normalize], so the three safety cards (approvals,
 * Live and Stop, the emergency stop) can be moved and are NEVER hidden, however
 * the request is worded: this file refuses the hide itself, and `normalize`
 * would put the card back even if it did not.
 *
 * UNDO IS CHAT'S OWN SHORT HISTORY ([History]). It refuses when the layout was
 * changed another way since (the Edit screen, a preset), because putting an
 * older whole layout back would silently throw that newer change away.
 */
object ChatLayout {

    /** The event kind: a doorbell carrying nothing; the phone reads the queue again. */
    const val EVENT = "ui"

    /** What this phone has not answered yet. */
    const val COMMANDS_PATH = "/api/ui/commands?device=phone"

    /** Where the answer goes, once per command. */
    const val RESULT_PATH = "/api/ui/commands/result"

    const val DEVICE = "phone"

    /** How many chat changes can be taken back. */
    const val HISTORY_LIMIT = 20

    private val VERBS = setOf("move", "hide", "show", "undo", "redo")
    private val ID_SHAPE = Regex("uc-[0-9]{1,9}")

    /** The owner's words for each group, for the sentences said back. */
    val GROUP_WORDS: Map<String, String> = mapOf(
        HudLayout.HERO to "the top",
        HudLayout.BODY to "the middle",
        HudLayout.COMPOSER to "the bottom",
        HudLayout.TOP_STRIP to "the More menu",
    )

    /** One waiting command, in the phone's own words. */
    data class Command(val id: String, val verb: String, val card: String, val region: String)

    /** What happened: whether it was applied, a short sentence, and the layout to keep. */
    data class Outcome(val ok: Boolean, val said: String, val layout: HudLayout.Layout)

    private fun text(o: JsonObject, key: String): String =
        (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()

    /**
     * The commands in a `GET /api/ui/commands` answer. Anything that is not a
     * well-formed command (a bad id, an unknown verb) is skipped, never guessed
     * at: a command is only a verb and catalogue names, never free text.
     */
    fun parseCommands(root: JsonObject?): List<Command> {
        val arr = root?.get("commands") as? JsonArray ?: return emptyList()
        return arr.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = text(o, "id")
            val verb = text(o, "verb")
            if (!ID_SHAPE.matches(id) || verb !in VERBS) null
            else Command(id, verb, text(o, "card"), text(o, "region"))
        }
    }

    /** The body of the one answer a command gets. */
    fun answerBody(id: String, ok: Boolean, said: String): String = buildJsonObject {
        put("id", id)
        put("device", DEVICE)
        put("ok", ok)
        put("said", said.take(200))
    }.toString()

    private fun refused(layout: HudLayout.Layout, said: String) = Outcome(false, said, layout)

    /**
     * Applies a move, hide or show to [layout]. Never throws; a refusal answers
     * the SAME layout back with the reason in plain words. Undo and redo are
     * [History]'s.
     */
    fun apply(layout: HudLayout.Layout, cmd: Command): Outcome {
        val safe = HudLayout.normalize(layout)
        val card = HudLayout.card(cmd.card)
        if (card == null || card.indicator) {
            return refused(safe, "That card is not on this phone.")
        }
        val title = card.title
        return when (cmd.verb) {
            "move" -> {
                if (cmd.region !in HudLayout.SECTIONS) {
                    return refused(safe, "The phone has no place called that.")
                }
                if (!safe.contains(card.id)) {
                    return refused(safe, "$title is hidden right now. Ask me to show it first.")
                }
                val next = HudLayout.apply(safe, HudLayout.Action.Last(card.id, cmd.region))
                val where = GROUP_WORDS.getValue(cmd.region)
                if (next == safe) Outcome(true, "$title was already at the end of $where.", safe)
                else Outcome(true, "Moved $title to $where.", next)
            }
            "hide" -> {
                if (card.safety) {
                    return refused(safe, "$title always stays on the phone. I can move it instead.")
                }
                if (!safe.contains(card.id)) {
                    return Outcome(true, "$title was already hidden.", safe)
                }
                val kept = HudLayout.SECTIONS.associateWith { section ->
                    safe.items(section).filter { it != card.id }
                }
                val next = HudLayout.normalize(HudLayout.Layout(safe.version, kept))
                Outcome(true, "Hid $title.", next)
            }
            "show" -> {
                if (safe.contains(card.id)) {
                    return Outcome(true, "$title was already showing.", safe)
                }
                val next = HudLayout.add(safe, card.id, card.section)
                if (next == null || !next.contains(card.id)) {
                    refused(safe, "$title is not available on this phone.")
                } else {
                    Outcome(true, "Showing $title again.", next)
                }
            }
            else -> refused(safe, "I do not know how to do that on the phone.")
        }
    }

    /**
     * Chat's own short history. [record] after a change chat made; [undo] and
     * [redo] only while the layout is still the one chat left behind.
     */
    class History(private val limit: Int = HISTORY_LIMIT) {
        private val past = ArrayDeque<HudLayout.Layout>()
        private val future = ArrayDeque<HudLayout.Layout>()
        private var last: HudLayout.Layout? = null

        fun record(before: HudLayout.Layout, after: HudLayout.Layout) {
            past.addLast(before)
            while (past.size > limit) past.removeFirst()
            future.clear()
            last = after
        }

        fun undo(current: HudLayout.Layout): Outcome {
            if (past.isEmpty()) return refused(current, "There is nothing of mine to undo.")
            if (current != last) {
                return refused(
                    current,
                    "The screen was changed another way since, so undoing would lose that change.",
                )
            }
            val back = past.removeLast()
            future.addLast(current)
            last = back
            return Outcome(true, "Put the last layout change back.", back)
        }

        fun redo(current: HudLayout.Layout): Outcome {
            if (future.isEmpty()) return refused(current, "There is nothing to redo.")
            if (current != last) {
                return refused(
                    current,
                    "The screen was changed another way since, so redoing would lose that change.",
                )
            }
            val ahead = future.removeLast()
            past.addLast(current)
            last = ahead
            return Outcome(true, "Redid the layout change.", ahead)
        }
    }
}
