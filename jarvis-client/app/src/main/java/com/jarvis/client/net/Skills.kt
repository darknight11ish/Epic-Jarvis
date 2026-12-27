package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Installed skills on Mind, and removing one - the desktop's Brain window,
 * Faculties, Skills (`jarvis-desktop/src/brain.js`, the skills list;
 * `src-tauri/src/brain.rs`, `brain_remove_skill`).
 *
 * `GET /api/skills` is read the way the desktop reads it: a `skills` list
 * (or a bare list, which the phone's `probe` hands over as `items`), each
 * with a name, a scan verdict, a description, a path, and Jarvis's own notes
 * about the skill (`skill-notes.patch`) - shown, because they go into the
 * model's context every time the skill is used.
 *
 * `POST /api/skills/decide` with `{"name": ..., "remove": true}` removes one.
 * Removal only: there is deliberately no route that installs a skill, because
 * installing runs the scanner and the approval gate on the PC. The desktop
 * asks "are you sure" first and raises no card of its own; whether the PC
 * raises one is the PC's business (its handler is in the owner's
 * `jarvis_hud.py`, not in this repository), and the phone shows it if it does
 * ([DesktopWrite]).
 */
object Skills {
    const val PATH = "/api/skills"
    const val DECIDE_PATH = "/api/skills/decide"

    /** The PC's skills menu read: installed AND turned-off skills (JARVIS-API section 178). */
    const val MENU_PATH = "/api/skills/menu"

    /**
     * "Is this add-on safe, and will it work here?" (`jarvis_addon_check.py`,
     * 2026-12-26): POST starts a check or adds a checked skill, GET reads how
     * it went, because a card can take a long time to answer.
     */
    const val CHECK_PATH = "/api/skills/check"

    /** One answer from [CHECK_PATH]. */
    data class AddonCheck(
        /** The PC is still working, or waiting for a card. */
        val working: Boolean,
        /** The PC's own plain words. */
        val words: String,
        /** What to send to add it, or null when it cannot be added. */
        val addable: String?,
    )

    fun checkBody(source: String, add: Boolean = false): String = buildJsonObject {
        put("source", source.trim())
        if (add) put("add", true)
    }.toString()

    fun readCheck(o: JsonObject?): AddonCheck {
        val canAdd = (o?.get("can_add") as? JsonPrimitive)?.booleanOrNull == true
        return AddonCheck(
            working = o?.text("state") == "working",
            words = o?.text("words") ?: o?.text("error") ?: "Your PC sent no answer.",
            addable = if (canAdd) o?.text("source") else null,
        )
    }

    /**
     * Self-test one skill or tool (`jarvis_tool_trial.py`, 2026-12-27): POST
     * starts it, GET reads how it went. Pretend runs with real look-ups for
     * four read-only tools on the PC, so there is no card.
     */
    const val TRY_PATH = "/api/skills/try"

    fun tryBody(name: String, ask: String): String = buildJsonObject {
        put("name", name.trim())
        put("ask", ask.trim())
    }.toString()

    /**
     * Ask the PC's model to draft a skill into the owner's private folder
     * (`jarvis_skill_draft.py`, 2026-12-27). Nothing is installed by it, so
     * there is no card; adding it is the PC's scan and one card.
     */
    const val DRAFT_PATH = "/api/skills/draft"

    fun draftBody(want: String): String = buildJsonObject {
        put("want", want.trim())
    }.toString()

    /** The PC's words, then the draft itself once it is written. */
    fun draftSaid(o: JsonObject?): String {
        val words = readCheck(o).words
        val text = o?.text("text")
        return if (text == null) words else "$words\n\n$text"
    }

    /** Turn one skill off or back on. */
    const val STATE_PATH = "/api/skills/state"

