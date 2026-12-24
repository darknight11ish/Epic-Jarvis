package com.jarvis.client.net

import com.jarvis.client.face.MiniAgent
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Mini agents at work (2026-12-24, docs/JARVIS-API.md "Mini agents"): what the
 * PC says about each one while a job runs (backend/jarvis_helpers.py
 * `snapshot`) - its name, its state and a fixed phrase. Never the job, a
 * search, an address or anything it read.
 *
 * It comes twice: on the event stream as [EVENT], for the face, and in
 * `GET /api/task` as `agents`, for the Task progress plate ([TaskProgress]).
 * Nothing here asks the PC for anything.
 *
 * No Android in this file, so the JVM tests can hold it (MiniAgentsTest.kt).
 * The desktop's half is jarvis-link.js `noteAgents` and task-progress.js.
 */
object MiniAgents {
    const val EVENT = "mini_agents"

    /** The kind of its row on the "Now" list. */
    const val KIND = "mini_agents"

    /**
     * The PC says it again every 20 seconds while a job runs, so one that goes
     * quiet for a minute is dropped; the finished ones stay 8 seconds.
     */
    const val KEEP_MS = 60_000L
    const val DONE_MS = 8_000L

    /** Each state, in the word shown. A state not here is left out, never guessed. */
    val WORDS: Map<String, String> = linkedMapOf(
        "waiting" to "waiting", "working" to "working", "needs_you" to "needs you", "stuck" to "stuck",
        "done" to "finished", "failed" to "could not finish", "stopped" to "stopped",
    )
    private val AT_REST = setOf("done", "failed", "stopped")
    private val BEGUN = setOf("running", "combining", "done", "stopped")

    /** One row of the plate. */
    data class Row(val n: Int, val name: String, val state: String, val doing: String) {
        val canStop: Boolean get() = state !in AT_REST

        /** "Moth: needs you, waiting for your yes to read its web pages"; the state's word is never said twice. */
        val line: String
            get() {
                val word = WORDS[state].orEmpty()
                return "$name: " + when {
                    !canStop || doing.isEmpty() -> word
                    doing.startsWith(word) -> doing
                    else -> "$word, $doing"
                }
            }
    }

    /** What the face is given: who, how each stands, and how long that may be shown. */
    data class Shown(val list: List<MiniAgent>, val keepMs: Long)

    private fun items(data: JsonElement?): List<Row> =
        ((data as? JsonObject)?.get("items") as? JsonArray).orEmpty().take(5).mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            fun text(k: String) = (o[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
            val n = (o["n"] as? JsonPrimitive)?.intOrNull ?: return@mapNotNull null
            val name = text("name")?.trim()?.ifEmpty { null } ?: return@mapNotNull null
            val state = text("state")?.takeIf { it in WORDS } ?: return@mapNotNull null
            Row(n, name, state, text("doing")?.trim().orEmpty())
        }

    private fun active(data: JsonElement?): Boolean =
        ((data as? JsonObject)?.get("active") as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull == true

    /** The plate's rows: only while a job runs. */
    fun rows(data: JsonElement?): List<Row> = if (active(data)) items(data) else emptyList()

    /** The face's: nobody before question one's yes, because nobody has started then. */
    fun shown(data: JsonElement?): Shown? {
        val state = ((data as? JsonObject)?.get("state") as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull ?: return null
        val list = if (state in BEGUN) items(data).map { MiniAgent(it.name.lowercase(), it.state) } else emptyList()
        return Shown(list, if (active(data)) KEEP_MS else DONE_MS)
    }

    /** The body that stops ONE of them. */
    fun stopBody(n: Int): String = """{"agent":$n}"""
}
