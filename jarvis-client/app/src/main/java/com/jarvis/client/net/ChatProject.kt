package com.jarvis.client.net

import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * A chat that belongs to ONE project (the PC's half is `POST /api/chat` with a
 * `project` field, docs/JARVIS-API.md section 88.7; `backend/test_project_chat.py`).
 *
 * The PC gives a scoped turn that project's own instructions, pinned notes,
 * work list, goals and numbers, and only that project's remembered facts. A
 * request with no `project` is exactly the turn it always was, so this field is
 * sent ONLY while the owner has chosen a project, never as an empty value.
 *
 * How the phone keeps it safe:
 * - The choice is one chat's, in memory only. A new conversation ends it, and
 *   choosing or leaving a project starts a new conversation, so nothing said
 *   under one project is carried into another turn's context.
 * - It is never sent in Jarvis Live, and never beside Incognito: a private chat
 *   uses nothing from memory, so a project could only mislead.
 * - The phone says "inside the project" under an answer ONLY when the PC's own
 *   route header names the same project. It never claims a scope the PC did not
 *   confirm: a PC without project chats ignores the field.
 */
object ChatProject {
    /** The real `/api/chat` field name. */
    const val FIELD = "project"

    /** The PC's route header key that carries the project it really used. */
    private const val HEADER_KEY = "project"

    data class Pick(val id: String, val name: String)

    const val BUTTON = "Chat about this project"
    const val LEAVE = "Leave the project chat"

    const val INCOGNITO =
        "An Incognito chat uses nothing from memory, so it cannot be about a project. " +
            "End Incognito first."

    const val UNAVAILABLE =
        "Not connected to the desktop, so the project chat waits until the link is back."

    /** The one line shown when the owner picks a project. */
    fun started(name: String): String =
        "New chat inside the project \"$name\". Atlas will use that project's notes, work " +
            "list and numbers, and only that project's remembered facts. Go back to Home to " +
            "ask. \"New conversation\" ends it."

    const val ENDED = "Left the project. The next chat is an ordinary one."

    /** The marker above the chat box while a project chat is on. */
    fun marker(name: String): String = "Project chat: $name"

    const val MARKER_LINE =
        "Atlas uses this project's notes and numbers here. \"New conversation\" leaves it."

    /** Under an answer the PC really scoped to this project. Never said otherwise. */
    fun answeredNote(name: String): String = "Answered inside the project \"$name\"."

    /**
     * The project the PC says it scoped the answer to, from `X-Jarvis-Route`
     * (a JSON object; `"project": {"id", "name"}`), or null when the header
     * says nothing about one.
     */
    fun fromRouteHeader(header: String?): Pick? {
        if (header.isNullOrBlank()) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val p = obj[HEADER_KEY] as? JsonObject ?: return null
        val id = (p["id"] as? JsonPrimitive)?.takeIf { it !is JsonNull && it.isString }?.content
            ?.trim()?.takeIf { it.isNotEmpty() } ?: return null
        val name = (p["name"] as? JsonPrimitive)?.takeIf { it !is JsonNull && it.isString }?.content
            ?.trim().orEmpty()
        return Pick(id, name)
    }

    /**
     * The sentence to add under an answer: only when a project was sent AND the
     * PC's header names that same project. Empty otherwise, never a guess.
     */
    fun noteFor(sent: Pick?, header: String?): String? {
        if (sent == null) return null
        val confirmed = fromRouteHeader(header) ?: return null
        if (confirmed.id != sent.id) return null
        return answeredNote(confirmed.name.ifEmpty { sent.name })
    }
}