    data class Skill(
        /** Shown. "(unnamed)" when the PC sent neither a name nor an id. */
        val title: String,
        /** What to post to remove it - null when there is no name to post. */
        val name: String?,
        val verdict: String,
        /** The verdict reads as clean ("clean", "ok", "pass"). */
        val clean: Boolean,
        /** The lines under it: description, path, then each of Jarvis's notes. */
        val lines: List<String>,
    )

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    /**
     * The skills, or null when the answer holds no list at all - the screen
     * then shows the answer's own keys, as it did before this existed.
     */
    fun read(answer: JsonObject): List<Skill>? {
        val list = (answer["skills"] as? JsonArray) ?: (answer["items"] as? JsonArray) ?: return null
        return list.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val name = o.text("name") ?: o.text("id")
            val verdict = o.text("verdict") ?: o.text("scan")
                ?: if ((o["ok"] as? JsonPrimitive)?.booleanOrNull == false) "flagged" else "clean"
            val notes = (o["notes"] as? JsonArray).orEmpty().mapNotNull { n ->
                when (n) {
                    is JsonPrimitive -> n.takeIf { it.isString }?.contentOrNull
                    is JsonObject -> n.text("note") ?: n.text("text")
                    else -> null
                }?.trim()?.takeIf { it.isNotEmpty() }
            }
            Skill(
                title = name ?: "(unnamed)",
                name = name,
                verdict = verdict,
                clean = Regex("clean|ok|pass", RegexOption.IGNORE_CASE).containsMatchIn(verdict),
                lines = listOfNotNull(o.text("description") ?: o.text("summary"), o.text("path")) +
                    notes.map { "Atlas's note: “$it”" },
            )
        }
    }

    /** A skill that is turned off: kept on the PC, not offered to the model. */
    data class OffSkill(
        val name: String,
        val description: String?,
        /** The PC's "This skill expects: ..." line, read from a Hermes or OpenClaw header. */
        val expects: String? = null,
        /** The PC's "Probably won't work here as it is: ..." line, when it has one. */
        val wontWork: String? = null,
    )

    /**
     * The turned-off skills from `GET /api/skills/menu`'s `off` list, or an
     * empty list when the answer holds none (an older PC with no menu route
     * simply shows no "turned off" section).
     */
    fun readOff(answer: JsonObject?): List<OffSkill> {
        val list = (answer?.get("off") as? JsonArray) ?: return emptyList()
        return list.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val name = o.text("name") ?: return@mapNotNull null
            OffSkill(name, o.text("description"), o.text("expects"), o.text("wont_work"))
        }
    }

    /** The body the PC's own menu sends: `{"name": ..., "on": true|false}`. Never `remove`. */
    fun stateBody(name: String, on: Boolean): String = buildJsonObject {
        put("name", name)
        put("on", on)
    }.toString()

    /** What to say after asking the PC to turn [name] off or on. */
    fun stateSaid(name: String, on: Boolean, o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done ->
            o.said ?: if (on) "$name is on again."
            else "$name is off. Atlas will not use it, and nothing was deleted."
        is DesktopWrite.Outcome.Waiting ->
            "Waiting for your approval to turn $name on. ${Approvals.WHERE} It stays off until you do."
        is DesktopWrite.Outcome.Refused ->
            "${if (on) "Not turned on" else "Not turned off"}. ${o.why}"
    }

    /** Shown before Turn on: the PC scans the skill again and asks first. */
    const val TURN_ON_NOTE =
        "Turning a skill back on makes Atlas scan it again and ask for your approval on the PC first."

    fun stateFailure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas cannot turn skills on or off from here (no /api/skills/state there)."
        else -> null
    }

    fun removeBody(name: String): String = buildJsonObject {
        put("name", name)
        put("remove", true)
    }.toString()

    /** Shown before Remove - the desktop's warning, in plainer words. */
    fun removeWarning(name: String): String =
        "Remove the skill \"$name\"? This cannot be undone. Putting it back means adding it " +
            "again, which runs Atlas's safety check and asks you first."

    /** What to say after asking the PC to remove [name]. */
    fun removeSaid(name: String, o: DesktopWrite.Outcome): String = when (o) {
        is DesktopWrite.Outcome.Done -> o.said ?: "Removed $name."
        is DesktopWrite.Outcome.Waiting ->
            "Waiting for your approval to remove $name. ${Approvals.WHERE} Nothing is removed until you do."
        is DesktopWrite.Outcome.Refused -> "Not removed. ${o.why}"
    }

    /** A failed request, in words. Null means use the generic sentence. */
    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound, ApiError.NotAvailable ->
            "Your PC's Atlas cannot remove skills (no /api/skills/decide there)."
        else -> null
    }
}
