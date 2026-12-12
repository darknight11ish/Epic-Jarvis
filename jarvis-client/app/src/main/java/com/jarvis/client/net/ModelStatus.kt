package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Loaded now" and "Measured results" on the phone (2026-12-12): what is
 * loaded into Atlas on the PC right now, and what benchmarks have already
 * measured there. The PC's two reads are documented in docs/JARVIS-API.md
 * sections 160.1 and 160.2 (`backend/jarvis_model_resources.py`, served by
 * `backend/jarvis_model_recommendations.py`).
 *
 * WHY THE PHONE HAS THEM NOW. They were the desktop's alone until the owner
 * made the phone their main app and asked for every feature to work there.
 * The PC lets a paired phone make exactly these two reads
 * (`jarvis_model_recommendations.PHONE_READABLE`); everything else on the
 * model advisor stays on the PC.
 *
 * WHAT IT IS NOT. Not a model catalogue (the owner's standing rule): neither
 * answer names a model the PC does not already have. Not a control: nothing
 * here loads, switches, measures or downloads anything. Every sentence shown
 * is the PC's own (`words`, `warnings`, a run's `words`), never one made up
 * here, and a missing number is never shown as zero.
 */
object ModelStatus {
    const val RESOURCES_PATH = "/api/models/resources"
    const val MEASURED_PATH = "/api/models/measured"

    /** How many stored runs or scorecards the plate lists under the summary. */
    const val ROWS_SHOWN = 5

    const val SCOPE =
        "Read-only. This shows what your PC reports. Nothing is loaded, switched or measured."

    const val OLD_PC =
        "This PC's Atlas keeps this on the PC. Update Atlas on the PC once, then it shows here."

    const val REFUSED =
        "Your PC didn't let this phone read it. If the rest of the app works, update Atlas on the PC."

    const val NO_WORDS = "Your PC answered, but said nothing to show."

    const val NOT_NOW = "Your PC couldn't read this just now. Try Refresh in a moment."

    /** One stored speed run or scorecard, as the PC worded it. */
    data class Row(val day: String, val title: String, val words: String)

    /** One answer: the PC's own lines, its warnings, and when it read them. */
    data class View(
        val available: Boolean,
        val lines: List<String>,
        val warnings: List<String>,
        val readAt: String?,
        val rows: List<Row>,
    )

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    /** A list of strings; anything that is not a non-empty string is dropped. */
    private fun JsonObject.texts(key: String): List<String> =
        (this[key] as? JsonArray).orEmpty().mapNotNull { el ->
            (el as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
        }

    /**
     * Reads either answer. `available: false` keeps the PC's `why` as its one
     * line, so an empty or missing module is said, never hidden.
     */
    fun view(answer: JsonObject): View {
        val available = (answer["available"] as? JsonPrimitive)?.booleanOrNull != false
        val lines = answer.texts("words").ifEmpty { listOfNotNull(answer.str("why")) }
        return View(
            available = available,
            lines = lines,
            warnings = answer.texts("warnings"),
            readAt = answer.str("read_at_words"),
            rows = rows(answer),
        )
    }

    /**
     * The newest stored runs, then scorecards, at most [ROWS_SHOWN] in all.
     * `resources` has neither list, so it has no rows.
     */
    fun rows(answer: JsonObject): List<Row> {
        val runs = (answer["runs"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val words = o.str("words") ?: return@mapNotNull null
            Row(o.str("day").orEmpty(), o.str("model") ?: "Speed run", words)
        }
        val cards = (answer["scorecards"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val words = o.str("words") ?: return@mapNotNull null
            val title = listOfNotNull(o.str("suite_label"), o.str("model")).joinToString(", ")
            Row(o.str("day").orEmpty(), title.ifEmpty { "Scorecard" }, words)
        }
        return (runs + cards).take(ROWS_SHOWN)
    }

    /** "Read at 14:02:11" - only when the PC said when. */
    fun readAtLine(v: View): String? = v.readAt?.let { "Read on the PC at $it." }

    /** The words for a failed read, or null to use the app's usual notice. */
    fun failure(e: ApiError): String? = when (e) {
        ApiError.NotFound -> OLD_PC
        ApiError.NotAvailable -> NOT_NOW
        ApiError.BadToken -> REFUSED
        else -> null
    }
}
