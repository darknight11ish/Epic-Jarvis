package com.jarvis.client.net

import java.util.Locale
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * "Preset suggestions" on the phone (2026-12-12, the owner's ask for full
 * phone parity "where it makes sense"): the model advisor's preset changes,
 * the owner's opinion on them, and a benchmark of a model the PC ALREADY has.
 * The PC's routes are docs/JARVIS-API.md section 160
 * (`backend/jarvis_model_recommendations.py`, `PHONE_POSTS`).
 *
 * NOT A CATALOGUE (the owner's standing rule). The suggestions compare only
 * models already measured on the PC, and a benchmark refuses a model that is
 * not installed (409). The Hugging Face check and the advisor's list of models
 * the PC does not have stay on the PC.
 *
 * NOTHING IS APPLIED HERE. A suggestion is words; applying a preset is still
 * the carded `/api/work/apply` the phone's preset control already uses. A
 * benchmark LOADS the model on the PC for a moment, so the runtime holds it on
 * a stale link. Every sentence shown is the PC's own (`why`, `error`, `note`),
 * and a missing number is never shown as zero.
 *
 * Kept apart from the screen so it is tested on the JVM.
 */
object PresetAdvice {
    const val RECOMMEND_PATH = "/api/presets/recommend"
    const val OPINION_PATH = "/api/presets/recommend/opinion"
    const val BENCHMARK_PATH = "/api/models/benchmark"

    /** The PC's own cap (`MAX_OPINION_CHARS` is larger; this box refuses first). */
    const val MAX_OPINION_CHARS = 500

    const val TITLE = "Preset suggestions"
    const val SCOPE =
        "Suggestions use only models already measured on your PC. Nothing changes until you apply a preset, which asks first."
    const val ASK = "Ask for suggestions"
    const val OPINION_HINT = "Your opinion, e.g. \"prefer less video memory\""
    const val SEND_OPINION = "Send my opinion"
    const val BENCH_HINT = "Installed model to measure, e.g. qwen3:8b"
    const val MEASURE = "Measure it"
    const val MEASURING = "Measuring on your PC… this loads the model for a moment."
    const val ASKING = "Asking your PC…"
    const val NONE = "Your PC has no preset changes to suggest from what it has measured."
    const val OLD_PC = "Your PC's Atlas keeps this on the PC. Update Atlas on the PC once, then it works here."
    const val NOT_NOW = "Your PC couldn't answer just now. Try again in a moment."
    const val EMPTY_OPINION = "Write what you think first."
    const val EMPTY_REF = "Type the name of a model your PC already has."

    /** One suggested change to one preset, in the PC's words. */
    data class Change(val row: String, val from: String, val to: String, val why: String)

    data class Suggestion(val preset: String, val changes: List<Change>)

    /** The PC's answer to a suggestions or opinion call. */
    data class Advice(val suggestions: List<Suggestion>, val words: String, val note: String)

    /** The PC's answer to a benchmark. */
    data class Measured(val ok: Boolean, val line: String, val note: String)

    private fun text(element: Any?): String =
        ((element as? JsonPrimitive)?.contentOrNull ?: "").trim()

    private fun number(element: Any?): String {
        val prim = element as? JsonPrimitive ?: return ""
        val d = prim.doubleOrNull ?: return text(prim)
        return if (d == Math.floor(d) && !d.isInfinite()) {
            String.format(Locale.US, "%,d", d.toLong())
        } else {
            String.format(Locale.US, "%.1f", d)
        }
    }

    /** What the row's name means to the owner. */
    fun rowWords(row: String): String = when (row) {
        "model" -> "Model"
        "lane" -> "Graphics card"
        "context" -> "Conversation length"
        else -> row.replaceFirstChar { it.uppercase() }
    }

    /** One change as one line: "Model: a → b". */
    fun changeLine(change: Change): String =
        "${rowWords(change.row)}: ${change.from} → ${change.to}"

    fun advice(obj: JsonObject): Advice {
        val list = obj["recommendations"] as? JsonArray ?: JsonArray(emptyList())
        val suggestions = list.mapNotNull { item ->
            val o = item as? JsonObject ?: return@mapNotNull null
            val preset = text(o["preset"])
            val changes = (o["changes"] as? JsonArray ?: JsonArray(emptyList())).mapNotNull { c ->
                val co = c as? JsonObject ?: return@mapNotNull null
                val row = text(co["row"])
                if (row.isEmpty()) return@mapNotNull null
                Change(row, number(co["from"]), number(co["to"]), text(co["why"]))
            }
            if (preset.isEmpty() || changes.isEmpty()) null else Suggestion(preset, changes)
        }
        val error = text(obj["error"])
        val words = when {
            error.isNotEmpty() -> error.replaceFirstChar { it.uppercase() }
            suggestions.isEmpty() -> NONE
            else -> ""
        }
        return Advice(suggestions, words, text(obj["note"]))
    }

    fun measured(obj: JsonObject): Measured {
        val ok = (obj["ok"] as? JsonPrimitive)?.contentOrNull == "true"
        val ref = text(obj["ref"])
        if (!ok) {
            // Not capitalised: the PC's sentence often starts with the model's
            // own name, which is lower case ("qwen3:8b is not installed").
            val why = text(obj["error"]).ifEmpty { NOT_NOW }
            return Measured(false, why, "")
        }
        val parts = mutableListOf<String>()
        number(obj["tokens_per_s"]).takeIf { it.isNotEmpty() }?.let { parts += "$it tokens a second" }
        number(obj["vram_gb"]).takeIf { it.isNotEmpty() }?.let { parts += "$it GB of video memory" }
        number(obj["context_tokens"]).takeIf { it.isNotEmpty() }?.let { parts += "$it-token context" }
        val line = if (parts.isEmpty()) "Measured $ref on your PC." else "Measured on your PC: $ref, ${parts.joinToString(", ")}."
        return Measured(true, line, text(obj["note"]))
    }

    /** One raw answer: the status and the body, kept so the PC's own words survive. */
    data class Reply(val code: Int, val body: JsonObject?)

    const val BAD_KEY = "Your PC didn't accept this phone's key."

    /**
     * Words for an answer that is not a success, or null for a success. An
     * older PC refuses these routes with 403 and its PC-only sentence, or has
     * no route (404): both mean "update the PC", not a bad key.
     */
    fun problem(reply: Reply): String? {
        val code = reply.code
        if (code in 200..299 && reply.body != null) return null
        val said = text(reply.body?.get("error")).replaceFirstChar { it.uppercase() }
        return when {
            code == 0 || reply.body == null && code !in listOf(401, 403, 404) -> NOT_NOW
            code == 403 && said.contains("PC screen") -> OLD_PC
            code == 404 -> OLD_PC
            code == 401 || code == 403 -> BAD_KEY
            said.isNotEmpty() -> said
            else -> NOT_NOW
        }
    }

    /** Suggestions (or opinion) answer, as the screen shows it. */
    fun adviceOf(reply: Reply): Advice {
        val body = reply.body
        if (reply.code == 503 && body != null) return advice(body)
        problem(reply)?.let { return Advice(emptyList(), it, "") }
        return advice(body ?: JsonObject(emptyMap()))
    }

    /** Benchmark answer, as the screen shows it. */
    fun measuredOf(reply: Reply): Measured {
        val body = reply.body
        if (body != null && reply.code in listOf(400, 409, 503)) return measured(body)
        problem(reply)?.let { return Measured(false, it, "") }
        return measured(body ?: JsonObject(emptyMap()))
    }

    fun opinionBody(textValue: String): String =
        JsonObject(mapOf("text" to JsonPrimitive(textValue.trim().take(MAX_OPINION_CHARS)))).toString()

    fun benchmarkBody(ref: String): String =
        JsonObject(mapOf("ref" to JsonPrimitive(ref.trim()))).toString()
}
