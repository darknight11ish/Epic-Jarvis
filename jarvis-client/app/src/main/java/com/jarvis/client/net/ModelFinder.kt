package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.doubleOrNull

/**
 * "Check for new models" on the phone (the owner, 2026-12-23): the desktop's
 * list of models the PC found that fit its graphics cards. A check only looks;
 * Download is the existing install, with its approval card on the PC.
 */
object ModelFinder {
    const val LIST_PATH = "/api/models/recommendations"
    const val CHECK_PATH = "/api/models/check"

    const val TITLE = "Check for new models"
    const val NOT_CHECKED = "Not checked yet. A check asks the PC to look through the public " +
        "model libraries for models that fit its graphics cards. Nothing downloads from it."
    const val NONE = "The PC looked and found no newer model it would suggest."
    const val CHECKING = "The PC is looking. This can take a couple of minutes."
    const val NOT_MEASURED = "A model that fits is not proven better until it is measured on this PC."

    data class Candidate(val ref: String, val sizeGb: Double?, val fits: Boolean, val why: String)

    data class Found(val checked: Boolean, val candidates: List<Candidate>)

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content?.takeIf { it.isNotBlank() }

    private fun JsonObject.num(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull

    /** The PC's answer, or null when it is not one. */
    fun parse(o: JsonObject?): Found? {
        val list = o?.get("candidates") as? JsonArray ?: return null
        val rows = list.mapNotNull { el ->
            val c = el as? JsonObject ?: return@mapNotNull null
            val ref = c.str("ref") ?: return@mapNotNull null
            val fit = c.str("fit_pooled") ?: c.str("fit")
            Candidate(ref, c.num("size_gb")?.takeIf { it > 0 }, fit == "fits" || fit == "tight", c.str("why").orEmpty())
        }
        return Found(o.num("checked_at") != null, rows)
    }

    /** Only what fits is offered, as on the PC. */
    fun offered(f: Found): List<Candidate> = f.candidates.filter { it.fits }

    fun sizeLine(c: Candidate): String? = c.sizeGb?.let { String.format(java.util.Locale.US, "%.1f GB download", it) }
}
