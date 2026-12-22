package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * "What's new" for a newer build: every change since the one on this phone.
 *
 * CI publishes `client-changes.json` beside the APK (`tools/gen_client_changes.py`):
 * the plain-words change notes, each with the time it reached `main`. The phone
 * keeps those newer than its own commit, however many builds it skipped.
 *
 * Pure, for the JVM tests; the request is [com.jarvis.client.platform.UpdateChecker].
 */
object ReleaseNotes {

    const val URL = UpdateCheck.REPO_URL + "/releases/download/client-latest/client-changes.json"

    /** `tools/gen_client_changes.py` keeps the file under this. */
    const val MAX_BYTES = 512 * 1024

    const val HEADING = "What's new since your version"
    const val SHOW_MORE = "Show more"
    const val SHOW_LESS = "Show less"
    const val OLDER_NOT_LISTED =
        "Your version is very old, so the oldest changes are not listed. The release page has the history."

    data class Change(val title: String, val detail: String)

    /** [olderMissing] is true when changes older than the file holds may be missing. */
    data class Since(val changes: List<Change>, val olderMissing: Boolean)

    fun count(n: Int): String = if (n == 1) "1 change" else "$n changes"

    /**
     * The changes newer than [ownCommitSeconds], newest first. Null when the
     * answer is unreadable, when this build does not know its own time, or when
     * nothing is newer: the card then shows the release page's short list.
     */
    fun since(body: String?, ownCommitSeconds: Long): Since? {
        if (body == null || ownCommitSeconds <= 0) return null
        val obj = runCatching { JarvisJson.parseToJsonElement(body) as? JsonObject }.getOrNull() ?: return null
        val all = (obj["changes"] as? JsonArray).orEmpty().mapNotNull { item ->
            val o = item as? JsonObject ?: return@mapNotNull null
            val at = (o["at"] as? JsonPrimitive)?.content?.toLongOrNull() ?: return@mapNotNull null
            val title = text(o, "title")?.takeIf { it.isNotBlank() } ?: return@mapNotNull null
            at to Change(title, text(o, "detail").orEmpty())
        }
        val newer = all.filter { it.first > ownCommitSeconds }
        if (newer.isEmpty()) return null
        val complete = (obj["complete"] as? JsonPrimitive)?.content == "true"
        // Cut short only when even the oldest entry in the file is newer than us.
        return Since(newer.map { it.second }, olderMissing = !complete && newer.size == all.size)
    }

    private fun text(o: JsonObject, key: String): String? =
        (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.content
}
