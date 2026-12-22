package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull

/**
 * Watching a website job (2026-12-20; the PC's backend/jarvis_web_tasks.py
 * part 4, docs/JARVIS-API.md `GET /api/browser/live`).
 *
 * While Atlas works on a website, the PC says where and which step in one
 * line, and - only while the owner has the Watch view open on Home - hands
 * back ONE picture of that browser tab (`?picture=1`), taken after the last
 * step. The picture is held in memory for the screen only, never saved, and
 * dropped when Watch closes or the job ends. Ignoring the line changes
 * nothing about the job.
 *
 * Pure Kotlin (no Android), so BrowserLiveTest runs it.
 */
object BrowserLive {
    const val PATH = "/api/browser/live"
    const val PICTURE_PATH = "$PATH?picture=1"

    const val WATCH = "Watch"
    const val HIDE = "Hide"
    const val PICTURE_LABEL = "The website Atlas is working on"

    data class Status(
        val running: Boolean,
        val words: String,
        val site: String,
        val step: Int,
        val total: Int,
        val waiting: Boolean,
        /** Base64 JPEG, only when asked for and the PC has one. */
        val jpeg: String?,
        /** Why there is no picture (switched off, no window yet), or "". */
        val pictureWords: String,
    )

    private val BASE64 = Regex("^[A-Za-z0-9+/=]+$")

    private fun str(o: JsonObject, key: String): String =
        (o[key] as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()

    fun parse(o: JsonObject): Status {
        val running = (o["running"] as? JsonPrimitive)?.booleanOrNull == true
        val jpeg = str(o, "jpeg").takeIf { it.isNotEmpty() && BASE64.matches(it) }
        return Status(
            running = running,
            words = str(o, "words").take(200),
            site = str(o, "site").take(120),
            step = (o["step"] as? JsonPrimitive)?.intOrNull ?: 0,
            total = (o["total"] as? JsonPrimitive)?.intOrNull ?: 0,
            waiting = (o["waiting"] as? JsonPrimitive)?.booleanOrNull == true,
            jpeg = if (running) jpeg else null,
            pictureWords = str(o, "picture_words").take(300),
        )
    }

    /** Ask for a picture only while Watch is open. */
    fun pathFor(watching: Boolean): String = if (watching) PICTURE_PATH else PATH

    /** How long to wait before the next read, in milliseconds. */
    fun pollMs(watching: Boolean): Long = if (watching) 1500L else 4000L
}
