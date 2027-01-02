package com.jarvis.client.net

import java.io.File
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.longOrNull

/**
 * "Free up space" (the owner approved the mock-up on 2026-12-29): the words,
 * what starts ticked, reading the PC's dry run, and clearing THIS phone's own
 * temporary files. The desktop's twin of the words is `free-space-rules.js`;
 * keep the two in step. Pure Kotlin, so it runs on a plain JVM.
 */
object FreeSpace {
    const val PLAN_PATH = "/api/storage/cleanup/plan"
    const val APPLY_PATH = "/api/storage/cleanup"

    const val TITLE = "Free up space"
    const val DETAIL = "Nothing goes by itself."
    const val PHONE_HEADING = "This phone"
    const val PHONE_ROW = "Temporary files on this phone"
    const val PHONE_DETAIL = "Atlas's own cache."
    const val PHONE_BUTTON = "Clear phone files"
    const val PC_HEADING = "Your PC"
    const val PC_ROW = "Clear files on your PC"
    const val PC_DETAIL = "The same list as on the PC, with the same approval card."
    const val PC_HIDE = "Hide the PC list"
    const val SAFE_HEADING = "Safe to clear"
    const val OTHER_HEADING = "Only if you tick them"
    const val NEVER = "Never touched: your memory, chats and recordings."
    const val AFTER = "Then one approval card. Nothing goes until you say yes."
    const val BUTTON = "Review and clear"
    const val MISSING = "Your PC's Atlas cannot clear space yet - run apply-patches.ps1 on the PC."
    const val LOOKING = "Looking at what can be cleared..."
    const val NONE_TICKED = "Tick at least one thing to clear."
    const val FAILED = "Atlas did not answer. Try again."

    data class Item(
        val key: String,
        val safe: Boolean,
        val ticked: Boolean,
        val title: String,
        val detail: String,
    )

    /** In the order drawn. Only the two that rebuild themselves start ticked. */
    val ROWS: List<Item> = listOf(
        Item("temp_files", true, true, "Temporary files",
            "Scratch files Atlas made over a week ago. Deleted."),
        Item("pycache", true, true, "Rebuildable cache", "Comes back by itself. Deleted."),
        Item("logs", false, false, "Old logs", "Moved aside, not deleted."),
        Item("old_deploy_snapshots", false, false, "Copies left by updates",
            "Newest 3 are always kept. Moved aside, not deleted."),
        Item("set_aside", false, false, "Set-aside files",
            "What earlier clean-ups moved aside. Deleted for good - cannot be put back."),
        Item("old_update_backups", false, false, "Old update backups",
            "Newest 3 are always kept. Deleted for good - cannot be put back."),
        Item("duplicate_call_audio", false, false, "Extra copy of call sound",
            "The recording itself stays. The spare copy is deleted for good."),
    )

    data class Size(val count: Int, val bytes: Long)

    fun planPath(): String = "$PLAN_PATH?categories=" + ROWS.joinToString(",") { it.key }

    /** `{"categories": [...]}`, only known names, in drawn order. */
    fun applyBody(ticked: Set<String>): String =
        JsonObject(mapOf("categories" to JsonArray(
            ROWS.filter { it.key in ticked }.map { JsonPrimitive(it.key) },
        ))).toString()

    /** The dry run's sizes per category, or null when it is not one. Paths are not kept. */
    fun sizes(body: JsonObject): Map<String, Size>? {
        val items = body["items"] as? JsonArray ?: return null
        val out = HashMap<String, Size>()
        for (row in ROWS) out[row.key] = Size(0, 0L)
        for (element in items) {
            val item = element as? JsonObject ?: continue
            val key = (item["category"] as? JsonPrimitive)?.contentOrNull ?: continue
            val old = out[key] ?: continue
            val bytes = (item["bytes"] as? JsonPrimitive)?.longOrNull ?: 0L
            out[key] = Size(old.count + 1, old.bytes + bytes)
        }
        return out
    }

    fun sizeWords(bytes: Long): String = when {
        bytes <= 0L -> "0 MB"
        bytes < 1024L * 1024L -> "under 1 MB"
        bytes < 1024L * 1024L * 1024L -> "%.1f MB".format(java.util.Locale.US, bytes / 1048576.0)
        else -> "%.1f GB".format(java.util.Locale.US, bytes / 1073741824.0)
    }

    fun rowSize(sizes: Map<String, Size>?, key: String): String {
        val size = sizes?.get(key) ?: return ""
        return if (size.count > 0) "${sizeWords(size.bytes)} now." else "Nothing to clear now."
    }

    /** The sentence after the PC answered the request. */
    fun answerWords(body: JsonObject): String {
        fun flag(name: String) = (body[name] as? JsonPrimitive)?.booleanOrNull == true
        fun words(name: String) = (body[name] as? JsonPrimitive)?.contentOrNull
        if (flag("nothing_to_clear")) return "There is nothing safe to clear in what you ticked."
        if (flag("waiting")) {
            val more = (body["remaining_count"] as? JsonPrimitive)?.intOrNull ?: 0
            val rest = if (more > 0) {
                " A card can list only so much: $more more are left for next time."
            } else {
                ""
            }
            return "Waiting for your approval.$rest"
        }
        return words("error") ?: words("message") ?: "Done."
    }

    // ------------------------------------------------------- this phone ----

    /** Leftover story uploads are only taken once they are this old. */
    private const val STALE_MILLIS = 24L * 60L * 60L * 1000L

    /**
     * The known-safe temporary files in the app's cache: the card pictures made
     * for sharing (made again when asked), and upload copies left behind for a
     * day or more. NEVER `received/` (files the PC sent that may not be saved
     * yet), `updates/` (an install may be waiting; it clears itself), or
     * anything else.
     */
    fun phoneFiles(cacheDir: File, now: Long = System.currentTimeMillis()): List<File> {
        val cards = File(cacheDir, "cards").listFiles()?.filter { it.isFile } ?: emptyList()
        val leftovers = cacheDir.listFiles()?.filter {
            it.isFile && it.name.startsWith("story-add-") && it.name.endsWith(".tmp") &&
                now - it.lastModified() > STALE_MILLIS
        } ?: emptyList()
        return cards + leftovers
    }

    fun phoneBytes(cacheDir: File, now: Long = System.currentTimeMillis()): Long =
        phoneFiles(cacheDir, now).sumOf { it.length() }

    /** Deletes [phoneFiles] and says how much went. */
    fun clearPhone(cacheDir: File, now: Long = System.currentTimeMillis()): String {
        var count = 0
        var bytes = 0L
        for (file in phoneFiles(cacheDir, now)) {
            val size = file.length()
            if (file.delete()) {
                count++
                bytes += size
            }
        }
        return if (count == 0) "Nothing to clear on this phone."
        else "Cleared ${sizeWords(bytes)} on this phone."
    }
}
