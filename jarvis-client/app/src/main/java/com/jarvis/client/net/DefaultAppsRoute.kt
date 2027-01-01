package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.net.URLEncoder

/**
 * Directions and default apps asked for by chat or Atlas Live (the PC's
 * `jarvis_default_apps.py`; JARVIS-API "Default apps and directions"). The
 * answer's `X-Jarvis-Route` carries `default_apps: {"do": ...}` and this phone
 * does it: the list of default apps is the phone's own and the PC never sees
 * it. The places are the owner's own words, passed to the maps app they chose.
 *
 * Pure, no Android: `DefaultAppsRouteTest`.
 */
object DefaultAppsRoute {
    const val GOOGLE_MAPS = "com.google.android.apps.maps"
    const val MAX_STOPS = 10

    val CATEGORIES = linkedMapOf(
        "maps" to "Maps", "browser" to "Web browser", "email" to "Email",
        "music" to "Music", "texting" to "Text messages", "calendar" to "Calendar",
    )
    private val MODES = listOf("driving", "walking", "bicycling", "transit")
    private val DOS = listOf("directions", "open", "show", "refresh", "delete", "ask")

    data class Request(
        val action: String,
        val category: String = "",
        val app: String = "",
        val stops: List<String> = emptyList(),
        val mode: String = "driving",
    )

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim().orEmpty()

    /** What the header asks, or null: anything malformed is silence. */
    fun fromRoute(header: String?): Request? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val body = root["default_apps"] as? JsonObject ?: return null
        val action = body.text("do")
        if (action !in DOS) return null
        val category = body.text("category")
        if (action == "open" && category !in CATEGORIES) return null
        val stops = (body["stops"] as? JsonArray).orEmpty().mapNotNull {
            (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content?.trim()?.takeIf { s -> s.isNotEmpty() }
        }
        if (action == "directions" && (stops.isEmpty() || stops.size > MAX_STOPS)) return null
        val mode = body.text("mode").takeIf { it in MODES } ?: "driving"
        return Request(action, category, body.text("app").take(40), stops, mode)
    }

    private fun encode(text: String) = URLEncoder.encode(text, "UTF-8").replace("+", "%20")

    /** Google Maps' documented directions link: the last stop is the destination. */
    fun mapsUrl(stops: List<String>, mode: String): String {
        val url = "https://www.google.com/maps/dir/?api=1&destination=${encode(stops.last())}" +
            "&travelmode=$mode"
        if (stops.size == 1) return url
        return url + "&waypoints=" + stops.dropLast(1).joinToString("%7C") { encode(it) }
    }

    /** One place, which is all a `geo:` link carries. */
    fun geoUri(place: String): String = "geo:0,0?q=${encode(place)}"

    /** The address to open, and a sentence to show when stops were left out. */
    data class Plan(val address: String, val note: String)

    /**
     * How to hand [stops] to the maps app [pkg] ("" = none is set, so Android
     * asks). Only Google Maps takes several stops from a link.
     */
    fun plan(pkg: String, appName: String, stops: List<String>, mode: String): Plan = when {
        pkg.isEmpty() || pkg == GOOGLE_MAPS -> Plan(mapsUrl(stops, mode), "")
        stops.size == 1 -> Plan(geoUri(stops[0]), "")
        else -> Plan(
            geoUri(stops[0]),
            "$appName takes one place from Atlas, so only ${stops[0]} is opened. " +
                "Still to go: ${stops.drop(1).joinToString(", then ")}.",
        )
    }
}
