package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * Branch chats (docs/JARVIS-API.md section 18.12): pick messages of a kept
 * chat into a new, incognito or cloud chat, and merge a branch back.
 *
 * The PC does the copying. A cloud branch is only TEXT for the message box:
 * nothing goes anywhere until the owner sends it, and the ordinary "what
 * leaves" card and privacy gates then apply. Pure Kotlin, so ChatBranchTest
 * runs it on a plain JVM.
 */
object ChatBranch {
    const val BRANCH_PATH = "/api/conversations/branch"
    const val MERGE_BACK_PATH = "/api/conversations/merge_back"
    const val UNMERGE_BACK_PATH = "/api/conversations/unmerge_back"

    const val NORMAL = "normal"
    const val INCOGNITO = "incognito"
    const val CLOUD = "cloud"

    const val BUTTON = "Branch…"
    const val PICK_HINT = "Tick the messages to take. A question and its answer go together."
    const val NEW_CHAT = "New chat"
    const val INCOGNITO_CHAT = "Incognito chat"
    const val CLOUD_CHAT = "Cloud chat"
    const val CLOUD_QUESTION = "Question for the cloud"
    const val CANCEL = "Cancel"
    const val MERGE_BACK = "Merge back"
    const val MERGE_SUMMARY = "Merge a summary"
    const val UNDO = "Undo merge back"
    const val NONE_PICKED = "Tick at least one message first."
    const val NO_QUESTION = "Type the question for the cloud first."
    const val OLD_PC = "This PC's Atlas cannot branch chats yet. Update it, then try again."
    const val FAILED = "Your PC did not do that."
    const val CAME_WITH_YOU = "These messages came with you. Nothing here is saved, and it cannot be merged back."
    const val CLOUD_NOTE = "Nothing has been sent. The box shows exactly what would go. " +
        "Follow-up questions do not carry these messages with them."
    const val BOX_BUSY = "The message box already has words in it. Send or clear them, then try again."

    fun branchedFrom(title: String, fresh: Int) = "Branched from \"$title\". New messages here: $fresh."

    fun body(chatId: String, picks: Collection<Int>, mode: String, question: String = ""): String =
        buildJsonObject {
            put("id", chatId)
            put("picks", JsonArray(picks.sorted().map { JsonPrimitive(it) }))
            put("mode", mode)
            if (mode == CLOUD) put("question", question)
        }.toString()

    fun mergeBody(chatId: String, summary: Boolean): String = buildJsonObject {
        put("id", chatId)
        put("summary", summary)
    }.toString()

    fun undoBody(chatId: String): String = buildJsonObject { put("id", chatId) }.toString()

    /** One picked message carried into an incognito chat. */
    data class Said(val role: String, val text: String, val provenance: String?)

    /** [ok] false: [said] is the PC's own sentence for why. */
    data class Result(
        val ok: Boolean,
        val said: String = "",
        val id: String? = null,
        val title: String = "",
        /** Cloud: the exact words for the box. */
        val text: String = "",
        /** Incognito: the picked messages. */
        val messages: List<Said> = emptyList(),
    )

    private fun JsonObject.string(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    fun result(body: JsonObject?): Result {
        if (body == null) return Result(false, FAILED)
        if ((body["ok"] as? JsonPrimitive)?.booleanOrNull != true) {
            return Result(false, body.string("message") ?: FAILED)
        }
        val messages = (body["messages"] as? JsonArray).orEmpty().mapNotNull { m ->
            val o = m as? JsonObject ?: return@mapNotNull null
            val role = o.string("role") ?: return@mapNotNull null
            Said(role, o.string("content").orEmpty(), o.string("provenance"))
        }
        return Result(
            true,
            id = body.string("id"),
            title = body.string("title").orEmpty(),
            text = body.string("text").orEmpty(),
            messages = messages,
        )
    }
}
