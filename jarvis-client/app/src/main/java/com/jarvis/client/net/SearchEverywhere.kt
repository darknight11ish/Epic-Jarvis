package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "Search everywhere" (2026-12-13; backend jarvis_search_everywhere.py,
 * `GET/POST /api/search-everywhere`): which of the owner's own places - old
 * chats, saved facts, files and notes - one "search everywhere for ..." in
 * chat or Atlas Live looks in.
 *
 * The rows are the PC's own (`sources`: id, label, on), so the phone names
 * none of the four itself and a place the PC adds later appears here without a
 * phone change. A change is ONE place on or off, at once in both directions
 * and with no card: it only narrows or restores what a private, screen-only
 * search reads (the prompt coach's shape). It is still held on a stale link
 * like every change sent to the PC (rule 4).
 */
object SearchEverywhere {
    const val PATH = "/api/search-everywhere"
    const val HEADING = "Search everywhere"

    /** The section's note, one constant so ui/SettingsSearch.kt can hold it. */
    const val NOTE =
        "Say \"search everywhere for\" and a word in chat or Atlas Live, and Atlas " +
            "looks through your old chats, saved facts, files and notes on your PC " +
            "at once. Answers stay on your screen: chats, files and notes are listed " +
            "by name only, nothing is read aloud, and nothing is sent anywhere. Turn " +
            "off a place below to leave it out."

    /** Byte for byte the desktop's MISSING (search-everywhere-settings.js). */
    const val MISSING =
        "Your PC's Atlas cannot show search everywhere yet - run apply-patches.ps1 on the PC."

    data class Place(val id: String, val label: String, val on: Boolean)

    /**
     * The PC's answer, read. Null when it carries no row this screen can draw;
     * a row without an id or a true/false `on` is dropped, never drawn as a
     * switch that says nothing.
     */
    fun parse(obj: JsonObject): List<Place>? {
        val rows = obj["sources"] as? JsonArray ?: return null
        val out = rows.mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = (o["id"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            val on = (o["on"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
            if (id.isEmpty() || on == null) return@mapNotNull null
            val label = (o["label"] as? JsonPrimitive)?.contentOrNull?.trim().orEmpty()
            Place(id, label.ifEmpty { id }, on)
        }
        return out.ifEmpty { null }
    }

    /** A PC whose Atlas has no such route yet. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** ONE change: `{"source": id, "on": true|false}` - the only body this makes. */
    fun changeBody(source: String, on: Boolean): String =
        JsonObject(mapOf("source" to JsonPrimitive(source), "on" to JsonPrimitive(on))).toString()

    /** What to tell the owner after a switch was pressed. */
    fun said(label: String, on: Boolean, outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Waiting -> outcome.said ?: "Your PC is waiting for a yes on its card."
        is DesktopWrite.Outcome.Refused -> "Not changed. ${outcome.why}"
        is DesktopWrite.Outcome.Done -> outcome.said
            ?: if (on) "$label: included in search everywhere." else "$label: left out of search everywhere."
    }
}
