package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * Whether this phone and the PC are on the same Atlas (the owner's question of
 * 2026-12-27; docs/JARVIS-API.md section 286; backend/jarvis_match.py).
 *
 * The version numbers are NOT compared: the phone's "0.2.N" and the desktop's
 * "0.2.M" count different build runs, so the bigger one means nothing. What
 * each side actually has is compared instead:
 *
 *  - The PC is older when it does not serve an address this app calls
 *    ([PATH] answers which), or has no [PATH] at all.
 *  - This phone is older when the PC sends something it does not know: a
 *    capability name, or a field on an approval card.
 *
 * The one thing paused is APPROVE on a card carrying a field this app cannot
 * show, because a yes to something you cannot see is not a yes. Deny, Stop
 * everything and Lockdown are never paused. A PC that is older needs no pause
 * of its own: a newer feature it lacks already answers "your PC is too old".
 *
 * Kept apart from the screen so it is tested on the JVM.
 */
object VersionMatch {

    const val PATH = "/api/match"

    enum class Side { SAME, PHONE_OLDER, PC_OLDER, BOTH }

    fun side(phoneOlder: Boolean, pcOlder: Boolean): Side = when {
        phoneOlder && pcOlder -> Side.BOTH
        phoneOlder -> Side.PHONE_OLDER
        pcOlder -> Side.PC_OLDER
        else -> Side.SAME
    }

    const val PHONE_OLDER_WORDS =
        "This phone's Atlas is older than your PC's. Say \"update my phone\" to update it."
    const val PC_OLDER_WORDS =
        "Your PC's Atlas is older than this phone's, so newer things here won't work yet. " +
            "On the PC, open Settings, then Updates, and press Update everything."
    const val BOTH_WORDS =
        "This phone and your PC are on different versions of Atlas. Say \"update my phone\" " +
            "here, and press Update everything on the PC."
    const val CARD_PAUSED =
        "Approve is paused: this card has details this older phone app can't show. " +
            "Update this phone, or approve it on your PC. Deny still works."

    fun words(side: Side): String? = when (side) {
        Side.SAME -> null
        Side.PHONE_OLDER -> PHONE_OLDER_WORDS
        Side.PC_OLDER -> PC_OLDER_WORDS
        Side.BOTH -> BOTH_WORDS
    }

    /**
     * Every capability `/api/version` can name (jarvis_events._capability_probe);
     * `backend/test_match.py` fails if the PC gains one that is not here.
     */
    val KNOWN_CAPABILITIES = setOf(
        "appearance", "approvals", "connectors", "lockdown", "memory", "models",
        "owner_check", "pairing", "persona", "power", "private_chat", "retrieve_count",
        "skills", "stop_all", "temporary_chat", "think_per_question", "voice", "voiceprint",
    )

    /**
     * Every field a waiting approval card can carry (jarvis_gate.pending()),
     * the "rating" jarvis_card_risk adds to it, and the ones [normalisePendingRow] adds itself; `backend/test_match.py`
     * fails if the gate gains one that is not here.
     */
    val KNOWN_CARD_FIELDS = setOf(
        "id", "action", "tier", "detail", "prompt", "created", "waited_until", "risk",
        "notice", "raised", "options", "task", "task_id", "source", "title", "summary",
        "replaces", "replaces_kind", "replaces_heading", "replaces_note", "expires_in",
        "expires_at_ms", "hidden_bytes", "hidden_bytes_more", "cost", "everyday",
        "sign_text", "summary_hidden", "form_picture", "unknown_fields", "rating",
        "undo_note", "cut",
    )

    fun unknownCapabilities(names: Set<String>): Set<String> = names - KNOWN_CAPABILITIES

    /** The names on a raw card row this app does not know, ignoring empty ones. */
    fun unknownCardFields(row: JsonObject): List<String> =
        row.filter { (name, value) -> name !in KNOWN_CARD_FIELDS && says(value) }.keys.sorted()

    private fun says(value: JsonElement): Boolean = when (value) {
        is JsonNull -> false
        is JsonObject -> value.isNotEmpty()
        is JsonArray -> value.isNotEmpty()
        is JsonPrimitive -> if (value.isString) value.content.isNotBlank() else value.booleanOrNull != false
    }

    /** The body of `POST /api/match`. */
    fun body(routes: List<String>, phoneOlder: Boolean): String = JsonObject(
        mapOf(
            "routes" to JsonArray(routes.map { JsonPrimitive(it) }),
            "phone_older" to JsonPrimitive(phoneOlder),
        ),
    ).toString()

    /** Whether the PC's answer says it is older; null when it did not say. */
    fun pcOlder(answer: JsonObject): Boolean? =
        (answer["pc_older"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
}
