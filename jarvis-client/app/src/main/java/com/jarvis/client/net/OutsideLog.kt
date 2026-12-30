package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * "What left this PC" (2026-12-21; backend/jarvis_outside_log.py,
 * `GET /api/outside-log`): every outside connection the PC's Atlas made - when,
 * which feature, which service, how big. Never what was said and never a key; the
 * PC keeps the list and the phone only reads it. The desktop draws the same list
 * (jarvis-desktop/src/outside-log.js). The phone's own connections (its update
 * download) are not in it, and the PC's sentences under the list say so
 * ([View.cannotSee]). Pure, so a test drives it with JSON.
 */
object OutsideLog {
    const val PATH = "/api/outside-log"
    const val TITLE = "What left this PC"
    const val NOTE = "Every time Atlas reached outside this PC: when, which feature, which service and how much. " +
        "Never what was said, and never a password or key. This list stays on your PC."
    const val NONE = "Nothing has left this PC in this time."
    const val SEE_TITLE = "What this list cannot see"

    data class Row(
        val at: Long,
        val feature: String,
        val service: String,
        val home: Boolean,
        val connections: Int,
        val bytesOut: Long,
        val bytesIn: Long,
    ) {
        val where: String get() = if (home) "Home network" else "Internet"
        val size: String get() = "${bytes(bytesOut)} out, ${bytes(bytesIn)} in"
    }

    /** One entry of the send record (backend/jarvis_send_record.py): words only. */
    data class Send(val at: Long, val what: String, val host: String, val detail: String)

    /** The send record as the PC wrote it; null from a PC that keeps none. */
    data class Sends(val title: String, val note: String, val none: String, val limits: String, val rows: List<Send>)

    data class View(
        val days: Int,
        val rows: List<Row>,
        val bytesOut: Long,
        val bytesIn: Long,
        val cannotSee: List<String>,
        val why: String,
        val available: Boolean,
        val sends: Sends? = null,
    )

    fun view(obj: JsonObject): View {
        fun JsonObject.long(k: String): Long = (this[k] as? JsonPrimitive)?.doubleOrNull?.toLong() ?: 0L
        fun JsonObject.text(k: String): String = (this[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()
        val rows = (obj["items"] as? JsonArray).orEmpty().mapNotNull { raw ->
            val o = raw as? JsonObject ?: return@mapNotNull null
            Row(
                at = o.long("at"),
                feature = o.text("feature").ifEmpty { "Atlas" },
                service = o.text("service").ifEmpty { o.text("host") },
                home = o.text("where") == "home",
                connections = o.long("connections").toInt().coerceAtLeast(1),
                bytesOut = o.long("bytes_out"),
                bytesIn = o.long("bytes_in"),
            )
        }
        val sends = (obj["sends"] as? JsonObject)?.let { s ->
            Sends(
                title = s.text("title"),
                note = s.text("note"),
                none = s.text("none"),
                limits = s.text("limits"),
                rows = (s["items"] as? JsonArray).orEmpty().mapNotNull { raw ->
                    val o = raw as? JsonObject ?: return@mapNotNull null
                    val size = o.long("bytes")
                    Send(
                        at = o.long("at"),
                        what = "${o.text("feature").ifEmpty { "Atlas" }}: ${o.text("kind")}",
                        host = o.text("host"),
                        detail = listOf(
                            o.text("status"),
                            if (size > 0) bytes(size) else "",
                            o.text("allowed").let { if (it.isEmpty()) "" else "Allowed by $it" },
                        ).filter { it.isNotEmpty() }.joinToString(" · "),
                    )
                },
            )
        }
        val see = (obj["cannot_see"] as? JsonArray).orEmpty().mapNotNull {
            (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull
        }
        return View(
            days = obj.long("days").toInt().coerceAtLeast(1),
            rows = rows,
            bytesOut = obj.long("bytes_out"),
            bytesIn = obj.long("bytes_in"),
            cannotSee = see,
            why = obj.text("why"),
            available = (obj["available"] as? JsonPrimitive)?.contentOrNull != "false",
            sends = sends,
        )
    }

    /** 12 B, 2.0 KB, 5.0 MB, 1.2 GB. */
    fun bytes(n: Long): String = when {
        n < 1024 -> "$n B"
        n < 1024 * 1024 -> "${one(n / 1024.0)} KB"
        n < 1024L * 1024 * 1024 -> "${one(n / 1048576.0)} MB"
        else -> "${one(n / 1073741824.0)} GB"
    }

    private fun one(v: Double): String = if (v < 10) String.format(java.util.Locale.US, "%.1f", v) else v.toLong().toString()
}
